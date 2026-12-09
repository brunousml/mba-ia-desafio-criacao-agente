"""SQLAlchemy 2.0 ORM repository implementing CondominiumRepository."""

from __future__ import annotations

from pathlib import Path
import threading

from sqlalchemy import Engine, delete, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from aurora.domain.entities import Reservation, SeedSnapshot, Visitor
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

        `codigos_emitidos` is never cleared so previously issued codes are never reused (G3-06).
        """
        self.ensure_schema()
        engine = self._get_engine()
        with session_scope(engine, immediate=True) as session:
            for apt in snapshot.apartments:
                stmt = sqlite_insert(ApartmentModel).values(
                    numero=apt.number,
                    morador=apt.resident,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["numero"],
                    set_={"morador": stmt.excluded.morador},
                )
                session.execute(stmt)

            for area in snapshot.areas:
                stmt = sqlite_insert(AreaModel).values(
                    id=area.id,
                    nome=area.name,
                    taxa=area.fee,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["id"],
                    set_={"nome": stmt.excluded.nome, "taxa": stmt.excluded.taxa},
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
                        status="ativa",
                    )
                )
                code_stmt = (
                    sqlite_insert(IssuedCodeModel)
                    .values(codigo=res.code)
                    .on_conflict_do_nothing(index_elements=["codigo"])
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

    def list_active_reservations(self, apartment: str) -> list[Reservation]:
        engine = self._get_engine()
        with session_scope(engine, immediate=False) as session:
            stmt = (
                select(ReservationModel)
                .where(
                    ReservationModel.apartment == apartment,
                    ReservationModel.status == "ativa",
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
