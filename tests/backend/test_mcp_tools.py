from dataclasses import replace
from uuid import uuid4

import anyio
from mcp import ClientSession
from mcp.client.stdio import stdio_client
from pydantic import SecretStr
import pytest
from sqlalchemy import select

from nexusrag.errors import ApiError
from nexusrag.mcp_client import LocalMcpClient
from nexusrag.models.identity import AuditEvent
from nexusrag.schemas.mcp import BINDING_ENV, HealthArguments, LocalBinding, TOOL_SCHEMAS
from nexusrag.security.credentials import read_access_token
from test_document_ingestion import collection, document_app  # noqa: F401
from test_embeddings import add
from test_postgres_identity import migration, scratch_database  # noqa: F401


@pytest.mark.postgres
def test_real_stdio_discovery_validation_authorization_timeout_and_exit(document_app):
    client, ingestion, admin, engineer, _, reader, departments, _ = document_app
    library = collection(client, admin)
    public, _ = add(client, ingestion, admin, library, "public.txt", b"Public recovery instructions.")
    private, _ = add(client, ingestion, admin, library, "finance.txt", b"Finance-only recovery instructions.",
                     "department", departments[1])
    user, family = read_access_token(ingestion.settings, engineer["Authorization"].split()[1])
    correlation = uuid4()
    binding = LocalBinding(database_url=SecretStr(ingestion.database.engine.url.render_as_string(hide_password=False)),
                           user_id=user, family_id=family, request_id=correlation, embeddings_enabled=False)
    worker = LocalMcpClient(binding)

    async def exercise():
        with anyio.fail_after(30):
            async with stdio_client(worker.parameters()) as streams, ClientSession(*streams) as session:
                await session.initialize()
                catalog = await session.list_tools()
                assert {tool.name for tool in catalog.tools} == set(TOOL_SCHEMAS)
                health = await session.call_tool("service_health", {})
                assert health.structured_content == {"status": "ready"}
                found = await session.call_tool("document_lookup", {"document_id": public.rsplit("/", 1)[-1]})
                assert found.structured_content["title"] == "public.txt"
                for args in ({"document_id": "not-a-uuid"}, {"document_id": public.rsplit("/", 1)[-1], "user_id": str(user)}):
                    invalid = await session.call_tool("document_lookup", args)
                    assert invalid.is_error and invalid.structured_content == {"status": 422}
                denied = await session.call_tool("document_lookup", {"document_id": private.rsplit("/", 1)[-1]})
                assert denied.is_error and denied.structured_content == {"status": 404}
                forbidden = await session.call_tool("launch_command", {})
                assert forbidden.is_error and forbidden.structured_content == {"status": 422}
        user_id, family_id = read_access_token(ingestion.settings, reader["Authorization"].split()[1])
        employee = replace(worker, binding=binding.model_copy(update={"user_id": user_id, "family_id": family_id}))
        with pytest.raises(ApiError) as denied:
            await employee.call("service_health", HealthArguments())
        assert denied.value.status == 403
        with pytest.raises(ApiError) as timeout:
            await replace(worker, timeout=0.001).call("service_health", HealthArguments())
        assert timeout.value.code == "mcp_timeout"

        class BrokenWorker(LocalMcpClient):
            def parameters(self):
                return super().parameters().model_copy(update={"env": {BINDING_ENV: ""}})

        with pytest.raises(ApiError) as failed:
            await BrokenWorker(binding).call("service_health", HealthArguments())
        assert failed.value.code == "mcp_unavailable"

    anyio.run(exercise)
    with ingestion.database.sessions() as db:
        outcomes = set(db.execute(select(AuditEvent.action, AuditEvent.outcome).where(
            AuditEvent.request_id == correlation,
        )).all())
    assert ("mcp_document_lookup", "success") in outcomes
    assert ("mcp_document_lookup", "denied") in outcomes
