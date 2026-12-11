"""Two-stage deterministic BM25 search over the condominium regulation (Guarantee 4).

Stage 1 selects at most one chapter; Stage 2 selects at most two articles strictly
within that chapter. If no chapter clears the minimum relevance threshold, returns None.
"""

from __future__ import annotations

from collections import Counter

from aurora.domain.entities import (
    Article,
    Chapter,
    RegulationIndex,
    RegulationSearchResult,
)
from aurora.infrastructure.regulation.bm25_scorer import bm25_score, compute_idf
from aurora.infrastructure.regulation.tokenizer import (
    expand_query,
    normalize_text,
    tokenize,
)

__all__ = ["Bm25RegulationRepository", "normalize_text", "tokenize"]

_TITLE_WEIGHT = 4.0
_MIN_CHAPTER_SCORE = 2.55
_SECOND_ARTICLE_RATIO = 0.65


class Bm25RegulationRepository:
    """RegulationRepository implementation using precomputed two-stage BM25 scoring."""

    def __init__(self, index: RegulationIndex) -> None:
        self._index = index

        self._chapter_title_tokens: list[Counter[str]] = []
        self._chapter_body_tokens: list[Counter[str]] = []
        chapter_doc_sets: list[set[str]] = []

        self._article_tokens_by_key: dict[tuple[str, int], tuple[Counter[str], int]] = {}
        article_doc_sets: list[set[str]] = []
        article_lengths: list[int] = []

        for chapter in index.chapters:
            t_counter = Counter(tokenize(chapter.title))
            b_tokens: list[str] = []
            for article in chapter.articles:
                a_tokens = tokenize(article.text)
                b_tokens.extend(a_tokens)
                self._article_tokens_by_key[(chapter.number, article.number)] = (
                    Counter(a_tokens),
                    len(a_tokens),
                )
                article_doc_sets.append(set(a_tokens))
                article_lengths.append(len(a_tokens))
            b_counter = Counter(b_tokens)
            self._chapter_title_tokens.append(t_counter)
            self._chapter_body_tokens.append(b_counter)
            chapter_doc_sets.append(set(t_counter.keys()) | set(b_counter.keys()))

        self._chapter_idf = compute_idf(chapter_doc_sets)
        self._chapter_body_lengths = [sum(c.values()) for c in self._chapter_body_tokens]
        self._avg_chapter_body_len = (
            sum(self._chapter_body_lengths) / len(self._chapter_body_lengths)
            if self._chapter_body_lengths
            else 1.0
        )

        self._article_idf = compute_idf(article_doc_sets)
        self._avg_article_len = (
            sum(article_lengths) / len(article_lengths) if article_lengths else 1.0
        )

    @property
    def index(self) -> RegulationIndex:
        return self._index

    def _select_chapter(self, query_weights: dict[str, float]) -> Chapter | None:
        if not self._index.chapters or not query_weights:
            return None

        best_chapter: Chapter | None = None
        best_score = 0.0

        for idx, chapter in enumerate(self._index.chapters):
            title_score = 0.0
            for term, q_weight in query_weights.items():
                if self._chapter_title_tokens[idx].get(term, 0) > 0:
                    title_score += q_weight * _TITLE_WEIGHT * self._chapter_idf.get(term, 1.0)

            body_score = bm25_score(
                query_weights,
                self._chapter_body_tokens[idx],
                self._chapter_body_lengths[idx],
                self._avg_chapter_body_len,
                self._chapter_idf,
            )
            total_score = title_score + body_score
            if total_score > best_score:
                best_score = total_score
                best_chapter = chapter

        if best_chapter is None or best_score < _MIN_CHAPTER_SCORE:
            return None
        return best_chapter

    def _select_articles(
        self,
        chapter: Chapter,
        query_weights: dict[str, float],
        *,
        max_articles: int = 2,
    ) -> tuple[Article, ...]:
        if not chapter.articles or max_articles <= 0:
            return ()

        scored: list[tuple[float, Article]] = []
        for article in chapter.articles:
            counts, length = self._article_tokens_by_key[(chapter.number, article.number)]
            score = bm25_score(
                query_weights,
                counts,
                length,
                self._avg_article_len,
                self._article_idf,
            )
            scored.append((score, article))

        scored.sort(key=lambda item: (-item[0], item[1].number))

        top_score, top_article = scored[0]
        if top_score <= 0.0:
            return (chapter.articles[0],)

        selected = [top_article]
        for candidate_score, candidate_article in scored[1:max_articles]:
            if candidate_score > 0.0 and candidate_score >= _SECOND_ARTICLE_RATIO * top_score:
                selected.append(candidate_article)

        return tuple(selected)

    def search(
        self,
        query: str,
        *,
        max_articles: int = 2,
    ) -> RegulationSearchResult | None:
        """Search the regulation in two stages: chapter first, then up to 2 articles inside it."""
        tokens = tokenize(query)
        if not tokens:
            return None
        query_weights = expand_query(tokens)

        chapter = self._select_chapter(query_weights)
        if chapter is None:
            return None

        articles = self._select_articles(chapter, query_weights, max_articles=max_articles)
        if not articles:
            return None

        return RegulationSearchResult(
            chapter_number=chapter.number,
            chapter_title=chapter.title,
            articles=articles,
        )
