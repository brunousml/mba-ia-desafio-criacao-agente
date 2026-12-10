"""Outcome DTO for cancelling a reservation belonging to the session apartment."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.area import Area


@dataclass(frozen=True)
class CancelReservationOutcome:
    """Result of attempting to cancel a reservation belonging to the session apartment."""

    status: str  # "cancelled" | "not_found" | "invalid_area" | "invalid_date"
    area: Area | None = None
    date: str | None = None
