"""Immutable domain entities and value objects for Residencial Aurora."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Apartment:
    """Condominium residential unit."""

    number: str
    resident: str


@dataclass(frozen=True)
class Area:
    """Bookable common area in the condominium."""

    id: str
    name: str
    fee: float


@dataclass(frozen=True)
class Reservation:
    """Common area reservation record."""

    code: str
    apartment: str
    area: str
    date: str
    status: str = "active"


@dataclass(frozen=True)
class Unavailable:
    """Indicates an area already has an active reservation on the requested date (G5).

    Intentionally carries no owner or reservation code to preserve apartment isolation (G2).
    """


@dataclass(frozen=True)
class Visitor:
    """Authorized visitor entry for an apartment on a specific date."""

    apartment: str
    name: str
    date: str


@dataclass(frozen=True)
class SeedSnapshot:
    """Initial read-only seed state loaded from dados/*.json."""

    apartments: tuple[Apartment, ...]
    areas: tuple[Area, ...]
    reservations: tuple[Reservation, ...]
    visitors: tuple[Visitor, ...]


@dataclass(frozen=True)
class Article:
    """Single regulation article including its clauses and sole paragraph."""

    number: int
    text: str


@dataclass(frozen=True)
class Chapter:
    """Regulation chapter grouping its ordered articles."""

    number: str
    title: str
    articles: tuple[Article, ...]


@dataclass(frozen=True)
class RegulationIndex:
    """In-memory structured index of the entire condominium regulation."""

    chapters: tuple[Chapter, ...]

    @property
    def total_articles(self) -> int:
        return sum(len(chapter.articles) for chapter in self.chapters)

    def get_chapter(self, number: str) -> Chapter | None:
        target = number.strip().upper()
        for chapter in self.chapters:
            if chapter.number.upper() == target:
                return chapter
        return None


@dataclass(frozen=True)
class RegulationSearchResult:
    """Result of a regulation search: at most two articles from a single chapter."""

    chapter_number: str
    chapter_title: str
    articles: tuple[Article, ...]
