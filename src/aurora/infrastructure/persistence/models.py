"""SQLAlchemy 2.0 ORM models for the condominium database (G3 and G5)."""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for condominium ORM models."""


class ApartmentModel(Base):
    """ORM mapping for the `apartments` table."""

    __tablename__ = "apartments"

    number: Mapped[str] = mapped_column(String, primary_key=True)
    resident: Mapped[str] = mapped_column(String, nullable=False)


class AreaModel(Base):
    """ORM mapping for the `areas` table."""

    __tablename__ = "areas"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    fee: Mapped[float] = mapped_column(Float, nullable=False)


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


class IssuedCodeModel(Base):
    """ORM mapping for the `issued_codes` table (preserved across restores, G3-06)."""

    __tablename__ = "issued_codes"

    code: Mapped[str] = mapped_column(String, primary_key=True)
    issued_at: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )
