from typing import Annotated

from anyio import fail_after
from fastapi import APIRouter, Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from nexusrag.api.dependencies import AuthSettings, Db, bearer, get_current_user, request_id, require_permission
from nexusrag.api.execution import while_connected
from nexusrag.errors import ApiError
from nexusrag.models.identity import User
from nexusrag.repositories.embedding_queries import database_ready
from nexusrag.schemas.answers import AnswerQuery, AnswerResponse
from nexusrag.security.permissions import Permission, grant_permissions
from nexusrag.services.answers import generate_answer
from nexusrag.services.ai_governance import governed_request

router = APIRouter(prefix="/answers", tags=["Grounded answers"])
Read = Annotated[User, Depends(require_permission(Permission.DOCUMENT_READ))]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
ANSWER_BODY = {"requestBody": {"required": True, "content": {"application/json": {"schema": AnswerQuery.model_json_schema()}}}}


async def answer_body(request: Request, _actor: Read) -> AnswerQuery:
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise ApiError(415, "invalid_answer_content_type", "Send the answer request as JSON.")
    data = bytearray()
    try:
        with fail_after(8):
            async for part in request.stream():
                if len(data) + len(part) > 4096:
                    raise ApiError(413, "answer_body_too_large", "The answer request is too large.")
                data.extend(part)
        return AnswerQuery.model_validate_json(data)
    except ValidationError:
        raise ApiError(422, "invalid_answer_request", "Check the question and search filters.") from None
    except TimeoutError:
        raise ApiError(408, "answer_body_timeout", "The answer request did not finish in time.") from None


@router.post("", openapi_extra=ANSWER_BODY)
async def answer(
    body: Annotated[AnswerQuery, Depends(answer_body)], request: Request, settings: AuthSettings,
    db: Db, actor: Read, credentials: Credentials,
) -> AnswerResponse:
    def reauthorize() -> User:
        user = get_current_user(settings, db, credentials)
        if Permission.DOCUMENT_READ not in grant_permissions([role.code for role in user.roles]):
            raise ApiError(403, "permission_denied", "You do not have permission to read documents.")
        return user

    state = request.app.state
    async with governed_request(state, actor.id, request_id(request), "answer"):
        provider = state.ai_governance.wrap_provider(state.answer_provider)
        if provider is None:
            raise ApiError(503, "answer_provider_disabled", "Local answer generation is disabled.")
        if not settings.embeddings_enabled or not await run_in_threadpool(database_ready, db):
            raise ApiError(503, "embedding_index_unavailable", "The embedding index is unavailable.")
        return await while_connected(
            request, lambda: generate_answer(db, actor, body, state.embedding_model, provider, reauthorize),
            ApiError(499, "answer_cancelled", "Answer generation was cancelled."),
        )
