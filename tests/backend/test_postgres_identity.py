import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from nexusrag import cli
from nexusrag.cli import initialize_admin
from nexusrag.config.settings import SERVICE_NAME, Settings
from nexusrag.errors import ApiError
from nexusrag.main import create_app
from nexusrag.models.identity import AuditEvent, Base, RefreshSession, User
from nexusrag.repositories.database import Database
from nexusrag.schemas.identity import UserCreate
from nexusrag.security.credentials import AUDIENCE, refresh_hash

pytestmark = pytest.mark.postgres
API = "/api/v1"
AUTH = API + "/auth"
ORIGIN = "http://127.0.0.1:5173"
CSRF = {"Origin": ORIGIN, "X-CSRF-Protection": "1"}
ADMIN_EMAIL = "phase2-admin@example.com"
EMPLOYEE_EMAIL = "phase2-employee@example.com"
COOKIE = "nexusrag_refresh"
INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


@pytest.fixture
def scratch_database():
    configured = os.getenv("NEXUSRAG_TEST_SERVER_URL")
    if not configured:
        pytest.skip("Set NEXUSRAG_TEST_SERVER_URL to run isolated PostgreSQL tests.")
    try:
        server = make_url(configured)
    except (ValueError, ArgumentError):
        pytest.fail("Invalid PostgreSQL test connection setting.", pytrace=False)
    if (
        server.drivername != "postgresql+psycopg" or server.host not in {"127.0.0.1", "::1", "localhost"}
        or server.database != "postgres" or server.query
    ):
        pytest.fail("Tests require the local PostgreSQL maintenance database with no query overrides.", pytrace=False)

    name = f"nexusrag_test_{uuid4().hex}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT", hide_parameters=True)
    owned = False
    database = Database(server.set(database=name))
    try:
        with admin.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
            owned = True
        yield database
    finally:
        database.close()
        try:
            if owned:
                with admin.connect() as connection:
                    connection.execute(text(f"DROP DATABASE {name}"))
        finally:
            admin.dispose()


def migration(database, action, revision=None):
    config = Config(str(INI))
    with database.engine.connect() as connection:
        config.attributes["connection"] = connection
        if revision is None:
            action(config)
        else:
            action(config, revision)


@pytest.fixture
def identity(scratch_database):
    migration(scratch_database, command.upgrade, "head")
    password = token_urlsafe(24)
    with scratch_database.sessions() as db:
        initialize_admin(db, UserCreate(email=ADMIN_EMAIL, display_name="Integration Admin", password=password))

    settings = Settings(
        _env_file=None, database_url=scratch_database.engine.url.render_as_string(hide_password=False),
        jwt_secret=token_urlsafe(48), cors_origins=[ORIGIN], environment="development",
    )
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as client:
        yield client, settings, password, scratch_database


def login(client, email, password, headers=CSRF):
    return client.post(AUTH + "/login", json={"email": email, "password": password}, headers=headers)


def bearer(response):
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def add_user(client, headers, email=EMPLOYEE_EMAIL):
    password = token_urlsafe(24)
    response = client.post(API + "/users", headers=headers, json={
        "email": email, "display_name": "Integration User", "password": password,
    })
    assert response.status_code == 201
    assert "password_hash" not in response.json()
    return response.json()["id"], password


def test_migrations_upgrade_downgrade_upgrade(scratch_database):
    assert not inspect(scratch_database.engine).get_table_names()
    migration(scratch_database, command.upgrade, "head")
    tables = set(inspect(scratch_database.engine).get_table_names())
    assert tables == set(Base.metadata.tables) | {"alembic_version"}
    migration(scratch_database, command.check)
    with scratch_database.engine.connect() as connection:
        assert set(connection.scalars(text("SELECT code FROM roles"))) == {"admin", "it_engineer", "employee"}

    migration(scratch_database, command.downgrade, "base")
    assert set(inspect(scratch_database.engine).get_table_names()) == {"alembic_version"}
    migration(scratch_database, command.upgrade, "head")
    assert set(inspect(scratch_database.engine).get_table_names()) == tables


