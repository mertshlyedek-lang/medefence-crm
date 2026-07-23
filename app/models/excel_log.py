"""Excel import/export işlem geçmişini tutan log tablosu."""
import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.production_lot import ProductionLot
    from app.models.user import User


class ExcelOperationType(str, enum.Enum):
    """Yapılan işlemin türü."""

    IMPORT = "import"
    EXPORT = "export"


class ExcelLogStatus(str, enum.Enum):
    """İşlemin sonuç durumu."""

    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"  # bazı satırlar hatalı işlendi


class ExcelLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Her Excel içe/dışa aktarma işleminin izlenebilirliği (audit trail) için."""

    __tablename__ = "excel_logs"

    operation_type: Mapped[ExcelOperationType] = mapped_column(
        Enum(ExcelOperationType, name="excel_operation_type_enum", native_enum=True),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[ExcelLogStatus] = mapped_column(
        Enum(ExcelLogStatus, name="excel_log_status_enum", native_enum=True),
        default=ExcelLogStatus.SUCCESS,
        nullable=False,
    )
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # İşlemi gerçekleştiren kullanıcı. Kullanıcı silinirse log kaydının da
    # anlamı kalmayacağından CASCADE kullanılıyor.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # İşlemin ilişkili olduğu üretim lotu (opsiyonel; örn. kullanıcı listesi
    # import edilirken bir lotla ilişkisi olmayabilir).
    production_lot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("production_lots.id", ondelete="SET NULL"),
        nullable=True,
    )

    # İlişkiler (relationships)
    user: Mapped["User"] = relationship(
        back_populates="excel_logs",
        foreign_keys=[user_id],
    )
    production_lot: Mapped["ProductionLot | None"] = relationship(
        back_populates="excel_logs",
        foreign_keys=[production_lot_id],
    )

    def __repr__(self) -> str:
        return (
            f"<ExcelLog file_name={self.file_name!r} "
            f"operation_type={self.operation_type!r} status={self.status!r}>"
        )
