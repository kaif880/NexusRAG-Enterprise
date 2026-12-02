import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from nexusrag.api.errors import error_response, handle_http_error, handle_validation_error
from nexusrag.api.health import router as health_router
from nexusrag.config.logging import configure_logging
from nexusrag.config.settings import API_VERSION, Settings
from nexusrag.schemas.errors import ErrorResponse


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logger = configure_logging(settings.log_level)
    app = FastAPI(
        title="NexusRAG Enterprise API",
        version=API_VERSION,
        docs_url="/docs" if settings.expose_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.expose_docs else None,
        responses={500: {"model": ErrorResponse, "description": "Internal Server Error"}},
    )
    app.include_router(health_router)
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
        allow_origins=[str(origin).removesuffix("/") for origin in settings.cors_origins],
        allow_methods=["GET"],
        allow_headers=[],
        allow_credentials=False,
    )
    return app
