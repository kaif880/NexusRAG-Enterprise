from dataclasses import replace
import os
import sys
from uuid import uuid4

import anyio
from mcp import ClientSession
from mcp.client.stdio import stdio_client
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from nexusrag.errors import ApiError
from nexusrag.mcp_client import LocalMcpClient
from nexusrag.schemas.mcp import BINDING_ENV, HealthArguments, LocalBinding, TOOL_SCHEMAS
from nexusrag.repositories.mcp_database import bind_worker_scope, require_restricted_worker
from nexusrag.security.credentials import read_access_token
from nexusrag.security.worker_access import access_policy
from nexusrag.services.identity import load_user
from test_document_ingestion import collection, document_app  # noqa: F401
from test_embeddings import add
from test_postgres_identity import migration, scratch_database  # noqa: F401


def test_worker_python_policy_denies_unrelated_io(tmp_path):
    models = tmp_path / "models"
    check = access_policy(models)
    check("open", (models / "model.onnx", "r", os.O_RDONLY))
    for event, args in (
        ("open", (tmp_path / "backend.env", "r", os.O_RDONLY)),
        ("open", (models / "model.onnx", "w", os.O_WRONLY)),
        ("socket.connect", (None, ("192.0.2.1", 443))),
        ("subprocess.Popen", ("synthetic",)),
    ):
        with pytest.raises(PermissionError):
            check(event, args)


@pytest.mark.postgres
def test_real_stdio_discovery_validation_authorization_timeout_and_exit(document_app):
    client, ingestion, admin, engineer, _, reader, departments, _ = document_app
    library = collection(client, admin)
    public, _ = add(client, ingestion, admin, library, "public.txt", b"Public recovery instructions.")
    private, _ = add(client, ingestion, admin, library, "finance.txt", b"Finance-only recovery instructions.",
                     "department", departments[1])
    user, family = read_access_token(ingestion.settings, engineer["Authorization"].split()[1])
    correlation = uuid4()
    binding = LocalBinding(database_url=ingestion.settings.mcp_database_url,
                           user_id=user, family_id=family, request_id=correlation, embeddings_enabled=False)
    worker = LocalMcpClient(binding, timeout=60)
    engine = create_engine(ingestion.settings.worker_db_url(), hide_parameters=True)
    try:
        with engine.connect() as db:
            require_restricted_worker(db)
            with Session(db) as session:
                assert session.scalar(text("SELECT count(*) FROM documents")) == 0
                bind_worker_scope(session, user, family)
                assert load_user(session, user, restricted=True).roles
                assert session.scalars(text("SELECT title FROM documents")).all() == ["public.txt"]
                admin_id, _ = read_access_token(ingestion.settings, admin["Authorization"].split()[1])
                bind_worker_scope(session, admin_id, family)
                assert session.scalar(text("SELECT count(*) FROM documents")) == 0
                bind_worker_scope(session, user, uuid4())
                assert session.scalar(text("SELECT count(*) FROM documents")) == 0
    finally:
        engine.dispose()

    async def exercise():
        with anyio.fail_after(60):
            async with stdio_client(worker.parameters()) as streams, ClientSession(*streams) as session:
                await session.initialize()
                catalog = await session.list_tools()
                assert {tool.name for tool in catalog.tools} == set(TOOL_SCHEMAS)
                health = await session.call_tool("service_health", {})
                assert health.structured_content["status"] == "ready"
                expected = {"windows_job", "windows_parent_only"} if sys.platform == "win32" else {"posix_rlimit"}
                assert health.structured_content["isolation"] in expected
                print("MCP isolation:", health.structured_content["isolation"])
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
            await BrokenWorker(binding, timeout=worker.timeout).call("service_health", HealthArguments())
        assert failed.value.code == "mcp_unavailable"

    anyio.run(exercise)
    worker_engine = create_engine(ingestion.settings.worker_db_url(), hide_parameters=True)
    try:
        with worker_engine.connect() as db:
            require_restricted_worker(db)
        for query in ("SELECT password_hash FROM users", "SELECT family_id FROM refresh_sessions",
                      "SELECT token_hash FROM refresh_sessions", "SELECT * FROM mcp_guard.logins",
                      "SELECT preview_text FROM document_versions", "SET ROLE postgres",
                      "SELECT id FROM action_proposals", "UPDATE incidents SET title='synthetic'", "DELETE FROM audit_events"):
            with pytest.raises(ProgrammingError), worker_engine.begin() as db:
                db.execute(text("SET TRANSACTION READ WRITE"))
                db.execute(text(query))
        with pytest.raises(ProgrammingError), worker_engine.begin() as db:
            db.execute(text("SET LOCAL row_security = off"))
            db.execute(text("SELECT title FROM documents"))
    finally:
        worker_engine.dispose()
    with ingestion.database.engine.connect() as db, pytest.raises(ValueError, match="excessive privileges"):
        require_restricted_worker(db)
