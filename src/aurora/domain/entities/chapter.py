"""Chapter domain value object."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.article import Article


@dataclass(frozen=True)
class Chapter:
    """Regulation chapter grouping its ordered articles."""

    number: str
    title: str
    articles: tuple[Article, ...]
