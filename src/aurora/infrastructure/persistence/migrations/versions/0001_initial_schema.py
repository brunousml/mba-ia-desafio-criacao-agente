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
        "apartamentos",
        sa.Column("numero", sa.String(), primary_key=True),
        sa.Column("morador", sa.String(), nullable=False),
    )

    op.create_table(
        "areas",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("nome", sa.String(), nullable=False),
        sa.Column("taxa", sa.Float(), nullable=False),
    )

    op.create_table(
        "reservas",
        sa.Column("codigo", sa.String(), primary_key=True),
        sa.Column(
            "apartamento",
            sa.String(),
            sa.ForeignKey("apartamentos.numero"),
            nullable=False,
        ),
        sa.Column("area", sa.String(), sa.ForeignKey("areas.id"), nullable=False),
        sa.Column("data", sa.String(), nullable=False),
        sa.Column(
            "status",
            sa.String(),
            nullable=False,
            server_default=sa.text("'ativa'"),
        ),
        sa.Column(
            "criada_em",
            sa.String(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.Column("cancelada_em", sa.String(), nullable=True),
        sa.CheckConstraint("status IN ('ativa', 'cancelada')", name="ck_reservas_status"),
    )

    op.create_index(
        "ux_reserva_ativa",
        "reservas",
        ["area", "data"],
        unique=True,
        sqlite_where=sa.text("status = 'ativa'"),
    )

    op.create_table(
        "visitantes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "apartamento",
            sa.String(),
            sa.ForeignKey("apartamentos.numero"),
            nullable=False,
        ),
        sa.Column("nome", sa.String(), nullable=False),
        sa.Column("data", sa.String(), nullable=False),
        sa.Column(
            "autorizado_em",
            sa.String(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.UniqueConstraint(
            "apartamento",
            "nome",
            "data",
            name="uq_visitantes_apartamento_nome_data",
        ),
    )

    op.create_table(
        "codigos_emitidos",
        sa.Column("codigo", sa.String(), primary_key=True),
        sa.Column(
            "emitido_em",
            sa.String(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
    )


def downgrade() -> None:
    op.drop_table("codigos_emitidos")
    op.drop_table("visitantes")
    op.drop_index("ux_reserva_ativa", table_name="reservas")
    op.drop_table("reservas")
    op.drop_table("areas")
    op.drop_table("apartamentos")
