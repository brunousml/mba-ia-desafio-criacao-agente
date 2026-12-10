"""Use case for restoring condominium reservations and visitors from seed (G3-03)."""

from __future__ import annotations

from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.ports.seed_data_source import SeedDataSource


class RestoreCondominiumData:
    """Reset reservations and visitors to the initial seed snapshot without touching sessions."""

    def __init__(
        self,
        repository: CondominiumRepository,
        seed_source: SeedDataSource,
    ) -> None:
        self._repository = repository
        self._seed_source = seed_source

    def execute(self) -> None:
        snapshot = self._seed_source.load_snapshot()
        self._repository.restore_from_seed(snapshot)
