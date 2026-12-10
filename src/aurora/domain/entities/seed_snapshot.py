"""SeedSnapshot domain value object."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.apartment import Apartment
from aurora.domain.entities.area import Area
from aurora.domain.entities.reservation import Reservation
from aurora.domain.entities.visitor import Visitor


@dataclass(frozen=True)
class SeedSnapshot:
    """Initial read-only seed state loaded from dados/*.json."""

    apartments: tuple[Apartment, ...]
    areas: tuple[Area, ...]
    reservations: tuple[Reservation, ...]
    visitors: tuple[Visitor, ...]
