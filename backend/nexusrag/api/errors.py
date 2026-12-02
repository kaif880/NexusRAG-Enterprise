from collections.abc import Mapping
from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from nexusrag.schemas.errors import ErrorResponse


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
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
