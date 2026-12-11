"""SQLAlchemy store for common area queries."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Engine, select

from aurora.domain.entities import Area
from aurora.infrastructure.persistence.connection import session_scope
from aurora.infrastructure.persistence.models import AreaModel


class AreaStore:
    """SQLAlchemy persistence adapter for common areas."""

    def __init__(self, engine_provider: Callable[[], Engine]) -> None:
        self._get_engine = engine_provider

    def list_areas(self) -> list[Area]:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = select(AreaModel).order_by(AreaModel.id.asc())
            rows = session.scalars(stmt).all()
            return [Area(id=row.id, name=row.name, fee=row.fee) for row in rows]

    def get_area(self, area_id: str) -> Area | None:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            row = session.get(AreaModel, area_id)
            if row is None:
                return None
            return Area(id=row.id, name=row.name, fee=row.fee)
