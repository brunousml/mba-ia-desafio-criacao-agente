"""Condominium schema lifecycle and seed restoration port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.seed_snapshot import SeedSnapshot


class CondominiumSchemaPort(Protocol):
    """Schema migration and seed restoration contract for condominium storage."""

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
