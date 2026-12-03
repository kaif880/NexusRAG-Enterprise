from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import event, insert, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from nexusrag.models.identity import AuditEvent, User, user_roles
from nexusrag.models.incidents import Incident, IncidentEvent
from nexusrag.schemas.approvals import ProposalBinding
from nexusrag.security.approval_receipts import issue_receipt
from nexusrag.security.permissions import RoleCode
from nexusrag.services import approvals, investigation_sources
from nexusrag.services.approval_evidence import seal, template_digest
from nexusrag.services.identity import load_user
from test_document_ingestion import BASE, collection, document_app  # noqa: F401
from test_embeddings import add
from test_postgres_identity import migration, scratch_database  # noqa: F401

QUEUE = BASE + "/approvals"
INCIDENTS = BASE + "/incidents"
RECOMMENDATION = "refresh_client_session"


@pytest.mark.postgres
def test_approval_migration_round_trip(scratch_database):
    migration(scratch_database, command.upgrade, "20261203_0005")
    migration(scratch_database, command.upgrade, "head")
    migration(scratch_database, command.check)
    migration(scratch_database, command.downgrade, "20261203_0005")
    migration(scratch_database, command.upgrade, "head")


@pytest.fixture
def approval_case(document_app):
    client, ingestion, admin, engineer, finance, employee, departments, members = document_app
    library = collection(client, admin)
    document, _ = add(client, ingestion, admin, library, "access.txt",
                      b"Gateway access was lost when the client session expired.\n"
                      b"Resolution action: refresh_client_session")
    ticket = client.post(INCIDENTS, headers=engineer, json={
        "title": "Gateway access", "description": "Gateway access was interrupted.",
        "severity": "medium", "priority": "p3",
    })
    assert ticket.status_code == 201, ticket.text
    incident_id = UUID(ticket.json()["id"])
    requester_id = members["engineer-docs@example.com"]

    def receipt(user_id=requester_id):
        with ingestion.database.sessions() as db:
            actor = load_user(db, user_id)
            incident = db.get(Incident, incident_id)
            source, = investigation_sources.knowledge(db, actor, incident).documents
        binding = ProposalBinding(
            id=uuid4(), incident_id=incident_id, incident_version=1, requester_id=user_id,
            recommendation=RECOMMENDATION, risk="low", template_digest=template_digest(RECOMMENDATION),
            runbook=seal(source), supporting_evidence=seal(source),
            expires=int((datetime.now(UTC) + timedelta(minutes=30)).timestamp()),
        )
        return issue_receipt(ingestion.settings, binding)

    return client, ingestion, (admin, engineer, finance, employee), members, incident_id, document, receipt


def submit(client, headers, receipt):
    result = client.post(QUEUE, headers=headers, json={"receipt": receipt})
    assert result.status_code == 200, result.text
    assert result.json()["state"] == "pending"
    return f"{QUEUE}/{result.json()['id']}"


@pytest.mark.postgres
def test_scoped_two_person_approval_and_concurrent_execution(approval_case):
    client, ingestion, (admin, engineer, finance, employee), members, incident_id, _, receipt = approval_case
    token = receipt()
    left, signature = token.rsplit(".", 1)
    altered = left + "." + ("a" if signature[0] != "a" else "b") + signature[1:]
    assert client.post(QUEUE, headers=engineer, json={"receipt": altered}).status_code == 422
    assert client.post(QUEUE, headers=admin, json={"receipt": token}).status_code == 403
    path = submit(client, engineer, token)
    assert submit(client, engineer, token) == path
    assert client.post(QUEUE, headers=engineer, json={"receipt": receipt()}).status_code == 409
    assert client.post(path + "/execute", headers=admin).status_code == 403
    assert client.post(path + "/approve", headers=engineer).status_code == 403
    assert client.get(path, headers=employee).status_code == 403
    with ingestion.database.engine.begin() as db:
        db.execute(insert(user_roles).values(user_id=members["finance-docs@example.com"], role_code=RoleCode.ADMIN))
    assert client.get(path, headers=finance).status_code == 404
    assert client.get(QUEUE, headers=finance).json()["total"] == 0
    with ingestion.database.sessions() as db:
        admin_id = db.scalar(select(User.id).where(User.email == "admin-docs@example.com"))
    self_path = submit(client, admin, receipt(admin_id))
    assert client.post(self_path + "/approve", headers=admin).status_code == 403
    with pytest.raises(DBAPIError, match="Proposal parameters are immutable"):
        with ingestion.database.engine.begin() as db:
            db.execute(text("UPDATE action_proposals SET risk='high' WHERE id=:id"),
                       {"id": UUID(path.rsplit("/", 1)[-1])})
    review = client.get(path, headers=admin).json()
    assert review["evidence_current"] and review["available_actions"] == ["approve", "reject"]
    assert "Resolution action:" in review["evidence"][0]["excerpt"]

    def call_twice(action):
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(client.post, path + "/" + action, headers=admin) for _ in range(2)]
            return [task.result() for task in requests]

    assert sorted(result.status_code for result in call_twice("approve")) == [200, 409]
    execution = call_twice("execute")
    assert all(r.status_code == 200 and r.json()["state"] == "executed" for r in execution)
    assert client.post(path + "/execute", headers=admin).json()["outcome"] == "plan_recorded"
    metrics = client.get(BASE + "/monitoring/metrics", headers=admin).json()
    for response in execution:
        assert any(trace["operation"] == "approval_execution" and trace["outcome"] == "succeeded"
                   and trace["request_id"] == response.headers["x-request-id"] for trace in metrics["traces"])
    assert path.rsplit("/", 1)[-1] not in str(metrics)
    view = client.get(f"{INCIDENTS}/{incident_id}", headers=engineer).json()
    assert (view["status"], view["version"]) == ("open", 2)
    with ingestion.database.sessions() as db:
        history = db.scalars(select(IncidentEvent).where(IncidentEvent.incident_id == incident_id,
                             IncidentEvent.action == "plan_recorded")).all()
        assert len(history) == 1 and history[0].resolution is None
        events = db.scalars(select(AuditEvent).where(AuditEvent.target_id == UUID(path.rsplit("/", 1)[-1]))).all()
        assert sum(e.action == "approval_executed" for e in events) == 1
    with pytest.raises(DBAPIError, match="Cannot remove MCP row security while a worker login is enrolled"):
        migration(ingestion.database, command.downgrade, "20261203_0005")


