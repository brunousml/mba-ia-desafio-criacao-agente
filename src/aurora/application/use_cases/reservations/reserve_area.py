"""Use case for creating a common area reservation (G1, G2, G5)."""

from __future__ import annotations

from aurora.application.use_cases.reservations.reserve_area_outcome import ReserveAreaOutcome
from aurora.application.use_cases.reservations.reserve_area_status import ReserveAreaStatus
from aurora.domain.entities.unavailable import Unavailable
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.validators.area import normalize_area
from aurora.domain.validators.iso_date import validate_iso_date


class ReserveArea:
    """Create a reservation for the session apartment, enforcing G1 decision and G5 atomicity."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def requires_confirmation(self, raw_area: str, raw_date: str) -> bool:
        """Return True iff the area is valid with fee > 0, date is valid, and date is free."""
        area = normalize_area(raw_area, self._repository.list_areas())
        if area is None or area.fee <= 0:
            return False

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return False

        return self._repository.is_area_available(area.id, valid_date)

    def execute(
        self,
        apartment: str,
        raw_area: str,
        raw_date: str,
        *,
        confirmed: bool = False,
    ) -> ReserveAreaOutcome:
        """Create the reservation. A paid area is never written without confirmed=True (G1)."""
        area = normalize_area(raw_area, self._repository.list_areas())
        if area is None:
            return ReserveAreaOutcome(status=ReserveAreaStatus.INVALID_AREA)

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return ReserveAreaOutcome(status=ReserveAreaStatus.INVALID_DATE, area=area)

        if area.fee > 0 and not confirmed:
            if self._repository.is_area_available(area.id, valid_date):
                status = ReserveAreaStatus.CONFIRMATION_REQUIRED
            else:
                status = ReserveAreaStatus.UNAVAILABLE
            return ReserveAreaOutcome(status=status, area=area, date=valid_date)

        result = self._repository.create_reservation(apartment, area.id, valid_date)
        if isinstance(result, Unavailable):
            return ReserveAreaOutcome(
                status=ReserveAreaStatus.UNAVAILABLE,
                area=area,
                date=valid_date,
            )

        return ReserveAreaOutcome(
            status=ReserveAreaStatus.CREATED,
            area=area,
            date=valid_date,
            reservation=result,
        )
