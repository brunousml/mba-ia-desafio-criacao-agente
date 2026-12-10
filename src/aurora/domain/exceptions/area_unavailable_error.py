"""Exception raised when an area is unavailable on a given date."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class AreaUnavailableError(AuroraDomainError):
    """Raised when an area is already reserved on a given date."""
