"""Persistent ADK DatabaseSessionService configured with SQLite WAL and timeout (G3-04)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from google.adk.sessions import DatabaseSessionService


def enable_sqlite_wal(db_path: Path) -> None:
    """Ensure the SQLite file exists with WAL journal mode persisted in the database header.

    Note: `busy_timeout` is per-connection in SQLite; ADK connections receive their
    lock wait timeout via `connect_args={"timeout": 5}` in `create_session_service`.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.commit()
    finally:
        conn.close()


def create_session_service(sessions_db: Path) -> DatabaseSessionService:
    """Create a DatabaseSessionService backed by SQLite WAL with lock wait timeout."""
    resolved = sessions_db.resolve()
    enable_sqlite_wal(resolved)
    db_url = f"sqlite+aiosqlite:///{resolved}"
    return DatabaseSessionService(
        db_url=db_url,
        connect_args={"timeout": 5},
    )
