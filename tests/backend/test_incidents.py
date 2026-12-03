from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import inspect, insert, select, text
from sqlalchemy.exc import DBAPIError

from nexusrag.models.identity import AuditEvent, Department, user_roles
from nexusrag.models.incidents import Incident
from nexusrag.schemas.identity import UserCreate
from nexusrag.security.permissions import RoleCode
from nexusrag.services.identity import create_user
from test_document_ingestion import document_app  # noqa: F401
from test_postgres_identity import migration, scratch_database  # noqa: F401

ROUTE = "/api/v1/incidents"
BASELINE = "20261203_0004"
INCIDENT_REVISION = "20261203_0005"
PAYLOAD = {"title": "Synthetic network interruption", "description": "Office access point dropped connections.",
           "severity": "medium", "priority": "p3"}


@pytest.mark.postgres
def test_incident_migration_preserves_existing_schema(scratch_database):
    migration(scratch_database, command.upgrade, BASELINE)
    original = set(inspect(scratch_database.engine).get_table_names())
    department_id = uuid4()
    with scratch_database.sessions.begin() as db:
        db.add(Department(id=department_id, name="Existing test department"))
    migration(scratch_database, command.upgrade, INCIDENT_REVISION)
    assert set(inspect(scratch_database.engine).get_table_names()) == original | {"incidents", "incident_events"}
    with scratch_database.engine.connect() as db:
        assert db.scalar(text("SELECT to_regclass('ix_incidents_search') IS NOT NULL"))
        assert db.scalar(text("SELECT '[1,0]'::vector <=> '[0,1]'::vector")) == 1
    migration(scratch_database, command.downgrade, BASELINE)
    assert set(inspect(scratch_database.engine).get_table_names()) == original
    with scratch_database.sessions() as db:
        assert db.get(Department, department_id).name == "Existing test department"
    migration(scratch_database, command.upgrade, INCIDENT_REVISION)
    with scratch_database.sessions.begin() as db:
        actor = create_user(db, UserCreate(
            email="incident-migration@example.com", display_name="Migration fixture", password=token_urlsafe(24),
        ), RoleCode.IT_ENGINEER)
        db.add(Incident(**PAYLOAD, kind="incident", department_id=department_id, created_by=actor.id))
    with pytest.raises(DBAPIError, match="Cannot downgrade while incident records exist"):
        migration(scratch_database, command.downgrade, BASELINE)
    migration(scratch_database, command.upgrade, "head")
    migration(scratch_database, command.check)


@pytest.mark.postgres
def test_ticket_lifecycle_search_and_history(document_app):
    client, ingestion, admin, engineer, _, _, departments, members = document_app
    created = client.post(ROUTE, headers=engineer, json=PAYLOAD)
    assert created.status_code == 201, created.text
    ticket = created.json()
    url = f"{ROUTE}/{ticket['id']}"
    assert ticket["ticket_id"].startswith("INC-") and ticket["department_id"] == str(departments[0])
    support = client.post(ROUTE, headers=admin, json=PAYLOAD | {
        "kind": "support", "department_id": str(departments[0]),
    }).json()
    assert support["ticket_id"].startswith("REQ-") and support["ticket_id"][4:] != ticket["ticket_id"][4:]

    def patch(path, version, **body):
        return client.patch(f"{url}/{path}", headers=engineer, json={"version": version, **body})

    assert patch("status", 1, status="closed").status_code == 409
    assigned = patch("assignment", 1, assignee_id=str(members["engineer-docs@example.com"]))
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["assignee_name"] == "Test Member"
    assert patch("classification", 1, severity="high", priority="p2").status_code == 409
    def classify():
        return patch("classification", 2, severity="high", priority="p2")

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.submit(classify), executor.submit(classify)
        responses = [first.result(), second.result()]
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert next(response for response in responses if response.status_code == 200).json()["version"] == 3
    assert patch("classification", 3, severity="high", priority="p2").json()["version"] == 3
    assert patch("status", 3, status="in_progress").json()["version"] == 4
    assert patch("status", 4, status="resolved").status_code == 422
    assert patch("status", 4, status="resolved", resolution="Replaced the test access point.").json()["version"] == 5
    assert patch("status", 5, status="in_progress").json()["version"] == 6
    assert patch("status", 6, status="resolved", resolution="Verified the monitoring fixture.").json()["version"] == 7
    closed = patch("status", 7, status="closed")
    assert closed.json()["allowed_statuses"] == [] and closed.json()["version"] == 8
    assert patch("assignment", 8, assignee_id=None).status_code == 409
    for query in ({"q": ticket["ticket_id"].lower()}, {"q": "access point", "status": "closed", "priority": "p2"},
                  {"kind": "incident", "severity": "high"}):
        found = client.get(ROUTE, headers=engineer, params=query)
        assert [item["id"] for item in found.json()["items"]] == [ticket["id"]]
    assert client.get(ROUTE, headers=engineer, params={"limit": 1, "offset": 1}).json()["total"] == 2
    history = client.get(url + "/history", headers=engineer).json()
    assert history["total"] == 8
    assert history["items"][0]["request_id"] == closed.headers["X-Request-ID"]
    assert [entry["resolution"] for entry in history["items"] if entry["resolution"]] == [
        "Verified the monitoring fixture.", "Replaced the test access point.",
    ]
    with ingestion.database.sessions() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.target_id == UUID(ticket["id"]))).all()
        assert len(events) == 8 and all(event.outcome == "success" for event in events)
    assert client.get(url, headers=engineer).json()["status"] == "closed"


