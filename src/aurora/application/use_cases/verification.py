"""Use cases for direct verification endpoints (R7-06)."""

from __future__ import annotations

from aurora.domain.entities import Reservation, Visitor
from aurora.domain.ports import CondominiumRepository


class ListApartmentReservations:
    """List active reservations for an apartment directly from the repository."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Reservation]:
        return self._repository.list_active_reservations(apartment)


class ListApartmentVisitors:
    """List authorized visitors for an apartment directly from the repository."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Visitor]:
        return self._repository.list_visitors(apartment)
