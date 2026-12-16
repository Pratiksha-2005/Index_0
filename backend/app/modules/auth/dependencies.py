"""FastAPI dependencies for extracting and validating the current user."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import UnauthorizedError
from app.db.redis import get_redis
from app.db.session import get_db
from app.modules.auth.revocation import AsyncRedisLike
from app.modules.auth.service import get_user_from_access_token
from app.modules.users.models import User

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
    redis_client: Annotated[AsyncRedisLike, Depends(get_redis)],
) -> User:
    """Authenticate and return the current active user from a Bearer access token."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise UnauthorizedError("Authentication required.")
    return await get_user_from_access_token(db, redis_client, credentials.credentials)
