"""Shared pytest fixtures for Residencial Aurora tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource
from aurora.interfaces.http.app import create_app


@pytest.fixture()
def tmp_db(tmp_path: Path) -> Path:
    """Create a fresh SQLite condominium database seeded from dados/ in tmp_path."""
    db_path = tmp_path / "condominio.db"
    repo = SqlAlchemyCondominiumRepository(db_path)
    try:
        RestoreCondominiumData(repo, JsonSeedDataSource()).execute()
    finally:
        repo.dispose()
    return db_path


@pytest.fixture()
def api_client(tmp_path: Path) -> Iterator[tuple[TestClient, Path, Path]]:
    """Provide a FastAPI TestClient backed by isolated temporary SQLite databases."""
    condominio_db = tmp_path / "condominio.db"
    sessoes_db = tmp_path / "sessoes.db"
    app = create_app(condominio_db=condominio_db, sessoes_db=sessoes_db)
    with TestClient(app) as client:
        yield client, condominio_db, sessoes_db
