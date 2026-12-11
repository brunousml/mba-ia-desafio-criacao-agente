"""SQLAlchemy ORM model for the `apartments` table."""

from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from aurora.infrastructure.persistence.models.base import Base


class ApartmentModel(Base):
    """ORM mapping for the `apartments` table."""

    __tablename__ = "apartments"

    number: Mapped[str] = mapped_column(String, primary_key=True)
    resident: Mapped[str] = mapped_column(String, nullable=False)
