"""SQLAlchemy 2.0 ORM repository implementing CondominiumRepository."""

from __future__ import annotations

import logging
import secrets
import threading
import time
from pathlib import Path
from typing import Any, cast

from sqlalchemy import CursorResult, Engine, delete, func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from aurora.domain.entities import (
    Apartment,
    Area,
    Reservation,
    SeedSnapshot,
    Unavailable,
    Visitor,
)
from aurora.domain.exceptions import DatabaseLockTimeoutError
from aurora.infrastructure.persistence.connection import (
    create_sqlite_engine,
    session_scope,
)
from aurora.infrastructure.persistence.migrations.runner import run_migrations
from aurora.infrastructure.persistence.models import (
    ApartmentModel,
    AreaModel,
    IssuedCodeModel,
    ReservationModel,
    VisitorModel,
)

logger = logging.getLogger(__name__)

_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_CODE_LENGTH = 6
_MAX_CODE_ATTEMPTS = 5


def _generate_reservation_code() -> str:
    suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))
    return f"RSV-{suffix}"


def _is_active_reservation_conflict(exc: IntegrityError) -> bool:
    orig = exc.orig
    error_name = getattr(orig, "sqlite_errorname", None)
    return (
        error_name == "SQLITE_CONSTRAINT_UNIQUE"
        and "reservations.area, reservations.date" in str(orig)
    )


def _is_lock_timeout(exc: OperationalError) -> bool:
    return "locked" in str(exc.orig).lower()


class SqlAlchemyCondominiumRepository:
    """SQLAlchemy ORM adapter for the condominium SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None
        self._engine_lock = threading.Lock()

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _get_engine(self) -> Engine:
        if self._engine is None:
            with self._engine_lock:
                if self._engine is None:
                    self._engine = create_sqlite_engine(self._db_path)
        return self._engine

    def dispose(self) -> None:
        """Close pooled SQLAlchemy connections."""
        with self._engine_lock:
            if self._engine is not None:
                self._engine.dispose()
                self._engine = None

    def database_exists(self) -> bool:
        return self._db_path.is_file() and self._db_path.stat().st_size > 0

    def ensure_schema(self) -> None:
        run_migrations(self._db_path)

    def restore_from_seed(self, snapshot: SeedSnapshot) -> None:
        """Run migrations and atomically restore reservations and visitors from seed data.

        `issued_codes` is never cleared so previously issued codes are never reused (G3-06).
        """
        self.ensure_schema()
        engine = self._get_engine()
        with session_scope(engine, immediate=True) as session:
            for apt in snapshot.apartments:
                stmt = sqlite_insert(ApartmentModel).values(
                    number=apt.number,
                    resident=apt.resident,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["number"],
                    set_={"resident": stmt.excluded.resident},
                )
                session.execute(stmt)

            for area in snapshot.areas:
                stmt = sqlite_insert(AreaModel).values(
                    id=area.id,
                    name=area.name,
                    fee=area.fee,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["id"],
                    set_={"name": stmt.excluded.name, "fee": stmt.excluded.fee},
                )
                session.execute(stmt)

            session.execute(delete(ReservationModel))
            session.execute(delete(VisitorModel))

            for res in snapshot.reservations:
                session.add(
                    ReservationModel(
                        code=res.code,
                        apartment=res.apartment,
                        area=res.area,
                        date=res.date,
                        status="active",
                    )
                )
                code_stmt = (
                    sqlite_insert(IssuedCodeModel)
                    .values(code=res.code)
                    .on_conflict_do_nothing(index_elements=["code"])
                )
                session.execute(code_stmt)

            for vis in snapshot.visitors:
                session.add(
                    VisitorModel(
                        apartment=vis.apartment,
                        name=vis.name,
                        date=vis.date,
                    )
                )

    def get_apartment(self, apartment: str) -> Apartment | None:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            row = session.get(ApartmentModel, apartment)
            if row is None:
                return None
            return Apartment(number=row.number, resident=row.resident)

    def list_active_reservations(self, apartment: str) -> list[Reservation]:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = (
                select(ReservationModel)
                .where(
                    ReservationModel.apartment == apartment,
                    ReservationModel.status == "active",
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

    def is_area_available(self, area_id: str, date: str) -> bool:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = select(ReservationModel.code).where(
                ReservationModel.area == area_id,
                ReservationModel.date == date,
                ReservationModel.status == "active",
            )
            return session.scalars(stmt).first() is None

    def _issue_code(self, session: Session) -> str:
        for _ in range(_MAX_CODE_ATTEMPTS):
            code = _generate_reservation_code()
            try:
                with session.begin_nested():
                    session.add(IssuedCodeModel(code=code))
                    session.flush()
                return code
            except IntegrityError:
                continue
        raise RuntimeError(
            f"Failed to issue a unique reservation code after {_MAX_CODE_ATTEMPTS} attempts"
        )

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
                code = self._issue_code(session)
                try:
                    session.add(
                        ReservationModel(
                            code=code,
                            apartment=apartment,
                            area=area_id,
                            date=date,
                            status="active",
                        )
                    )
                    session.flush()
                except IntegrityError as exc:
                    if _is_active_reservation_conflict(exc):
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
                    status="active",
                )
        except OperationalError as exc:
            if _is_lock_timeout(exc):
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
                        ReservationModel.status == "active",
                    )
                    .values(
                        status="cancelled",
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
            if _is_lock_timeout(exc):
                logger.warning("db.lock_timeout database=condominium operation=cancel_reservation")
                raise DatabaseLockTimeoutError(
                    "Could not acquire write lock within busy_timeout"
                ) from exc
            raise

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
            if _is_lock_timeout(exc):
                logger.warning("db.lock_timeout database=condominium operation=authorize_visitor")
                raise DatabaseLockTimeoutError(
                    "Could not acquire write lock within busy_timeout"
                ) from exc
            raise
