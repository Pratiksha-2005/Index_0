"""Isolated API tests for /api/v1/auth endpoints using in-memory SQLite."""

from collections.abc import AsyncGenerator, Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from jose import jwt as jose_jwt
from redis.exceptions import RedisError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token
from app.db.base import Base, User
from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app

TEST_JWT_SECRET = "isolated-auth-test-signing-key-32bytes"


class FakeAsyncRedis:
    """In-memory async Redis test double supporting set/exists and outage simulation."""

    def __init__(self) -> None:
        self.store: dict[str, tuple[str, int | None]] = {}
        self.fail_on_ops: bool = False

    async def set(self, name: str, value: str, *, ex: int | None = None) -> bool:
        if self.fail_on_ops:
            raise RedisError("Simulated Redis unavailability")
        self.store[name] = (value, ex)
        return True

    async def exists(self, *names: str) -> int:
        if self.fail_on_ops:
            raise RedisError("Simulated Redis unavailability")
        return sum(1 for name in names if name in self.store)


@pytest.fixture
def fake_redis() -> FakeAsyncRedis:
    """Provide an isolated in-memory async Redis double."""
    return FakeAsyncRedis()


@pytest.fixture
def auth_client(
    monkeypatch: pytest.MonkeyPatch,
    fake_redis: FakeAsyncRedis,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    """Provide a TestClient backed by in-memory SQLite and FakeAsyncRedis."""
    monkeypatch.setattr(settings, "APP_SECRET_KEY", TEST_JWT_SECRET)

    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=sqlite_engine)
    Base.metadata.create_all(bind=sqlite_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    async def override_get_redis() -> AsyncGenerator[FakeAsyncRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=sqlite_engine)
        sqlite_engine.dispose()


def test_register_creates_user_and_returns_public_fields(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """POST /api/v1/auth/register normalizes email and hides hashed_password."""
    client, _ = auth_client
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "  Ada Lovelace  ",
            "email": "  Ada.Lovelace@Example.COM  ",
            "password": "StrongPassword!123",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["full_name"] == "Ada Lovelace"
    assert body["email"] == "ada.lovelace@example.com"
    assert body["is_active"] is True
    assert body["is_verified"] is False
    assert "hashed_password" not in body
    assert "password" not in body


def test_register_duplicate_email_returns_409(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """POST /api/v1/auth/register returns 409 on case-insensitive duplicate email."""
    client, _ = auth_client
    payload = {
        "full_name": "Grace Hopper",
        "email": "grace@example.com",
        "password": "StrongPassword!123",
    }
    first = client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201

    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Grace Two",
            "email": "  GRACE@EXAMPLE.COM ",
            "password": "AnotherPassword!123",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


@pytest.mark.parametrize(
    "payload",
    [
        {
            "full_name": "Attacker",
            "email": "attacker@example.com",
            "password": "StrongPassword!123",
            "is_verified": True,
        },
        {
            "full_name": "Attacker",
            "email": "attacker2@example.com",
            "password": "StrongPassword!123",
            "is_active": False,
        },
        {
            "full_name": "Bad Email",
            "email": "not-an-email",
            "password": "StrongPassword!123",
        },
        {
            "full_name": "Short Pass",
            "email": "short@example.com",
            "password": "short",
        },
        {
            "full_name": "Long Multibyte Pass",
            "email": "long@example.com",
            "password": "é" * 40,
        },
    ],
)
def test_register_rejects_privileged_fields_and_invalid_inputs(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    payload: dict[str, object],
) -> None:
    """Registration rejects extra/privileged fields, invalid emails, and >72-byte passwords."""
    client, _ = auth_client
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


def test_login_returns_access_and_refresh_tokens(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """POST /api/v1/auth/login authenticates user and issues access and refresh tokens."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alan Turing",
            "email": "alan@example.com",
            "password": "EnigmaBreaker!99",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "  ALAN@example.com ", "password": "EnigmaBreaker!99"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert isinstance(body["refresh_token"], str) and body["refresh_token"]


def test_login_rejects_invalid_credentials_uniformly(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Wrong password and unknown email must return the exact same 401 error."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Margaret Hamilton",
            "email": "margaret@example.com",
            "password": "ApolloFlight!99",
        },
    )

    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "margaret@example.com", "password": "WrongPassword!99"},
    )
    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "ApolloFlight!99"},
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json() == unknown_email.json()


def test_login_rejects_inactive_account(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Inactive users must not be able to log in."""
    client, session_factory = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Inactive User",
            "email": "inactive@example.com",
            "password": "StrongPassword!123",
        },
    )
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "inactive@example.com"))
        assert user is not None
        user.is_active = False
        db.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": "StrongPassword!123"},
    )
    assert response.status_code == 401


