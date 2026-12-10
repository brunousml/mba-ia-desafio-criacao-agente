"""Reservation domain entity."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Reservation:
    """Common area reservation record."""

    code: str
    apartment: str
    area: str
    date: str
    status: str = "active"
