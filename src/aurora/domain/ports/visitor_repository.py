"""Visitor authorization persistence repository port."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.visitor import Visitor


class VisitorRepository(Protocol):
    """Persistence contract for visitor authorizations."""

    def list_visitors(self, apartment: str) -> list[Visitor]:
        """Return authorized visitors for an apartment, ordered by date and name."""
        ...

    def authorize_visitor(self, apartment: str, name: str, date: str) -> Visitor:
        """Idempotently record a visitor authorization for an apartment on a date."""
        ...
