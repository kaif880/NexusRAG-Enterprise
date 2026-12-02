from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from nexusrag.config.settings import Settings
from nexusrag.main import create_app

ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def app():
    settings = Settings(_env_file=None, cors_origins=[ORIGIN], expose_docs=True, log_level="INFO")
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def test_health_reports_liveness(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "nexusrag-api", "version": "0.1.0"}
    assert response.headers["Cache-Control"] == "no-store"
    assert UUID(response.headers["X-Request-ID"]).version == 4


def test_openapi_documents_health(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/health" in response.json()["paths"]
    assert client.get("/docs").status_code == 200


def test_settings_can_disable_api_docs(monkeypatch):
    monkeypatch.setenv("NEXUSRAG_EXPOSE_DOCS", "false")
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/docs").status_code == 404


def test_cors_allows_the_configured_origin_without_credentials(client):
    response = client.get("/health", headers={"Origin": ORIGIN})

    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "Access-Control-Allow-Credentials" not in response.headers


def test_cors_omits_permission_for_an_unlisted_origin(client):
    response = client.get("/health", headers={"Origin": "https://unlisted.example"})

    assert "Access-Control-Allow-Origin" not in response.headers


def test_cors_rejects_write_method_preflight(client):
    response = client.options(
        "/health", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
    )

    assert response.status_code == 400
    assert response.headers["Access-Control-Allow-Methods"] == "GET"


def test_unknown_route_returns_a_correlated_error(client):
    response = client.get("/unknown", headers={"X-Request-ID": "untrusted"})

    assert response.status_code == 404
    assert response.json() == {
        "code": "http_error",
        "message": "Not Found",
        "request_id": response.headers["X-Request-ID"],
    }
    assert response.headers["X-Request-ID"] != "untrusted"


def test_validation_failure_omits_input(app, client):
    @app.get("/example/{quantity}")
    async def example(quantity: int):
        return quantity

    response = client.get("/example/private-value")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert "private-value" not in response.text


def test_unexpected_error_is_sanitized_and_keeps_cors(app, client):
    @app.get("/broken")
    async def broken():
        raise RuntimeError("private exception details")

    response = client.get("/broken", headers={"Origin": ORIGIN})

    assert response.status_code == 500
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert response.json() == {
        "code": "internal_error",
        "message": "An unexpected error occurred.",
        "request_id": response.headers["X-Request-ID"],
    }
