"""Use case for listing all bookable common areas and their fees."""

from __future__ import annotations

from aurora.domain.entities.area import Area
from aurora.domain.ports.condominium_repository import CondominiumRepository


class ListAreas:
    """List all bookable common areas and their fees."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self) -> list[Area]:
        return self._repository.list_areas()
