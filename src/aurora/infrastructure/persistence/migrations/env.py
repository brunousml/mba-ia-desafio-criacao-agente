"""Alembic environment script for the condominium SQLite database."""

from __future__ import annotations

from pathlib import Path

from alembic import context

from aurora.infrastructure.persistence.connection import create_sqlite_engine
from aurora.infrastructure.persistence.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the configured WAL SQLite engine."""
    db_path: Path | None = config.attributes.get("db_path")
    if db_path is None:
        raw_url = config.get_main_option("sqlalchemy.url") or ""
        db_path = Path(raw_url.removeprefix("sqlite:///"))

    engine = create_sqlite_engine(db_path)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
