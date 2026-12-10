"""Exception raised when the backing LLM provider is temporarily unavailable."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError


class ModelUnavailableError(AuroraDomainError):
    """Raised when the LLM fails after retries (429 exhausted, 5xx, timeout)."""
