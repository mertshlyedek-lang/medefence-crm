"""Üretim lotu (Production Lot) ile ilgili Pydantic şemaları."""
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.production_lot import CaliberEnum, LotSource, LotStatus, ShiftEnum


class LotGenerateRequest(BaseModel):
    """Operatörün kalibre/makine/vardiya seçerek tek tıkla yeni lot talep
    ederken gönderdiği bilgiler. Lot numarası, operatör ve tarih/saat bilgisi
    sunucu tarafında otomatik üretilir; istemciden alınmaz."""

    caliber: CaliberEnum
    machine_no: str = Field(..., max_length=50, examples=["M-12"])
    shift: ShiftEnum
    quantity: int = Field(
        default=0,
        ge=0,
        description="Biliniyorsa planlanan/üretilecek miktar; bilinmiyorsa 0 girilebilir ve sonradan güncellenebilir.",
    )
    defect_quantity: int = Field(
        default=0,
        ge=0,
        description="Biliniyorsa fire/ıskarta adedi; genellikle kalite kontrol aşamasında güncellenir.",
    )
    revision_number: int = Field(
        default=1,
        ge=1,
        le=99,
        description=(
            "Revizyon No / Revizyon Sayısı (örn. Rev-01, Rev-02). Aynı fiziksel "
            "evrağın/lotun tekrar işlenmesi (rework) durumunda artırılır; "
            "1'den büyükse üretilen lot numarasının sonuna '-R{no}' olarak eklenir."
        ),
    )


class LotRead(BaseModel):
    """Bir üretim lotunun standart API temsili."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lot_number: str
    caliber: CaliberEnum
    quantity: int
    defect_quantity: int
    revision_number: int
    production_date: date
    machine_no: str
    shift: ShiftEnum
    status: LotStatus
    source: LotSource
    gunpowder_lot_no: str | None = None
    primer_lot_no: str | None = None
    ambient_temperature_c: float | None = None
    ambient_humidity_percent: float | None = None
    operator_notes: str | None = None
    operator_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class LotStatusUpdateRequest(BaseModel):
    """`PATCH /lots/{lot_number}/status` için durum güncelleme isteği.

    Geçerli durum geçişleri (state machine) `lot_service` içinde
    zorunlu kılınır: PLANLANDI -> URETIMDE -> KALITE_KONTROLDE ->
    ONAYLANDI/REDDEDILDI -> SEVK_EDILDI. Kalite kararları (ONAYLANDI/
    REDDEDILDI) yalnızca Admin/Merkez rolündeki kullanıcılar tarafından
    verilebilir.
    """

    status: LotStatus
    note: str | None = Field(
        default=None,
        max_length=1000,
        description="Durum değişikliğiyle ilgili opsiyonel not (örn. red gerekçesi).",
    )
    defect_quantity: int | None = Field(
        default=None,
        ge=0,
        description="Kalite kontrol sırasında belirlenen fire/ıskarta adedi (verilirse günceller).",
    )


class LotTraceabilityRead(LotRead):
    """İzlenebilirlik (traceability) yanıtı; operatör bilgisiyle zenginleştirilmiş."""

    operator_username: str | None = None
    operator_full_name: str | None = None


class LotFilterParams(BaseModel):
    """`GET /lots/` için opsiyonel filtre query parametreleri."""

    caliber: CaliberEnum | None = None
    status: LotStatus | None = None
    machine_no: str | None = None
    shift: ShiftEnum | None = None
    date_from: date | None = None
    date_to: date | None = None
