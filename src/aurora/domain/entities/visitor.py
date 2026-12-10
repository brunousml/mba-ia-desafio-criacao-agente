"""Visitor domain entity."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Visitor:
    """Authorized visitor entry for an apartment on a specific date."""

    apartment: str
    name: str
    date: str
