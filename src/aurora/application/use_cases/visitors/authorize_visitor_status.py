"""Status enum for authorizing a visitor."""

from __future__ import annotations

from enum import StrEnum


class AuthorizeVisitorStatus(StrEnum):
    """Possible outcomes of attempting to authorize a visitor."""

    AUTHORIZED = "authorized"
    INVALID_NAME = "invalid_name"
    INVALID_DATE = "invalid_date"
    CONFIRMATION_REQUIRED = "confirmation_required"
