"""Exception raised when the SQLite write lock times out."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class DatabaseLockTimeoutError(AuroraDomainError):
    """Raised when the SQLite write lock could not be acquired within busy_timeout."""
