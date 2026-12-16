"""FastAPI application entrypoint for INDEX_0."""

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


def create_app() -> FastAPI:
    """Create and configure the INDEX_0 FastAPI application."""
    application = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="INDEX_0 Autonomous Software Engineering Intelligence Platform API",
        debug=settings.APP_DEBUG,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @application.get("/health", tags=["health"])
    async def health_check() -> dict[str, str]:
        """Return service liveness without requiring database or Redis connectivity."""
        return {"status": "ok"}

    logger.debug("Initialized FastAPI application '%s'.", settings.APP_NAME)
    return application


app = create_app()
