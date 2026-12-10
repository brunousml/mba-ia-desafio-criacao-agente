"""Use case for initializing condominium schema and seed on first startup (G3-01, G3-02)."""

from __future__ import annotations

from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.ports.seed_data_source import SeedDataSource


class InitializeCondominiumData:
    """Initialize schema and seed on first startup; only run migrations if DB exists."""

    def __init__(
        self,
        repository: CondominiumRepository,
        seed_source: SeedDataSource,
    ) -> None:
        self._repository = repository
        self._seed_source = seed_source

    def execute(self) -> bool:
        """Return True if initial seed was loaded, False if existing DB was preserved."""
        if not self._repository.database_exists():
            snapshot = self._seed_source.load_snapshot()
            self._repository.restore_from_seed(snapshot)
            return True
        self._repository.ensure_schema()
        return False
