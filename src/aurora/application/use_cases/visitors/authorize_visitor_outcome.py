"""Outcome DTO for authorizing a visitor for the session apartment."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.domain.entities.visitor import Visitor


@dataclass(frozen=True)
class AuthorizeVisitorOutcome:
    """Result of attempting to authorize a visitor for the session apartment."""

    status: str  # "authorized" | "invalid_name" | "invalid_date" | "confirmation_required"
    visitor: Visitor | None = None
