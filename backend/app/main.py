"""FastAPI application entrypoint for INDEX_0."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)

CORS_ALLOW_METHODS: tuple[str, ...] = ("GET", "POST", "PATCH", "DELETE", "OPTIONS")
CORS_ALLOW_HEADERS: tuple[str, ...] = ("Authorization", "Content-Type", "Accept")


def _get_cors_origins() -> list[str]:
    """Resolve explicit allowed frontend origins without permitting wildcards."""
    origin = settings.APP_BASE_URL.strip().rstrip("/")
    if not origin or origin == "*":
        return []
    return [origin]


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
    application.add_middleware(
        CORSMiddleware,
        allow_origins=_get_cors_origins(),
        allow_credentials=False,
        allow_methods=list(CORS_ALLOW_METHODS),
        allow_headers=list(CORS_ALLOW_HEADERS),
    )
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @application.get("/health", tags=["health"])
    async def health_check() -> dict[str, str]:
        """Return service liveness without requiring database or Redis connectivity."""
        return {"status": "ok"}

    logger.debug("Initialized FastAPI application '%s'.", settings.APP_NAME)
    return application


app = create_app()
