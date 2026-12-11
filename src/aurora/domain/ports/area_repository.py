"""Common area query repository port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.area import Area


class AreaRepository(Protocol):
    """Persistence contract for common area queries."""

    def list_areas(self) -> list[Area]:
        """Return all bookable common areas ordered by id."""
        ...

    def get_area(self, area_id: str) -> Area | None:
        """Return a single common area by its normalized id, or None."""
        ...
