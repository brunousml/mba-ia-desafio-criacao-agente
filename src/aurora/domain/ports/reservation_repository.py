"""Reservation persistence repository port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.reservation import Reservation
from aurora.domain.entities.unavailable import Unavailable


class ReservationRepository(Protocol):
    """Persistence contract for common area reservations."""

    def list_active_reservations(self, apartment: str) -> list[Reservation]:
        """Return active reservations for an apartment, ordered by date."""
        ...

    def is_area_available(self, area_id: str, date: str) -> bool:
        """Return True if no active reservation exists for (area_id, date)."""
        ...

    def create_reservation(
        self,
        apartment: str,
        area_id: str,
        date: str,
    ) -> Reservation | Unavailable:
        """Atomically create an active reservation enforcing G5 uniqueness."""
        ...

    def cancel_reservation(self, apartment: str, area_id: str, date: str) -> bool:
        """Cancel an active reservation belonging to apartment; return True if updated."""
        ...
