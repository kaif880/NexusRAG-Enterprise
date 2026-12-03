from typing import Annotated

from anyio import fail_after
from fastapi import APIRouter, Depends, Request
from pydantic import SecretStr, ValidationError
from starlette.requests import ClientDisconnect

from nexusrag.api.dependencies import AuthSettings, Credentials, CurrentUser, get_current_user, request_id
from nexusrag.api.execution import while_connected
from nexusrag.errors import ApiError
from nexusrag.mcp_client import LocalMcpClient
from nexusrag.schemas.agents import AgentEvent, AgentRequest, AgentResponse
from nexusrag.schemas.mcp import LocalBinding
from nexusrag.security.credentials import read_access_token
from nexusrag.services.agent_tools import AgentTools
from nexusrag.services.approval_evidence import attach_receipts
from nexusrag.services.ai_governance import audit_ai, governed_request
from nexusrag.services.agents import run_agent
from nexusrag.services.authentication import unauthorized

router = APIRouter(prefix="/agents", tags=["Read-only agents"])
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
    credentials: Credentials, actor: CurrentUser,
) -> AgentResponse:
    state = request.app.state
    database = state.database
    if database is None:
        raise ApiError(503, "database_unavailable", "The database is unavailable.")
    principal = read_access_token(settings, credentials.credentials) if credentials else None
    if principal is None:
        raise unauthorized()
    user_id, family_id = principal
    correlation = request_id(request)
    mcp_events: list[AgentEvent] = []
    async with governed_request(state, actor.id, correlation, body.action):
        url = settings.worker_db_url()
        if url is None:
            raise ApiError(503, "mcp_database_unavailable", "A restricted MCP database login is required.")
        binding = LocalBinding(
            database_url=SecretStr(url.render_as_string(hide_password=False)),
            user_id=user_id, family_id=family_id, request_id=correlation, embeddings_enabled=settings.embeddings_enabled,
            cpu_seconds=settings.mcp_cpu_seconds,
            memory_mib=settings.mcp_memory_mib,
            frame_bytes=settings.mcp_frame_bytes,
        )
        try:
            async with LocalMcpClient(binding, timeout=45 if body.action == "investigate" else 30,
                                      frame_limit=settings.mcp_frame_bytes, on_event=mcp_events.append) as mcp:
                tools = AgentTools(
                    database=database, authenticate=lambda db: get_current_user(settings, db, credentials),
                    request_id=correlation, model=state.embedding_model,
                    provider=state.ai_governance.wrap_provider(state.answer_provider),
                    embeddings_enabled=settings.embeddings_enabled, mcp=mcp,
                )
                response = await while_connected(
                    request, lambda: run_agent(body, tools, settings.agent_timeout_seconds, mcp_events=mcp_events),
                    ApiError(499, "agent_cancelled", "The agent request was cancelled."),
                )
        finally:
            if mcp_events:
                outcomes = {"succeeded": "success", "denied": "denied", "rejected": "denied"}
                await audit_ai(database, user_id, correlation, [
                    ("ai_mcp_frame_rejected" if event.outcome == "rejected" else f"mcp_{event.tool}",
                     outcomes.get(event.outcome, "failure")) for event in mcp_events
                ])
    if response.result.action == "investigate":
        attach_receipts(settings, user_id, response.result.data)
    return response
