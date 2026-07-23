"""Yönetici dashboard'u / konsolide analiz servisiyle ilgili Pydantic şemaları."""
from datetime import date, datetime

from pydantic import BaseModel, Field


class DashboardPeriod(BaseModel):
    """Özetin hesaplandığı filtre aralığı (yanıt içinde şeffaflık için)."""

    date_from: date | None = None
    date_to: date | None = None
    machine_no: str | None = None
    caliber: str | None = None


class ProductionSummary(BaseModel):
    """Ortalama & toplam üretim metrikleri."""

    total_quantity: int
    total_lot_count: int
    active_machine_count: int = Field(description="Dönem içinde en az bir lot üreten makine sayısı")
    average_quantity_per_machine: float = Field(
        description="Toplam üretim / aktif makine sayısı"
    )


class MachineDefectStat(BaseModel):
    """Bir makinenin fire/ıskarta oranı."""

    machine_no: str
    total_quantity: int
    total_defect_quantity: int
    defect_rate_percent: float


class DefectSummary(BaseModel):
    """Fire / ıskarta analizi."""

    total_defect_quantity: int
    total_defect_rate_percent: float = Field(
        description="Toplam fire / toplam üretim (ağırlıklı ortalama)"
    )
    average_lot_defect_rate_percent: float = Field(
        description="Lot başına hata oranlarının basit ortalaması"
    )
    top_defective_machines: list[MachineDefectStat] = Field(
        description="Hata oranı en yüksek ilk 3 makine"
    )


class EnvironmentalSummary(BaseModel):
    """OCR ile okunan evraklardan derlenen ortam koşulu ortalamaları."""

    average_temperature_c: float | None = None
    average_humidity_percent: float | None = None
    temperature_sample_count: int = 0
    humidity_sample_count: int = 0


class DowntimeReasonStat(BaseModel):
    """En sık karşılaşılan duruş/gözlem notu ve tekrar sayısı."""

    note: str
    occurrence_count: int


class RecentOperatorNote(BaseModel):
    """Operatörlerin duruş kağıtlarına aldığı en son notlardan biri."""

    lot_number: str
    machine_no: str
    operator_username: str | None = None
    production_date: date
    updated_at: datetime
    note: str


class DashboardSummary(BaseModel):
    """`GET /dashboard/summary` yanıtı: yönetici ekranındaki tüm KPI kartları
    ve konsolide özetler."""

    period: DashboardPeriod
    production: ProductionSummary
    defects: DefectSummary
    environment: EnvironmentalSummary
    common_downtime_reasons: list[DowntimeReasonStat]
    recent_operator_notes: list[RecentOperatorNote]


class MachineStatRow(BaseModel):
    """`GET /dashboard/machine-stats` yanıtındaki tek bir (makine, dönem) satırı."""

    machine_no: str
    period_label: str = Field(
        description="Granülariteye göre: GÜNLÜK 'YYYY-MM-DD', HAFTALIK 'YYYY-Www', AYLIK 'YYYY-MM'"
    )
    lot_count: int
    total_quantity: int
    total_defect_quantity: int
    defect_rate_percent: float


class MachineStatsResponse(BaseModel):
    granularity: str
    period: DashboardPeriod
    rows: list[MachineStatRow]
