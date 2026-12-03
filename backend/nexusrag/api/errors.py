from collections.abc import Mapping
from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError, TimeoutError
from starlette.exceptions import HTTPException

from nexusrag.errors import ApiError
from nexusrag.schemas.errors import ErrorResponse


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request.state.error_code = code
    error = ErrorResponse(code=code, message=message, request_id=request.state.request_id)
    response = JSONResponse(status_code=status_code, content=error.model_dump(), headers=headers)
    response.headers["Cache-Control"] = "no-store"
    return response


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "Request failed."
    return error_response(request, exc.status_code, "http_error", message, exc.headers)


async def handle_validation_error(request: Request, _exc: RequestValidationError) -> JSONResponse:
    return error_response(request, 422, "validation_error", "Request validation failed.")


async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
    return error_response(request, exc.status, exc.code, exc.message, exc.headers)


async def handle_integrity_error(request: Request, _exc: IntegrityError) -> JSONResponse:
    return error_response(request, 409, "resource_conflict", "The requested change conflicts with existing data.")


async def handle_database_unavailable(
    request: Request, _exc: OperationalError | InterfaceError | TimeoutError,
) -> JSONResponse:
    return error_response(request, 503, "database_unavailable", "The database is unavailable.")
