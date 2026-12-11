"""Exception raised when a confirmation id is not pending in the session."""

from __future__ import annotations

from typing import Literal

from aurora.domain.exceptions.aurora_domain_error import AuroraDomainError

ConfirmationRejectionReason = Literal["already_answered", "unknown"]


class ConfirmationNotPendingError(AuroraDomainError):
    """Raised when attempting to answer a confirmation id that is not pending."""

    def __init__(
        self,
        message: str = "Confirmation is not pending in this session.",
        *,
        reason: ConfirmationRejectionReason = "unknown",
    ) -> None:
        super().__init__(message)
        self.reason: ConfirmationRejectionReason = reason
