"""Read-only seed data source port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.seed_snapshot import SeedSnapshot


class SeedDataSource(Protocol):
    """Read-only source of initial condominium seed data (dados/*.json)."""

    def load_snapshot(self) -> SeedSnapshot:
        """Load apartments, areas, initial reservations, and initial visitors."""
        ...
