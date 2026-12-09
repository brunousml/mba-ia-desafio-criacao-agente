"""Alembic database migrations packaged with aurora."""

from aurora.infrastructure.persistence.migrations.runner import run_migrations

__all__ = ["run_migrations"]
