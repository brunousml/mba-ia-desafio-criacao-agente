"""ISO calendar date validator (YYYY-MM-DD)."""

from __future__ import annotations

import re
from datetime import date

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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
