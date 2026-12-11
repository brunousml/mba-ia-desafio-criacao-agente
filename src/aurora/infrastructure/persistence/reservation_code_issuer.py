"""Unique reservation code generator backed by the `issued_codes` table (G3-06)."""

from __future__ import annotations

import secrets

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aurora.infrastructure.persistence.models import IssuedCodeModel

_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_CODE_LENGTH = 6
_MAX_CODE_ATTEMPTS = 5


class ReservationCodeIssuer:
    """Issues globally unique `RSV-XXXXXX` codes that are never reused across restores."""

    def __init__(self, *, max_attempts: int = _MAX_CODE_ATTEMPTS) -> None:
        self._max_attempts = max_attempts

    @staticmethod
    def generate_code() -> str:
        """Generate a candidate reservation code."""
        suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))
        return f"RSV-{suffix}"

    def issue(self, session: Session) -> str:
        """Reserve and return a unique reservation code inside the active transaction."""
        for _ in range(self._max_attempts):
            code = self.generate_code()
            try:
                with session.begin_nested():
                    session.add(IssuedCodeModel(code=code))
                    session.flush()
                return code
            except IntegrityError:
                continue
        raise RuntimeError(
            f"Failed to issue a unique reservation code after {self._max_attempts} attempts"
        )
