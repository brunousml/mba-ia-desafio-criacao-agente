"""Initial condominium database schema (G3 and G5).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "apartments",
        sa.Column("number", sa.String(), primary_key=True),
        sa.Column("resident", sa.String(), nullable=False),
    )

    op.create_table(
        "areas",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("fee", sa.Float(), nullable=False),
    )

    op.create_table(
        "reservations",
        sa.Column("code", sa.String(), primary_key=True),
        sa.Column(
            "apartment",
            sa.String(),
            sa.ForeignKey("apartments.number"),
            nullable=False,
        ),
        sa.Column("area", sa.String(), sa.ForeignKey("areas.id"), nullable=False),
        sa.Column("date", sa.String(), nullable=False),
        sa.Column(
            "status",
            sa.String(),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column(
            "created_at",
            sa.String(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.Column("cancelled_at", sa.String(), nullable=True),
        sa.CheckConstraint("status IN ('active', 'cancelled')", name="ck_reservations_status"),
    )

    op.create_index(
        "ux_active_reservation",
        "reservations",
        ["area", "date"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "visitors",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "apartment",
            sa.String(),
            sa.ForeignKey("apartments.number"),
            nullable=False,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("date", sa.String(), nullable=False),
        sa.Column(
            "authorized_at",
            sa.String(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.UniqueConstraint(
            "apartment",
            "name",
            "date",
            name="uq_visitors_apartment_name_date",
        ),
    )

    op.create_table(
        "issued_codes",
        sa.Column("code", sa.String(), primary_key=True),
        sa.Column(
            "issued_at",
            sa.String(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
    )


def downgrade() -> None:
    op.drop_table("issued_codes")
    op.drop_table("visitors")
    op.drop_index("ux_active_reservation", table_name="reservations")
    op.drop_table("reservations")
    op.drop_table("areas")
    op.drop_table("apartments")
