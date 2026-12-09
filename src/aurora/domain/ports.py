"""Internal ports (Protocols) defining infrastructure boundaries."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities import (
    RegulationSearchResult,
    Reservation,
    SeedSnapshot,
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


class RegulationRepository(Protocol):
    """Contract for searching the condominium regulation (G4)."""

    def search(self, query: str, *, max_articles: int = 2) -> RegulationSearchResult | None:
        """Return up to max_articles from a single matching chapter, or None."""
        ...
