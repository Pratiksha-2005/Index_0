"""Alembic migration environment for INDEX_0."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import settings
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_database_url() -> str:
    """Return configured database URL from INDEX_0 settings."""
    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL must be set in root .env for Alembic migrations.")
    return settings.DATABASE_URL


def _configure_alembic_url() -> str:
    """Resolve and safely escape '%' characters for ConfigParser interpolation."""
    db_url = _get_database_url()
    config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    return db_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without opening a database connection."""
    url = _configure_alembic_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using an explicit SQLAlchemy Engine."""
    db_url = _configure_alembic_url()
    connectable = create_engine(db_url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
