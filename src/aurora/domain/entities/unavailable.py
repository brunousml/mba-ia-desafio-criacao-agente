"""Unavailable domain value object."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Unavailable:
    """Indicates an area already has an active reservation on the requested date (G5).

    Intentionally carries no owner or reservation code to preserve apartment isolation (G2).
    """
