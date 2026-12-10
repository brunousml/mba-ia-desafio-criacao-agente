"""Use case for listing active reservations of the session apartment (G2)."""

from __future__ import annotations

from aurora.domain.entities.reservation import Reservation
from aurora.domain.ports.condominium_repository import CondominiumRepository


class ListMyReservations:
    """List active reservations for the session apartment only (G2)."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Reservation]:
        return self._repository.list_active_reservations(apartment)
