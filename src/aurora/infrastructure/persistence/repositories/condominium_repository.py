"""SQLAlchemy 2.0 ORM repository facade implementing CondominiumRepository."""

from __future__ import annotations

import threading
from pathlib import Path

from sqlalchemy import Engine

from aurora.domain.entities import (
    Apartment,
    Area,
    Reservation,
    SeedSnapshot,
    Unavailable,
    Visitor,
)
from aurora.infrastructure.persistence.connection import create_sqlite_engine
from aurora.infrastructure.persistence.migrations.runner import run_migrations
from aurora.infrastructure.persistence.repositories.apartment_store import ApartmentStore
from aurora.infrastructure.persistence.repositories.area_store import AreaStore
from aurora.infrastructure.persistence.repositories.reservation_store import ReservationStore
from aurora.infrastructure.persistence.repositories.seed_restorer import SeedRestorer
from aurora.infrastructure.persistence.repositories.visitor_store import VisitorStore


class SqlAlchemyCondominiumRepository:
    """Thin SQLAlchemy facade owning engine lifecycle and delegating to entity stores."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None
        self._engine_lock = threading.Lock()
        self._seed_restorer = SeedRestorer(self._get_engine)
        self._apartments = ApartmentStore(self._get_engine)
        self._areas = AreaStore(self._get_engine)
        self._reservations = ReservationStore(self._get_engine)
        self._visitors = VisitorStore(self._get_engine)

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
        """Run migrations and atomically restore reservations and visitors from seed data."""
        self.ensure_schema()
        self._seed_restorer.restore_from_seed(snapshot)

    def get_apartment(self, apartment: str) -> Apartment | None:
        return self._apartments.get_apartment(apartment)

    def list_active_reservations(self, apartment: str) -> list[Reservation]:
        return self._reservations.list_active_reservations(apartment)

    def list_visitors(self, apartment: str) -> list[Visitor]:
        return self._visitors.list_visitors(apartment)

    def list_areas(self) -> list[Area]:
        return self._areas.list_areas()

    def get_area(self, area_id: str) -> Area | None:
        return self._areas.get_area(area_id)

    def is_area_available(self, area_id: str, date: str) -> bool:
        return self._reservations.is_area_available(area_id, date)

    def create_reservation(
        self,
        apartment: str,
        area_id: str,
        date: str,
    ) -> Reservation | Unavailable:
        return self._reservations.create_reservation(apartment, area_id, date)

    def cancel_reservation(self, apartment: str, area_id: str, date: str) -> bool:
        return self._reservations.cancel_reservation(apartment, area_id, date)

    def authorize_visitor(self, apartment: str, name: str, date: str) -> Visitor:
        return self._visitors.authorize_visitor(apartment, name, date)
