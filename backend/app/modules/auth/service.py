"""Authentication business logic for user registration, login, and token validation."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.jwt import TokenType, verify_access_token_for_logout
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_access_token,
    verify_password,
    verify_refresh_token,
)
from app.modules.auth.revocation import AsyncRedisLike, is_token_revoked, revoke_token
from app.modules.auth.schemas import (
    AccessTokenResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
)
from app.modules.users.models import User


def normalize_email(email: str) -> str:
    """Normalize email addresses consistently for storage and lookup."""
    return email.strip().lower()


def _parse_subject_uuid(subject: str) -> uuid.UUID:
    try:
        return uuid.UUID(subject)
    except ValueError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Register a standard inactive-verification user account after duplicate checks."""
    normalized_email = normalize_email(payload.email)
    existing_user = db.scalar(select(User).where(User.email == normalized_email))
    if existing_user is not None:
        raise ConflictError("An account with this email already exists.")

    user = User(
        full_name=payload.full_name,
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An account with this email already exists.") from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, payload: LoginRequest) -> TokenResponse:
    """Authenticate a user by normalized email and password and issue JWTs."""
    normalized_email = normalize_email(payload.email)
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password.")
    if not user.is_active:
        raise UnauthorizedError("Invalid email or password.")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


async def refresh_access_token(
    db: Session,
    redis_client: AsyncRedisLike,
    payload: RefreshTokenRequest,
) -> AccessTokenResponse:
    """Validate an unrevoked refresh token and issue a new access token for an active user."""
    claims = verify_refresh_token(payload.refresh_token)
    if await is_token_revoked(
        redis_client,
        jti=claims["jti"],
        token_type=TokenType.REFRESH,
    ):
        raise UnauthorizedError("Authentication token has been revoked.")

    user_id = _parse_subject_uuid(claims["sub"])

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid authentication token.")

    return AccessTokenResponse(access_token=create_access_token(user.id))


async def get_user_from_access_token(
    db: Session,
    redis_client: AsyncRedisLike,
    token: str,
) -> User:
    """Validate an unrevoked access token and return the corresponding active user."""
    claims = verify_access_token(token)
    if await is_token_revoked(
        redis_client,
        jti=claims["jti"],
        token_type=TokenType.ACCESS,
    ):
        raise UnauthorizedError("Authentication token has been revoked.")

    user_id = _parse_subject_uuid(claims["sub"])

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid authentication token.")
    return user


async def logout_user(
    redis_client: AsyncRedisLike,
    *,
    refresh_token: str,
    access_token: str | None = None,
) -> None:
    """Verify and revoke the refresh token and, if un-expired, matching access token."""
    refresh_claims = verify_refresh_token(refresh_token)

    access_claims = None
    access_expired = False
    if access_token is not None:
        access_claims, access_expired = verify_access_token_for_logout(access_token)
        if access_claims["sub"] != refresh_claims["sub"]:
            raise UnauthorizedError("Access and refresh tokens do not belong to the same user.")

    await revoke_token(
        redis_client,
        jti=refresh_claims["jti"],
        token_type=TokenType.REFRESH,
        exp=refresh_claims["exp"],
    )

    if access_claims is not None and not access_expired:
        await revoke_token(
            redis_client,
            jti=access_claims["jti"],
            token_type=TokenType.ACCESS,
            exp=access_claims["exp"],
        )
