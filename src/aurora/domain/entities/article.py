"""Article domain value object."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Article:
    """Single regulation article including its clauses and sole paragraph."""

    number: int
    text: str
