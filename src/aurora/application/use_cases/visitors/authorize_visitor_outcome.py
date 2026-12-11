"""Outcome DTO for authorizing a visitor for the session apartment."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.application.use_cases.visitors.authorize_visitor_status import AuthorizeVisitorStatus
from aurora.domain.entities.visitor import Visitor


@dataclass(frozen=True)
class AuthorizeVisitorOutcome:
    """Result of attempting to authorize a visitor for the session apartment."""

    status: AuthorizeVisitorStatus
    visitor: Visitor | None = None
