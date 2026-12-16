"""Standard logging configuration for the INDEX_0 backend."""

import logging

from app.core.config import settings

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def configure_logging() -> None:
    """Configure root logging level and formatting without adding duplicate handlers."""
    level = logging.DEBUG if settings.APP_DEBUG else logging.INFO
    root_logger = logging.getLogger()

    if not root_logger.handlers:
        logging.basicConfig(level=level, format=LOG_FORMAT, datefmt=DATE_FORMAT)
    else:
        root_logger.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    """Return a named standard library logger."""
    return logging.getLogger(name)
