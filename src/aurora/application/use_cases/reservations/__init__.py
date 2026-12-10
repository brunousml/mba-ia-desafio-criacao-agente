"""Application use cases for common area reservations (G1, G2, G5)."""

from aurora.application.use_cases.reservations.availability_outcome import AvailabilityOutcome
from aurora.application.use_cases.reservations.cancel_reservation import CancelReservation
from aurora.application.use_cases.reservations.cancel_reservation_outcome import (
    CancelReservationOutcome,
)
from aurora.application.use_cases.reservations.check_availability import CheckAvailability
from aurora.application.use_cases.reservations.list_areas import ListAreas
from aurora.application.use_cases.reservations.list_my_reservations import ListMyReservations
from aurora.application.use_cases.reservations.reserve_area import ReserveArea
from aurora.application.use_cases.reservations.reserve_area_outcome import ReserveAreaOutcome

__all__ = [
    "AvailabilityOutcome",
    "CancelReservation",
    "CancelReservationOutcome",
    "CheckAvailability",
    "ListAreas",
    "ListMyReservations",
    "ReserveArea",
    "ReserveAreaOutcome",
]
