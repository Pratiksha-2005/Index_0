"""Health endpoint and application smoke tests for INDEX_0."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app, create_app


def test_app_imports_and_configures_health_route() -> None:
    """Verify app.main imports cleanly and configures the INDEX_0 FastAPI app."""
    assert isinstance(app, FastAPI)
    assert app.title == "INDEX_0"
    assert "/health" in {getattr(route, "path", None) for route in app.routes}

    fresh_app = create_app()
    assert isinstance(fresh_app, FastAPI)
    assert fresh_app.title == "INDEX_0"


def test_health_returns_http_200() -> None:
    """Verify GET /health returns HTTP 200 OK without external services."""
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200


def test_health_returns_valid_json() -> None:
    """Verify GET /health returns an application/json response body."""
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.headers["content-type"].startswith("application/json")
    payload = response.json()
    assert isinstance(payload, dict)


def test_health_contains_expected_status() -> None:
    """Verify GET /health reports status='ok'."""
    with TestClient(app) as client:
        response = client.get("/health")

    payload = response.json()
    assert payload.get("status") == "ok"


def test_health_response_matches_exact_contract() -> None:
    """Verify GET /health response schema contains only the documented contract."""
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.json() == {"status": "ok"}
