"""Use case for checking common area availability without exposing owner details (G2-05)."""

from __future__ import annotations

from aurora.application.use_cases.reservations.availability_outcome import AvailabilityOutcome
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.validators.area import normalize_area
from aurora.domain.validators.iso_date import validate_iso_date


class CheckAvailability:
    """Check whether a common area is free on a given ISO date (G2-05)."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, raw_area: str, raw_date: str) -> AvailabilityOutcome:
        area = normalize_area(raw_area, self._repository.list_areas())
        if area is None:
            return AvailabilityOutcome(
                area=None, date=None, available=None, error_code="invalid_area"
            )

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return AvailabilityOutcome(
                area=area, date=None, available=None, error_code="invalid_date"
            )

        available = self._repository.is_area_available(area.id, valid_date)
        return AvailabilityOutcome(area=area, date=valid_date, available=available)
