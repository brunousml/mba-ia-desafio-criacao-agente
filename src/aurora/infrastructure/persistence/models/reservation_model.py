"""SQLAlchemy ORM model for the `reservations` table (G5 partial uniqueness)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from aurora.infrastructure.persistence.models.base import Base


class ReservationModel(Base):
    """ORM mapping for the `reservations` table, enforcing G5 partial uniqueness."""

    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'cancelled')", name="ck_reservations_status"),
        Index(
            "ux_active_reservation",
            "area",
            "date",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
    )

    code: Mapped[str] = mapped_column(String, primary_key=True)
    apartment: Mapped[str] = mapped_column(
        String,
        ForeignKey("apartments.number"),
        nullable=False,
    )
    area: Mapped[str] = mapped_column(
        String,
        ForeignKey("areas.id"),
        nullable=False,
    )
    date: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    created_at: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )
    cancelled_at: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        default=None,
    )
