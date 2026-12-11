"""Shared pytest fixtures for Residencial Aurora tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fake_model import ScriptedLlm
from fastapi.testclient import TestClient

from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource
from aurora.interfaces.http.app import create_app


@pytest.fixture()
def tmp_db(tmp_path: Path) -> Path:
    """Create a fresh SQLite condominium database seeded from dados/ in tmp_path."""
    db_path = tmp_path / "condominium.db"
    repo = SqlAlchemyCondominiumRepository(db_path)
    try:
        RestoreCondominiumData(repo, JsonSeedDataSource()).execute()
    finally:
        repo.dispose()
    return db_path


@pytest.fixture()
def api_client(tmp_path: Path) -> Iterator[tuple[TestClient, Path, Path]]:
    """Provide a FastAPI TestClient backed by isolated temporary SQLite databases."""
    condominium_db = tmp_path / "condominium.db"
    sessions_db = tmp_path / "sessions.db"
    app = create_app(
        condominium_db=condominium_db,
        sessions_db=sessions_db,
        model=ScriptedLlm(),
    )
    with TestClient(app) as client:
        yield client, condominium_db, sessions_db
