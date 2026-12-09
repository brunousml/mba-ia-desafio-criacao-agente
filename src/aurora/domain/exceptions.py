"""Domain exceptions for Residencial Aurora."""

from __future__ import annotations


class AuroraDomainError(Exception):
    """Base exception for domain-level rule violations."""


class ApartmentNotFoundError(AuroraDomainError):
    """Raised when an apartment does not exist in the condominium."""


class AreaUnavailableError(AuroraDomainError):
    """Raised when an area is already reserved on a given date."""


class ReservationNotFoundError(AuroraDomainError):
    """Raised when no matching active reservation is found for cancellation."""


class SessionMissingApartmentError(AuroraDomainError):
    """Raised when a session state does not contain an apartment identifier (G2-03)."""


class DatabaseLockTimeoutError(AuroraDomainError):
    """Raised when the SQLite write lock could not be acquired within busy_timeout."""
