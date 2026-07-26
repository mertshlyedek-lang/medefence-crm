"""Paletleme (Palletizing) modülü iş mantığı.

Kalite Kontrol (KK) önceden bir Palet İş Emri tanımlar (hangi Lot'lardan
kaçar koli girebileceği). Saha çalışanı koli barkodu okuttukça sistem bu
reçeteye göre kabul/red kararı verir; yalnızca kabul edilen okutmalar
sayaçları artırır. Tüm reçete eksiksiz karşılanınca iş emri otomatik olarak
tamamlanır.

Eşzamanlılık: Aynı palete birden fazla terminalden/okuyucudan neredeyse eş
zamanlı okutma yapılabileceğinden, `scan_box` bir okutmayı işlerken hem
`PalletWorkOrder` hem de ilgili `PalletLotAllocation` satırını
`SELECT ... FOR UPDATE` ile kilitler — `lot_service` içindeki atomik lot
sayaç deseniyle aynı yaklaşım.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.pallet import (
    PalletBoxScan,
    PalletLotAllocation,
    PalletScanRejectionReason,
    PalletWorkOrder,
    PalletWorkOrderStatus,
)
from app.models.production_lot import ProductionLot
from app.models.user import User
from app.schemas.pallet import PalletLotAllocationCreate, PalletWorkOrderRead

_TERMINAL_STATUSES = {PalletWorkOrderStatus.TAMAMLANDI, PalletWorkOrderStatus.IPTAL}
_BARCODE_SEPARATORS = ("-", "_", "#")


class PalletWorkOrderNotFoundError(Exception):
    """Verilen palet numarasıyla eşleşen bir iş emri bulunamadığında fırlatılır."""


class DuplicatePalletNumberError(ValueError):
    """Aynı palet numarasıyla zaten bir iş emri varsa fırlatılır."""


class LotNotFoundForPalletError(ValueError):
    """Reçetede belirtilen bir Lot numarası `production_lots` içinde
    bulunamadığında fırlatılır (yalnızca gerçekten üretilmiş lotlar bir
    palete tahsis edilebilir)."""

    def __init__(self, lot_number: str) -> None:
        self.lot_number = lot_number
        super().__init__(f"Lot numarası bulunamadı: '{lot_number}'")


@dataclass
class ScanOutcome:
    """Bir koli okutma denemesinin sonucu."""

    work_order: PalletWorkOrder
    accepted: bool
    message: str
    resolved_lot_number: str | None
    rejection_reason: PalletScanRejectionReason | None


def _load_options():
    return (
        joinedload(PalletWorkOrder.allocations),
        joinedload(PalletWorkOrder.created_by),
        joinedload(PalletWorkOrder.started_by),
        joinedload(PalletWorkOrder.completed_by),
    )


def to_work_order_read(work_order: PalletWorkOrder) -> PalletWorkOrderRead:
    """Bir `PalletWorkOrder` ORM nesnesini, kullanıcı adlarıyla
    zenginleştirilmiş `PalletWorkOrderRead` şemasına dönüştürür."""
    base = PalletWorkOrderRead.model_validate(work_order)
    base.created_by_username = work_order.created_by.username if work_order.created_by else None
    base.started_by_username = work_order.started_by.username if work_order.started_by else None
    base.completed_by_username = (
        work_order.completed_by.username if work_order.completed_by else None
    )
    return base


def create_pallet_work_order(
    db: Session,
    *,
    pallet_number: str,
    allocations: list[PalletLotAllocationCreate],
    notes: str | None,
    created_by: User,
) -> PalletWorkOrder:
    """KK'nin bir Palet İş Emri (reçete) tanımlaması. İş emrinin bu kullanıcı
    tarafından oluşturulmuş olması, sistemde "KK onayı" bilgisini oluşturur."""
    existing = db.execute(
        select(PalletWorkOrder).where(PalletWorkOrder.pallet_number == pallet_number)
    ).scalar_one_or_none()
    if existing is not None:
        raise DuplicatePalletNumberError(
            f"'{pallet_number}' numaralı bir palet iş emri zaten mevcut."
        )

    for allocation_in in allocations:
        lot_exists = db.execute(
            select(ProductionLot.id).where(ProductionLot.lot_number == allocation_in.lot_number)
        ).scalar_one_or_none()
        if lot_exists is None:
            raise LotNotFoundForPalletError(allocation_in.lot_number)

    work_order = PalletWorkOrder(
        pallet_number=pallet_number,
        status=PalletWorkOrderStatus.PLANLANDI,
        notes=notes,
        created_by_id=created_by.id,
    )
    work_order.allocations = [
        PalletLotAllocation(
            lot_number=allocation_in.lot_number,
            allowed_box_count=allocation_in.allowed_box_count,
            scanned_box_count=0,
        )
        for allocation_in in allocations
    ]

    db.add(work_order)
    try:
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - nadir yarış durumu
        db.rollback()
        raise DuplicatePalletNumberError(
            f"'{pallet_number}' numaralı bir palet iş emri zaten mevcut."
        ) from exc

    reloaded = get_pallet_work_order_by_number(db, pallet_number=pallet_number)
    assert reloaded is not None
    return reloaded


def get_pallet_work_order_by_number(
    db: Session, *, pallet_number: str
) -> PalletWorkOrder | None:
    return (
        db.execute(
            select(PalletWorkOrder)
            .options(*_load_options())
            .where(PalletWorkOrder.pallet_number == pallet_number)
        )
        .unique()
        .scalar_one_or_none()
    )


def list_pallet_work_orders(
    db: Session, *, status: PalletWorkOrderStatus | None = None, limit: int = 100, offset: int = 0
) -> list[PalletWorkOrder]:
    stmt = select(PalletWorkOrder).options(*_load_options())
    if status is not None:
        stmt = stmt.where(PalletWorkOrder.status == status)
    stmt = stmt.order_by(PalletWorkOrder.created_at.desc()).offset(offset).limit(limit)
    return list(db.execute(stmt).unique().scalars().all())


def _resolve_lot_number_from_barcode(db: Session, barcode: str) -> str | None:
    """Okutulan ham barkod değerinden geçerli bir `production_lots.lot_number`
    çözümlemeye çalışır.

    Strateji (en isabetliden en gevşeğe):
    1. Barkodun tamamı doğrudan bilinen bir Lot numarasıyla birebir eşleşiyor
       mu (fabrikada koli etiketleri genellikle Lot numarasını barkod olarak
       basar).
    2. Eşleşmiyorsa, barkodun koli bazında benzersiz bir sonek içerdiği
       varsayılır (örn. "12Y1260723-R02-B003" -> son "-B003" koli sırasıdır);
       yaygın ayırıcılarla (`-`, `_`, `#`) sondan bölünüp geri kalan önekin
       bilinen bir Lot ile eşleşip eşleşmediği kontrol edilir. Lot
       numaralarının kendi içinde de "-" barındırabildiği (örn. revizyon
       soneki) göz önüne alınarak yalnızca SON ayırıcıdan bölünür.

    Hiçbir eşleşme bulunamazsa `None` döner (barkod tanınmadı).
    """
    barcode_clean = barcode.strip()
    if not barcode_clean:
        return None

    exact_match = db.execute(
        select(ProductionLot.lot_number).where(ProductionLot.lot_number == barcode_clean)
    ).scalar_one_or_none()
    if exact_match is not None:
        return exact_match

    for separator in _BARCODE_SEPARATORS:
        if separator not in barcode_clean:
            continue
        prefix = barcode_clean.rsplit(separator, 1)[0]
        if not prefix:
            continue
        match = db.execute(
            select(ProductionLot.lot_number).where(ProductionLot.lot_number == prefix)
        ).scalar_one_or_none()
        if match is not None:
            return match

    return None


def scan_box(
    db: Session, *, pallet_number: str, barcode: str, scanned_by: User
) -> ScanOutcome:
    """Bir koli barkodu okutma denemesini işler.

    KK'nin tanımladığı reçeteye göre kabul/red kararı verir; her denemeyi
    (kabul veya red) `PalletBoxScan` tablosuna kaydeder. Yalnızca kabul
    edilen okutmalar ilgili `PalletLotAllocation.scanned_box_count`'u
    artırır. Reçetedeki tüm koliler tam eşleşmeyle okutulduğunda iş emri
    otomatik olarak `TAMAMLANDI` durumuna geçer.
    """
    work_order = (
        db.execute(
            select(PalletWorkOrder)
            .where(PalletWorkOrder.pallet_number == pallet_number)
            .with_for_update()
        )
        .scalars()
        .one_or_none()
    )
    if work_order is None:
        raise PalletWorkOrderNotFoundError(
            f"Palet iş emri bulunamadı: '{pallet_number}'"
        )

    def _log_and_return(
        *,
        accepted: bool,
        message: str,
        resolved_lot_number: str | None,
        rejection_reason: PalletScanRejectionReason | None,
    ) -> ScanOutcome:
        scan = PalletBoxScan(
            pallet_work_order_id=work_order.id,
            barcode=barcode,
            resolved_lot_number=resolved_lot_number,
            accepted=accepted,
            rejection_reason=rejection_reason,
            scanned_by_id=scanned_by.id,
        )
        db.add(scan)
        db.commit()
        refreshed = get_pallet_work_order_by_number(db, pallet_number=pallet_number)
        assert refreshed is not None
        return ScanOutcome(
            work_order=refreshed,
            accepted=accepted,
            message=message,
            resolved_lot_number=resolved_lot_number,
            rejection_reason=rejection_reason,
        )

    if work_order.status in _TERMINAL_STATUSES:
        return _log_and_return(
            accepted=False,
            message=(
                f"Bu palet iş emri zaten '{work_order.status.value}' durumunda; "
                "yeni koli kabul edilmiyor."
            ),
            resolved_lot_number=None,
            rejection_reason=PalletScanRejectionReason.WORK_ORDER_NOT_ACTIVE,
        )

    resolved_lot_number = _resolve_lot_number_from_barcode(db, barcode)
    if resolved_lot_number is None:
        return _log_and_return(
            accepted=False,
            message="Barkod tanınmadı: geçerli bir Lot numarasına karşılık gelmiyor.",
            resolved_lot_number=None,
            rejection_reason=PalletScanRejectionReason.LOT_NOT_FOUND,
        )

    allocation = (
        db.execute(
            select(PalletLotAllocation)
            .where(
                PalletLotAllocation.pallet_work_order_id == work_order.id,
                PalletLotAllocation.lot_number == resolved_lot_number,
            )
            .with_for_update()
        )
        .scalars()
        .one_or_none()
    )
    if allocation is None:
        return _log_and_return(
            accepted=False,
            message=f"'{resolved_lot_number}' lotu bu palet için tanımlı değil.",
            resolved_lot_number=resolved_lot_number,
            rejection_reason=PalletScanRejectionReason.LOT_NOT_ALLOWED,
        )

    if allocation.scanned_box_count >= allocation.allowed_box_count:
        return _log_and_return(
            accepted=False,
            message=(
                f"'{resolved_lot_number}' lotu için belirlenen koli adedi "
                f"({allocation.allowed_box_count}) doldu."
            ),
            resolved_lot_number=resolved_lot_number,
            rejection_reason=PalletScanRejectionReason.QUOTA_EXCEEDED,
        )

    # --- KABUL ---
    allocation.scanned_box_count += 1
    now = datetime.now(timezone.utc)
    if work_order.status == PalletWorkOrderStatus.PLANLANDI:
        work_order.status = PalletWorkOrderStatus.DIZILIYOR
        work_order.started_at = now
        work_order.started_by_id = scanned_by.id

    db.flush()

    remaining_allocations = db.execute(
        select(PalletLotAllocation).where(
            PalletLotAllocation.pallet_work_order_id == work_order.id
        )
    ).scalars().all()
    is_complete = all(a.scanned_box_count >= a.allowed_box_count for a in remaining_allocations)

    message = (
        f"✔ Koli kabul edildi: {resolved_lot_number} "
        f"({allocation.scanned_box_count}/{allocation.allowed_box_count})"
    )
    if is_complete:
        work_order.status = PalletWorkOrderStatus.TAMAMLANDI
        work_order.completed_at = now
        work_order.completed_by_id = scanned_by.id
        message = "✔ Palet tamamlandı! Reçetedeki tüm koliler eksiksiz okutuldu."

    return _log_and_return(
        accepted=True,
        message=message,
        resolved_lot_number=resolved_lot_number,
        rejection_reason=None,
    )
