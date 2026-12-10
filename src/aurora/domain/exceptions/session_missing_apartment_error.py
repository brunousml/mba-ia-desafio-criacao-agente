"""Exception raised when session state lacks an apartment identifier (G2-03)."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class SessionMissingApartmentError(AuroraDomainError):
    """Raised when a session state does not contain an apartment identifier (G2-03)."""
