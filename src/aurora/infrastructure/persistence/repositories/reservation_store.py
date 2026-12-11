"""SQLAlchemy store for reservations enforcing G5 concurrency guarantees."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any, cast

from sqlalchemy import CursorResult, Engine, func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from aurora.domain.entities import Reservation, ReservationStatus, Unavailable
from aurora.domain.exceptions import DatabaseLockTimeoutError
from aurora.infrastructure.persistence.connection import session_scope
from aurora.infrastructure.persistence.models import ReservationModel
from aurora.infrastructure.persistence.reservation_code_issuer import ReservationCodeIssuer
from aurora.infrastructure.persistence.sqlite_errors import (
    is_active_reservation_conflict,
    is_lock_timeout,
)

logger = logging.getLogger(__name__)


class ReservationStore:
    """SQLAlchemy persistence adapter for reservations."""

    def __init__(
        self,
        engine_provider: Callable[[], Engine],
        code_issuer: ReservationCodeIssuer | None = None,
    ) -> None:
        self._get_engine = engine_provider
        self._code_issuer = code_issuer or ReservationCodeIssuer()

    def list_active_reservations(self, apartment: str) -> list[Reservation]:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = (
                select(ReservationModel)
                .where(
                    ReservationModel.apartment == apartment,
                    ReservationModel.status == ReservationStatus.ACTIVE,
                )
                .order_by(ReservationModel.date.asc(), ReservationModel.code.asc())
            )
            rows = session.scalars(stmt).all()
            return [
                Reservation(
                    code=row.code,
                    apartment=row.apartment,
                    area=row.area,
                    date=row.date,
                    status=row.status,
                )
                for row in rows
            ]

    def is_area_available(self, area_id: str, date: str) -> bool:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = select(ReservationModel.code).where(
                ReservationModel.area == area_id,
                ReservationModel.date == date,
                ReservationModel.status == ReservationStatus.ACTIVE,
            )
            return session.scalars(stmt).first() is None

    def create_reservation(
        self,
        apartment: str,
        area_id: str,
        date: str,
    ) -> Reservation | Unavailable:
        engine = self._get_engine()
        started_at = time.monotonic()
        try:
            with session_scope(engine, immediate=True) as session:
                lock_wait_ms = round((time.monotonic() - started_at) * 1000, 2)
                code = self._code_issuer.issue(session)
                try:
                    session.add(
                        ReservationModel(
                            code=code,
                            apartment=apartment,
                            area=area_id,
                            date=date,
                            status=ReservationStatus.ACTIVE,
                        )
                    )
                    session.flush()
                except IntegrityError as exc:
                    if is_active_reservation_conflict(exc):
                        session.rollback()
                        logger.info(
                            "reservation.contention_lost area=%s date=%s "
                            "apartment=%s lock_wait_ms=%s",
                            area_id,
                            date,
                            apartment,
                            lock_wait_ms,
                        )
                        return Unavailable()
                    logger.error(
                        "db.unexpected_integrity_error database=condominium error=%s",
                        getattr(exc.orig, "sqlite_errorname", type(exc.orig).__name__),
                    )
                    raise
                logger.info(
                    "reservation.created code=%s area=%s date=%s apartment=%s lock_wait_ms=%s",
                    code,
                    area_id,
                    date,
                    apartment,
                    lock_wait_ms,
                )
                return Reservation(
                    code=code,
                    apartment=apartment,
                    area=area_id,
                    date=date,
                    status=ReservationStatus.ACTIVE,
                )
        except OperationalError as exc:
            if is_lock_timeout(exc):
                logger.warning("db.lock_timeout database=condominium operation=create_reservation")
                raise DatabaseLockTimeoutError(
                    "Could not acquire write lock within busy_timeout"
                ) from exc
            raise

    def cancel_reservation(self, apartment: str, area_id: str, date: str) -> bool:
        engine = self._get_engine()
        try:
            with session_scope(engine, immediate=True) as session:
                stmt = (
                    update(ReservationModel)
                    .where(
                        ReservationModel.apartment == apartment,
                        ReservationModel.area == area_id,
                        ReservationModel.date == date,
                        ReservationModel.status == ReservationStatus.ACTIVE,
                    )
                    .values(
                        status=ReservationStatus.CANCELLED,
                        cancelled_at=func.datetime("now"),
                    )
                )
                result = cast(CursorResult[Any], session.execute(stmt))
                cancelled = (result.rowcount or 0) > 0
                if cancelled:
                    logger.info(
                        "reservation.cancelled area=%s date=%s apartment=%s",
                        area_id,
                        date,
                        apartment,
                    )
                return cancelled
        except OperationalError as exc:
            if is_lock_timeout(exc):
                logger.warning("db.lock_timeout database=condominium operation=cancel_reservation")
                raise DatabaseLockTimeoutError(
                    "Could not acquire write lock within busy_timeout"
                ) from exc
            raise
