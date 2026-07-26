"""Paletleme (Palletizing) modülü — Kalite Kontrol (KK) Palet İş Emri
tanımlama ve Saha Çalışanı koli dizim/okutma süreci.

İş akışı özeti:
    1. KK (Admin/Merkez) önceden bir `PalletWorkOrder` (Palet İş Emri)
       oluşturur ve bu palete girmesine izin verilen Lot Numaralarını ve
       Koli Adetlerini `PalletLotAllocation` satırları olarak tanımlar
       (örn. PLT-104 -> Lot-A: 20 koli, Lot-B: 10 koli). İş emrinin KK
       tarafından oluşturulmuş olması, kendisi "KK onayı" bilgisidir
       (`PalletWorkOrder.created_by_id`).
    2. Saha çalışanı ilgili iş emrini seçip koli barkodu okutur. Her okutma
       denemesi (kabul veya red) `PalletBoxScan` tablosuna denetim
       (audit) kaydı olarak işlenir.
    3. Okutulan barkoddan çözümlenen Lot, iş emrinde tanımlı değilse veya
       o Lot için belirlenen koli adedi zaten dolmuşsa okutma reddedilir
       ve ilgili `PalletLotAllocation.scanned_box_count` ARTIRILMAZ.
    4. Tüm satırlardaki koli adetleri eksiksiz (tam eşleşmeyle) okutulunca
       iş emri otomatik olarak `TAMAMLANDI` durumuna geçer; başlama/bitiş
       zamanı ve kimin tamamladığı bilgisi kaydedilir.
"""
import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.db.enum_types import PgEnum
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class PalletWorkOrderStatus(str, enum.Enum):
    """Palet İş Emri'nin yaşam döngüsü durumu."""

    PLANLANDI = "planlandi"  # KK tarafından tanımlandı, dizime henüz başlanmadı
    DIZILIYOR = "diziliyor"  # Saha çalışanı en az bir koli okuttu, dizim sürüyor
    TAMAMLANDI = "tamamlandi"  # Reçetedeki tüm koliler tam eşleşmeyle okutuldu
    IPTAL = "iptal"  # KK/Admin tarafından iptal edildi


class PalletScanRejectionReason(str, enum.Enum):
    """Bir koli okutma denemesinin reddedilme nedeni."""

    LOT_NOT_FOUND = "lot_not_found"  # Barkoddan geçerli bir Lot numarası çözümlenemedi
    LOT_NOT_ALLOWED = "lot_not_allowed"  # Bu Lot, bu palet için KK tarafından tanımlanmamış
    QUOTA_EXCEEDED = "quota_exceeded"  # Bu Lot için belirlenen koli adedi zaten dolmuş
    WORK_ORDER_NOT_ACTIVE = "work_order_not_active"  # İş emri tamamlanmış/iptal edilmiş


class PalletWorkOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """KK tarafından tanımlanan Palet İş Emri (örn. "PLT-104")."""

    __tablename__ = "pallet_work_orders"

    pallet_number: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )
    status: Mapped[PalletWorkOrderStatus] = mapped_column(
        PgEnum(PalletWorkOrderStatus, name="pallet_work_order_status_enum"),
        default=PalletWorkOrderStatus.PLANLANDI,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # KK onay bilgisi: iş emrini (reçeteyi) tanımlayan Kalite Kontrol kullanıcısı.
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    # Dizime (ilk kabul edilen okutmayla) başlayan saha çalışanı ve zamanı.
    started_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Reçeteyi eksiksiz tamamlayan (son kabul edilen okutmayı yapan) saha çalışanı ve zamanı.
    completed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by: Mapped["User"] = relationship(foreign_keys=[created_by_id])
    started_by: Mapped["User | None"] = relationship(foreign_keys=[started_by_id])
    completed_by: Mapped["User | None"] = relationship(foreign_keys=[completed_by_id])

    allocations: Mapped[list["PalletLotAllocation"]] = relationship(
        back_populates="work_order",
        cascade="all, delete-orphan",
        order_by="PalletLotAllocation.created_at",
    )
    scans: Mapped[list["PalletBoxScan"]] = relationship(
        back_populates="work_order",
        cascade="all, delete-orphan",
        order_by="PalletBoxScan.created_at",
    )

    def __repr__(self) -> str:
        return f"<PalletWorkOrder pallet_number={self.pallet_number!r} status={self.status!r}>"


class PalletLotAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Bir Palet İş Emri içinde, izin verilen tek bir Lot + Koli Adedi satırı
    (örn. PLT-104 içinde "Lot-A: 20 koli"). `scanned_box_count`, kabul
    edilen okutmalarla atomik olarak (satır kilidiyle) artırılan sayaçtır.
    """

    __tablename__ = "pallet_lot_allocations"
    __table_args__ = (
        UniqueConstraint(
            "pallet_work_order_id", "lot_number", name="uq_pallet_lot_allocations_key"
        ),
    )

    pallet_work_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pallet_work_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    # `production_lots.lot_number` benzersiz (unique) olduğu için buraya
    # referans veren bir FK tanımlanabilir; böylece var olmayan bir Lot
    # numarasıyla reçete oluşturulması veritabanı seviyesinde de engellenir.
    lot_number: Mapped[str] = mapped_column(
        String(50), ForeignKey("production_lots.lot_number", ondelete="RESTRICT"), nullable=False
    )
    allowed_box_count: Mapped[int] = mapped_column(Integer, nullable=False)
    scanned_box_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    work_order: Mapped["PalletWorkOrder"] = relationship(back_populates="allocations")

    def __repr__(self) -> str:
        return (
            f"<PalletLotAllocation lot_number={self.lot_number!r} "
            f"{self.scanned_box_count}/{self.allowed_box_count}>"
        )


class PalletBoxScan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Her koli barkodu okutma denemesinin (kabul VEYA red) denetim kaydı.
    Reddedilen okutmalar da izlenebilirlik için saklanır; yalnızca kabul
    edilenler ilgili `PalletLotAllocation.scanned_box_count`'u artırır."""

    __tablename__ = "pallet_box_scans"

    pallet_work_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pallet_work_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    barcode: Mapped[str] = mapped_column(String(150), nullable=False)
    # Barkoddan çözümlenen Lot numarası; hiçbir Lot ile eşleşmediyse NULL.
    resolved_lot_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    accepted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    rejection_reason: Mapped[PalletScanRejectionReason | None] = mapped_column(
        PgEnum(PalletScanRejectionReason, name="pallet_scan_rejection_reason_enum"),
        nullable=True,
    )
    scanned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    work_order: Mapped["PalletWorkOrder"] = relationship(back_populates="scans")
    scanned_by: Mapped["User"] = relationship(foreign_keys=[scanned_by_id])

    def __repr__(self) -> str:
        return (
            f"<PalletBoxScan barcode={self.barcode!r} accepted={self.accepted} "
            f"reason={self.rejection_reason!r}>"
        )