@pytest.mark.postgres
def test_incident_roles_department_scope_and_assignee_validation(document_app):
    client, ingestion, admin, engineer, finance, employee, departments, members = document_app
    finance_id = members["finance-docs@example.com"]
    with ingestion.database.engine.begin() as db:
        db.execute(insert(user_roles).values(user_id=finance_id, role_code=RoleCode.IT_ENGINEER))

    assert client.get(ROUTE).status_code == 401
    assert client.post(ROUTE, headers=employee, json=PAYLOAD).status_code == 403
    assert client.post(ROUTE, headers=engineer, json=PAYLOAD | {"created_by": str(uuid4())}).status_code == 422
    assert client.post(ROUTE, headers=engineer, json=PAYLOAD | {"department_id": str(departments[1])}).status_code == 404
    ticket = client.post(ROUTE, headers=engineer, json=PAYLOAD).json()
    url = f"{ROUTE}/{ticket['id']}"
    assert client.get(ROUTE, headers=finance, params={"q": ticket["ticket_id"]}).json()["total"] == 0
    assert client.get(ROUTE, headers=finance, params={"department_id": departments[0]}).json()["total"] == 0
    for path in (url, url + "/history", url + "/assignees"):
        assert client.get(path, headers=finance).status_code == 404
        assert client.get(path, headers=admin).status_code == 200
    denied = client.patch(url + "/status", headers=finance, json={"version": 1, "status": "in_progress"})
    assert denied.status_code == 404
    for user_id in (finance_id, members["engineer-reader@example.com"]):
        assert client.patch(url + "/assignment", headers=admin,
                            json={"version": 1, "assignee_id": str(user_id)}).status_code == 422
    assert [x["id"] for x in client.get(url + "/assignees", headers=admin).json()] == [
        str(members["engineer-docs@example.com"]),
    ]
    assert [x["id"] for x in client.get(ROUTE + "/departments", headers=finance).json()["items"]] == [
        str(departments[1]),
    ]
    with ingestion.database.engine.begin() as db:
        db.execute(text("UPDATE users SET is_active=false WHERE id=:id"), {"id": members["engineer-docs@example.com"]})
    assert client.get(url + "/assignees", headers=admin).json() == []
    assert client.get(url, headers=engineer).status_code == 401
    with ingestion.database.sessions() as db:
        denied_event = db.scalar(select(AuditEvent).where(AuditEvent.request_id == UUID(denied.headers["X-Request-ID"])))
        assert denied_event.action == "incident_access_denied" and denied_event.actor_id == finance_id
