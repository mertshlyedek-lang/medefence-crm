"""AI destekli evrak okuma (OCR) ile ilgili Pydantic şemaları."""
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.production_lot import CaliberEnum, ShiftEnum
from app.schemas.lot import LotRead


class DocumentExtractionResult(BaseModel):
    """GPT-4o Vision / Gemini gibi bir görsel dil modelinden ayrıştırılan,
    yapılandırılmış dolum/duruş kağıdı verisi.

    `*_raw` alanları AI'ın belgeden okuduğu ham metni taşır; normalize
    edilmiş (`shift`, `caliber`) alanlar `None` ise sistem bu değeri
    güvenilir biçimde eşleştirememiş demektir (bkz. `confidence_warnings`).
    """

    model_config = ConfigDict(extra="ignore")

    machine_no: str | None = None
    shift_raw: str | None = None
    shift: ShiftEnum | None = None
    production_date: date | None = None
    caliber_raw: str | None = None
    caliber: CaliberEnum | None = None
    quantity: int | None = None
    defect_quantity: int | None = Field(default=None, description="Fire/ıskarta (hatalı) adedi")
    revision_number: int | None = Field(
        default=None,
        ge=1,
        le=99,
        description=(
            "Revizyon No / Revizyon Sayısı (örn. Rev-01, Rev-02). Belgede el "
            "yazısıyla belirtilmişse AI tarafından okunur; okunamazsa "
            "kullanıcı inceleme adımında (Adım 2) elle girer/düzeltir."
        ),
    )
    gunpowder_lot_no: str | None = Field(default=None, description="Barut lot numarası")
    primer_lot_no: str | None = Field(default=None, description="Kapsül lot numarası")
    ambient_temperature_c: float | None = Field(default=None, description="Ortam sıcaklığı (°C)")
    ambient_humidity_percent: float | None = Field(default=None, description="Ortam bağıl nemi (%)")
    operator_notes: str | None = Field(default=None, description="Operatör duruş/gözlem notları")
    table_rows: list[dict[str, Any]] = Field(
        default_factory=list, description="Belgedeki tablo satırları (sütun başlığı -> değer)"
    )
    confidence_warnings: list[str] = Field(
        default_factory=list, description="AI'ın emin olamadığı alanlar hakkında notlar"
    )
    raw_ai_response: dict[str, Any] = Field(
        default_factory=dict, description="Denetim (audit) amaçlı AI'ın ham JSON yanıtı"
    )


class OCRFinalizeRequest(DocumentExtractionResult):
    """`POST /ocr/finalize` istek gövdesi (Adım 3): kullanıcının Adım 1'de AI
    ile taranan ve Adım 2'de tabloda inceleyip gerektiğinde düzenlediği
    veriyi taşır. `DocumentExtractionResult`'tan farklı olarak lot
    oluşturmak için zorunlu olan alanlar burada artık `None` olamaz."""

    machine_no: str = Field(..., max_length=50)
    shift: ShiftEnum
    caliber: CaliberEnum
    quantity: int = Field(..., ge=0)
    revision_number: int = Field(default=1, ge=1, le=99)


class OCRProcessResult(BaseModel):
    """`POST /ocr/process-document` yanıtı: oluşturulan lot, ayrıştırılan
    veri ve anında üretilen Excel dosyası (base64 kodlu)."""

    lot: LotRead
    extraction: DocumentExtractionResult
    excel_file_name: str
    excel_file_base64: str = Field(description="Üretilen .xlsx dosyasının base64 ile kodlanmış içeriği")
