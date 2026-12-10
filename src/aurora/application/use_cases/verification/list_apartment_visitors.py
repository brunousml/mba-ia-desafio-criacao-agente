"""Use case for direct verification endpoint listing apartment visitors (R7-06)."""

from __future__ import annotations

from aurora.domain.entities.visitor import Visitor
from aurora.domain.ports.condominium_repository import CondominiumRepository


class ListApartmentVisitors:
    """List authorized visitors for an apartment directly from the repository."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Visitor]:
        return self._repository.list_visitors(apartment)
