"""Common area input normalization validator."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from aurora.domain.entities.area import Area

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
