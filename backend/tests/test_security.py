"""Unit tests for password hashing and JWT security primitives."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from jose import jwt as jose_jwt

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_access_token,
    verify_password,
    verify_refresh_token,
)

TEST_SIGNING_SECRET = "unit-test-only-ephemeral-signing-key-32b"


@pytest.fixture
def configured_secret(monkeypatch: pytest.MonkeyPatch) -> str:
    """Temporarily populate settings.APP_SECRET_KEY for isolated unit tests."""
    monkeypatch.setattr(settings, "APP_SECRET_KEY", TEST_SIGNING_SECRET)
    return TEST_SIGNING_SECRET


def test_hash_password_differs_from_plaintext() -> None:
    """Password hashes must never equal the plaintext input."""
    plaintext = "CorrectHorseBatteryStaple!99"
    hashed = hash_password(plaintext)

    assert hashed != plaintext
    assert hashed.startswith("$2b$")


def test_verify_password_succeeds_for_matching_password() -> None:
    """Correct plaintext password must verify against its bcrypt hash."""
    plaintext = "ValidSecret#2026"
    hashed = hash_password(plaintext)

    assert verify_password(plaintext, hashed) is True


def test_verify_password_fails_for_wrong_password() -> None:
    """Incorrect plaintext password must fail verification."""
    hashed = hash_password("OriginalSecret#2026")

    assert verify_password("WrongSecret#2026", hashed) is False


def test_hash_password_uses_unique_salts() -> None:
    """Hashing the same password twice must produce distinct salted hashes."""
    plaintext = "SamePasswordAcrossHashes!1"
    hash_one = hash_password(plaintext)
    hash_two = hash_password(plaintext)

    assert hash_one != hash_two
    assert verify_password(plaintext, hash_one) is True
    assert verify_password(plaintext, hash_two) is True


@pytest.mark.parametrize(
    ("plain", "hashed"),
    [
        ("SomePassword123!", "not-a-valid-bcrypt-hash"),
        ("SomePassword123!", "$2b$12$invalidhashpayload"),
        ("SomePassword123!", ""),
        ("", "$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234"),
    ],
)
def test_verify_password_handles_malformed_hashes_safely(plain: str, hashed: str) -> None:
    """Malformed or empty hashes must return False instead of raising."""
    assert verify_password(plain, hashed) is False


def test_access_token_decodes_successfully(configured_secret: str) -> None:
    """Valid access token decodes with expected subject, type, and timestamps."""
    user_id = str(uuid.uuid4())
    token = create_access_token(user_id)

    payload = verify_access_token(token)
    assert payload["sub"] == user_id
    assert payload["type"] == TokenType.ACCESS.value
    assert "exp" in payload
    assert "iat" in payload
    assert "jti" in payload


def test_refresh_token_decodes_successfully(configured_secret: str) -> None:
    """Valid refresh token decodes with expected subject and refresh type."""
    user_id = str(uuid.uuid4())
    token = create_refresh_token(user_id)

    payload = verify_refresh_token(token)
    assert payload["sub"] == user_id
    assert payload["type"] == TokenType.REFRESH.value


def test_expired_token_is_rejected(configured_secret: str) -> None:
    """Expired tokens must raise UnauthorizedError."""
    token = create_access_token("user-expired", expires_delta=timedelta(seconds=-5))

    with pytest.raises(UnauthorizedError):
        verify_access_token(token)


def test_invalid_signature_is_rejected(configured_secret: str) -> None:
    """Tokens signed with a different secret must be rejected."""
    token = create_access_token("user-123", secret_key="wrong-signing-key-completely-different")

    with pytest.raises(UnauthorizedError):
        verify_access_token(token)


@pytest.mark.parametrize("bad_token", ["not-a-jwt", "header.payload", ""])
def test_malformed_token_is_rejected(configured_secret: str, bad_token: str) -> None:
    """Malformed or empty JWT strings must raise UnauthorizedError."""
    with pytest.raises(UnauthorizedError):
        decode_token(bad_token)


def test_wrong_token_type_is_rejected(configured_secret: str) -> None:
    """Refresh tokens must not validate as access tokens and vice versa."""
    refresh_token = create_refresh_token("user-123")
    access_token = create_access_token("user-123")

    with pytest.raises(UnauthorizedError):
        verify_access_token(refresh_token)

    with pytest.raises(UnauthorizedError):
        verify_refresh_token(access_token)


@pytest.mark.parametrize(
    "claims",
    [
        {"type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        {"sub": "   ", "type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
    ],
)
def test_missing_subject_is_rejected(configured_secret: str, claims: dict[str, object]) -> None:
    """Tokens missing a subject or having a blank subject must be rejected."""
    token = jose_jwt.encode(claims, configured_secret, algorithm=settings.JWT_ALGORITHM)

    with pytest.raises(UnauthorizedError):
        decode_token(token)


def test_reserved_claims_cannot_be_overwritten_via_extra_claims(configured_secret: str) -> None:
    """Extra claims must never overwrite reserved sub, exp, iat, type, or jti claims."""
    expected_sub = "user-real"
    attempted_exp = int((datetime.now(UTC) + timedelta(days=365)).timestamp())
    token = create_access_token(
        expected_sub,
        expires_delta=timedelta(minutes=5),
        extra_claims={
            "sub": "user-impersonated",
            "type": "refresh",
            "exp": attempted_exp,
            "iat": 1,
            "jti": "forged-jti",
            "role": "member",
        },
    )

    payload = verify_access_token(token)
    assert payload["sub"] == expected_sub
    assert payload["type"] == TokenType.ACCESS.value
    assert payload["jti"] != "forged-jti"
    assert payload["iat"] > 1
    assert payload["exp"] < attempted_exp
    assert payload["role"] == "member"


def test_missing_app_secret_key_fails_explicitly(monkeypatch: pytest.MonkeyPatch) -> None:
    """Token signing and verification must fail explicitly when APP_SECRET_KEY is empty."""
    monkeypatch.setattr(settings, "APP_SECRET_KEY", "")

    with pytest.raises(RuntimeError):
        create_access_token("user-123")

    with pytest.raises(RuntimeError):
        decode_token("a.b.c")


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "user-123", "type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        {
            "sub": "user-123",
            "type": "access",
            "jti": "   ",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        {
            "sub": "user-123",
            "type": "refresh",
            "jti": 12345,
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
    ],
)
def test_missing_or_malformed_jti_is_rejected(
    configured_secret: str,
    claims: dict[str, object],
) -> None:
    """Tokens missing a non-empty string jti must be rejected with UnauthorizedError."""
    token = jose_jwt.encode(claims, configured_secret, algorithm=settings.JWT_ALGORITHM)

    with pytest.raises(UnauthorizedError):
        decode_token(token)
