import logging
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError, TimeoutError
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from nexusrag.api.administration import router as administration_router
from nexusrag.api.agents import router as agents_router
from nexusrag.api.answers import router as answers_router
from nexusrag.api.approvals import router as approvals_router
from nexusrag.api.auth import router as auth_router
from nexusrag.api.documents import router as documents_router
from nexusrag.api.embeddings import router as embeddings_router
from nexusrag.api.errors import (
    error_response, handle_api_error, handle_database_unavailable, handle_http_error,
    handle_integrity_error, handle_validation_error,
)
from nexusrag.api.health import router as health_router
from nexusrag.api.incidents import router as incidents_router
from nexusrag.api.readiness import router as readiness_router
from nexusrag.config.logging import configure_logging
from nexusrag.config.settings import API_VERSION, Settings
from nexusrag.embeddings.model import EmbeddingModel
from nexusrag.errors import ApiError
from nexusrag.repositories.database import Database
from nexusrag.schemas.errors import ErrorResponse
from nexusrag.security.credentials import dummy_hash
from nexusrag.security.rate_limit import LoginLimiter
from nexusrag.services.answer_provider import OllamaAnswerProvider
from nexusrag.services.ai_governance import AiGovernance


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logger = configure_logging(settings.log_level)
    database_url = settings.db_url()
    database = Database(database_url) if database_url is not None else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            if settings.auth_enabled:
                dummy_hash()
            yield
        finally:
            if database is not None:
                database.close()

    app = FastAPI(
        title="NexusRAG Enterprise API",
        version=API_VERSION,
        docs_url="/docs" if settings.expose_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.expose_docs else None,
        responses={500: {"model": ErrorResponse, "description": "Internal Server Error"}},
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.login_limiter = LoginLimiter()
    app.state.embedding_model = EmbeddingModel(settings)
    app.state.answer_provider = OllamaAnswerProvider(settings) if settings.answer_provider == "ollama" else None
    app.state.ai_governance = AiGovernance(settings)
    app.include_router(health_router)
    app.include_router(readiness_router)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(administration_router, prefix="/api/v1")
    app.include_router(documents_router, prefix="/api/v1")
    app.include_router(embeddings_router, prefix="/api/v1")
    app.include_router(answers_router, prefix="/api/v1")
    app.include_router(agents_router, prefix="/api/v1")
    app.include_router(incidents_router, prefix="/api/v1")
    app.include_router(approvals_router, prefix="/api/v1")
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(IntegrityError, handle_integrity_error)
    for database_error in (OperationalError, InterfaceError, TimeoutError):
        app.add_exception_handler(database_error, handle_database_unavailable)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)

    @app.middleware("http")
    async def log_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid4())
        request.state.request_id = request_id
        start = perf_counter()
        fields = {"request_id": request_id, "method": request.method}
        level = logging.INFO

        try:
            response = await call_next(request)
        except Exception as exc:
            fields["error_type"] = type(exc).__name__
            level = logging.ERROR
            response = error_response(request, 500, "internal_error", "An unexpected error occurred.")

        response.headers["X-Request-ID"] = request_id
        if request.url.path.startswith("/api/v1/"):
            response.headers.setdefault("Cache-Control", "no-store")
        logger.log(
            level,
            "http_request",
            extra={
                "request_fields": {
                    **fields,
                    "route": getattr(request.scope.get("route"), "path", None),
                    "status_code": response.status_code,
                    "duration_ms": round((perf_counter() - start) * 1000, 2),
                }
            },
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_methods=["GET", "POST", "PATCH", "PUT"] if settings.auth_enabled else ["GET"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Protection"] if settings.auth_enabled else [],
        allow_credentials=settings.auth_enabled,
    )
    return app
