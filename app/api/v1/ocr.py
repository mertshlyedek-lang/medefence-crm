"""AI destekli evrak (dolum/duruş kağıdı) okuma endpoint'i.

- `POST /process-document` : Evrak fotoğrafı/PDF yükleme, AI ile okuma ve
  anında hem bir `ProductionLot` kaydı hem de orijinal şablonla uyumlu bir
  Excel (.xlsx) dosyası oluşturma.
"""
import base64

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_lot_operator
from app.db.session import get_db
from app.models.excel_log import ExcelLogStatus, ExcelOperationType
from app.models.production_lot import CaliberEnum, LotSource, ShiftEnum
from app.models.user import User
from app.schemas.ocr import OCRProcessResult
from app.services import excel_service, lot_service, ocr_service
from app.services.lot_service import InvalidMachineNoError
from app.services.ocr_service import OCRExtractionError, OCRProvider, get_ocr_provider

router = APIRouter()

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "application/pdf"}


@router.post(
    "/process-document",
    response_model=OCRProcessResult,
    status_code=status.HTTP_201_CREATED,
    summary="Dolum/duruş kağıdı fotoğrafını AI ile okuyup anında lot + Excel oluşturur",
)
def process_document(
    file: UploadFile = File(..., description="JPG/PNG/PDF evrak fotoğrafı"),
    machine_no_override: str | None = Form(
        default=None, description="AI makine no'yu okuyamazsa elle belirtilir"
    ),
    shift_override: ShiftEnum | None = Form(
        default=None, description="AI vardiyayı okuyamazsa elle belirtilir"
    ),
    caliber_override: CaliberEnum | None = Form(
        default=None, description="AI kalibreyi okuyamazsa elle belirtilir"
    ),
    quantity_override: int | None = Form(
        default=None, description="AI miktarı okuyamazsa elle belirtilir"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lot_operator),
    provider: OCRProvider = Depends(get_ocr_provider),
) -> OCRProcessResult:
    """Sadece Admin, Merkez veya Fabrika rolündeki kullanıcılar evrak
    yükleyip lot oluşturabilir (Depo rolü üretim başlatamaz)."""
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Desteklenmeyen dosya tipi: {file.content_type}. Kabul edilen: JPG, PNG, PDF.",
        )

    image_bytes = file.file.read()
    if not image_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Yüklenen dosya boş.")

    try:
        extraction = ocr_service.extract_document_data(
            image_bytes=image_bytes, mime_type=file.content_type, provider=provider
        )
    except OCRExtractionError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    machine_no = machine_no_override or extraction.machine_no
    shift = shift_override or extraction.shift
    caliber = caliber_override or extraction.caliber
    quantity = quantity_override if quantity_override is not None else (extraction.quantity or 0)

    missing = [
        name
        for name, value in (("machine_no", machine_no), ("shift", shift), ("caliber", caliber))
        if not value
    ]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "AI evraktan şu alanları güvenilir biçimde okuyamadı: "
                f"{', '.join(missing)}. Lütfen ilgili form alanlarını (*_override) "
                "elle belirterek tekrar deneyin."
            ),
        )

    try:
        lot = lot_service.create_production_lot(
            db,
            caliber=caliber,
            machine_no=machine_no,
            shift=shift,
            quantity=quantity,
            operator=current_user,
            source=LotSource.OCR,
            defect_quantity=extraction.defect_quantity or 0,
            gunpowder_lot_no=extraction.gunpowder_lot_no,
            primer_lot_no=extraction.primer_lot_no,
            ambient_temperature_c=extraction.ambient_temperature_c,
            ambient_humidity_percent=extraction.ambient_humidity_percent,
            operator_notes=extraction.operator_notes,
        )
    except InvalidMachineNoError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    excel_bytes = excel_service.build_extraction_excel(extraction, lot_number=lot.lot_number)
    excel_file_name = f"{lot.lot_number}_evrak.xlsx"
    excel_service.log_excel_operation(
        db,
        operation_type=ExcelOperationType.EXPORT,
        file_name=excel_file_name,
        status=ExcelLogStatus.SUCCESS,
        row_count=1,
        error_message=None,
        user=current_user,
        production_lot_id=lot.id,
    )

    return OCRProcessResult(
        lot=lot,
        extraction=extraction,
        excel_file_name=excel_file_name,
        excel_file_base64=base64.b64encode(excel_bytes).decode("ascii"),
    )
