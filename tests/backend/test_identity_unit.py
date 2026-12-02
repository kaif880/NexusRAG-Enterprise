from secrets import token_urlsafe

from fastapi.testclient import TestClient
import pytest

from nexusrag.config.settings import Settings
from nexusrag.main import create_app
from nexusrag.security.credentials import hash_password, verify_password
from nexusrag.security.permissions import Permission, grant_permissions


def test_password_hash_is_salted_argon2id():
    password = token_urlsafe(24)
    first, second = hash_password(password), hash_password(password)
    assert first.startswith("$argon2id$")
    assert second != first
    assert verify_password(first, password)
    assert not verify_password(first, token_urlsafe(24))


def test_unrecognized_roles_grant_no_permissions():
    assert not grant_permissions(["unrecognized"])
    assert Permission.USERS_MANAGE not in grant_permissions(["employee", "it_engineer"])


def test_configuration_rejects_production_without_secure_settings():
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="production")


def test_liveness_remains_available_without_configured_database():
    settings = Settings(_env_file=None, database_url=None, jwt_secret=None)
    with TestClient(create_app(settings)) as client:
        live = client.get("/health")
        readiness = client.get("/ready")
        assert live.status_code == 200
        assert readiness.status_code == 503
        assert readiness.json()["code"] == "database_unavailable"
