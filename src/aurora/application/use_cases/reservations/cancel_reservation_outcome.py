"""Outcome DTO for cancelling a reservation belonging to the session apartment."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.application.use_cases.reservations.cancel_reservation_status import (
    CancelReservationStatus,
)
from aurora.domain.entities.area import Area


@dataclass(frozen=True)
class CancelReservationOutcome:
    """Result of attempting to cancel a reservation belonging to the session apartment."""

    status: CancelReservationStatus
    area: Area | None = None
    date: str | None = None
