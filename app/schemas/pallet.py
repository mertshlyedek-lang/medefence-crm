"""Paletleme modülü (Palet İş Emri, Lot tahsisi, koli okutma) şemaları."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.models.pallet import PalletScanRejectionReason, PalletWorkOrderStatus


class PalletLotAllocationCreate(BaseModel):
    """KK'nin bir Palet İş Emri için tanımladığı tek bir Lot + Koli Adedi
    satırı (örn. "Lot-A: 20 koli")."""

    lot_number: str = Field(..., min_length=1, max_length=50)
    allowed_box_count: int = Field(..., gt=0, le=100_000)


class PalletWorkOrderCreateRequest(BaseModel):
    """`POST /pallets/work-orders` istek gövdesi: KK'nin Palet İş Emri
    (reçete) tanımlaması."""

    pallet_number: str = Field(..., min_length=1, max_length=50, examples=["PLT-104"])
    allocations: list[PalletLotAllocationCreate] = Field(..., min_length=1)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("allocations")
    @classmethod
    def _no_duplicate_lots(
        cls, value: list[PalletLotAllocationCreate]
    ) -> list[PalletLotAllocationCreate]:
        seen = set()
        for allocation in value:
            key = allocation.lot_number.strip().upper()
            if key in seen:
                raise ValueError(
                    f"Aynı Lot Numarası ('{allocation.lot_number}') birden fazla kez tanımlanamaz."
                )
            seen.add(key)
        return value


class PalletLotAllocationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lot_number: str
    allowed_box_count: int
    scanned_box_count: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def remaining_box_count(self) -> int:
        return max(self.allowed_box_count - self.scanned_box_count, 0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_complete(self) -> bool:
        return self.scanned_box_count >= self.allowed_box_count


class PalletWorkOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pallet_number: str
    status: PalletWorkOrderStatus
    notes: str | None = None
    created_by_id: uuid.UUID
    started_by_id: uuid.UUID | None = None
    started_at: datetime | None = None
    completed_by_id: uuid.UUID | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    allocations: list[PalletLotAllocationRead] = Field(default_factory=list)

    # İzlenebilirlik için kullanıcı adları (ilişkiler üzerinden doldurulur).
    created_by_username: str | None = None
    started_by_username: str | None = None
    completed_by_username: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_required_boxes(self) -> int:
        return sum(a.allowed_box_count for a in self.allocations)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_scanned_boxes(self) -> int:
        return sum(a.scanned_box_count for a in self.allocations)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def progress_percent(self) -> float:
        total = self.total_required_boxes
        if total == 0:
            return 0.0
        return round(self.total_scanned_boxes / total * 100, 2)


class PalletBoxScanRequest(BaseModel):
    """`POST /pallets/work-orders/{pallet_number}/scan` istek gövdesi."""

    barcode: str = Field(..., min_length=1, max_length=150)


class PalletBoxScanResult(BaseModel):
    """Bir koli okutma denemesinin sonucu: kabul edildiyse sayaç güncellenmiş
    hâliyle, reddedildiyse anlaşılır bir gerekçeyle birlikte döner (mobil
    arayüz bu bilgiye göre yeşil/kırmızı + sesli uyarı gösterir)."""

    accepted: bool
    message: str
    resolved_lot_number: str | None = None
    rejection_reason: PalletScanRejectionReason | None = None
    work_order: PalletWorkOrderRead


class PalletBoxScanLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    barcode: str
    resolved_lot_number: str | None = None
    accepted: bool
    rejection_reason: PalletScanRejectionReason | None = None
    scanned_by_id: uuid.UUID
    scanned_by_username: str | None = None
    created_at: datetime
