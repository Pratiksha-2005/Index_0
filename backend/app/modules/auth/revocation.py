"""Redis-backed JWT revocation helpers using separate access/refresh namespaces."""

import math
from datetime import UTC, datetime
from typing import Protocol

from redis.exceptions import RedisError

from app.core.exceptions import ServiceUnavailableError
from app.core.jwt import TokenType
from app.core.logging import get_logger

logger = get_logger(__name__)

ACCESS_REVOCATION_PREFIX = "auth:revoked:access:"
REFRESH_REVOCATION_PREFIX = "auth:revoked:refresh:"


class AsyncRedisLike(Protocol):
    """Minimal async Redis protocol required for token revocation checks."""

    async def set(self, name: str, value: str, *, ex: int | None = None) -> object: ...

    async def exists(self, *names: str) -> int: ...


def build_revocation_key(token_type: TokenType, jti: str) -> str:
    """Return a namespaced Redis key for the given token type and jti."""
    prefix = (
        ACCESS_REVOCATION_PREFIX
        if token_type == TokenType.ACCESS
        else REFRESH_REVOCATION_PREFIX
    )
    return f"{prefix}{jti}"


def calculate_remaining_ttl(exp: int | float) -> int:
    """Calculate remaining token lifetime in seconds, clamped to at least 1 second."""
    remaining = math.ceil(float(exp) - datetime.now(UTC).timestamp())
    return max(1, remaining)


async def revoke_token(
    redis_client: AsyncRedisLike,
    *,
    jti: str,
    token_type: TokenType,
    exp: int | float,
) -> None:
    """Store a token identifier in Redis until its expiration timestamp."""
    key = build_revocation_key(token_type, jti)
    ttl = calculate_remaining_ttl(exp)
    try:
        await redis_client.set(key, "1", ex=ttl)
    except RedisError as exc:
        logger.error("Redis error while revoking %s token.", token_type.value)
        raise ServiceUnavailableError("Authentication revocation store is unavailable.") from exc


async def is_token_revoked(
    redis_client: AsyncRedisLike,
    *,
    jti: str,
    token_type: TokenType,
) -> bool:
    """Return True if the token identifier is revoked; fail closed if Redis errors."""
    key = build_revocation_key(token_type, jti)
    try:
        return bool(await redis_client.exists(key))
    except RedisError as exc:
        logger.error("Redis error while checking %s token revocation.", token_type.value)
        raise ServiceUnavailableError("Authentication revocation store is unavailable.") from exc
