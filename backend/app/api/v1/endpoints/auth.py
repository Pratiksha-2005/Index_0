"""Authentication API v1 endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import UnauthorizedError
from app.db.redis import get_redis
from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.revocation import AsyncRedisLike
from app.modules.auth.schemas import (
    AccessTokenResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)
from app.modules.auth.service import (
    authenticate_user,
    logout_user,
    refresh_access_token,
    register_user,
)
from app.modules.users.models import User

router = APIRouter(prefix="/auth", tags=["auth"])
_optional_bearer = HTTPBearer(auto_error=False)


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Register a new user account."""
    return register_user(db, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Authenticate credentials and issue access and refresh JWTs."""
    return authenticate_user(db, payload)


@router.post(
    "/refresh",
    response_model=AccessTokenResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh(
    payload: RefreshTokenRequest,
    db: Annotated[Session, Depends(get_db)],
    redis_client: Annotated[AsyncRedisLike, Depends(get_redis)],
) -> AccessTokenResponse:
    """Exchange a valid unrevoked refresh token for a new access token."""
    return await refresh_access_token(db, redis_client, payload)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def logout(
    payload: RefreshTokenRequest,
    redis_client: Annotated[AsyncRedisLike, Depends(get_redis)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)],
) -> None:
    """Revoke the refresh token and optionally the matching caller access token."""
    access_token: str | None = None
    if credentials is not None:
        if credentials.scheme.lower() != "bearer" or not credentials.credentials:
            raise UnauthorizedError("Invalid authentication token.")
        access_token = credentials.credentials

    await logout_user(
        redis_client,
        refresh_token=payload.refresh_token,
        access_token=access_token,
    )


@router.get(
    "/me",
    response_model=UserPublic,
    status_code=status.HTTP_200_OK,
)
def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Return the authenticated user's public profile."""
    return current_user
