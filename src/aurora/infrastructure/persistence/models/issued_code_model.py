"""SQLAlchemy ORM model for the `issued_codes` table (G3-06)."""

from __future__ import annotations

from sqlalchemy import String, text
from sqlalchemy.orm import Mapped, mapped_column

from aurora.infrastructure.persistence.models.base import Base


class IssuedCodeModel(Base):
    """ORM mapping for the `issued_codes` table (preserved across restores, G3-06)."""

    __tablename__ = "issued_codes"

    code: Mapped[str] = mapped_column(String, primary_key=True)
    issued_at: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )
