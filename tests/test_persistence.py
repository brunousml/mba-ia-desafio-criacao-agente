"""Integration and static tests for persistence, migrations, WAL, and G5 index (Wave 1)."""

from __future__ import annotations

import ast
import asyncio
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from aurora.application.use_cases.restore_data import (
    InitializeCondominiumData,
    RestoreCondominiumData,
)
from aurora.infrastructure.adk.session_service import create_session_service
from aurora.infrastructure.persistence.connection import (
    create_sqlite_engine,
    session_scope,
)
from aurora.infrastructure.persistence.models import IssuedCodeModel, ReservationModel
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource


@pytest.mark.integration
def test_i01_restore_idempotent_migrations_and_sessions_untouched(tmp_path: Path) -> None:
    """I-01 (G3-01..G3-03, G3-06): alembic_version present, idempotent restore, sessions intact."""
    condominium_db = tmp_path / "condominium.db"
    sessions_db = tmp_path / "sessions.db"

    # Seed a dummy file representing existing ADK sessions DB.
    sessions_db.write_bytes(b"session-db-sentinel")
    sentinel_mtime = sessions_db.stat().st_mtime_ns

    repo = SqlAlchemyCondominiumRepository(condominium_db)
    seed_source = JsonSeedDataSource()
    try:
        # First startup initializes missing DB (G3-01).
        seeded = InitializeCondominiumData(repo, seed_source).execute()
        assert seeded is True
        assert condominium_db.is_file()

        # Verify alembic_version table exists and has a revision.
        conn = sqlite3.connect(str(condominium_db))
        try:
            version_row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
            assert version_row is not None and version_row[0] == "0001_initial_schema"
            initial_res = conn.execute(
                "SELECT code, apartment, area, date, status FROM reservations ORDER BY code"
            ).fetchall()
            initial_vis = conn.execute(
                "SELECT apartment, name, date FROM visitors ORDER BY apartment, name"
            ).fetchall()
        finally:
            conn.close()

        # Mutate DB (extra reservation + issued code) and verify Initialize keeps it (G3-02).
        engine = create_sqlite_engine(condominium_db)
        try:
            with session_scope(engine, immediate=True) as session:
                session.add(
                    ReservationModel(
                        code="RSV-EXTRA1",
                        apartment="102",
                        area="quadra",
                        date="2030-05-01",
                        status="active",
                    )
                )
                session.add(IssuedCodeModel(code="RSV-EXTRA1"))
        finally:
            engine.dispose()

        seeded_again = InitializeCondominiumData(repo, seed_source).execute()
        assert seeded_again is False
        assert any(r.code == "RSV-EXTRA1" for r in repo.list_active_reservations("102"))

        # Restore twice (G3-03): data resets to dados/, issued codes preserved (G3-06).
        restore_uc = RestoreCondominiumData(repo, seed_source)
        restore_uc.execute()
        restore_uc.execute()

        conn = sqlite3.connect(str(condominium_db))
        try:
            after_res = conn.execute(
                "SELECT code, apartment, area, date, status FROM reservations ORDER BY code"
            ).fetchall()
            after_vis = conn.execute(
                "SELECT apartment, name, date FROM visitors ORDER BY apartment, name"
            ).fetchall()
            issued_codes = {
                row[0] for row in conn.execute("SELECT code FROM issued_codes").fetchall()
            }
        finally:
            conn.close()

        assert after_res == initial_res
        assert after_vis == initial_vis
        assert "RSV-EXTRA1" in issued_codes
        assert {"RSV-1377", "RSV-4821", "RSV-2950"}.issubset(issued_codes)

        # Sessions DB was never touched by restore.
        assert sessions_db.read_bytes() == b"session-db-sentinel"
        assert sessions_db.stat().st_mtime_ns == sentinel_mtime
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i03_partial_unique_index_enforces_single_active_reservation(tmp_db: Path) -> None:
    """I-03 (G5-01, G5-05): duplicate active (area, date) fails; succeeds after cancel."""
    engine = create_sqlite_engine(tmp_db)
    try:
        with session_scope(engine, immediate=True) as session:
            session.add(
                ReservationModel(
                    code="RSV-G50001",
                    apartment="101",
                    area="churrasqueira",
                    date="2030-06-15",
                    status="active",
                )
            )

        # Second active reservation on same (area, date) must fail with IntegrityError.
        with pytest.raises(IntegrityError), session_scope(engine, immediate=True) as session:
            session.add(
                ReservationModel(
                    code="RSV-G50002",
                    apartment="102",
                    area="churrasqueira",
                    date="2030-06-15",
                    status="active",
                )
            )

        # Cancelling the first frees the date (G5-05).
        with session_scope(engine, immediate=True) as session:
            session.execute(
                text(
                    "UPDATE reservations SET status = 'cancelled', cancelled_at = datetime('now') "
                    "WHERE code = 'RSV-G50001'"
                )
            )

        with session_scope(engine, immediate=True) as session:
            session.add(
                ReservationModel(
                    code="RSV-G50003",
                    apartment="102",
                    area="churrasqueira",
                    date="2030-06-15",
                    status="active",
                )
            )
    finally:
        engine.dispose()


@pytest.mark.integration
def test_foreign_keys_rollback_and_empty_db_file(tmp_db: Path, tmp_path: Path) -> None:
    """FK enforcement, automatic rollback on error, and 0-byte DB file initialization."""
    engine = create_sqlite_engine(tmp_db)
    try:
        # Unknown apartment must be rejected by PRAGMA foreign_keys = ON.
        with pytest.raises(IntegrityError), session_scope(engine, immediate=True) as session:
            session.add(
                ReservationModel(
                    code="RSV-BADFK1",
                    apartment="999",
                    area="quadra",
                    date="2030-07-01",
                    status="active",
                )
            )

        # Exception inside session_scope rolls back earlier inserts in the same transaction.
        with (
            pytest.raises(RuntimeError, match="forced-rollback"),
            session_scope(engine, immediate=True) as session,
        ):
            session.add(IssuedCodeModel(code="RSV-ROLL01"))
            session.flush()
            raise RuntimeError("forced-rollback")

        with session_scope(engine, immediate=False) as session:
            row = session.get(IssuedCodeModel, "RSV-ROLL01")
            assert row is None
    finally:
        engine.dispose()

    # A 0-byte DB file must be treated as uninitialized and receive the initial seed.
    empty_db = tmp_path / "empty.db"
    empty_db.touch()
    assert empty_db.stat().st_size == 0
    repo = SqlAlchemyCondominiumRepository(empty_db)
    try:
        seeded = InitializeCondominiumData(repo, JsonSeedDataSource()).execute()
        assert seeded is True
        assert any(r.code == "RSV-1377" for r in repo.list_active_reservations("101"))
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i11_wal_mode_enabled_on_both_databases(tmp_db: Path, tmp_path: Path) -> None:
    """I-11: PRAGMA journal_mode returns 'wal' on both condominium.db and sessions.db."""
    conn = sqlite3.connect(str(tmp_db))
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"
    finally:
        conn.close()

    sessions_db = tmp_path / "sessions.db"
    service = create_session_service(sessions_db)
    try:
        assert service is not None
    finally:
        asyncio.run(service.close())

    conn = sqlite3.connect(str(sessions_db))
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"
    finally:
        conn.close()


@pytest.mark.static
def test_c08_unique_index_and_alembic_version_in_sqlite_master(tmp_db: Path) -> None:
    """C-08: ux_active_reservation and alembic_version exist in sqlite_master."""
    conn = sqlite3.connect(str(tmp_db))
    try:
        objects = {
            (row[0], row[1])
            for row in conn.execute(
                "SELECT type, name FROM sqlite_master "
                "WHERE name IN ('ux_active_reservation', 'alembic_version')"
            ).fetchall()
        }
    finally:
        conn.close()

    assert ("index", "ux_active_reservation") in objects
    assert ("table", "alembic_version") in objects


@pytest.mark.static
def test_database_schema_uses_english_identifiers(tmp_db: Path) -> None:
    """Tables, columns, and indexes follow the English naming rule (AGENTS.md)."""
    conn = sqlite3.connect(str(tmp_db))
    try:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
            )
        ]
        schema = {
            table: {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for table in tables
        }
    finally:
        conn.close()

    assert schema == {
        "apartments": {"number", "resident"},
        "areas": {"id", "name", "fee"},
        "reservations": {
            "code",
            "apartment",
            "area",
            "date",
            "status",
            "created_at",
            "cancelled_at",
        },
        "visitors": {"id", "apartment", "name", "date", "authorized_at"},
        "issued_codes": {"code", "issued_at"},
    }


@pytest.mark.static
def test_clean_architecture_layer_boundaries() -> None:
    """Static check: domain/ has zero framework imports; application/ only imports domain/."""
    src_root = Path(__file__).resolve().parents[1] / "src" / "aurora"
    forbidden_frameworks = {"fastapi", "sqlalchemy", "alembic", "google", "pydantic", "uvicorn"}

    for py_file in (src_root / "domain").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden_frameworks, f"{py_file} imports {alias.name}"
                    assert not alias.name.startswith(
                        ("aurora.infrastructure", "aurora.interfaces", "aurora.application")
                    ), f"{py_file} violates domain boundary by importing {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden_frameworks, f"{py_file} imports {node.module}"
                assert not node.module.startswith(
                    ("aurora.infrastructure", "aurora.interfaces", "aurora.application")
                ), f"{py_file} violates domain boundary by importing {node.module}"

    for py_file in (src_root / "application").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden_frameworks, f"{py_file} imports {alias.name}"
                    assert not alias.name.startswith(
                        ("aurora.infrastructure", "aurora.interfaces")
                    ), f"{py_file} violates application boundary by importing {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden_frameworks, f"{py_file} imports {node.module}"
                assert not node.module.startswith(("aurora.infrastructure", "aurora.interfaces")), (
                    f"{py_file} violates application boundary by importing {node.module}"
                )


@pytest.mark.static
def test_single_responsibility_one_class_per_file() -> None:
    """Static check: domain/ and application/use_cases/ follow one-class-per-file SRP."""
    src_root = Path(__file__).resolve().parents[1] / "src" / "aurora"

    for py_file in (src_root / "domain").rglob("*.py"):
        if py_file.name == "__init__.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef)]
        assert len(classes) <= 1, f"{py_file} defines multiple domain classes: {classes}"

    for py_file in (src_root / "application" / "use_cases").rglob("*.py"):
        if py_file.name == "__init__.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef)]
        assert len(classes) <= 1, f"{py_file} defines multiple use case classes: {classes}"
