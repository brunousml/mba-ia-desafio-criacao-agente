"""Status enum for cancelling a reservation."""

from __future__ import annotations

from enum import StrEnum


class CancelReservationStatus(StrEnum):
    """Possible outcomes of attempting to cancel a reservation."""

    CANCELLED = "cancelled"
    NOT_FOUND = "not_found"
    INVALID_AREA = "invalid_area"
    INVALID_DATE = "invalid_date"
