"""Domain exception hierarchy and FastAPI exception handlers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class INDEX0Error(Exception):
    """Base application exception for INDEX_0."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str = "An unexpected error occurred.",
        *,
        status_code: int | None = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class NotFoundError(INDEX0Error):
    """Raised when a requested resource does not exist."""

    status_code: int = status.HTTP_404_NOT_FOUND
    error_code: str = "not_found"

    def __init__(self, message: str = "Resource not found.") -> None:
        super().__init__(message)


class ForbiddenError(INDEX0Error):
    """Raised when an authenticated caller lacks permission for an action."""

    status_code: int = status.HTTP_403_FORBIDDEN
    error_code: str = "forbidden"

    def __init__(self, message: str = "Access forbidden.") -> None:
        super().__init__(message)


class UnauthorizedError(INDEX0Error):
    """Raised when authentication credentials are missing or invalid."""

    status_code: int = status.HTTP_401_UNAUTHORIZED
    error_code: str = "unauthorized"

    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message)


class ConflictError(INDEX0Error):
    """Raised when an operation conflicts with existing resource state."""

    status_code: int = status.HTTP_409_CONFLICT
    error_code: str = "conflict"

    def __init__(self, message: str = "Resource conflict.") -> None:
        super().__init__(message)


class ServiceUnavailableError(INDEX0Error):
    """Raised when a required backing service is unavailable."""

    status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code: str = "service_unavailable"

    def __init__(self, message: str = "Service temporarily unavailable.") -> None:
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    """Register global FastAPI exception handlers for INDEX0Error subclasses."""

    @app.exception_handler(INDEX0Error)
    async def index0_error_handler(_request: Request, exc: INDEX0Error) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                }
            },
        )
