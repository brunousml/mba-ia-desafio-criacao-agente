"""Internal ports (Protocols) defining infrastructure boundaries."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities import (
    Area,
    RegulationSearchResult,
    Reservation,
    SeedSnapshot,
    Unavailable,
    Visitor,
)


class SeedDataSource(Protocol):
    """Read-only source of initial condominium seed data (dados/*.json)."""

    def load_snapshot(self) -> SeedSnapshot:
        """Load apartments, areas, initial reservations, and initial visitors."""
        ...


class CondominiumRepository(Protocol):
    """Persistence contract for condominium data."""

    def database_exists(self) -> bool:
        """Return True if the backing condominium database file already exists."""
        ...

    def ensure_schema(self) -> None:
        """Apply schema migrations idempotently up to head."""
        ...

    def restore_from_seed(self, snapshot: SeedSnapshot) -> None:
        """Apply migrations and reset reservations/visitors to the seed snapshot.

        Preserves previously issued reservation codes (G3-06).
        """
        ...

    def list_active_reservations(self, apartment: str) -> list[Reservation]:
        """Return active reservations for an apartment, ordered by date."""
        ...

    def list_visitors(self, apartment: str) -> list[Visitor]:
        """Return authorized visitors for an apartment, ordered by date and name."""
        ...

    def list_areas(self) -> list[Area]:
        """Return all bookable common areas ordered by id."""
        ...

    def get_area(self, area_id: str) -> Area | None:
        """Return a single common area by its normalized id, or None."""
        ...

    def is_area_available(self, area_id: str, date: str) -> bool:
        """Return True if no active reservation exists for (area_id, date)."""
        ...

    def create_reservation(
        self,
        apartment: str,
        area_id: str,
        date: str,
    ) -> Reservation | Unavailable:
        """Atomically create an active reservation enforcing G5 uniqueness."""
        ...

    def cancel_reservation(self, apartment: str, area_id: str, date: str) -> bool:
        """Cancel an active reservation belonging to apartment; return True if updated."""
        ...

    def authorize_visitor(self, apartment: str, name: str, date: str) -> Visitor:
        """Idempotently record a visitor authorization for an apartment on a date."""
        ...


class RegulationRepository(Protocol):
    """Contract for searching the condominium regulation (G4)."""

    def search(self, query: str, *, max_articles: int = 2) -> RegulationSearchResult | None:
        """Return up to max_articles from a single matching chapter, or None."""
        ...
