"""Programmatic Alembic migration runner."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig

from aurora.infrastructure.persistence.connection import sqlite_url

_MIGRATIONS_DIR = Path(__file__).resolve().parent


def run_migrations(db_path: Path) -> None:
    """Apply all pending Alembic migrations idempotently up to head."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    alembic_cfg = AlembicConfig()
    alembic_cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    alembic_cfg.set_main_option("sqlalchemy.url", sqlite_url(db_path))
    alembic_cfg.attributes["db_path"] = db_path
    command.upgrade(alembic_cfg, "head")
