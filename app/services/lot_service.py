"""Otomatik lot üretim motoru.

Paketleme/Dolum operatörlerinin onay beklemeden, tek istekte (hedef: ~1
saniye) benzersiz bir lot numarası alıp üretime başlayabilmesini sağlar.

Lot numarası formatı (KALİBRE koda dahil edilmez; kalibre ayrı bir alan
olarak lot kaydında tutulur):

    [MAKİNE_KODU][VARDİYA][GÜNLÜK_SIRA][YILIN_SON_HANESİ][AY][GÜN]
    örn:  1Y260723
          -> Makine kodu: 1, Vardiya: Y (Akşam), Günlük sıra: 2,
             Yıl: '6' (2026), Ay: 07, Gün: 23

    - MAKİNE_KODU: `machine_no` alanındaki sayısal karakterler (örn. "M-12" -> "12").
    - VARDİYA: "X" (Sabah) veya "Y" (Akşam).
    - GÜNLÜK_SIRA: aynı gün, aynı makine ve aynı vardiya için 1'den başlayan
      sayaç (zero-pad uygulanmaz).
    - YILIN_SON_HANESİ + AY + GÜN: örn. 2026-07-23 -> "6" + "07" + "23".

    REVİZYON (rework): `revision_number` 1'den büyükse (aynı fiziksel
    evrağın/lotun tekrar işlenmesi), lot numarasının sonuna
    "-R{revision_number:02d}" eklenir (örn. "1Y260723-R02").

ÇAKIŞMA ÖNLENMESİ (concurrency):
    Aynı (üretim tarihi, makine kodu, vardiya) anahtarına ait günlük sıra
    numarası, `lot_sequences` tablosundaki ilgili satır `SELECT ... FOR
    UPDATE` ile kilitlenip artırılarak üretilir. PostgreSQL bu satır
    üzerinde bir yazma kilidi (row lock) uygular; aynı anahtar için
    eşzamanlı gelen ikinci bir istek, birinci işlemin transaction'ı
    commit/rollback olana kadar bu satırda otomatik olarak bekler. Böylece
    iki operatör aynı anda istek yapsa bile aynı sıra numarası iki kez
    verilmez.
"""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.lot_sequence import LotSequence
from app.models.production_lot import (
    CaliberEnum,
    LotSource,
    LotStatus,
    ProductionLot,
    ShiftEnum,
)
from app.models.user import User, UserRole
from app.schemas.lot import LotRead, LotTraceabilityRead

_DIGITS_RE = re.compile(r"\d+")


class InvalidMachineNoError(ValueError):
    """`machine_no` içinden lot numarası için kullanılabilecek bir sayısal
    kod çıkarılamadığında fırlatılır."""


class LotNotFoundError(Exception):
    """Verilen lot numarasıyla eşleşen bir kayıt bulunamadığında fırlatılır."""


class InvalidStatusTransitionError(Exception):
    """Lotun mevcut durumundan istenen duruma geçiş kurallara aykırı
    olduğunda fırlatılır."""


class InsufficientRoleForTransitionError(Exception):
    """Kullanıcının rolü, istenen durum geçişini (örn. kalite kararı)
    yapmaya yetmediğinde fırlatılır."""


# Lot yaşam döngüsü: her durumdan hangi durum(lar)a geçilebileceğini
# tanımlar. REDDEDILDI -> URETIMDE, reddedilen bir lotun yeniden işlenmesi
# (rework) senaryosunu destekler. SEVK_EDILDI nihai (terminal) durumdur.
_FORWARD_TRANSITIONS: dict[LotStatus, set[LotStatus]] = {
    LotStatus.PLANLANDI: {LotStatus.URETIMDE},
    LotStatus.URETIMDE: {LotStatus.KALITE_KONTROLDE},
    LotStatus.KALITE_KONTROLDE: {LotStatus.ONAYLANDI, LotStatus.REDDEDILDI},
    LotStatus.ONAYLANDI: {LotStatus.SEVK_EDILDI},
    LotStatus.REDDEDILDI: {LotStatus.URETIMDE},
    LotStatus.SEVK_EDILDI: set(),
}

# Kalite kontrol kararları (onay/red) yalnızca Merkez veya Admin rolündeki
# kullanıcılar tarafından verilebilir.
_QUALITY_DECISION_STATUSES = {LotStatus.ONAYLANDI, LotStatus.REDDEDILDI}
_QUALITY_ROLES = {UserRole.ADMIN, UserRole.MERKEZ}


def _extract_machine_code(machine_no: str) -> str:
    """Makine adından (örn. "M-12") lot numarasında kullanılacak sayısal
    kodu ("12") çıkarır. Birden fazla sayı grubu varsa hepsi birleştirilir
    (örn. "M-1-2" -> "12")."""
    digits = "".join(_DIGITS_RE.findall(machine_no))
    if not digits:
        raise InvalidMachineNoError(
            f"Makine numarasından ('{machine_no}') sayısal bir kod çıkarılamadı."
        )
    return digits


