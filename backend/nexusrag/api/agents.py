from typing import Annotated

from anyio import fail_after
from fastapi import APIRouter, Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from starlette.requests import ClientDisconnect

from nexusrag.api.dependencies import AuthSettings, bearer, get_current_user, request_id
from nexusrag.api.execution import while_connected
from nexusrag.errors import ApiError
from nexusrag.schemas.agents import AgentRequest, AgentResponse
from nexusrag.services.agent_tools import AgentTools
from nexusrag.services.agents import run_agent
from nexusrag.services.authentication import unauthorized

router = APIRouter(prefix="/agents", tags=["Read-only agents"])
Credentials = Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
AGENT_BODY = {"requestBody": {"required": True, "content": {"application/json": {"schema": AgentRequest.model_json_schema()}}}}


async def agent_body(request: Request, credentials: Credentials) -> AgentRequest:
    if credentials is None:
        raise unauthorized()
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise ApiError(415, "invalid_agent_content_type", "Send the agent request as JSON.")
    data = bytearray()
    try:
        with fail_after(8):
            async for part in request.stream():
                if len(data) + len(part) > 4096:
                    raise ApiError(413, "agent_body_too_large", "The agent request is too large.")
                data.extend(part)
        return AgentRequest.model_validate_json(data)
    except ValidationError:
        raise ApiError(422, "invalid_agent_request", "Check the action, query, and source filters.") from None
    except TimeoutError:
        raise ApiError(408, "agent_body_timeout", "The agent request did not finish in time.") from None
    except ClientDisconnect:
        raise ApiError(499, "agent_cancelled", "The agent request was cancelled.") from None


@router.post("/run", openapi_extra=AGENT_BODY)
async def run(
    body: Annotated[AgentRequest, Depends(agent_body)], request: Request, settings: AuthSettings,
    credentials: Credentials,
) -> AgentResponse:
    state = request.app.state
    database = state.database
    if database is None:
        raise ApiError(503, "database_unavailable", "The database is unavailable.")
    tools = AgentTools(
        database=database, authenticate=lambda db: get_current_user(settings, db, credentials),
        request_id=request_id(request), model=state.embedding_model, provider=state.answer_provider,
        embeddings_enabled=settings.embeddings_enabled,
    )
    return await while_connected(
        request, lambda: run_agent(body, tools, settings.agent_timeout_seconds),
        ApiError(499, "agent_cancelled", "The agent request was cancelled."),
    )
