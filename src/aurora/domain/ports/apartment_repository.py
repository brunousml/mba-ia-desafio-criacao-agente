"""Apartment lookup repository port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.apartment import Apartment


class ApartmentRepository(Protocol):
    """Persistence contract for apartment lookups."""

    def get_apartment(self, apartment: str) -> Apartment | None:
        """Return an apartment by number, or None if it does not exist."""
        ...
