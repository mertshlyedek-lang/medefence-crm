"""Excel import/export servisi.

`pandas` + `openpyxl` kullanarak:
    - AI (OCR) ile okunan tek bir evrağı, orijinal şablona benzer .xlsx
      dosyasına dönüştürür (`build_extraction_excel`).
    - Dışarıdan yüklenen toplu üretim Excel dosyalarını `production_lots`
      tablosuna aktarır (`import_lots_from_excel`); kısmi başarıyı
      destekler (hatalı satırlar atlanır, geçerli satırlar işlenir).
    - Filtrelenmiş lot listesini tek tıkla .xlsx olarak dışa aktarır
      (`export_lots_to_excel`).
    - Yapılan her işlemi `excel_logs` tablosuna kaydeder.
"""
from __future__ import annotations

import io
from datetime import date, datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from app.models.excel_log import ExcelLog, ExcelLogStatus, ExcelOperationType
from app.models.production_lot import (
    CaliberEnum,
    LotSource,
    LotStatus,
    ProductionLot,
    ShiftEnum,
)
from app.models.user import User
from app.schemas.excel import ExcelImportError, ExcelImportResult
from app.schemas.ocr import DocumentExtractionResult
from app.services import lot_service

# `production_lots` tablosuna toplu aktarım için Excel dosyasında bulunması
# zorunlu sütunlar (büyük/küçük harf duyarsız, boşluklar kırpılır).
REQUIRED_IMPORT_COLUMNS = {"caliber", "machine_no", "shift", "quantity", "production_date"}


