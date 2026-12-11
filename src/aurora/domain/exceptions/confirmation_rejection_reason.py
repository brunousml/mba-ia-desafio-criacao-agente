"""Reason enum for rejected confirmation responses."""

from __future__ import annotations

from enum import StrEnum


class ConfirmationRejectionReason(StrEnum):
    """Reason why a confirmation id was rejected as not pending."""

    ALREADY_ANSWERED = "already_answered"
    UNKNOWN = "unknown"
