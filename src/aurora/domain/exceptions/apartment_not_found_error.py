"""Exception raised when an apartment does not exist."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class ApartmentNotFoundError(AuroraDomainError):
    """Raised when an apartment does not exist in the condominium."""
