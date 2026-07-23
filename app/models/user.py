"""Kullanıcılar ve yetki rolleri (Admin, Merkez, Fabrika, Depo)."""
import enum
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.db.enum_types import PgEnum
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.excel_log import ExcelLog
    from app.models.production_lot import ProductionLot


class UserRole(str, enum.Enum):
    """Sistem içindeki yetki rolleri."""

    ADMIN = "admin"  # Tam yetkili sistem yöneticisi
    MERKEZ = "merkez"  # Merkez ofis / yönetim
    FABRIKA = "fabrika"  # Üretim tesisi (MES) kullanıcısı
    DEPO = "depo"  # Depo / lojistik kullanıcısı


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Sisteme giriş yapabilen kullanıcılar."""

    __tablename__ = "users"

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    username: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )
    email: Mapped[str | None] = mapped_column(
        String(150), unique=True, index=True, nullable=True
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        PgEnum(UserRole, name="user_role_enum"),
        default=UserRole.FABRIKA,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # İlişkiler (relationships)
    production_lots: Mapped[list["ProductionLot"]] = relationship(
        back_populates="operator",
        foreign_keys="ProductionLot.operator_id",
    )
    excel_logs: Mapped[list["ExcelLog"]] = relationship(
        back_populates="user",
        foreign_keys="ExcelLog.user_id",
    )

    def __repr__(self) -> str:
        return f"<User username={self.username!r} role={self.role!r}>"
