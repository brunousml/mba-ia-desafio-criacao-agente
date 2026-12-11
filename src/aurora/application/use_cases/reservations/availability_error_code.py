"""Error code enum for checking common area availability."""

from __future__ import annotations

from enum import StrEnum


class AvailabilityErrorCode(StrEnum):
    """Validation error codes when checking common area availability."""

    INVALID_AREA = "invalid_area"
    INVALID_DATE = "invalid_date"
