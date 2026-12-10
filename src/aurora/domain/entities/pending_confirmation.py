"""Immutable pending confirmation value object."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PendingConfirmation:
    """Action awaiting explicit resident confirmation via the confirmations route."""

    id: str
    action: str
    details: dict[str, str | float]
    invocation_id: str | None = None
