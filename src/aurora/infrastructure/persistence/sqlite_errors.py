"""SQLite exception classification helpers for G5 concurrency and lock timeouts."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError, OperationalError


def is_active_reservation_conflict(exc: IntegrityError) -> bool:
    """Return True when IntegrityError is caused by the G5 partial unique index."""
    orig = exc.orig
    error_name = getattr(orig, "sqlite_errorname", None)
    return (
        error_name == "SQLITE_CONSTRAINT_UNIQUE"
        and "reservations.area, reservations.date" in str(orig)
    )


def is_lock_timeout(exc: OperationalError) -> bool:
    """Return True when OperationalError indicates SQLite busy_timeout expiration."""
    return "locked" in str(exc.orig).lower()
