"""Exception raised when no active reservation matches a cancellation request."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class ReservationNotFoundError(AuroraDomainError):
    """Raised when no matching active reservation is found for cancellation."""
