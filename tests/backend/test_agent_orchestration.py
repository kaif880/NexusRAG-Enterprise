import json
import logging
from types import SimpleNamespace
from uuid import UUID, uuid4

import anyio
import pytest
from langsmith.run_helpers import get_tracing_context
from sqlalchemy import delete, select, text

from nexusrag.api.execution import while_connected
from nexusrag.errors import ApiError
from nexusrag.mcp_client import LocalMcpClient
from nexusrag.models.identity import AuditEvent, user_roles
from nexusrag.schemas.agents import AgentRequest, GroundedResult, RetrievalResult
from nexusrag.schemas.answers import AnswerResponse, AnswerTiming
from nexusrag.schemas.embeddings import SemanticResults
from nexusrag.services.agents import MAX_STEPS, run_agent, step
from test_document_ingestion import BASE, document_app  # noqa: F401
from test_embeddings import real_model  # noqa: F401
from test_grounded_answers import FakeAnswer, QUESTION, seed_answer
from test_postgres_identity import migration, scratch_database  # noqa: F401

ROUTE = BASE + "/agents/run"


@pytest.mark.parametrize("action", ["retrieve", "answer"])
def test_graph_routes_once_and_terminates_with_tracing_disabled(action, monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    calls = []

    async def tool(selected, body):
        assert get_tracing_context()["enabled"] is False
        calls.append((selected, body.query))
        if selected == "retrieve":
            return RetrievalResult(data=SemanticResults(results=[], latency_ms=0))
        return GroundedResult(data=AnswerResponse(
            status="insufficient_evidence", answer="No accessible evidence.", citations=[],
            timing=AnswerTiming(retrieval_ms=0, total_ms=0),
        ))

    request = AgentRequest(query="synthetic fixture", action=action)
    tools = SimpleNamespace(request_id=uuid4(), run=tool)
    result = anyio.run(run_agent, request, tools, 1)
    assert calls == [(action, request.query)]
    assert result.steps == MAX_STEPS
    assert result.request_id == tools.request_id and result.result.action == action
    with pytest.raises(ApiError, match="step limit"):
        step({"request": request, "steps": MAX_STEPS})


def test_graph_expires_and_cancels_the_tool():
    cancelled = []

    async def slow(action, body):
        try:
            await anyio.sleep_forever()
        finally:
            cancelled.append(action)

    with pytest.raises(ApiError) as error:
        anyio.run(run_agent, AgentRequest(query="synthetic fixture"), SimpleNamespace(request_id=uuid4(), run=slow), 0.05)
    assert error.value.code == "agent_timeout"
    assert cancelled == ["answer"]


def test_disconnect_cancels_graph_without_result():
    async def scenario():
        started, cancelled = anyio.Event(), anyio.Event()

        async def tool(action, body):
            started.set()
            try:
                await anyio.sleep_forever()
            finally:
                cancelled.set()

        class Disconnected:
            async def is_disconnected(self):
                await started.wait()
                return True

        with pytest.raises(ApiError) as error:
            await while_connected(
                Disconnected(), lambda: run_agent(
                    AgentRequest(query="synthetic fixture"), SimpleNamespace(request_id=uuid4(), run=tool), 5,
                ), ApiError(499, "agent_cancelled", "Cancelled."),
            )
        assert error.value.status == 499 and cancelled.is_set()

    anyio.run(scenario)


def test_unexpected_tool_error_fails_closed(monkeypatch):
    events = []
    monkeypatch.setattr("nexusrag.services.agents.logger.info", lambda event, **metadata: events.append((event, metadata)))

    async def broken(action, body):
        raise RuntimeError("internal untrusted detail")

    with pytest.raises(ApiError) as error:
        anyio.run(run_agent, AgentRequest(query="synthetic fixture"), SimpleNamespace(request_id=uuid4(), run=broken), 1)
    assert error.value.code == "agent_execution_failed"
    assert "internal untrusted detail" not in error.value.message
    assert [name for name, _ in events] == ["agent_execution_started", "agent_tool_execution", "agent_execution_finished"]
    for _, metadata in events:
        assert set(metadata["extra"]["request_fields"]) == {"request_id", "action", "outcome", "duration_ms"}
    assert events[-1][1]["extra"]["request_fields"]["outcome"] == "failed"


@pytest.mark.postgres
@pytest.mark.model
def test_agent_api_enforces_current_permissions_and_read_only_routes(document_app, real_model, monkeypatch, caplog):
    client, ingestion, admin, engineer, _, reader, _, members = document_app
    provider = FakeAnswer()
    monkeypatch.setattr(logging.getLogger("nexusrag"), "propagate", True)
    source, version, (hidden, attack) = seed_answer(document_app, real_model, provider, adversarial=True)
    assert client.post(ROUTE, json={"query": QUESTION}).status_code == 401
    assert client.post(ROUTE, headers=reader, json={"query": QUESTION}).status_code == 403
    assert client.get(f"{BASE}/documents/{source}", headers=reader).status_code == 200
    for spoof in ({"action": "run_command"}, {"tool": "upload"}, {"user_id": str(members["engineer-docs@example.com"])},
                  {"role": "admin"}, {"permissions": ["documents:read"]}):
        assert client.post(ROUTE, headers=engineer, json={"query": QUESTION} | spoof).status_code == 422
    retrieved = client.post(ROUTE, headers=engineer, json={"action": "retrieve", "query": QUESTION, "document_id": source})
    assert retrieved.status_code == 200
    assert retrieved.json()["result"]["data"]["results"][0]["version_id"] == version
    assert retrieved.json()["request_id"] == retrieved.headers["X-Request-ID"]
    assert [(event["source"], event["tool"], event["outcome"]) for event in retrieved.json()["events"]] == [
        ("mcp", "knowledge_search", "succeeded"), ("graph", "retrieve", "succeeded"),
    ]
    hidden_id = hidden.rsplit("/", 1)[-1]
    excluded = client.post(ROUTE, headers=engineer, json={"action": "retrieve", "query": QUESTION, "document_id": hidden_id})
    assert excluded.json()["result"]["data"]["results"] == []
    allowed = client.post(ROUTE, headers=admin, json={"action": "retrieve", "query": QUESTION, "document_id": hidden_id})
    assert allowed.json()["result"]["data"]["results"]
    assert provider.prompts == []
    injection = client.post(ROUTE, headers=engineer, json={"query": QUESTION, "document_id": attack.rsplit("/", 1)[-1]})
    assert injection.json()["result"]["data"]["status"] == "insufficient_evidence" and provider.prompts == []
    answered = client.post(ROUTE, headers=engineer, json={"query": QUESTION, "document_id": source})
    assert answered.status_code == 200
    assert answered.json()["result"]["data"]["citations"][0]["version_id"] == version
    assert len(provider.prompts) == 1

    valid = SemanticResults.model_validate(retrieved.json()["result"]["data"])
    private = SemanticResults.model_validate(allowed.json()["result"]["data"])
    forged = valid.model_copy(update={"results": [valid.results[0].model_copy(update={"source": {"marker": "fabricated"}})]})
    duplicate = valid.model_copy(update={"results": valid.results * 2})
    for backend_reply, body in ((private, {"action": "retrieve"}), (private, {"action": "answer"}),
                                (forged, {"action": "retrieve"}), (duplicate, {"action": "retrieve"}),
                                (valid, {"action": "retrieve", "document_id": hidden_id})):
        async def stub(self, name, arguments):
            return backend_reply

        monkeypatch.setattr(LocalMcpClient, "call", stub)
        rejected = client.post(ROUTE, headers=engineer, json={"query": QUESTION} | body)
        assert rejected.status_code == 503 and "mcp_result_unverified" in rejected.text
        assert "fabricated" not in rejected.text and "Privileged access code" not in rejected.text
    assert len(provider.prompts) == 1
    with ingestion.database.engine.begin() as db:
        db.execute(text("UPDATE documents SET visibility='private' WHERE id=:id"), {"id": source})
    revoked = client.post(ROUTE, headers=engineer, json={"query": QUESTION, "action": "retrieve", "document_id": source})
    assert revoked.status_code == 503
    with ingestion.database.engine.begin() as db:
        db.execute(delete(user_roles).where(user_roles.c.user_id == members["engineer-docs@example.com"]))
    denied = client.post(ROUTE, headers=engineer, json={"query": QUESTION, "document_id": source})
    assert denied.status_code == 403 and len(provider.prompts) == 1
    with ingestion.database.sessions() as db:
        assert db.scalar(select(AuditEvent).where(
            AuditEvent.action == "permission_denied", AuditEvent.outcome == "denied",
            AuditEvent.request_id == UUID(denied.headers["X-Request-ID"]),
            AuditEvent.actor_id == members["engineer-docs@example.com"],
        )) is not None
    logs = caplog.text
    assert "mcp_result_rejected" in logs
    assert all(marker not in logs for marker in (QUESTION, "Privileged access code", "fabricated", engineer["Authorization"]))
    print(json.dumps({"agent_security": {
        name: {"total_ms": response.json()["latency_ms"], "mcp_ms": response.json()["events"][0]["duration_ms"]}
        for name, response in (("public", retrieved), ("excluded", excluded), ("admin", allowed),
                               ("indirect_injection", injection), ("deterministic_answer", answered))
    }}))
