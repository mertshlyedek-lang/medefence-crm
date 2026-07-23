"""add defect_quantity to production_lots

Revision ID: c3e7a1f9b6d2
Revises: 9a1f3c7b2d4e
Create Date: 2026-07-23 23:40:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3e7a1f9b6d2"
down_revision: Union[str, None] = "9a1f3c7b2d4e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Fire/ıskarta adedi - yönetici dashboard'undaki hata oranı (%)
    # analizlerinin temel veri kaynağı.
    op.add_column(
        "production_lots",
        sa.Column("defect_quantity", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("production_lots", "defect_quantity")
