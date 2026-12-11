"""Composite condominium persistence repository port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.ports.apartment_repository import ApartmentRepository
from aurora.domain.ports.area_repository import AreaRepository
from aurora.domain.ports.condominium_schema_port import CondominiumSchemaPort
from aurora.domain.ports.reservation_repository import ReservationRepository
from aurora.domain.ports.visitor_repository import VisitorRepository


class CondominiumRepository(
    CondominiumSchemaPort,
    ApartmentRepository,
    AreaRepository,
    ReservationRepository,
    VisitorRepository,
    Protocol,
):
    """Composite persistence contract for all condominium data."""