def _get_or_create_locked_sequence(
    db: Session, *, production_date: date, machine_code: str, shift: ShiftEnum
) -> LotSequence:
    """İlgili (üretim tarihi, makine kodu, vardiya) sayaç satırını
    kilitleyerek döner.

    Satır yoksa oluşturur. İki eşzamanlı istek aynı anahtar için satırı ilk
    kez oluşturmaya çalışırsa (her ikisi de "satır yok" görürse), unique
    constraint çakışması bir SAVEPOINT (nested transaction) ile güvenle
    yakalanır ve satır tekrar okunup kilitlenerek devam edilir.
    """
    seq = (
        db.execute(
            select(LotSequence)
            .where(
                LotSequence.production_date == production_date,
                LotSequence.machine_code == machine_code,
                LotSequence.shift == shift,
            )
            .with_for_update()
        )
        .scalars()
        .one_or_none()
    )
    if seq is not None:
        return seq

    seq = LotSequence(
        production_date=production_date,
        machine_code=machine_code,
        shift=shift,
        last_value=0,
    )
    db.add(seq)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        # Başka bir istek aynı anahtar satırını bizden önce oluşturdu;
        # şimdi onu kilitleyerek alıyoruz.
        seq = (
            db.execute(
                select(LotSequence)
                .where(
                    LotSequence.production_date == production_date,
                    LotSequence.machine_code == machine_code,
                    LotSequence.shift == shift,
                )
                .with_for_update()
            )
            .scalars()
            .one()
        )
    return seq


def generate_lot_number(
    db: Session,
    *,
    machine_no: str,
    shift: ShiftEnum,
    production_date: date,
    revision_number: int = 1,
) -> str:
    """Verilen makine/vardiya/tarih için atomik olarak bir sonraki lot
    numarasını üretir (veritabanına henüz commit etmez, `flush` eder).

    `revision_number` 1 (varsayılan/ilk revizyon) olduğunda lot numarası
    formatı değişmez (geriye dönük uyumluluk). 1'den büyükse (aynı fiziksel
    evrağın/lotun tekrar işlenmesi/rework durumu), lot numarasının sonuna
    `-R{revision_number:02d}` (örn. "-R02") eklenir; böylece izlenebilirlik
    kaydında hangi revizyona ait olduğu tek bakışta görülür.
    """
    machine_code = _extract_machine_code(machine_no)
    seq = _get_or_create_locked_sequence(
        db,
        production_date=production_date,
        machine_code=machine_code,
        shift=shift,
    )
    seq.last_value += 1
    db.flush()

    year_last_digit = production_date.year % 10
    base_lot_number = (
        f"{machine_code}{shift.value}{seq.last_value}"
        f"{year_last_digit}{production_date.month:02d}{production_date.day:02d}"
    )
    if revision_number and revision_number > 1:
        return f"{base_lot_number}-R{revision_number:02d}"
    return base_lot_number


def create_production_lot(
    db: Session,
    *,
    caliber: CaliberEnum,
    machine_no: str,
    shift: ShiftEnum,
    quantity: int,
    operator: User,
    source: LotSource = LotSource.MANUEL,
    defect_quantity: int = 0,
    revision_number: int = 1,
    gunpowder_lot_no: str | None = None,
    primer_lot_no: str | None = None,
    ambient_temperature_c: float | None = None,
    ambient_humidity_percent: float | None = None,
    operator_notes: str | None = None,
) -> ProductionLot:
    """Yeni bir üretim lotu oluşturur.

    Lot, onay beklemeden doğrudan `URETIMDE` durumunda açılır. Kim
    (operator_id), hangi makinede (machine_no) ve ne zaman (created_at)
    üretildiği bilgisi bu satıra otomatik olarak işlenir. `source`, lotun
    manuel mi, AI destekli OCR ile mi yoksa toplu Excel içe aktarma ile mi
    oluşturulduğunu izlenebilirlik amacıyla kaydeder. `revision_number`,
    aynı fiziksel evrağın/lotun kaçıncı kez (rework) işlendiğini kaydeder
    (bkz. `generate_lot_number`).
    """
    production_date = date.today()
    lot_number = generate_lot_number(
        db,
        machine_no=machine_no,
        shift=shift,
        production_date=production_date,
        revision_number=revision_number,
    )

    lot = ProductionLot(
        lot_number=lot_number,
        caliber=caliber,
        quantity=quantity,
        production_date=production_date,
        machine_no=machine_no,
        shift=shift,
        status=LotStatus.URETIMDE,
        operator_id=operator.id,
        source=source,
        defect_quantity=defect_quantity,
        revision_number=revision_number,
        gunpowder_lot_no=gunpowder_lot_no,
        primer_lot_no=primer_lot_no,
        ambient_temperature_c=ambient_temperature_c,
        ambient_humidity_percent=ambient_humidity_percent,
        operator_notes=operator_notes,
    )
    db.add(lot)
    db.commit()
    db.refresh(lot)
    return lot


