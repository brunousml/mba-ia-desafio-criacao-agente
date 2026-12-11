"""Use case for authorizing a visitor entry for the session apartment (G1, G2)."""

from __future__ import annotations

from aurora.application.use_cases.visitors.authorize_visitor_outcome import (
    AuthorizeVisitorOutcome,
)
from aurora.application.use_cases.visitors.authorize_visitor_status import AuthorizeVisitorStatus
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.validators.iso_date import validate_iso_date
from aurora.domain.validators.visitor_name import validate_visitor_name


class AuthorizeVisitor:
    """Authorize a visitor entry for the session apartment on a given date."""

    def __init__(self, repository: CondominiumRepository) -> None:
        self._repository = repository

    def requires_confirmation(self, raw_name: str, raw_date: str) -> bool:
        """Return True iff the visitor name and ISO date are valid (G1)."""
        return (
            validate_visitor_name(raw_name) is not None and validate_iso_date(raw_date) is not None
        )

    def execute(
        self, apartment: str, raw_name: str, raw_date: str, *, confirmed: bool = False
    ) -> AuthorizeVisitorOutcome:
        valid_name = validate_visitor_name(raw_name)
        if valid_name is None:
            return AuthorizeVisitorOutcome(status=AuthorizeVisitorStatus.INVALID_NAME)

        valid_date = validate_iso_date(raw_date)
        if valid_date is None:
            return AuthorizeVisitorOutcome(status=AuthorizeVisitorStatus.INVALID_DATE)

        # G1: granting physical access is never written without an approved confirmation.
        if not confirmed:
            return AuthorizeVisitorOutcome(status=AuthorizeVisitorStatus.CONFIRMATION_REQUIRED)

        visitor = self._repository.authorize_visitor(apartment, valid_name, valid_date)
        return AuthorizeVisitorOutcome(status=AuthorizeVisitorStatus.AUTHORIZED, visitor=visitor)
