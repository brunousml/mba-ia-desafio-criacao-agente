"""RegulationIndex domain value object."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.chapter import Chapter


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
