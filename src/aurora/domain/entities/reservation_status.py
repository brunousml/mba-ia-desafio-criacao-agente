"""Reservation lifecycle status enum."""

from __future__ import annotations

from enum import StrEnum


class ReservationStatus(StrEnum):
    """Lifecycle status of a common area reservation."""

    ACTIVE = "active"
    CANCELLED = "cancelled"
