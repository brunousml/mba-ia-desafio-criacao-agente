"""Pure BM25 scoring functions for regulation retrieval (G4)."""

from __future__ import annotations

import math
from collections import Counter

BM25_K1 = 1.2
BM25_B = 0.75


def compute_idf(doc_tokens_list: list[set[str]]) -> dict[str, float]:
    """Compute smoothed BM25 inverse document frequency across a collection."""
    num_docs = len(doc_tokens_list)
    df: Counter[str] = Counter()
    for doc_tokens in doc_tokens_list:
        df.update(doc_tokens)
    return {
        term: math.log(1.0 + (num_docs - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()
    }


def bm25_score(
    query_weights: dict[str, float],
    doc_counts: Counter[str],
    doc_len: int,
    avg_doc_len: float,
    idf: dict[str, float],
) -> float:
    """Compute weighted BM25 score for a single document."""
    if doc_len == 0 or avg_doc_len <= 0:
        return 0.0
    score = 0.0
    for term, q_weight in query_weights.items():
        tf = doc_counts.get(term, 0)
        if tf == 0:
            continue
        term_idf = idf.get(term, 0.0)
        denom = tf + BM25_K1 * (1.0 - BM25_B + BM25_B * (doc_len / avg_doc_len))
        score += q_weight * term_idf * (tf * (BM25_K1 + 1.0)) / denom
    return score
