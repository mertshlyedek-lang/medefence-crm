"""Yönetici dashboard'u API endpoint'leri.

- `GET /summary`                    : Canlı KPI kartları (toplam/ortalama
  üretim, fire oranı, ortam koşulları, duruş notları özeti).
- `GET /machine-stats`              : Makine bazlı günlük/haftalık/aylık
  üretim ve hata kıyaslaması.
- `GET /export-consolidated-report` : Tüm özetleri içeren konsolide
  Excel (.xlsx) veya PDF dökümü.

Yalnızca yönetim rolündeki kullanıcılar (Admin, Merkez) erişebilir.
"""
import io
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_merkez_or_admin
from app.db.session import get_db
from app.models.production_lot import CaliberEnum
from app.models.user import User
from app.schemas.dashboard import DashboardPeriod, DashboardSummary, MachineStatsResponse
from app.services import analytics_service

router = APIRouter()


@router.get(
    "/summary",
    response_model=DashboardSummary,
    summary="Yönetici ekranı için canlı KPI özetini döner",
)
def get_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_merkez_or_admin),
    date_from: date | None = Query(default=None, description="Üretim tarihi >= (YYYY-MM-DD)"),
    date_to: date | None = Query(default=None, description="Üretim tarihi <= (YYYY-MM-DD)"),
    machine_no: str | None = Query(default=None),
    caliber: CaliberEnum | None = Query(default=None),
) -> DashboardSummary:
    return analytics_service.get_dashboard_summary(
        db, date_from=date_from, date_to=date_to, machine_no=machine_no, caliber=caliber
    )


@router.get(
    "/machine-stats",
    response_model=MachineStatsResponse,
    summary="Makine bazlı günlük/haftalık/aylık üretim ve hata kıyaslama verileri",
)
def get_machine_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_merkez_or_admin),
    granularity: Literal["daily", "weekly", "monthly"] = Query(default="daily"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    machine_no: str | None = Query(default=None),
    caliber: CaliberEnum | None = Query(default=None),
) -> MachineStatsResponse:
    rows = analytics_service.get_machine_stats(
        db,
        granularity=granularity,
        date_from=date_from,
        date_to=date_to,
        machine_no=machine_no,
        caliber=caliber,
    )
    return MachineStatsResponse(
        granularity=granularity,
        period=DashboardPeriod(
            date_from=date_from,
            date_to=date_to,
            machine_no=machine_no,
            caliber=caliber.value if caliber else None,
        ),
        rows=rows,
    )


@router.get(
    "/export-consolidated-report",
    summary="Konsolide yönetici raporunu Excel (.xlsx) veya PDF olarak indirir",
)
def export_consolidated_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_merkez_or_admin),
    format: Literal["xlsx", "pdf"] = Query(default="xlsx"),
    granularity: Literal["daily", "weekly", "monthly"] = Query(default="daily"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    machine_no: str | None = Query(default=None),
    caliber: CaliberEnum | None = Query(default=None),
) -> StreamingResponse:
    summary = analytics_service.get_dashboard_summary(
        db, date_from=date_from, date_to=date_to, machine_no=machine_no, caliber=caliber
    )
    machine_stats = analytics_service.get_machine_stats(
        db,
        granularity=granularity,
        date_from=date_from,
        date_to=date_to,
        machine_no=machine_no,
        caliber=caliber,
    )

    if format == "pdf":
        content = analytics_service.build_consolidated_report_pdf(summary, machine_stats)
        media_type = "application/pdf"
        file_name = "konsolide_rapor.pdf"
    else:
        content = analytics_service.build_consolidated_report_excel(summary, machine_stats)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        file_name = "konsolide_rapor.xlsx"

    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
