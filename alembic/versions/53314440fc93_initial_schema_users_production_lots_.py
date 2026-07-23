"""initial schema - users, production_lots, excel_logs

Revision ID: 53314440fc93
Revises:
Create Date: 2026-07-23 22:24:00.831682

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "53314440fc93"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


user_role_enum = postgresql.ENUM(
    "admin", "merkez", "fabrika", "depo", name="user_role_enum", create_type=False
)
caliber_enum = postgresql.ENUM(
    "9x19mm",
    "7.62x39mm",
    "7.62x51mm",
    "5.56x45mm",
    "12.7x99mm",
    "12_gauge",
    name="caliber_enum",
    create_type=False,
)
lot_status_enum = postgresql.ENUM(
    "planlandi",
    "uretimde",
    "kalite_kontrolde",
    "onaylandi",
    "reddedildi",
    "sevk_edildi",
    name="lot_status_enum",
    create_type=False,
)
excel_operation_type_enum = postgresql.ENUM(
    "import", "export", name="excel_operation_type_enum", create_type=False
)
excel_log_status_enum = postgresql.ENUM(
    "success", "failed", "partial", name="excel_log_status_enum", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    user_role_enum.create(bind, checkfirst=True)
    caliber_enum.create(bind, checkfirst=True)
    lot_status_enum.create(bind, checkfirst=True)
    excel_operation_type_enum.create(bind, checkfirst=True)
    excel_log_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("role", user_role_enum, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_username", "users", ["username"])
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "production_lots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lot_number", sa.String(length=50), nullable=False),
        sa.Column("caliber", caliber_enum, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("production_date", sa.Date(), nullable=False),
        sa.Column("machine_no", sa.String(length=50), nullable=False),
        sa.Column("status", lot_status_enum, nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_production_lots"),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name="fk_production_lots_created_by_id_users",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("lot_number", name="uq_production_lots_lot_number"),
    )
    op.create_index("ix_production_lots_id", "production_lots", ["id"])
    op.create_index(
        "ix_production_lots_lot_number", "production_lots", ["lot_number"]
    )

    op.create_table(
        "excel_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_type", excel_operation_type_enum, nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("status", excel_log_status_enum, nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("production_lot_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_excel_logs"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_excel_logs_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["production_lot_id"],
            ["production_lots.id"],
            name="fk_excel_logs_production_lot_id_production_lots",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_excel_logs_id", "excel_logs", ["id"])


def downgrade() -> None:
    op.drop_table("excel_logs")
    op.drop_table("production_lots")
    op.drop_table("users")

    bind = op.get_bind()
    excel_log_status_enum.drop(bind, checkfirst=True)
    excel_operation_type_enum.drop(bind, checkfirst=True)
    lot_status_enum.drop(bind, checkfirst=True)
    caliber_enum.drop(bind, checkfirst=True)
    user_role_enum.drop(bind, checkfirst=True)