def update_lot_status(
    db: Session,
    *,
    lot_number: str,
    new_status: LotStatus,
    actor: User,
    note: str | None = None,
    defect_quantity: int | None = None,
) -> ProductionLot:
    """Bir lotun durumunu, tanımlı yaşam döngüsü kurallarına göre günceller.

    Geçerli akış: PLANLANDI -> URETIMDE -> KALITE_KONTROLDE ->
    ONAYLANDI/REDDEDILDI -> SEVK_EDILDI (REDDEDILDI'dan yeniden işleme için
    URETIMDE'ye dönülebilir). ONAYLANDI/REDDEDILDI kararı yalnızca Admin
    veya Merkez rolündeki kullanıcılar tarafından verilebilir.
    """
    lot = db.execute(
        select(ProductionLot).where(ProductionLot.lot_number == lot_number)
    ).scalar_one_or_none()
    if lot is None:
        raise LotNotFoundError(f"Lot numarası bulunamadı: {lot_number}")

    allowed_next = _FORWARD_TRANSITIONS.get(lot.status, set())
    if new_status not in allowed_next:
        allowed_desc = ", ".join(s.value for s in allowed_next) or "yok (nihai durum)"
        raise InvalidStatusTransitionError(
            f"'{lot.status.value}' durumundan '{new_status.value}' durumuna geçilemez. "
            f"İzin verilen sonraki durum(lar): {allowed_desc}."
        )

    if new_status in _QUALITY_DECISION_STATUSES and actor.role not in _QUALITY_ROLES:
        raise InsufficientRoleForTransitionError(
            "Kalite kontrol onay/red kararı yalnızca Merkez veya Admin rolündeki "
            "kullanıcılar tarafından verilebilir."
        )

    lot.status = new_status
    if defect_quantity is not None:
        lot.defect_quantity = defect_quantity
    if note:
        prefix = f"{lot.operator_notes}\n" if lot.operator_notes else ""
        lot.operator_notes = f"{prefix}[{new_status.value}] {note}"

    db.commit()
    db.refresh(lot)
    return lot


def list_production_lots(
    db: Session,
    *,
    caliber: CaliberEnum | None = None,
    status: LotStatus | None = None,
    machine_no: str | None = None,
    shift: ShiftEnum | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[ProductionLot]:
    """Opsiyonel filtrelerle (kalibre, durum, makine, vardiya, tarih aralığı)
    üretim lotu listesini en yeniden eskiye sıralı döner."""
    stmt = select(ProductionLot)
    if caliber is not None:
        stmt = stmt.where(ProductionLot.caliber == caliber)
    if status is not None:
        stmt = stmt.where(ProductionLot.status == status)
    if machine_no is not None:
        stmt = stmt.where(ProductionLot.machine_no == machine_no)
    if shift is not None:
        stmt = stmt.where(ProductionLot.shift == shift)
    if date_from is not None:
        stmt = stmt.where(ProductionLot.production_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(ProductionLot.production_date <= date_to)

    stmt = stmt.order_by(ProductionLot.created_at.desc()).offset(offset).limit(limit)
    return list(db.execute(stmt).scalars().all())


def get_production_lot_by_number(db: Session, *, lot_number: str) -> ProductionLot | None:
    """Verilen Lot Numarasına sahip `ProductionLot` kaydını döner (yoksa
    `None`). Örn. koli etiketi (barkod) üretmeden önce lotun gerçekten var
    olduğunu doğrulamak için kullanılır."""
    return db.execute(
        select(ProductionLot).where(ProductionLot.lot_number == lot_number)
    ).scalar_one_or_none()


def get_lot_traceability(
    db: Session, *, lot_number: str
) -> LotTraceabilityRead | None:
    """Bir lot numarasının geriye dönük tam künyesini (operatör, makine,
    vardiya, tarih/saat) operatör bilgisiyle zenginleştirilmiş olarak döner.
    Lot bulunamazsa `None` döner."""
    lot = (
        db.execute(
            select(ProductionLot)
            .options(joinedload(ProductionLot.operator))
            .where(ProductionLot.lot_number == lot_number)
        )
        .unique()
        .scalar_one_or_none()
    )
    if lot is None:
        return None

    base = LotRead.model_validate(lot)
    return LotTraceabilityRead(
        **base.model_dump(),
        operator_username=lot.operator.username if lot.operator else None,
        operator_full_name=lot.operator.full_name if lot.operator else None,
    )
