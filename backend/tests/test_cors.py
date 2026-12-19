"""Focused regression tests for FastAPI CORS configuration."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app, create_app

FRONTEND_ORIGIN = "http://localhost:3000"
UNTRUSTED_ORIGIN = "https://untrusted.example.com"


def test_cors_preflight_allows_localhost_3000_and_required_methods_headers() -> None:
    """OPTIONS preflight from http://localhost:3000 succeeds with explicit CORS headers."""
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": FRONTEND_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization, content-type, accept",
            },
        )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == FRONTEND_ORIGIN
    assert response.headers.get("access-control-allow-credentials") is None

    allowed_methods = {
        method.strip()
        for method in response.headers.get("access-control-allow-methods", "").split(",")
        if method.strip()
    }
    assert {"GET", "POST", "PATCH", "DELETE", "OPTIONS"}.issubset(allowed_methods)
    assert "PUT" not in allowed_methods

    allowed_headers = {
        header.strip().lower()
        for header in response.headers.get("access-control-allow-headers", "").split(",")
        if header.strip()
    }
    assert {"authorization", "content-type", "accept"}.issubset(allowed_headers)


def test_cors_preflight_rejects_unallowed_method_and_header() -> None:
    """Preflight rejects unused HTTP methods and unlisted custom request headers."""
    with TestClient(app) as client:
        bad_method = client.options(
            "/api/v1/organizations",
            headers={
                "Origin": FRONTEND_ORIGIN,
                "Access-Control-Request-Method": "PUT",
            },
        )
        bad_header = client.options(
            "/api/v1/organizations",
            headers={
                "Origin": FRONTEND_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-custom-untrusted",
            },
        )

    assert bad_method.status_code == 400
    assert bad_header.status_code == 400


def test_cors_blocks_unrelated_origin_on_preflight_and_simple_requests() -> None:
    """Requests from an unrelated origin never receive Access-Control-Allow-Origin."""
    with TestClient(app) as client:
        preflight = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": UNTRUSTED_ORIGIN,
                "Access-Control-Request-Method": "POST",
            },
        )
        health = client.get("/health", headers={"Origin": UNTRUSTED_ORIGIN})

    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert "access-control-allow-origin" not in health.headers


def test_cors_allows_origin_on_regular_health_and_error_responses() -> None:
    """Simple GET and global exception responses preserve CORS headers for allowed origin."""
    with TestClient(app) as client:
        health = client.get("/health", headers={"Origin": FRONTEND_ORIGIN})
        unauth = client.get("/api/v1/auth/me", headers={"Origin": FRONTEND_ORIGIN})

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert health.headers.get("access-control-allow-origin") == FRONTEND_ORIGIN

    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthorized"
    assert unauth.headers.get("access-control-allow-origin") == FRONTEND_ORIGIN


def test_cors_never_permits_wildcard_origin_from_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Setting APP_BASE_URL='*' never configures Access-Control-Allow-Origin: *."""
    monkeypatch.setattr(settings, "APP_BASE_URL", "*")
    fresh_app = create_app()

    with TestClient(fresh_app) as client:
        response = client.get("/health", headers={"Origin": FRONTEND_ORIGIN})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
