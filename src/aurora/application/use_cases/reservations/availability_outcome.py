"""Outcome DTO for checking common area availability (G2-05)."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.application.use_cases.reservations.availability_error_code import AvailabilityErrorCode
from aurora.domain.entities.area import Area


@dataclass(frozen=True)
class AvailabilityOutcome:
    """Result of checking common area availability without exposing owner details (G2-05)."""

    area: Area | None
    date: str | None
    available: bool | None
    error_code: AvailabilityErrorCode | None = None