def test_refresh_issues_new_access_token(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """POST /api/v1/auth/refresh exchanges a valid refresh token for a new access token."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Katherine Johnson",
            "email": "katherine@example.com",
            "password": "OrbitalMath!123",
        },
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "katherine@example.com", "password": "OrbitalMath!123"},
    )
    refresh_token = login_resp.json()["refresh_token"]

    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_resp.status_code == 200
    body = refresh_resp.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "katherine@example.com"


def test_refresh_rejects_access_token_inactive_or_nonexistent_user(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Refresh endpoint rejects access tokens, inactive users, and deleted users."""
    client, session_factory = auth_client
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Refresh Edge",
            "email": "edge@example.com",
            "password": "StrongPassword!123",
        },
    )
    user_id = reg.json()["id"]
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "edge@example.com", "password": "StrongPassword!123"},
    )
    access_token = login_resp.json()["access_token"]
    refresh_token = login_resp.json()["refresh_token"]

    wrong_type = client.post("/api/v1/auth/refresh", json={"refresh_token": access_token})
    assert wrong_type.status_code == 401

    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "edge@example.com"))
        assert user is not None
        user.is_active = False
        db.commit()

    inactive_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert inactive_resp.status_code == 401

    missing_user_refresh = create_refresh_token("00000000-0000-0000-0000-000000000000")
    missing_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": missing_user_refresh},
    )
    assert missing_resp.status_code == 401
    assert user_id != "00000000-0000-0000-0000-000000000000"


def test_me_returns_authenticated_user_and_rejects_invalid_tokens(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """GET /api/v1/auth/me requires a valid active-user Bearer access token."""
    client, session_factory = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Barbara Liskov",
            "email": "barbara@example.com",
            "password": "Substitution!123",
        },
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "barbara@example.com", "password": "Substitution!123"},
    )
    access_token = login_resp.json()["access_token"]
    refresh_token = login_resp.json()["refresh_token"]

    me_ok = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_ok.status_code == 200
    body = me_ok.json()
    assert body["email"] == "barbara@example.com"
    assert body["full_name"] == "Barbara Liskov"
    assert "hashed_password" not in body

    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {refresh_token}"},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )

    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "barbara@example.com"))
        assert user is not None
        user.is_active = False
        db.commit()

    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        ).status_code
        == 401
    )

    ghost_token = create_access_token("00000000-0000-0000-0000-000000000001")
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {ghost_token}"},
        ).status_code
        == 401
    )


def test_logout_revokes_refresh_token_and_returns_204(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    fake_redis: FakeAsyncRedis,
) -> None:
    """POST /api/v1/auth/logout returns 204 and blocks further refresh with that token."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Logout User",
            "email": "logout@example.com",
            "password": "StrongPassword!123",
        },
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "logout@example.com", "password": "StrongPassword!123"},
    )
    refresh_token = login_resp.json()["refresh_token"]

    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token},
    )
    assert logout_resp.status_code == 204
    assert logout_resp.content == b""
    assert any(k.startswith("auth:revoked:refresh:") for k in fake_redis.store)

    refresh_after = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_after.status_code == 401


def test_logout_with_access_token_revokes_both_without_breaking_new_session(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    fake_redis: FakeAsyncRedis,
) -> None:
    """Providing Bearer access token on /logout revokes both tokens in separate namespaces."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dual Revoke",
            "email": "dual@example.com",
            "password": "StrongPassword!123",
        },
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "dual@example.com", "password": "StrongPassword!123"},
    )
    access_token = login_resp.json()["access_token"]
    refresh_token = login_resp.json()["refresh_token"]

    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert logout_resp.status_code == 204

    refresh_keys = [k for k in fake_redis.store if k.startswith("auth:revoked:refresh:")]
    access_keys = [k for k in fake_redis.store if k.startswith("auth:revoked:access:")]
    assert len(refresh_keys) == 1
    assert len(access_keys) == 1
    assert fake_redis.store[refresh_keys[0]][1] > 0
    assert fake_redis.store[access_keys[0]][1] > 0

    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        ).status_code
        == 401
    )

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "dual@example.com", "password": "StrongPassword!123"},
    )
    assert new_login.status_code == 200
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {new_login.json()['access_token']}"},
        ).status_code
        == 200
    )


