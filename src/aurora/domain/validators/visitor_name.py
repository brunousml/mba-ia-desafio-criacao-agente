"""Visitor name normalization and validation."""

from __future__ import annotations


def validate_visitor_name(raw_name: str) -> str | None:
    """Validate and normalize a visitor name; return trimmed non-empty string or None."""
    if not isinstance(raw_name, str):
        return None
    cleaned = " ".join(raw_name.split())
    return cleaned if cleaned else None
