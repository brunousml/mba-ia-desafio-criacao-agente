"""Immutable conversation turn result value object."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.pending_confirmation import PendingConfirmation


@dataclass(frozen=True)
class ConversationTurn:
    """Result of sending a message or answering a confirmation in a session."""

    reply: str
    pending_confirmations: tuple[PendingConfirmation, ...]