def test_logout_rejects_wrong_token_type_expired_missing_jti_and_cross_user(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    fake_redis: FakeAsyncRedis,
) -> None:
    """Logout rejects wrong token types, expired tokens, missing jti, and user mismatch."""
    client, _ = auth_client
    user_a = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "User A",
            "email": "usera@example.com",
            "password": "StrongPassword!123",
        },
    ).json()
    user_b = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "User B",
            "email": "userb@example.com",
            "password": "StrongPassword!123",
        },
    ).json()

    login_a = client.post(
        "/api/v1/auth/login",
        json={"email": "usera@example.com", "password": "StrongPassword!123"},
    ).json()
    login_b = client.post(
        "/api/v1/auth/login",
        json={"email": "userb@example.com", "password": "StrongPassword!123"},
    ).json()

    assert (
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": login_a["access_token"]},
        ).status_code
        == 401
    )

    assert (
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": login_a["refresh_token"]},
            headers={"Authorization": f"Bearer {login_a['refresh_token']}"},
        ).status_code
        == 401
    )

    expired_refresh = create_refresh_token(user_a["id"], expires_delta=timedelta(seconds=-5))
    assert (
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": expired_refresh},
        ).status_code
        == 401
    )

    missing_jti_refresh = jose_jwt.encode(
        {
            "sub": user_a["id"],
            "type": "refresh",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        TEST_JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": missing_jti_refresh},
        ).status_code
        == 401
    )

    assert user_a["id"] != user_b["id"]
    mismatch = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": login_b["refresh_token"]},
        headers={"Authorization": f"Bearer {login_a['access_token']}"},
    )
    assert mismatch.status_code == 401
    assert len(fake_redis.store) == 0


def test_redis_unavailable_fails_safely_for_auth_operations(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    fake_redis: FakeAsyncRedis,
) -> None:
    """When Redis errors, /refresh, /me, and /logout must fail closed with 503."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Redis Outage",
            "email": "outage@example.com",
            "password": "StrongPassword!123",
        },
    )
    tokens = client.post(
        "/api/v1/auth/login",
        json={"email": "outage@example.com", "password": "StrongPassword!123"},
    ).json()

    fake_redis.fail_on_ops = True

    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_resp.status_code == 503
    assert refresh_resp.json()["error"]["code"] == "service_unavailable"

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_resp.status_code == 503

    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout_resp.status_code == 503


def test_logout_with_expired_access_token_still_revokes_valid_refresh_token(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    fake_redis: FakeAsyncRedis,
) -> None:
    """Expired access tokens must not block revocation of a valid refresh token."""
    client, _ = auth_client
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Expired Access Logout",
            "email": "expired.access@example.com",
            "password": "StrongPassword!123",
        },
    )
    user_id = reg.json()["id"]
    tokens = client.post(
        "/api/v1/auth/login",
        json={"email": "expired.access@example.com", "password": "StrongPassword!123"},
    ).json()

    expired_access = create_access_token(
        user_id,
        expires_delta=timedelta(seconds=-30),
        secret_key=TEST_JWT_SECRET,
    )

    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_access}"},
        ).status_code
        == 401
    )

    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {expired_access}"},
    )
    assert logout_resp.status_code == 204
    assert any(k.startswith("auth:revoked:refresh:") for k in fake_redis.store)

    refresh_after = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_after.status_code == 401


def test_logout_with_invalid_access_token_rejects_and_preserves_security(
    auth_client: tuple[TestClient, sessionmaker[Session]],
    fake_redis: FakeAsyncRedis,
) -> None:
    """Invalid signatures, wrong types, or mismatched user tokens must fail 401."""
    client, _ = auth_client
    user_a = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Valid User",
            "email": "valida@example.com",
            "password": "StrongPassword!123",
        },
    ).json()
    user_b = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Other User",
            "email": "otherb@example.com",
            "password": "StrongPassword!123",
        },
    ).json()
    tokens_a = client.post(
        "/api/v1/auth/login",
        json={"email": "valida@example.com", "password": "StrongPassword!123"},
    ).json()

    wrong_secret_access = create_access_token(
        user_a["id"],
        secret_key="completely-different-signing-key-32b",
    )
    bad_sig_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens_a["refresh_token"]},
        headers={"Authorization": f"Bearer {wrong_secret_access}"},
    )
    assert bad_sig_resp.status_code == 401

    wrong_user_expired = create_access_token(
        user_b["id"],
        expires_delta=timedelta(seconds=-10),
        secret_key=TEST_JWT_SECRET,
    )
    mismatch_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens_a["refresh_token"]},
        headers={"Authorization": f"Bearer {wrong_user_expired}"},
    )
    assert mismatch_resp.status_code == 401
    assert len(fake_redis.store) == 0


def test_logout_repeated_calls_remain_idempotent(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Repeating /logout with the same valid tokens succeeds idempotently and stays revoked."""
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Repeat Logout",
            "email": "repeat@example.com",
            "password": "StrongPassword!123",
        },
    )
    tokens = client.post(
        "/api/v1/auth/login",
        json={"email": "repeat@example.com", "password": "StrongPassword!123"},
    ).json()

    first = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    second = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert first.status_code == 204
    assert second.status_code == 204
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        ).status_code
        == 401
    )
