"""add revision_number to production_lots

Revision ID: d4f8b1e6a3c7
Revises: c3e7a1f9b6d2
Create Date: 2026-07-26 20:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f8b1e6a3c7"
down_revision: Union[str, None] = "c3e7a1f9b6d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Aynı fiziksel evrağın/lotun tekrar işlenmesi (rework) durumunda kaçıncı
    # revizyon olduğunu belirtir (örn. "Rev-02" -> 2). Mobil arayüzdeki
    # manuel Lot Üretim formu ve OCR inceleme adımı bu alanı doldurur.
    op.add_column(
        "production_lots",
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
    )


def downgrade() -> None:
    op.drop_column("production_lots", "revision_number")