def test_ready_and_audited_bootstrap_on_real_postgres(identity):
    client, _, password, database = identity
    assert client.get("/ready").json() == {"status": "ready"}
    with database.engine.connect() as connection:
        assert connection.scalar(text("SELECT current_database()")).startswith("nexusrag_test_")
    with database.sessions() as db, pytest.raises(ApiError, match="active administrator"):
        initialize_admin(db, UserCreate(email=EMPLOYEE_EMAIL, display_name="Other Admin", password=password))


def test_init_admin_cli_accepts_windows_unicode_password(scratch_database, monkeypatch, capsys):
    settings = Settings(
        _env_file=None, database_url=scratch_database.engine.url.render_as_string(hide_password=False),
        jwt_secret=token_urlsafe(48), cors_origins=[ORIGIN], environment="development",
    )
    prefix = token_urlsafe(24)
    windows_password = prefix + "\ud83d\ude00"
    login_password = prefix + "\U0001f600"
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli.sys, "argv", ["nexusrag.cli", "init-admin"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    answers = iter([ADMIN_EMAIL, "Integration Admin"] * 3)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    monkeypatch.setattr(cli, "getpass", lambda _prompt: windows_password)

    assert cli.main() == 1
    assert "Apply the Alembic migrations" in capsys.readouterr().err

    migration(scratch_database, command.upgrade, "head")
    assert cli.main() == 0
    assert capsys.readouterr().out == "Administrator initialized.\n"
    assert cli.main() == 1
    assert capsys.readouterr().err == "An active administrator already exists.\n"

    with scratch_database.sessions() as db:
        [user] = list(db.scalars(select(User)))
        assert user.password_hash.startswith("$argon2id$")
        event = db.scalar(select(AuditEvent).where(AuditEvent.action == "administrator_initialized"))
        assert event is not None and event.target_id == user.id

    with TestClient(create_app(settings)) as client:
        response = login(client, ADMIN_EMAIL, login_password)
        assert response.status_code == 200
        assert response.json()["user"]["roles"] == ["admin"]


def test_valid_and_invalid_login_and_private_profile(identity):
    client, _, password, _ = identity
    good = login(client, ADMIN_EMAIL.upper(), password)
    headers = bearer(good)
    assert good.headers["cache-control"] == "no-store"
    cookie = good.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ("httponly", "samesite=strict", "path=/api/v1/auth"))
    assert "; secure" not in cookie
    profile = client.get(AUTH + "/me", headers=headers).json()
    assert profile["email"] == ADMIN_EMAIL and profile["roles"] == ["admin"]
    assert "audit:read" in profile["permissions"]
    assert "password_hash" not in profile
    assert client.get(API + "/users").status_code == 401
    wrong = login(client, ADMIN_EMAIL, token_urlsafe(24))
    unknown = login(client, "unknown@example.com", token_urlsafe(24))
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["message"] == unknown.json()["message"]


def test_expired_access_token_and_absolute_refresh_expiry(identity):
    client, settings, password, database = identity
    issued = login(client, ADMIN_EMAIL, password)
    bearer(issued)
    original = issued.json()["access_token"]
    claims = jwt.decode(original, settings.signing_key(), algorithms=["HS256"], audience=AUDIENCE, issuer=SERVICE_NAME)
    claims["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    expired = jwt.encode(claims, settings.signing_key(), algorithm="HS256")
    assert client.get(AUTH + "/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    with database.sessions() as db:
        session = db.scalar(select(RefreshSession))
        session.created_at = datetime.now(UTC) - timedelta(days=2)
        session.expires_at = datetime.now(UTC) - timedelta(days=1)
        db.commit()
    assert client.post(AUTH + "/refresh", headers=CSRF).status_code == 401
    assert client.get(AUTH + "/me", headers=bearer(issued)).status_code == 401


def test_rotation_rejects_replay_and_revokes_whole_family(identity):
    client, _, password, database = identity
    issued = login(client, ADMIN_EMAIL, password)
    assert issued.status_code == 200
    old = client.cookies.get(COOKIE)
    rotated = client.post(AUTH + "/refresh", headers=CSRF)
    headers = bearer(rotated)
    new = client.cookies.get(COOKIE)
    assert old != new
    with database.sessions() as db:
        sessions = list(db.scalars(select(RefreshSession).order_by(RefreshSession.created_at)))
        assert {item.token_hash for item in sessions} == {refresh_hash(old), refresh_hash(new)}
        assert sessions[0].expires_at == sessions[1].expires_at
        assert sessions[0].revoked_at is not None and sessions[1].revoked_at is None
    assert client.get(AUTH + "/me", headers=headers).status_code == 200
    client.cookies.clear()
    client.cookies.set(COOKIE, old, domain="127.0.0.1", path=AUTH)
    assert client.post(AUTH + "/refresh", headers=CSRF).status_code == 401
    assert client.get(AUTH + "/me", headers=headers).status_code == 401


def test_logout_clears_cookie_revokes_access_and_records_audit(identity):
    client, _, password, _ = identity
    headers = bearer(login(client, ADMIN_EMAIL, password))
    logout = client.post(AUTH + "/logout", headers=CSRF)
    assert logout.status_code == 204 and logout.content == b""
    assert client.cookies.get(COOKIE) is None
    assert client.get(AUTH + "/me", headers=headers).status_code == 401
    assert client.post(AUTH + "/refresh", headers=CSRF).status_code == 401
    new_headers = bearer(login(client, ADMIN_EMAIL, password))
    rows = client.get(API + "/audit-logs", headers=new_headers).json()["items"]
    event = next(event for event in rows if event["action"] == "logout")
    assert event["request_id"] == logout.headers["x-request-id"] and event["actor_id"]


def test_employee_and_engineer_cannot_escalate_or_read_audit(identity):
    client, _, password, _ = identity
    admin = bearer(login(client, ADMIN_EMAIL, password))
    user_id, user_password = add_user(client, admin)
    employee = bearer(login(client, EMPLOYEE_EMAIL, user_password))
    assert client.get(API + "/users", headers=employee).status_code == 403
    assert client.put(API + f"/users/{user_id}/roles", headers=employee, json={"roles": ["admin"]}).status_code == 403
    assert client.get(API + "/audit-logs", headers=employee).status_code == 403
    assert client.put(API + f"/users/{user_id}/roles", headers=admin, json={"roles": ["it_engineer"]}).status_code == 200
    current = client.get(AUTH + "/me", headers=employee).json()
    assert current["roles"] == ["it_engineer"] and "it:workspace" in current["permissions"]
    assert client.get(API + "/users", headers=employee).status_code == 403
    assert client.patch(API + f"/users/{uuid4()}/status", headers=employee, json={"is_active": False}).status_code == 403
    rows = client.get(API + "/audit-logs", headers=admin).json()["items"]
    assert any(row["action"] == "permission_denied" and row["actor_id"] == user_id for row in rows)


def test_disable_revokes_existing_sessions_and_reactivate_allows_login(identity):
    client, _, password, _ = identity
    admin = bearer(login(client, ADMIN_EMAIL, password))
    user_id, user_password = add_user(client, admin)
    employee = bearer(login(client, EMPLOYEE_EMAIL, user_password))
    url = API + f"/users/{user_id}/status"
    assert client.patch(url, headers=admin, json={"is_active": False}).status_code == 200
    assert client.get(AUTH + "/me", headers=employee).status_code == 401
    assert client.post(AUTH + "/refresh", headers=CSRF).status_code == 401
    assert login(client, EMPLOYEE_EMAIL, user_password).json()["code"] == "invalid_credentials"
    assert client.patch(url, headers=admin, json={"is_active": True}).status_code == 200
    assert login(client, EMPLOYEE_EMAIL, user_password).status_code == 200


def test_last_admin_guard_and_concurrent_deactivation(identity):
    client, _, password, _ = identity
    initial = login(client, ADMIN_EMAIL, password)
    admin, admin_id = bearer(initial), initial.json()["user"]["id"]
    assert client.patch(API + f"/users/{admin_id}/status", headers=admin, json={"is_active": False}).status_code == 409
    assert client.put(API + f"/users/{admin_id}/roles", headers=admin, json={"roles": ["employee"]}).status_code == 409
    second_id, second_password = add_user(client, admin)
    assert client.put(API + f"/users/{second_id}/roles", headers=admin, json={"roles": ["admin"]}).status_code == 200
    second = bearer(login(client, EMPLOYEE_EMAIL, second_password))

    def disable(record):
        user_id, headers = record
        return client.patch(API + f"/users/{user_id}/status", headers=headers, json={"is_active": False}).status_code

    with ThreadPoolExecutor(max_workers=2) as tasks:
        assert sorted(tasks.map(disable, [(admin_id, admin), (second_id, second)])) == [200, 409]


def test_departments_pagination_and_correlated_audit(identity):
    client, _, password, _ = identity
    headers = bearer(login(client, ADMIN_EMAIL, password))
    created = client.post(API + "/departments", headers=headers, json={"name": "Engineering"})
    assert created.status_code == 201
    department = created.json()["id"]
    conflict = client.post(API + "/departments", headers=headers, json={"name": "engineering"})
    assert conflict.status_code == 409
    renamed = client.patch(API + f"/departments/{department}", headers=headers, json={"name": "IT Operations"})
    assert renamed.status_code == 200
    user_id, _ = add_user(client, headers)
    updated = client.patch(API + f"/users/{user_id}", headers=headers, json={
        "display_name": "Updated profile", "department_id": department,
    })
    assert updated.json()["department_id"] == department
    listing = client.get(API + "/users", params={"q": "Updated", "limit": 1}, headers=headers)
    assert listing.json()["total"] == 1 and listing.json()["items"][0]["id"] == user_id
    assert client.get(API + "/departments", headers=headers).json()["total"] == 1
    audit = client.get(API + "/audit-logs", params={"limit": 100}, headers=headers).json()
    event = next(event for event in audit["items"] if event["request_id"] == created.headers["x-request-id"])
    assert event["action"] == "department_created" and event["outcome"] == "success"
    assert event["target_id"] == department and event["actor_id"]
    assert password not in str(audit) and "token_hash" not in str(audit)


def test_origin_cookie_policy_and_rate_limiting(identity):
    client, _, _, _ = identity
    preflight = client.options(AUTH + "/login", headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-csrf-protection",
    })
    assert preflight.status_code == 200 and preflight.headers["access-control-allow-origin"] == ORIGIN
    assert preflight.headers["access-control-allow-credentials"] == "true"
    blocked = client.post(AUTH + "/refresh", headers={
        "Origin": "https://untrusted.example", "X-CSRF-Protection": "1",
    })
    assert blocked.status_code == 403 and "access-control-allow-origin" not in blocked.headers
    assert client.post(AUTH + "/logout", headers={"Origin": ORIGIN}).status_code == 403
    for _ in range(5):
        assert login(client, EMPLOYEE_EMAIL, token_urlsafe(24)).status_code == 401
    throttled = login(client, EMPLOYEE_EMAIL, token_urlsafe(24))
    assert throttled.status_code == 429 and int(throttled.headers["retry-after"]) > 0


def test_production_refresh_cookie_is_secure(identity):
    _, settings, password, _ = identity
    origin = "https://workspace.example.com"
    production = Settings(
        _env_file=None, database_url=settings.database_url, jwt_secret=settings.jwt_secret,
        cors_origins=[origin], environment="production",
    )
    with TestClient(create_app(production), base_url="https://api.example.com") as client:
        response = login(client, ADMIN_EMAIL, password, {"Origin": origin, "X-CSRF-Protection": "1"})
        assert response.status_code == 200
        cookie = response.headers["set-cookie"]
        assert cookie.startswith("__Secure-nexusrag_refresh=") and "; Secure" in cookie
