"""SQLAlchemy store for apartment lookups."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Engine

from aurora.domain.entities import Apartment
from aurora.infrastructure.persistence.connection import session_scope
from aurora.infrastructure.persistence.models import ApartmentModel


class ApartmentStore:
    """SQLAlchemy persistence adapter for apartments."""

    def __init__(self, engine_provider: Callable[[], Engine]) -> None:
        self._get_engine = engine_provider

    def get_apartment(self, apartment: str) -> Apartment | None:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            row = session.get(ApartmentModel, apartment)
            if row is None:
                return None
            return Apartment(number=row.number, resident=row.resident)
