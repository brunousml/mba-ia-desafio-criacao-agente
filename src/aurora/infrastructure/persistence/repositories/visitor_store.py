"""SQLAlchemy store for visitor authorizations."""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import Engine, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import OperationalError

from aurora.domain.entities import Visitor
from aurora.domain.exceptions import DatabaseLockTimeoutError
from aurora.infrastructure.persistence.connection import session_scope
from aurora.infrastructure.persistence.models import VisitorModel
from aurora.infrastructure.persistence.sqlite_errors import is_lock_timeout

logger = logging.getLogger(__name__)


class VisitorStore:
    """SQLAlchemy persistence adapter for visitor authorizations."""

    def __init__(self, engine_provider: Callable[[], Engine]) -> None:
        self._get_engine = engine_provider

    def list_visitors(self, apartment: str) -> list[Visitor]:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = (
                select(VisitorModel)
                .where(VisitorModel.apartment == apartment)
                .order_by(VisitorModel.date.asc(), VisitorModel.name.asc())
            )
            rows = session.scalars(stmt).all()
            return [
                Visitor(
                    apartment=row.apartment,
                    name=row.name,
                    date=row.date,
                )
                for row in rows
            ]

    def authorize_visitor(self, apartment: str, name: str, date: str) -> Visitor:
        engine = self._get_engine()
        try:
            with session_scope(engine, immediate=True) as session:
                stmt = (
                    sqlite_insert(VisitorModel)
                    .values(apartment=apartment, name=name, date=date)
                    .on_conflict_do_nothing(index_elements=["apartment", "name", "date"])
                )
                session.execute(stmt)
                return Visitor(apartment=apartment, name=name, date=date)
        except OperationalError as exc:
            if is_lock_timeout(exc):
                logger.warning("db.lock_timeout database=condominium operation=authorize_visitor")
                raise DatabaseLockTimeoutError(
                    "Could not acquire write lock within busy_timeout"
                ) from exc
            raise
