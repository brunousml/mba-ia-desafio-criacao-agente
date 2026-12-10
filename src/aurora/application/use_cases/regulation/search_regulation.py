"""Use case for deterministic two-stage regulation search (G4)."""

from __future__ import annotations

from aurora.domain.entities.regulation_search_result import RegulationSearchResult
from aurora.domain.ports.regulation_repository import RegulationRepository


class SearchRegulation:
    """Query the condominium regulation returning at most 2 articles from 1 chapter."""

    def __init__(self, repository: RegulationRepository) -> None:
        self._repository = repository

    def execute(
        self,
        query: str,
        *,
        max_articles: int = 2,
    ) -> RegulationSearchResult | None:
        return self._repository.search(query, max_articles=max_articles)
