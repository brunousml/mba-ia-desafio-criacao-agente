"""SQLAlchemy ORM model for the `areas` table."""

from __future__ import annotations

from sqlalchemy import Float, String
from sqlalchemy.orm import Mapped, mapped_column

from aurora.infrastructure.persistence.models.base import Base


class AreaModel(Base):
    """ORM mapping for the `areas` table."""

    __tablename__ = "areas"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    fee: Mapped[float] = mapped_column(Float, nullable=False)
