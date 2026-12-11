"""Transactional seed restoration for the condominium SQLite database (G3-06)."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Engine, delete
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from aurora.domain.entities import ReservationStatus, SeedSnapshot
from aurora.infrastructure.persistence.connection import session_scope
from aurora.infrastructure.persistence.models import (
    ApartmentModel,
    AreaModel,
    IssuedCodeModel,
    ReservationModel,
    VisitorModel,
)


class SeedRestorer:
    """Atomically restores condominium tables from a read-only seed snapshot."""

    def __init__(self, engine_provider: Callable[[], Engine]) -> None:
        self._get_engine = engine_provider

    def restore_from_seed(self, snapshot: SeedSnapshot) -> None:
        """Atomically restore apartments, areas, reservations, and visitors from seed data.

        `issued_codes` is never cleared so previously issued codes are never reused (G3-06).
        """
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
                        status=ReservationStatus.ACTIVE,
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
