"""RegulationSearchResult domain value object."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.article import Article


@dataclass(frozen=True)
class RegulationSearchResult:
    """Result of a regulation search: at most two articles from a single chapter."""

    chapter_number: str
    chapter_title: str
    articles: tuple[Article, ...]
