"""SQLAlchemy 2.0 SQLite engine setup with WAL, busy_timeout, foreign keys, and BEGIN IMMEDIATE."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, event
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def _warn_if_wal_inactive(database: str, row: Any) -> None:
    """Log `db.wal_disabled` when the filesystem refused WAL (e.g. network volume)."""
    mode = str(row[0]).lower() if row else "?"
    if mode != "wal":
        logger.warning("db.wal_disabled database=%s journal_mode=%s", database, mode)


def sqlite_url(db_path: Path) -> str:
    """Build a synchronous SQLite SQLAlchemy URL from a filesystem path."""
    return f"sqlite:///{db_path.resolve()}"


def create_sqlite_engine(db_path: Path) -> Engine:
    """Create a SQLAlchemy SQLite Engine with WAL, busy_timeout, and FK enforcement."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        sqlite_url(db_path),
        connect_args={"timeout": 5.0},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn: Any, _connection_record: Any) -> None:
        # Disable pysqlite implicit transactions so SQLAlchemy emits BEGIN / BEGIN IMMEDIATE.
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        try:
            cursor.execute("PRAGMA journal_mode = WAL;")
            _warn_if_wal_inactive("condominium", cursor.fetchone())
            cursor.execute("PRAGMA busy_timeout = 5000;")
            cursor.execute("PRAGMA foreign_keys = ON;")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(conn: Connection) -> None:
        if conn.info.get("immediate", False):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            conn.exec_driver_sql("BEGIN")

    return engine


@contextmanager
def session_scope(
    engine: Engine,
    *,
    immediate: bool = False,
) -> Iterator[Session]:
    """Provide a transactional SQLAlchemy Session, optionally using BEGIN IMMEDIATE."""
    with engine.connect() as conn:
        conn.info["immediate"] = immediate
        try:
            with Session(bind=conn, expire_on_commit=False) as session, session.begin():
                if immediate:
                    # Force eager BEGIN IMMEDIATE so write-lock acquisition happens immediately.
                    session.connection()
                yield session
        finally:
            conn.info.pop("immediate", None)
