"""add ocr metadata fields and lot_source to production_lots

Revision ID: 9a1f3c7b2d4e
Revises: 6c318a2374a1
Create Date: 2026-07-23 23:15:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9a1f3c7b2d4e"
down_revision: Union[str, None] = "6c318a2374a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


lot_source_enum = postgresql.ENUM(
    "manuel", "ocr", "excel_import", name="lot_source_enum", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    lot_source_enum.create(bind, checkfirst=True)

    # AI destekli evrak okuma (OCR) ile doldurulan ek üretim bilgileri.
    op.add_column(
        "production_lots", sa.Column("gunpowder_lot_no", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "production_lots", sa.Column("primer_lot_no", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "production_lots", sa.Column("ambient_temperature_c", sa.Float(), nullable=True)
    )
    op.add_column(
        "production_lots", sa.Column("ambient_humidity_percent", sa.Float(), nullable=True)
    )
    op.add_column("production_lots", sa.Column("operator_notes", sa.Text(), nullable=True))

    # Lotun nasıl oluşturulduğu (manuel / ocr / excel_import) - izlenebilirlik.
    op.add_column(
        "production_lots",
        sa.Column("source", lot_source_enum, nullable=False, server_default="manuel"),
    )


def downgrade() -> None:
    op.drop_column("production_lots", "source")
    op.drop_column("production_lots", "operator_notes")
    op.drop_column("production_lots", "ambient_humidity_percent")
    op.drop_column("production_lots", "ambient_temperature_c")
    op.drop_column("production_lots", "primer_lot_no")
    op.drop_column("production_lots", "gunpowder_lot_no")

    bind = op.get_bind()
    lot_source_enum.drop(bind, checkfirst=True)
