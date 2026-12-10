"""Exception raised when a conversation session cannot be found."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class SessionNotFoundError(AuroraDomainError):
    """Raised when a session_id does not exist in the session store."""
