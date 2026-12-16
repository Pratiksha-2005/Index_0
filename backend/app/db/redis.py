"""Lazy asynchronous Redis client and FastAPI dependency for INDEX_0."""

from collections.abc import AsyncGenerator

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

_redis_client: aioredis.Redis | None = None


def get_redis_client() -> aioredis.Redis:
    """Return a lazily initialized async Redis client without exposing credentials."""
    global _redis_client
    if _redis_client is None:
        if not settings.REDIS_URL:
            logger.error("Redis client requested while REDIS_URL is not configured.")
            raise ServiceUnavailableError("Authentication revocation store is unavailable.")
        try:
            _redis_client = aioredis.Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
            )
        except (RedisError, ValueError) as exc:
            logger.error("Failed to initialize Redis client.")
            raise ServiceUnavailableError(
                "Authentication revocation store is unavailable."
            ) from exc
    return _redis_client


async def close_redis_client() -> None:
    """Close the shared async Redis client if it has been initialized."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """FastAPI dependency yielding the configured async Redis client."""
    yield get_redis_client()
