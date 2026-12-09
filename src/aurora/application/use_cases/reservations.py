"""Application use cases for common area reservations (G1, G2, G5)."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.application.use_cases.validation import normalize_area, validate_iso_date
from aurora.domain.entities import Area, Reservation, Unavailable
from aurora.domain.ports import CondominiumRepository


@dataclass(frozen=True)
class AvailabilityOutcome:
    """Result of checking common area availability without exposing owner details (G2-05)."""

    area: Area | None
    date: str | None
    available: bool | None
    error_code: str | None = None


@dataclass(frozen=True)
class ReserveAreaOutcome:
    """Result of attempting to create a reservation."""

    status: str
    # "created" | "unavailable" | "confirmation_required" | "invalid_area" | "invalid_date"
    area: Area | None = None
    date: str | None = None
    reservation: Reservation | None = None


@dataclass(frozen=True)
class CancelReservationOutcome:
    """Result of attempting to cancel a reservation belonging to the session apartment."""

    status: str  # "cancelled" | "not_found" | "invalid_area" | "invalid_date"
    area: Area | None = None
    date: str | None = None


class ListAreas:
    """List all bookable common areas and their fees."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self) -> list[Area]:
        return self._repository.list_areas()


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
            return ReserveAreaOutcome(status="invalid_area")

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return ReserveAreaOutcome(status="invalid_date", area=area)

        if area.fee > 0 and not confirmed:
            if self._repository.is_area_available(area.id, valid_date):
                status = "confirmation_required"
            else:
                status = "unavailable"
            return ReserveAreaOutcome(status=status, area=area, date=valid_date)

        result = self._repository.create_reservation(apartment, area.id, valid_date)
        if isinstance(result, Unavailable):
            return ReserveAreaOutcome(status="unavailable", area=area, date=valid_date)

        return ReserveAreaOutcome(
            status="created",
            area=area,
            date=valid_date,
            reservation=result,
        )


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


class ListMyReservations:
    """List active reservations for the session apartment only (G2)."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Reservation]:
        return self._repository.list_active_reservations(apartment)
