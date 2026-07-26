"""Üretim lotu (Production Lot) API endpoint'leri.

- `POST /generate`   : Operatörün tek tıkla, anında yeni lot numarası aldığı
                       otomatik üretim endpoint'i (onay beklemez).
- `GET /`            : Filtrelenebilir lot listesi.
- `GET /{lot_number}/traceability` : Bir lotun geriye dönük tam künyesi.
- `PATCH /{lot_number}/status` : Kalite kontrol onay/red ve üretim akışı
                       durum güncellemesi.
- `GET /{lot_number}/barcode` : Koli etiketi için basılabilir barkod/QR
                       görseli (bkz. Paletleme modülü — koli barkodu
                       doğrudan Lot Numarasıdır).
"""
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, require_lot_operator
from app.db.session import get_db
from app.models.production_lot import CaliberEnum, LotStatus, ProductionLot, ShiftEnum
from app.models.user import User
from app.schemas.lot import (
    LotGenerateRequest,
    LotRead,
    LotStatusUpdateRequest,
    LotTraceabilityRead,
)
from app.services import barcode_service, lot_service
from app.services.barcode_service import UnsupportedBarcodeSymbologyError
from app.services.lot_service import (
    InsufficientRoleForTransitionError,
    InvalidMachineNoError,
    InvalidStatusTransitionError,
    LotNotFoundError,
)

router = APIRouter()


@router.post(
    "/generate",
    response_model=LotRead,
    status_code=status.HTTP_201_CREATED,
    summary="Kalibre/makine/vardiya seçerek onay beklemeden anında yeni üretim lotu üretir",
)
def generate_lot(
    payload: LotGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lot_operator),
) -> ProductionLot:
    """Sadece Admin, Merkez veya Fabrika rolündeki kullanıcılar lot
    üretebilir (Depo rolü üretim başlatamaz)."""
    try:
        return lot_service.create_production_lot(
            db,
            caliber=payload.caliber,
            machine_no=payload.machine_no,
            shift=payload.shift,
            quantity=payload.quantity,
            operator=current_user,
            defect_quantity=payload.defect_quantity,
            revision_number=payload.revision_number,
        )
    except InvalidMachineNoError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get(
    "/",
    response_model=list[LotRead],
    summary="Üretim lotlarını kalibre/durum/makine/vardiya/tarihe göre filtreleyerek listeler",
)
def list_lots(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    caliber: CaliberEnum | None = Query(default=None),
    status_: LotStatus | None = Query(default=None, alias="status"),
    machine_no: str | None = Query(default=None),
    shift: ShiftEnum | None = Query(default=None),
    date_from: date | None = Query(default=None, description="Üretim tarihi >= (YYYY-MM-DD)"),
    date_to: date | None = Query(default=None, description="Üretim tarihi <= (YYYY-MM-DD)"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[ProductionLot]:
    """Giriş yapmış her rol (Admin, Merkez, Fabrika, Depo) lot listesini
    görüntüleyebilir; yazma yetkisi gerekmez."""
    return lot_service.list_production_lots(
        db,
        caliber=caliber,
        status=status_,
        machine_no=machine_no,
        shift=shift,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{lot_number}/traceability",
    response_model=LotTraceabilityRead,
    summary="Bir lot numarasının üretim künyesini (operatör, makine, vardiya, tarih/saat) getirir",
)
def get_lot_traceability(
    lot_number: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> LotTraceabilityRead:
    trace = lot_service.get_lot_traceability(db, lot_number=lot_number)
    if trace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lot numarası bulunamadı",
        )
    return trace


@router.patch(
    "/{lot_number}/status",
    response_model=LotRead,
    summary="Lot durumunu günceller (Planlandı -> Üretimde -> Kalite Kontrolde -> Onaylandı/Reddedildi -> Sevk Edildi)",
)
def update_lot_status(
    lot_number: str,
    payload: LotStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lot_operator),
) -> ProductionLot:
    """Durum akışı kurallara göre zorunlu kılınır; kalite kararları
    (Onaylandı/Reddedildi) yalnızca Admin/Merkez rolündeki kullanıcılar
    tarafından verilebilir."""
    try:
        return lot_service.update_lot_status(
            db,
            lot_number=lot_number,
            new_status=payload.status,
            actor=current_user,
            note=payload.note,
            defect_quantity=payload.defect_quantity,
        )
    except LotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InsufficientRoleForTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/{lot_number}/barcode",
    summary="Koli etiketi için basılabilir barkod/QR görseli (.png) döner",
)
def get_lot_barcode(
    lot_number: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    format: str = Query(  # noqa: A002 - FastAPI query adı olarak 'format' okunaklı
        default="code128",
        description="'code128' (el tipi barkod okuyucular için) veya 'qr' (kamera ile okutma için)",
    ),
) -> StreamingResponse:
    """Paletleme modülündeki koli okutma mantığı, okutulan barkodu doğrudan
    bir Lot Numarasıyla eşleştirir (ayrı bir "koli kimliği" kaydı yoktur).
    Bu nedenle bir lota ait tüm kolilerin etiketi birebir aynı görseldir;
    aynı etiketten gerektiği kadar kopya basılır (kopya sayısı istemci
    tarafında, örn. yazdırma önizlemesinde belirlenir)."""
    lot = lot_service.get_production_lot_by_number(db, lot_number=lot_number)
    if lot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lot numarası bulunamadı")

    try:
        image_bytes = barcode_service.generate_lot_label_png(lot.lot_number, symbology=format)
    except UnsupportedBarcodeSymbologyError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    return StreamingResponse(
        io.BytesIO(image_bytes),
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{lot.lot_number}_etiket.png"'},
    )
