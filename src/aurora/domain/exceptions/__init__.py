"""Domain exceptions for Residencial Aurora."""

from aurora.domain.exceptions.apartment_not_found_error import ApartmentNotFoundError
from aurora.domain.exceptions.area_unavailable_error import AreaUnavailableError
from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError
from aurora.domain.exceptions.confirmation_not_pending_error import ConfirmationNotPendingError
from aurora.domain.exceptions.confirmation_rejection_reason import ConfirmationRejectionReason
from aurora.domain.exceptions.database_lock_timeout_error import DatabaseLockTimeoutError
from aurora.domain.exceptions.model_unavailable_error import ModelUnavailableError
from aurora.domain.exceptions.reservation_not_found_error import ReservationNotFoundError
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError
from aurora.domain.exceptions.session_not_found_error import SessionNotFoundError

__all__ = [
    "ApartmentNotFoundError",
    "AreaUnavailableError",
    "AuroraDomainError",
    "ConfirmationNotPendingError",
    "ConfirmationRejectionReason",
    "DatabaseLockTimeoutError",
    "ModelUnavailableError",
    "ReservationNotFoundError",
    "SessionMissingApartmentError",
    "SessionNotFoundError",
]
