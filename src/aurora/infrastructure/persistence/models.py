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
    """ORM mapping for the `apartamentos` table."""

    __tablename__ = "apartamentos"

    number: Mapped[str] = mapped_column("numero", String, primary_key=True)
    resident: Mapped[str] = mapped_column("morador", String, nullable=False)


class AreaModel(Base):
    """ORM mapping for the `areas` table."""

    __tablename__ = "areas"

    id: Mapped[str] = mapped_column("id", String, primary_key=True)
    name: Mapped[str] = mapped_column("nome", String, nullable=False)
    fee: Mapped[float] = mapped_column("taxa", Float, nullable=False)


class ReservationModel(Base):
    """ORM mapping for the `reservas` table, enforcing G5 partial uniqueness."""

    __tablename__ = "reservas"
    __table_args__ = (
        CheckConstraint("status IN ('ativa', 'cancelada')", name="ck_reservas_status"),
        Index(
            "ux_reserva_ativa",
            "area",
            "data",
            unique=True,
            sqlite_where=text("status = 'ativa'"),
        ),
    )

    code: Mapped[str] = mapped_column("codigo", String, primary_key=True)
    apartment: Mapped[str] = mapped_column(
        "apartamento",
        String,
        ForeignKey("apartamentos.numero"),
        nullable=False,
    )
    area: Mapped[str] = mapped_column(
        "area",
        String,
        ForeignKey("areas.id"),
        nullable=False,
    )
    date: Mapped[str] = mapped_column("data", String, nullable=False)
    status: Mapped[str] = mapped_column(
        "status",
        String,
        nullable=False,
        default="ativa",
        server_default=text("'ativa'"),
    )
    created_at: Mapped[str] = mapped_column(
        "criada_em",
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )
    cancelled_at: Mapped[str | None] = mapped_column(
        "cancelada_em",
        String,
        nullable=True,
        default=None,
    )


class VisitorModel(Base):
    """ORM mapping for the `visitantes` table."""

    __tablename__ = "visitantes"
    __table_args__ = (
        UniqueConstraint(
            "apartamento",
            "nome",
            "data",
            name="uq_visitantes_apartamento_nome_data",
        ),
    )

    id: Mapped[int] = mapped_column("id", Integer, primary_key=True, autoincrement=True)
    apartment: Mapped[str] = mapped_column(
        "apartamento",
        String,
        ForeignKey("apartamentos.numero"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column("nome", String, nullable=False)
    date: Mapped[str] = mapped_column("data", String, nullable=False)
    authorized_at: Mapped[str] = mapped_column(
        "autorizado_em",
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )


class IssuedCodeModel(Base):
    """ORM mapping for the `codigos_emitidos` table (preserved across restores, G3-06)."""

    __tablename__ = "codigos_emitidos"

    code: Mapped[str] = mapped_column("codigo", String, primary_key=True)
    issued_at: Mapped[str] = mapped_column(
        "emitido_em",
        String,
        nullable=False,
        server_default=text("(datetime('now'))"),
    )
