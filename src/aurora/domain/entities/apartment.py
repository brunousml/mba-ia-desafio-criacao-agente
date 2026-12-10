"""Apartment domain entity."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Apartment:
    """Condominium residential unit."""

    number: str
    resident: str
