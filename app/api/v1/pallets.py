"""Paletleme (Palletizing) modülü API endpoint'leri.

- `POST /work-orders`                  : KK'nin Palet İş Emri (reçete) tanımlaması.
- `GET /work-orders`                   : İş emirlerini (opsiyonel durum filtresiyle) listeler.
- `GET /work-orders/{pallet_number}`   : Bir iş emrinin güncel ilerleme durumu.
- `POST /work-orders/{pallet_number}/scan` : Saha çalışanının koli barkodu okutması.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, require_merkez_or_admin, require_pallet_operator
from app.db.session import get_db
from app.models.pallet import PalletWorkOrderStatus
from app.models.user import User
from app.schemas.pallet import (
    PalletBoxScanRequest,
    PalletBoxScanResult,
    PalletWorkOrderCreateRequest,
    PalletWorkOrderRead,
)
from app.services import pallet_service
from app.services.pallet_service import (
    DuplicatePalletNumberError,
    LotNotFoundForPalletError,
    PalletWorkOrderNotFoundError,
)

router = APIRouter()


@router.post(
    "/work-orders",
    response_model=PalletWorkOrderRead,
    status_code=status.HTTP_201_CREATED,
    summary="Kalite Kontrol (KK): yeni bir Palet İş Emri (Lot + Koli Adedi reçetesi) tanımlar",
)
def create_work_order(
    payload: PalletWorkOrderCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_merkez_or_admin),
) -> PalletWorkOrderRead:
    """Yalnızca Kalite Kontrol yetkisine (Admin/Merkez) sahip kullanıcılar
    palet iş emri tanımlayabilir. İş emrinin bu kullanıcı tarafından
    oluşturulmuş olması sistemde "KK onayı" bilgisini temsil eder."""
    try:
        work_order = pallet_service.create_pallet_work_order(
            db,
            pallet_number=payload.pallet_number,
            allocations=payload.allocations,
            notes=payload.notes,
            created_by=current_user,
        )
    except DuplicatePalletNumberError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except LotNotFoundForPalletError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return pallet_service.to_work_order_read(work_order)


@router.get(
    "/work-orders",
    response_model=list[PalletWorkOrderRead],
    summary="Palet iş emirlerini (opsiyonel durum filtresiyle) listeler",
)
def list_work_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    status_: PalletWorkOrderStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[PalletWorkOrderRead]:
    """Giriş yapmış her rol iş emirlerini görüntüleyebilir (saha çalışanının
    dizime başlamak için hangi paletlerin hazır olduğunu görmesi gerekir)."""
    work_orders = pallet_service.list_pallet_work_orders(
        db, status=status_, limit=limit, offset=offset
    )
    return [pallet_service.to_work_order_read(w) for w in work_orders]


@router.get(
    "/work-orders/{pallet_number}",
    response_model=PalletWorkOrderRead,
    summary="Bir palet iş emrinin güncel reçete/ilerleme durumunu getirir",
)
def get_work_order(
    pallet_number: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> PalletWorkOrderRead:
    work_order = pallet_service.get_pallet_work_order_by_number(db, pallet_number=pallet_number)
    if work_order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Palet iş emri bulunamadı"
        )
    return pallet_service.to_work_order_read(work_order)


@router.post(
    "/work-orders/{pallet_number}/scan",
    response_model=PalletBoxScanResult,
    summary="Saha Çalışanı Dizim Modu: bir koli barkodu okutur (KK reçetesine göre kabul/red)",
)
def scan_box(
    pallet_number: str,
    payload: PalletBoxScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_pallet_operator),
) -> PalletBoxScanResult:
    """Okutulan koli, KK'nin bu palet için tanımladığı Lot listesinde yoksa
    veya o Lot'un koli adedi zaten dolmuşsa `accepted=false` ile reddedilir
    (mobil arayüz bu durumda kırmızı yanıp sesli uyarı verir); sayaç yalnızca
    kabul edilen okutmalarda güncellenir. Bu, geçerli bir istek olduğu için
    (sunucu hatası değil) her koşulda `200 OK` döner — kabul/red bilgisi
    yanıt gövdesindeki `accepted`/`rejection_reason` alanlarındadır."""
    try:
        outcome = pallet_service.scan_box(
            db, pallet_number=pallet_number, barcode=payload.barcode, scanned_by=current_user
        )
    except PalletWorkOrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return PalletBoxScanResult(
        accepted=outcome.accepted,
        message=outcome.message,
        resolved_lot_number=outcome.resolved_lot_number,
        rejection_reason=outcome.rejection_reason,
        work_order=pallet_service.to_work_order_read(outcome.work_order),
    )
