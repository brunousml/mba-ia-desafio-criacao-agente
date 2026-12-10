"""Use case for direct verification endpoint listing apartment reservations (R7-06)."""

from __future__ import annotations

from aurora.domain.entities.reservation import Reservation
from aurora.domain.ports.condominium_repository import CondominiumRepository


class ListApartmentReservations:
    """List active reservations for an apartment directly from the repository."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Reservation]:
        return self._repository.list_active_reservations(apartment)