def log_excel_operation(
    db: Session,
    *,
    operation_type: ExcelOperationType,
    file_name: str,
    status: ExcelLogStatus,
    row_count: int | None,
    error_message: str | None,
    user: User,
    production_lot_id=None,
) -> ExcelLog:
    """Bir Excel içe/dışa aktarma işlemini `excel_logs` tablosuna kaydeder."""
    log = ExcelLog(
        operation_type=operation_type,
        file_name=file_name,
        status=status,
        row_count=row_count,
        error_message=error_message,
        user_id=user.id,
        production_lot_id=production_lot_id,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def build_extraction_excel(
    extraction: DocumentExtractionResult, *, lot_number: str | None = None
) -> bytes:
    """AI ile okunan tek bir dolum/duruş kağıdını, orijinal kağıt şablonuna
    benzer, çok sayfalı bir `.xlsx` dosyasına dönüştürür ve bayt dizisi
    olarak döner."""
    header_rows = [
        ("Lot Numarası", lot_number or "-"),
        ("Makine No", extraction.machine_no or "-"),
        (
            "Vardiya",
            extraction.shift.value if extraction.shift else (extraction.shift_raw or "-"),
        ),
        (
            "Üretim Tarihi",
            extraction.production_date.isoformat() if extraction.production_date else "-",
        ),
        (
            "Kalibre",
            extraction.caliber.value if extraction.caliber else (extraction.caliber_raw or "-"),
        ),
        ("Miktar", extraction.quantity if extraction.quantity is not None else "-"),
        (
            "Fire/Iskarta Adedi",
            extraction.defect_quantity if extraction.defect_quantity is not None else "-",
        ),
        (
            "Revizyon No",
            extraction.revision_number if getattr(extraction, "revision_number", None) else "-",
        ),
        ("Barut Lot No", extraction.gunpowder_lot_no or "-"),
        ("Kapsül Lot No", extraction.primer_lot_no or "-"),
        (
            "Ortam Sıcaklığı (°C)",
            extraction.ambient_temperature_c if extraction.ambient_temperature_c is not None else "-",
        ),
        (
            "Ortam Nemi (%)",
            extraction.ambient_humidity_percent if extraction.ambient_humidity_percent is not None else "-",
        ),
        ("Operatör Notları", extraction.operator_notes or "-"),
    ]
    header_df = pd.DataFrame(header_rows, columns=["Alan", "Değer"])
    rows_df = pd.DataFrame(extraction.table_rows) if extraction.table_rows else pd.DataFrame()

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        header_df.to_excel(writer, sheet_name="Evrak Bilgileri", index=False)
        if not rows_df.empty:
            rows_df.to_excel(writer, sheet_name="Tablo Satırları", index=False)
        if extraction.confidence_warnings:
            pd.DataFrame({"Uyarılar": extraction.confidence_warnings}).to_excel(
                writer, sheet_name="Uyarılar", index=False
            )
    buffer.seek(0)
    return buffer.getvalue()


def export_lots_to_excel(
    db: Session,
    *,
    user: User,
    caliber: CaliberEnum | None = None,
    status: LotStatus | None = None,
    machine_no: str | None = None,
    shift: ShiftEnum | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[bytes, str]:
    """Filtrelenmiş (tarih/kalibre/makine vb.) lot listesini `.xlsx` olarak
    döner (bayt dizisi, dosya adı) ve işlemi `excel_logs`'a kaydeder."""
    lots = lot_service.list_production_lots(
        db,
        caliber=caliber,
        status=status,
        machine_no=machine_no,
        shift=shift,
        date_from=date_from,
        date_to=date_to,
        limit=10_000,
        offset=0,
    )

    records = [
        {
            "Lot Numarası": lot.lot_number,
            "Kalibre": lot.caliber.value,
            "Miktar": lot.quantity,
            "Fire/Iskarta Adedi": lot.defect_quantity,
            "Fire Oranı (%)": (
                round(lot.defect_quantity / lot.quantity * 100, 2) if lot.quantity else 0.0
            ),
            "Revizyon No": lot.revision_number,
            "Üretim Tarihi": lot.production_date.isoformat(),
            "Makine No": lot.machine_no,
            "Vardiya": lot.shift.value,
            "Durum": lot.status.value,
            "Kaynak": lot.source.value,
            "Barut Lot No": lot.gunpowder_lot_no or "",
            "Kapsül Lot No": lot.primer_lot_no or "",
            "Operatör": lot.operator.username if lot.operator else "",
            "Oluşturulma Zamanı": lot.created_at.isoformat(),
        }
        for lot in lots
    ]
    df = pd.DataFrame(records)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Lotlar", index=False)
    buffer.seek(0)
    content = buffer.getvalue()

    file_name = f"lot_export_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.xlsx"
    log_excel_operation(
        db,
        operation_type=ExcelOperationType.EXPORT,
        file_name=file_name,
        status=ExcelLogStatus.SUCCESS,
        row_count=len(records),
        error_message=None,
        user=user,
    )
    return content, file_name


def _row_value(row: pd.Series, key: str) -> str | None:
    value = row.get(key)
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text or None


def import_lots_from_excel(
    db: Session, *, file_bytes: bytes, file_name: str, user: User
) -> ExcelImportResult:
    """Toplu üretim/test Excel dosyasındaki satırları `production_lots`
    tablosuna aktarır.

    Zorunlu sütunlar: `caliber`, `machine_no`, `shift`, `quantity`,
    `production_date`. Opsiyonel sütunlar: `lot_number` (boşsa otomatik
    üretilir), `status` (boşsa `URETIMDE`), `defect_quantity` (boşsa 0),
    `revision_number` (boşsa 1). Her satır bağımsız bir
    SAVEPOINT içinde işlenir; bir satırdaki hata yalnızca o satırı etkiler,
    önceki başarılı satırları geri almaz (kısmi başarı / partial success).
    """
    try:
        df = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
    except Exception as exc:  # pragma: no cover - bozuk/okunamayan dosya
        message = f"Dosya okunamadı: {exc}"
        log_excel_operation(
            db,
            operation_type=ExcelOperationType.IMPORT,
            file_name=file_name,
            status=ExcelLogStatus.FAILED,
            row_count=0,
            error_message=message,
            user=user,
        )
        return ExcelImportResult(
            total_rows=0,
            success_count=0,
            failed_count=0,
            created_lot_numbers=[],
            errors=[ExcelImportError(row=0, message=message)],
        )

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing_columns = REQUIRED_IMPORT_COLUMNS - set(df.columns)
    if missing_columns:
        message = f"Eksik zorunlu sütun(lar): {', '.join(sorted(missing_columns))}"
        log_excel_operation(
            db,
            operation_type=ExcelOperationType.IMPORT,
            file_name=file_name,
            status=ExcelLogStatus.FAILED,
            row_count=0,
            error_message=message,
            user=user,
        )
        return ExcelImportResult(
            total_rows=0,
            success_count=0,
            failed_count=0,
            created_lot_numbers=[],
            errors=[ExcelImportError(row=0, message=message)],
        )

    created_lot_numbers: list[str] = []
    errors: list[ExcelImportError] = []

    for idx, row in df.iterrows():
        excel_row_no = int(idx) + 2  # 1. satır başlık; pandas 0-indexli
        try:
            with db.begin_nested():
                caliber_value = _row_value(row, "caliber")
                shift_value = _row_value(row, "shift")
                machine_no = _row_value(row, "machine_no")
                quantity_value = row.get("quantity")
                production_date_value = row.get("production_date")

                if not caliber_value:
                    raise ValueError("'caliber' alanı boş olamaz")
                if not shift_value:
                    raise ValueError("'shift' alanı boş olamaz")
                if not machine_no:
                    raise ValueError("'machine_no' alanı boş olamaz")
                if production_date_value is None or (
                    isinstance(production_date_value, float) and pd.isna(production_date_value)
                ):
                    raise ValueError("'production_date' alanı boş olamaz")

                caliber = CaliberEnum(caliber_value)
                shift = ShiftEnum(shift_value)
                quantity = int(quantity_value)
                defect_quantity_value = row.get("defect_quantity")
                defect_quantity = (
                    int(defect_quantity_value)
                    if defect_quantity_value is not None and not pd.isna(defect_quantity_value)
                    else 0
                )
                revision_number_value = row.get("revision_number")
                revision_number = (
                    int(revision_number_value)
                    if revision_number_value is not None and not pd.isna(revision_number_value)
                    else 1
                )
                production_date = (
                    production_date_value.date()
                    if hasattr(production_date_value, "date")
                    else pd.to_datetime(production_date_value).date()
                )

                lot_number_value = _row_value(row, "lot_number")
                lot_number = lot_number_value or lot_service.generate_lot_number(
                    db,
                    machine_no=machine_no,
                    shift=shift,
                    production_date=production_date,
                    revision_number=revision_number,
                )

                status_value = _row_value(row, "status")
                lot_status = LotStatus(status_value) if status_value else LotStatus.URETIMDE

                lot = ProductionLot(
                    lot_number=lot_number,
                    caliber=caliber,
                    quantity=quantity,
                    defect_quantity=defect_quantity,
                    revision_number=revision_number,
                    production_date=production_date,
                    machine_no=machine_no,
                    shift=shift,
                    status=lot_status,
                    operator_id=user.id,
                    source=LotSource.EXCEL_IMPORT,
                )
                db.add(lot)
                db.flush()

            created_lot_numbers.append(lot_number)
        except Exception as exc:
            errors.append(ExcelImportError(row=excel_row_no, message=str(exc)))
            continue

    total_rows = len(df)
    success_count = len(created_lot_numbers)
    failed_count = len(errors)
    overall_status = (
        ExcelLogStatus.SUCCESS
        if failed_count == 0
        else ExcelLogStatus.PARTIAL
        if success_count > 0
        else ExcelLogStatus.FAILED
    )
    log_excel_operation(
        db,
        operation_type=ExcelOperationType.IMPORT,
        file_name=file_name,
        status=overall_status,
        row_count=total_rows,
        error_message="; ".join(f"Satır {e.row}: {e.message}" for e in errors) or None,
        user=user,
    )

    return ExcelImportResult(
        total_rows=total_rows,
        success_count=success_count,
        failed_count=failed_count,
        created_lot_numbers=created_lot_numbers,
        errors=errors,
    )
