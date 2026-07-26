"""add pallet module tables (work orders, lot allocations, box scans)

Revision ID: e7c2a9f4b1d8
Revises: d4f8b1e6a3c7
Create Date: 2026-07-26 21:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7c2a9f4b1d8"
down_revision: Union[str, None] = "d4f8b1e6a3c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

pallet_work_order_status_enum = postgresql.ENUM(
    "planlandi",
    "diziliyor",
    "tamamlandi",
    "iptal",
    name="pallet_work_order_status_enum",
    create_type=False,
)
pallet_scan_rejection_reason_enum = postgresql.ENUM(
    "lot_not_found",
    "lot_not_allowed",
    "quota_exceeded",
    "work_order_not_active",
    name="pallet_scan_rejection_reason_enum",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    pallet_work_order_status_enum.create(bind, checkfirst=True)
    pallet_scan_rejection_reason_enum.create(bind, checkfirst=True)

    op.create_table(
        "pallet_work_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("pallet_number", sa.String(length=50), nullable=False),
        sa.Column("status", pallet_work_order_status_enum, nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("started_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["started_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["completed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("pallet_number"),
    )
    op.create_index(
        "ix_pallet_work_orders_pallet_number", "pallet_work_orders", ["pallet_number"]
    )

    op.create_table(
        "pallet_lot_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("pallet_work_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lot_number", sa.String(length=50), nullable=False),
        sa.Column("allowed_box_count", sa.Integer(), nullable=False),
        sa.Column("scanned_box_count", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["pallet_work_order_id"], ["pallet_work_orders.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["lot_number"], ["production_lots.lot_number"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "pallet_work_order_id", "lot_number", name="uq_pallet_lot_allocations_key"
        ),
    )

    op.create_table(
        "pallet_box_scans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("pallet_work_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("barcode", sa.String(length=150), nullable=False),
        sa.Column("resolved_lot_number", sa.String(length=50), nullable=True),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        sa.Column("rejection_reason", pallet_scan_rejection_reason_enum, nullable=True),
        sa.Column("scanned_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["pallet_work_order_id"], ["pallet_work_orders.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["scanned_by_id"], ["users.id"], ondelete="RESTRICT"),
    )


def downgrade() -> None:
    op.drop_table("pallet_box_scans")
    op.drop_table("pallet_lot_allocations")
    op.drop_index("ix_pallet_work_orders_pallet_number", table_name="pallet_work_orders")
    op.drop_table("pallet_work_orders")

    bind = op.get_bind()
    pallet_scan_rejection_reason_enum.drop(bind, checkfirst=True)
    pallet_work_order_status_enum.drop(bind, checkfirst=True)
