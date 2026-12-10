"""Use case for listing authorized visitors of the session apartment (G2)."""

from __future__ import annotations

from aurora.domain.entities.visitor import Visitor
from aurora.domain.ports.condominium_repository import CondominiumRepository


class ListMyVisitors:
    """List authorized visitors for the session apartment only (G2)."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Visitor]:
        return self._repository.list_visitors(apartment)
