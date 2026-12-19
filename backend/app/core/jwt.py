"""JWT creation and verification utilities for INDEX_0."""

import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from jose import ExpiredSignatureError, JWTError, jwt

from app.core.config import settings
from app.core.exceptions import UnauthorizedError


class TokenType(StrEnum):
    """Supported JWT token types."""

    ACCESS = "access"
    REFRESH = "refresh"


RESERVED_JWT_CLAIMS: frozenset[str] = frozenset({"sub", "exp", "iat", "type", "jti"})


def _resolve_signing_key(secret_key: str | None) -> str:
    key = settings.APP_SECRET_KEY if secret_key is None else secret_key
    if not key:
        raise RuntimeError("APP_SECRET_KEY is not configured.")
    return key


def _create_token(
    subject: str | uuid.UUID,
    token_type: TokenType,
    expires_delta: timedelta,
    extra_claims: dict[str, Any] | None = None,
    *,
    secret_key: str | None = None,
    algorithm: str | None = None,
) -> str:
    subject_str = str(subject).strip()
    if not subject_str:
        raise ValueError("JWT subject must not be empty.")

    key = _resolve_signing_key(secret_key)
    signing_algorithm = algorithm or settings.JWT_ALGORITHM

    now = datetime.now(UTC)
    expire = now + expires_delta

    payload: dict[str, Any] = {}
    if extra_claims:
        for claim_key, claim_value in extra_claims.items():
            if claim_key not in RESERVED_JWT_CLAIMS:
                payload[claim_key] = claim_value

    payload.update(
        {
            "sub": subject_str,
            "type": token_type.value,
            "iat": now,
            "exp": expire,
            "jti": str(uuid.uuid4()),
        }
    )
    return jwt.encode(payload, key, algorithm=signing_algorithm)


def create_access_token(
    subject: str | uuid.UUID,
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
    *,
    secret_key: str | None = None,
    algorithm: str | None = None,
) -> str:
    """Create a signed JWT access token with UTC timestamps."""
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return _create_token(
        subject=subject,
        token_type=TokenType.ACCESS,
        expires_delta=delta,
        extra_claims=extra_claims,
        secret_key=secret_key,
        algorithm=algorithm,
    )


def create_refresh_token(
    subject: str | uuid.UUID,
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
    *,
    secret_key: str | None = None,
    algorithm: str | None = None,
) -> str:
    """Create a signed JWT refresh token with UTC timestamps."""
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    )
    return _create_token(
        subject=subject,
        token_type=TokenType.REFRESH,
        expires_delta=delta,
        extra_claims=extra_claims,
        secret_key=secret_key,
        algorithm=algorithm,
    )


def decode_token(
    token: str,
    expected_type: TokenType | str | None = None,
    *,
    secret_key: str | None = None,
    algorithms: list[str] | None = None,
    verify_exp: bool = True,
) -> dict[str, Any]:
    """Decode and validate a JWT signature, expiration, subject, and token type."""
    if not token or not isinstance(token, str):
        raise UnauthorizedError("Invalid authentication token.")

    key = _resolve_signing_key(secret_key)
    allowed_algorithms = algorithms or [settings.JWT_ALGORITHM]

    try:
        payload = jwt.decode(
            token,
            key,
            algorithms=allowed_algorithms,
            options={
                "require_exp": verify_exp,
                "require_sub": True,
                "verify_exp": verify_exp,
            },
        )
    except ExpiredSignatureError as exc:
        raise UnauthorizedError("Authentication token has expired.") from exc
    except JWTError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    exp = payload.get("exp")
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        raise UnauthorizedError("Invalid authentication token.")

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise UnauthorizedError("Token subject is missing or invalid.")

    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti.strip():
        raise UnauthorizedError("Token identifier is missing or invalid.")

    token_type = payload.get("type")
    if token_type not in (TokenType.ACCESS.value, TokenType.REFRESH.value):
        raise UnauthorizedError("Invalid token type.")

    if expected_type is not None:
        expected_value = (
            expected_type.value if isinstance(expected_type, TokenType) else expected_type
        )
        if token_type != expected_value:
            raise UnauthorizedError("Unexpected token type.")

    return payload


def verify_access_token(
    token: str,
    *,
    secret_key: str | None = None,
    algorithms: list[str] | None = None,
) -> dict[str, Any]:
    """Decode and validate an access JWT token."""
    return decode_token(
        token,
        expected_type=TokenType.ACCESS,
        secret_key=secret_key,
        algorithms=algorithms,
    )


def verify_refresh_token(
    token: str,
    *,
    secret_key: str | None = None,
    algorithms: list[str] | None = None,
) -> dict[str, Any]:
    """Decode and validate a refresh JWT token."""
    return decode_token(
        token,
        expected_type=TokenType.REFRESH,
        secret_key=secret_key,
        algorithms=algorithms,
    )


def verify_access_token_for_logout(
    token: str,
    *,
    secret_key: str | None = None,
    algorithms: list[str] | None = None,
) -> tuple[dict[str, Any], bool]:
    """Decode an access token for logout while preserving signature/type checks.

    Returns ``(claims, is_expired)`` so logout can revoke a matching valid
    refresh token even if the caller's access token has already expired.
    """
    claims = decode_token(
        token,
        expected_type=TokenType.ACCESS,
        secret_key=secret_key,
        algorithms=algorithms,
        verify_exp=False,
    )
    is_expired = float(claims["exp"]) <= datetime.now(UTC).timestamp()
    return claims, is_expired
