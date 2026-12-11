"""Exception raised when a confirmation id is not pending in the session."""

from __future__ import annotations

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError
from aurora.domain.exceptions.confirmation_rejection_reason import ConfirmationRejectionReason


class ConfirmationNotPendingError(AuroraDomainError):
    """Raised when attempting to answer a confirmation id that is not pending."""

    def __init__(
        self,
        message: str = "Confirmation is not pending in this session.",
        *,
        reason: ConfirmationRejectionReason = ConfirmationRejectionReason.UNKNOWN,
    ) -> None:
        super().__init__(message)
        self.reason: ConfirmationRejectionReason = reason
