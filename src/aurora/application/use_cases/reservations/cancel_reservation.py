"""Use case for cancelling an active reservation of the session apartment (G2-04)."""

from __future__ import annotations

from aurora.application.use_cases.reservations.cancel_reservation_outcome import (
    CancelReservationOutcome,
)
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.validators.area import normalize_area
from aurora.domain.validators.iso_date import validate_iso_date


class CancelReservation:
    """Cancel an active reservation belonging strictly to the session apartment (G2-04)."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str, raw_area: str, raw_date: str) -> CancelReservationOutcome:
        area = normalize_area(raw_area, self._repository.list_areas())
        if area is None:
            return CancelReservationOutcome(status="invalid_area")

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return CancelReservationOutcome(status="invalid_date", area=area)

        cancelled = self._repository.cancel_reservation(apartment, area.id, valid_date)
        status = "cancelled" if cancelled else "not_found"
        return CancelReservationOutcome(status=status, area=area, date=valid_date)
