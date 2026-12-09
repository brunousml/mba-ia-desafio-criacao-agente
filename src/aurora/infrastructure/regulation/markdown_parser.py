"""Parser for dados/regulamento.md into structured chapters and articles (G4)."""

from __future__ import annotations

import re
from pathlib import Path

from aurora.domain.entities import Article, Chapter, RegulationIndex
from aurora.infrastructure.persistence.seed_loader import resolve_data_dir

_CHAPTER_RE = re.compile(r"^##\s+Cap[ií]tulo\s+([IVXLCDM]+)\s*:\s*(.+?)\s*$")
_ARTICLE_RE = re.compile(r"^\*\*Art\.\s*(\d+)[º.]\*\*")


def parse_regulation(markdown: str) -> RegulationIndex:
    """Parse regulation markdown text into chapters and articles."""
    chapters: list[Chapter] = []
    current_chapter_num: str | None = None
    current_chapter_title: str | None = None
    current_articles: list[Article] = []
    current_article_num: int | None = None
    current_article_lines: list[str] = []

    def flush_article() -> None:
        nonlocal current_article_num, current_article_lines
        if current_article_num is not None:
            text = "\n".join(current_article_lines).strip()
            current_articles.append(Article(number=current_article_num, text=text))
            current_article_num = None
            current_article_lines = []

    def flush_chapter() -> None:
        nonlocal current_chapter_num, current_chapter_title, current_articles
        flush_article()
        if current_chapter_num is not None and current_chapter_title is not None:
            chapters.append(
                Chapter(
                    number=current_chapter_num,
                    title=current_chapter_title,
                    articles=tuple(current_articles),
                )
            )
            current_chapter_num = None
            current_chapter_title = None
            current_articles = []

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()
        chapter_match = _CHAPTER_RE.match(line)
        if chapter_match:
            flush_chapter()
            current_chapter_num = chapter_match.group(1)
            current_chapter_title = chapter_match.group(2)
            continue

        article_match = _ARTICLE_RE.match(line)
        if article_match:
            flush_article()
            current_article_num = int(article_match.group(1))
            current_article_lines = [line]
            continue

        if current_article_num is not None:
            current_article_lines.append(line)

    flush_chapter()
    return RegulationIndex(chapters=tuple(chapters))


def load_regulation_index(path: Path | None = None) -> RegulationIndex:
    """Load and parse dados/regulamento.md from disk (read-only)."""
    resolved = path if path is not None else resolve_data_dir() / "regulamento.md"
    markdown = resolved.read_text(encoding="utf-8")
    return parse_regulation(markdown)
