"""Application use cases for visitor authorizations (G1, G2)."""

from __future__ import annotations

from dataclasses import dataclass

from aurora.application.use_cases.validation import validate_iso_date, validate_visitor_name
from aurora.domain.entities import Visitor
from aurora.domain.ports import CondominiumRepository


@dataclass(frozen=True)
class AuthorizeVisitorOutcome:
    """Result of attempting to authorize a visitor for the session apartment."""

    status: str  # "authorized" | "invalid_name" | "invalid_date" | "confirmation_required"
    visitor: Visitor | None = None


class AuthorizeVisitor:
    """Authorize a visitor entry for the session apartment on a given date."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(
        self, apartment: str, raw_name: str, raw_date: str, *, confirmed: bool = False
    ) -> AuthorizeVisitorOutcome:
        valid_name = validate_visitor_name(raw_name)
        if valid_name is None:
            return AuthorizeVisitorOutcome(status="invalid_name")

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return AuthorizeVisitorOutcome(status="invalid_date")

        # G1: granting physical access is never written without an approved confirmation.
        if not confirmed:
            return AuthorizeVisitorOutcome(status="confirmation_required")

        visitor = self._repository.authorize_visitor(apartment, valid_name, valid_date)
        return AuthorizeVisitorOutcome(status="authorized", visitor=visitor)


class ListMyVisitors:
    """List authorized visitors for the session apartment only (G2)."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def execute(self, apartment: str) -> list[Visitor]:
        return self._repository.list_visitors(apartment)
