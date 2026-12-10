"""Outcome DTO for creating a common area reservation."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.area import Area
from aurora.domain.entities.reservation import Reservation


@dataclass(frozen=True)
class ReserveAreaOutcome:
    """Result of attempting to create a reservation."""

    status: str
    # "created" | "unavailable" | "confirmation_required" | "invalid_area" | "invalid_date"
    area: Area | None = None
    date: str | None = None
    reservation: Reservation | None = None
