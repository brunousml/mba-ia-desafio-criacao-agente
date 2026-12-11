"""Immutable pending confirmation value object."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class PendingConfirmation:
    """Action awaiting explicit resident confirmation via the confirmations route."""

    id: str
    action: str
    details: Mapping[str, str | float]
    invocation_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.details, MappingProxyType):
            object.__setattr__(self, "details", MappingProxyType(dict(self.details)))
