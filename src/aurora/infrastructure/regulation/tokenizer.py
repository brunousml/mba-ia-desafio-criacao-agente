"""Text normalization, tokenization, and synonym query expansion for regulation search (G4)."""

from __future__ import annotations

import re
import unicodedata

from aurora.infrastructure.regulation.lexicon import (
    PLACE_TERMS,
    SERVICE_ELEVATOR_TERMS,
    STOPWORDS,
    SYNONYMS,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_PLACE_WEIGHT = 0.2
_SYNONYM_WEIGHT = 0.6


def normalize_text(text: str) -> str:
    """Lowercase and strip diacritics for accent-insensitive Portuguese matching."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def tokenize(text: str) -> list[str]:
    """Extract normalized non-stopword tokens from text."""
    normalized = normalize_text(text)
    tokens: list[str] = []
    for token in _TOKEN_RE.findall(normalized):
        if len(token) < 2 or token in STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def expand_query(tokens: list[str]) -> dict[str, float]:
    """Assign weights to original query tokens (1.0) and expanded synonyms (0.6)."""
    weights: dict[str, float] = {}
    for token in tokens:
        weights[token] = max(weights.get(token, 0.0), 1.0)
        singular: str | None = None
        if token.endswith("s") and len(token) > 3:
            candidate = token[:-1]
            if candidate not in STOPWORDS:
                singular = candidate
                weights[singular] = max(weights.get(singular, 0.0), 0.85)
        for syn in SYNONYMS.get(token, ()):
            weights[syn] = max(weights.get(syn, 0.0), _SYNONYM_WEIGHT)
        if singular is not None:
            for syn in SYNONYMS.get(singular, ()):
                weights[syn] = max(weights.get(syn, 0.0), _SYNONYM_WEIGHT)
    # Furniture in the elevator is a move; furniture elsewhere is not.
    if "moveis" in tokens and {"elevador", "elevadores"} & set(tokens):
        for term in ("mudanca", "mudancas"):
            weights[term] = max(weights.get(term, 0.0), _SYNONYM_WEIGHT)
    service_elevator = "servico" in tokens and set(tokens) <= SERVICE_ELEVATOR_TERMS
    if not service_elevator and any(token not in PLACE_TERMS for token in tokens):
        for term in PLACE_TERMS & weights.keys():
            weights[term] = _PLACE_WEIGHT
    return weights
