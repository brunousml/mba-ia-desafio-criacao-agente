"""Domain exceptions for Residencial Aurora."""

from aurora.domain.exceptions.apartment_not_found_error import ApartmentNotFoundError
from aurora.domain.exceptions.area_unavailable_error import AreaUnavailableError
from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError
from aurora.domain.exceptions.database_lock_timeout_error import DatabaseLockTimeoutError
from aurora.domain.exceptions.reservation_not_found_error import ReservationNotFoundError
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError

__all__ = [
    "ApartmentNotFoundError",
    "AreaUnavailableError",
    "AuroraDomainError",
    "DatabaseLockTimeoutError",
    "ReservationNotFoundError",
    "SessionMissingApartmentError",
]
