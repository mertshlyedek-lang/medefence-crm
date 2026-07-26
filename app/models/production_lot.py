"""Mermi üretim lotları (Production Lots) - MES çekirdek tablosu."""
import enum
import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Date, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.db.enum_types import PgEnum
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.excel_log import ExcelLog
    from app.models.user import User


class CaliberEnum(str, enum.Enum):
    """Üretimi yapılan mermi kalibreleri.

    Not: İleride kalibre kataloğu genişleyip ayrı bir tabloya taşınabilir;
    ilk aşama için sabit bir liste yeterlidir.
    """

    CAL_9X19 = "9x19mm"
    CAL_7_62X39 = "7.62x39mm"
    CAL_7_62X51 = "7.62x51mm"
    CAL_5_56X45 = "5.56x45mm"
    CAL_12_7X99 = "12.7x99mm"
    CAL_12_GAUGE = "12_gauge"


class ShiftEnum(str, enum.Enum):
    """Üretim vardiyaları. Lot numarası formatında (VARDİYA) segmentini oluşturur.

    Not: Fabrikada yalnızca iki vardiya işletilmektedir (gece vardiyası yok).
    """

    SABAH = "X"
    AKSAM = "Y"


class LotStatus(str, enum.Enum):
    """Üretim lotunun yaşam döngüsü (lifecycle) durumu."""

    PLANLANDI = "planlandi"
    URETIMDE = "uretimde"
    KALITE_KONTROLDE = "kalite_kontrolde"
    ONAYLANDI = "onaylandi"
    REDDEDILDI = "reddedildi"
    SEVK_EDILDI = "sevk_edildi"


class LotSource(str, enum.Enum):
    """Lot kaydının nasıl oluşturulduğu (izlenebilirlik/denetim amaçlı)."""

    MANUEL = "manuel"  # /lots/generate ile operatör tarafından
    OCR = "ocr"  # AI destekli evrak okuma ile
    EXCEL_IMPORT = "excel_import"  # toplu Excel içe aktarma ile


class ProductionLot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Bir üretim koşusunda (run) üretilen mermi lotunu temsil eder.

    Lot, `app.services.lot_service` tarafından otomatik olarak üretilir;
    operatör (`operator_id`), makine (`machine_no`) ve üretim zamanı
    (`created_at`) bilgileri oluşturma anında otomatik loglanır.
    """

    __tablename__ = "production_lots"

    lot_number: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )
    caliber: Mapped[CaliberEnum] = mapped_column(
        PgEnum(CaliberEnum, name="caliber_enum"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    production_date: Mapped[date] = mapped_column(Date, nullable=False)
    machine_no: Mapped[str] = mapped_column(String(50), nullable=False)
    shift: Mapped[ShiftEnum] = mapped_column(
        PgEnum(ShiftEnum, name="shift_enum"), nullable=False
    )
    status: Mapped[LotStatus] = mapped_column(
        PgEnum(LotStatus, name="lot_status_enum"),
        default=LotStatus.PLANLANDI,
        nullable=False,
    )
    source: Mapped[LotSource] = mapped_column(
        PgEnum(LotSource, name="lot_source_enum"),
        default=LotSource.MANUEL,
        server_default=LotSource.MANUEL.value,
        nullable=False,
    )

    # AI destekli evrak okuma (OCR) ile doldurulan, üretimle ilgili ek
    # bilgiler. Manuel/Excel kaynaklı lotlarda boş (null) kalabilir.
    gunpowder_lot_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    primer_lot_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ambient_temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    ambient_humidity_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    operator_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Fire/ıskarta (hatalı/kusurlu) adedi. Dashboard'daki hata oranı (%)
    # analizleri `defect_quantity / quantity` üzerinden hesaplanır. Genellikle
    # kalite kontrol aşamasında (bkz. `update_lot_status`) belirlenir.
    defect_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # Aynı fiziksel evrağın/lotun tekrar işlenmesi (rework) durumunda
    # kaçıncı revizyon olduğunu belirtir (örn. "Rev-02" -> 2). Operatör
    # tarafından manuel lot üretim formunda veya OCR inceleme adımında
    # girilir; varsayılan 1'dir (ilk/tek revizyon). 1'den büyükse
    # `lot_number` sonuna "-R{revision_number:02d}" olarak eklenir (bkz.
    # `lot_service.create_production_lot`).
    revision_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )

    # Lotu üreten operatör. Kullanıcı silinirse geçmiş üretim kaydı
    # kaybolmamalı, bu yüzden ON DELETE SET NULL kullanılıyor.
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # İlişkiler (relationships)
    operator: Mapped["User | None"] = relationship(
        back_populates="production_lots",
        foreign_keys=[operator_id],
    )
    excel_logs: Mapped[list["ExcelLog"]] = relationship(
        back_populates="production_lot",
        foreign_keys="ExcelLog.production_lot_id",
    )

    def __repr__(self) -> str:
        return (
            f"<ProductionLot lot_number={self.lot_number!r} "
            f"caliber={self.caliber!r} status={self.status!r}>"
        )
