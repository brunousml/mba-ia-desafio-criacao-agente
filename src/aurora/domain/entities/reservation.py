"""Reservation domain entity."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.reservation_status import ReservationStatus


@dataclass(frozen=True)
class Reservation:
    """Common area reservation record."""

    code: str
    apartment: str
    area: str
    date: str
    status: str = ReservationStatus.ACTIVE
