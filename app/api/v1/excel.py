"""Excel toplu import/export endpoint'leri.

- `POST /import` : Toplu üretim/test Excel dosyası yükleyip `production_lots`
  tablosuna aktarma (kısmi başarı desteklenir).
- `GET /export`  : Seçilen tarih/kalibre/makine/vardiya/duruma göre
  filtrelenmiş lot listesini tek tıkla `.xlsx` olarak indirme.
"""
import io
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, require_lot_operator
from app.db.session import get_db
from app.models.production_lot import CaliberEnum, LotStatus, ShiftEnum
from app.models.user import User
from app.schemas.excel import ExcelImportResult
from app.services import excel_service

router = APIRouter()


@router.post(
    "/import",
    response_model=ExcelImportResult,
    summary="Toplu üretim lotu Excel dosyasını (.xlsx) içe aktarır",
)
def import_excel(
    file: UploadFile = File(..., description=".xlsx dosyası"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lot_operator),
) -> ExcelImportResult:
    """Zorunlu sütunlar: `caliber`, `machine_no`, `shift`, `quantity`,
    `production_date`. Opsiyonel: `lot_number`, `status`. Sadece Admin,
    Merkez veya Fabrika rolündeki kullanıcılar toplu içe aktarım yapabilir.
    """
    content = file.file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Yüklenen dosya boş.")

    return excel_service.import_lots_from_excel(
        db, file_bytes=content, file_name=file.filename or "import.xlsx", user=current_user
    )


@router.get(
    "/export",
    summary="Filtrelenmiş lot listesini .xlsx olarak indirir",
)
def export_excel(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    caliber: CaliberEnum | None = Query(default=None),
    status_: LotStatus | None = Query(default=None, alias="status"),
    machine_no: str | None = Query(default=None),
    shift: ShiftEnum | None = Query(default=None),
    date_from: date | None = Query(default=None, description="Üretim tarihi >= (YYYY-MM-DD)"),
    date_to: date | None = Query(default=None, description="Üretim tarihi <= (YYYY-MM-DD)"),
) -> StreamingResponse:
    """Giriş yapmış her rol dışa aktarım yapabilir (salt okunur işlem)."""
    content, file_name = excel_service.export_lots_to_excel(
        db,
        user=current_user,
        caliber=caliber,
        status=status_,
        machine_no=machine_no,
        shift=shift,
        date_from=date_from,
        date_to=date_to,
    )
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