@pytest.mark.postgres
@pytest.mark.parametrize("change", ["reject", "expire", "version", "evidence", "approval_seal"])
def test_terminal_or_unsafe_proposals_cannot_execute(approval_case, monkeypatch, change):
    client, ingestion, (admin, engineer, _, _), _, incident_id, document, receipt = approval_case
    original_receipt = receipt()
    path = submit(client, engineer, original_receipt)
    if change == "reject":
        assert client.post(path + "/reject", headers=admin).json()["state"] == "rejected"
        assert client.post(path + "/approve", headers=admin).status_code == 409
        assert client.post(path + "/execute", headers=admin).status_code == 403
        assert client.post(QUEUE, headers=engineer, json={"receipt": original_receipt}).json()["state"] == "rejected"
        assert submit(client, engineer, receipt()) != path
    else:
        assert client.post(path + "/approve", headers=admin).json()["state"] == "approved"
        if change == "expire":
            class Later(datetime):
                @classmethod
                def now(cls, tz=None):
                    return datetime.now(tz) + timedelta(hours=1)

            monkeypatch.setattr(approvals, "datetime", Later)
        if change == "version":
            edited = client.patch(f"{INCIDENTS}/{incident_id}/classification", headers=engineer,
                                  json={"version": 1, "severity": "high", "priority": "p2"})
            assert edited.status_code == 200
        if change == "evidence":
            assert client.post(document + "/archive", headers=admin).status_code == 204
        if change == "approval_seal":
            with ingestion.database.engine.begin() as db:
                db.execute(text("UPDATE approval_decisions SET seal=:seal"), {"seal": "0" * 64})
        result = client.post(path + "/execute", headers=admin)
        if change == "approval_seal":
            assert result.status_code == 403
        else:
            assert result.status_code == 200, result.text
            assert result.json()["state"] == ("expired" if change == "expire" else "failed")
        if change == "evidence":
            assert client.get(path, headers=engineer).json()["evidence"] == []
    with ingestion.database.sessions() as db:
        assert db.scalar(select(IncidentEvent.id).where(IncidentEvent.action == "plan_recorded")) is None


@pytest.mark.postgres
def test_audit_write_failure_rolls_back_execution_and_retry_succeeds(approval_case):
    client, ingestion, (admin, engineer, _, _), _, incident_id, _, receipt = approval_case
    path = submit(client, engineer, receipt())
    assert client.post(path + "/approve", headers=admin).json()["state"] == "approved"
    engine = client.app.state.database.engine

    def fail_audit(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO audit_events") and parameters.get("action") == "approval_executed":
            raise IntegrityError("synthetic audit failure", None, RuntimeError("audit unavailable"))

    event.listen(engine, "before_cursor_execute", fail_audit)
    try:
        failed = client.post(path + "/execute", headers=admin)
        assert failed.status_code == 409, failed.text
    finally:
        event.remove(engine, "before_cursor_execute", fail_audit)
    assert client.get(path, headers=admin).json()["state"] == "approved"
    assert client.get(f"{INCIDENTS}/{incident_id}", headers=engineer).json()["version"] == 1
    with ingestion.database.sessions() as db:
        assert db.scalar(select(IncidentEvent.id).where(IncidentEvent.action == "plan_recorded")) is None
    assert client.post(path + "/execute", headers=admin).json()["state"] == "executed"
