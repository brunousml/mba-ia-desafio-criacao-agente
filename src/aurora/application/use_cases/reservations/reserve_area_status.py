"""Status enum for creating a common area reservation."""

from __future__ import annotations

from enum import StrEnum


class ReserveAreaStatus(StrEnum):
    """Possible outcomes of attempting to create a reservation."""

    CREATED = "created"
    UNAVAILABLE = "unavailable"
    CONFIRMATION_REQUIRED = "confirmation_required"
    INVALID_AREA = "invalid_area"
    INVALID_DATE = "invalid_date"
