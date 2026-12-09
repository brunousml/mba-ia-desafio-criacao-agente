"""Input normalization and validation helpers for application use cases."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from datetime import date

from aurora.domain.entities import Area

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SEPARATOR_RE = re.compile(r"[\s_-]+")


def _fold_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.strip().lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _SEPARATOR_RE.sub(" ", without_accents).strip()


def normalize_area(raw_area: str, areas: Sequence[Area]) -> Area | None:
    """Resolve an area id or human-readable name (case/accent-insensitive) to a known Area."""
    if not isinstance(raw_area, str) or not raw_area.strip():
        return None

    normalized = _fold_text(raw_area)
    if not normalized:
        return None

    for area in areas:
        if normalized == _fold_text(area.id) or normalized == _fold_text(area.name):
            return area

    # Unambiguous leading-word match (e.g. "salao" -> "salao-de-festas")
    prefix = f"{normalized} "
    matches = [
        area
        for area in areas
        if _fold_text(area.name).startswith(prefix) or _fold_text(area.id).startswith(prefix)
    ]
    if len(matches) == 1:
        return matches[0]

    return None


def validate_iso_date(raw_date: str) -> str | None:
    """Validate an ISO calendar date string (YYYY-MM-DD); return canonical string or None."""
    if not isinstance(raw_date, str):
        return None
    cleaned = raw_date.strip()
    if not _ISO_DATE_RE.match(cleaned):
        return None
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError:
        return None
    return parsed.isoformat()


def validate_visitor_name(raw_name: str) -> str | None:
    """Validate and normalize a visitor name; return trimmed non-empty string or None."""
    if not isinstance(raw_name, str):
        return None
    cleaned = " ".join(raw_name.split())
    return cleaned if cleaned else None
