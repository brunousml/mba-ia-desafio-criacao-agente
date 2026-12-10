"""Regulation search repository port (G4)."""

from __future__ import annotations

from typing import Protocol

from aurora.domain.entities.regulation_search_result import RegulationSearchResult


class RegulationRepository(Protocol):
    """Contract for searching the condominium regulation (G4)."""

    def search(self, query: str, *, max_articles: int = 2) -> RegulationSearchResult | None:
        """Return up to max_articles from a single matching chapter, or None."""
        ...
