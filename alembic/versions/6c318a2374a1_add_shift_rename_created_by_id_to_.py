"""add shift, rename created_by_id to operator_id, add lot_sequences

Revision ID: 6c318a2374a1
Revises: 53314440fc93
Create Date: 2026-07-23 22:45:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6c318a2374a1"
down_revision: Union[str, None] = "53314440fc93"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


shift_enum = postgresql.ENUM(
    "X", "Y", name="shift_enum", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    shift_enum.create(bind, checkfirst=True)

    # production_lots.quantity: 0 sayısı üzerinden lot açılıp miktarın
    # sonradan güncellenebilmesi için server-side default ekleniyor.
    op.alter_column(
        "production_lots",
        "quantity",
        existing_type=sa.Integer(),
        server_default="0",
    )

    # Yeni kolon: shift (vardiya: X=Sabah, Y=Akşam). Mevcut satırlar için
    # geçici bir varsayılan (X) atanır, ardından varsayılan kaldırılır; yeni
    # kayıtlar bu değeri uygulama katmanından açıkça almak zorundadır.
    op.add_column(
        "production_lots",
        sa.Column("shift", shift_enum, nullable=False, server_default="X"),
    )
    op.alter_column("production_lots", "shift", server_default=None)

    # created_by_id -> operator_id (isim ve anlam netleştirmesi: lotu üreten
    # operatör).
    op.drop_constraint(
        "fk_production_lots_created_by_id_users",
        "production_lots",
        type_="foreignkey",
    )
    op.alter_column(
        "production_lots", "created_by_id", new_column_name="operator_id"
    )
    op.create_foreign_key(
        "fk_production_lots_operator_id_users",
        "production_lots",
        "users",
        ["operator_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Atomik lot numarası sayaç tablosu (üretim tarihi + makine kodu +
    # vardiya başına günlük sıra numarası).
    op.create_table(
        "lot_sequences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("production_date", sa.Date(), nullable=False),
        sa.Column("machine_code", sa.String(length=20), nullable=False),
        sa.Column("shift", shift_enum, nullable=False),
        sa.Column(
            "last_value", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lot_sequences"),
        sa.UniqueConstraint(
            "production_date",
            "machine_code",
            "shift",
            name="uq_lot_sequences_key",
        ),
    )
    op.create_index("ix_lot_sequences_id", "lot_sequences", ["id"])


def downgrade() -> None:
    op.drop_table("lot_sequences")

    op.drop_constraint(
        "fk_production_lots_operator_id_users",
        "production_lots",
        type_="foreignkey",
    )
    op.alter_column(
        "production_lots", "operator_id", new_column_name="created_by_id"
    )
    op.create_foreign_key(
        "fk_production_lots_created_by_id_users",
        "production_lots",
        "users",
        ["created_by_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_column("production_lots", "shift")

    op.alter_column(
        "production_lots",
        "quantity",
        existing_type=sa.Integer(),
        server_default=None,
    )

    bind = op.get_bind()
    shift_enum.drop(bind, checkfirst=True)
