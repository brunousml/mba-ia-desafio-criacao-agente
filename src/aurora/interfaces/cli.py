"""CLI entrypoints for `aurora-api` and `aurora-restaurar`."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource


def _configure_logging() -> None:
    level_name = os.environ.get("LOG_LEVEL", "INFO").strip().upper() or "INFO"
    logging.basicConfig(
        level=getattr(logging, level_name, logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
    )


def api() -> None:
    """Start the Residencial Aurora HTTP API on AURORA_HOST:8000."""
    load_dotenv()
    _configure_logging()
    host = os.environ.get("AURORA_HOST", "").strip() or "127.0.0.1"
    uvicorn.run(
        "aurora.interfaces.http.app:app",
        host=host,
        port=8000,
        workers=1,
        reload=False,
        timeout_graceful_shutdown=55,
    )


def restore() -> None:
    """Restore reservations and visitors from dados/ without touching SESSIONS_DB (G3-03)."""
    load_dotenv()
    _configure_logging()
    db_path = Path(os.environ.get("CONDOMINIUM_DB", "").strip() or "var/condominium.db")
    repository = SqlAlchemyCondominiumRepository(db_path)
    try:
        RestoreCondominiumData(repository, JsonSeedDataSource()).execute()
    finally:
        repository.dispose()
