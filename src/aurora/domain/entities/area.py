"""Area domain entity."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
    """Bookable common area in the condominium."""

    id: str
    name: str
    fee: float
