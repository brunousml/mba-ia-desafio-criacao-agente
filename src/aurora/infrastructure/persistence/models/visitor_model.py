"""SQLAlchemy ORM model for the `visitors` table."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from aurora.infrastructure.persistence.models.base import Base


class VisitorModel(Base):
    """ORM mapping for the `visitors` table."""

    __tablename__ = "visitors"
    __table_args__ = (
        UniqueConstraint(
            "apartment",
            "name",
            "date",
            name="uq_visitors_apartment_name_date",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apartment: Mapped[str] = mapped_column(
        String,
        ForeignKey("apartments.number"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    date: Mapped[str] = mapped_column(String, nullable=False)
    authorized_at: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )
