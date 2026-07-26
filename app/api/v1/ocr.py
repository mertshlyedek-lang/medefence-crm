"""AI destekli evrak (dolum/duruş kağıdı) okuma endpoint'leri.

Mobil/tablet kullanımı için üç adımlı akış:
    1. `POST /extract`          : Fotoğrafı AI ile tara, sonucu döner (DB'ye
                                   henüz hiçbir şey yazılmaz).
    2. (İstemci tarafı)         : Kullanıcı çıkarılan veriyi tabloda
                                   inceler/düzenler (Revizyon No dahil).
    3. `POST /finalize`         : İncelenip onaylanan/düzenlenen veriden lot
                                   ve indirilebilir Excel oluşturur.

Geriye dönük uyumluluk için `POST /process-document` (tara + doğrudan
lot/Excel oluştur, tek adımda) de korunur; iç mantığı `/finalize` ile
paylaşılır.
"""
import base64

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_lot_operator
from app.db.session import get_db
from app.models.excel_log import ExcelLogStatus, ExcelOperationType
from app.models.production_lot import CaliberEnum, LotSource, ShiftEnum
from app.models.user import User
from app.schemas.ocr import DocumentExtractionResult, OCRFinalizeRequest, OCRProcessResult
from app.services import excel_service, lot_service, ocr_service
from app.services.lot_service import InvalidMachineNoError
from app.services.ocr_service import OCRExtractionError, OCRProvider, get_ocr_provider

router = APIRouter()

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "application/pdf"}


def _read_and_validate_upload(file: UploadFile) -> bytes:
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Desteklenmeyen dosya tipi: {file.content_type}. Kabul edilen: JPG, PNG, PDF.",
        )
    image_bytes = file.file.read()
    if not image_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Yüklenen dosya boş.")
    return image_bytes


def _finalize_lot_and_excel(
    db: Session,
    *,
    extraction: DocumentExtractionResult,
    machine_no: str,
    shift: ShiftEnum,
    caliber: CaliberEnum,
    quantity: int,
    defect_quantity: int,
    revision_number: int,
    current_user: User,
) -> OCRProcessResult:
    """Onaylanan/düzenlenen veriden bir `ProductionLot` ve buna eşlik eden
    indirilebilir Excel dosyasını oluşturur. `/process-document` (tek adım)
    ve `/finalize` (3 adımlı akışın son adımı) tarafından ortak kullanılır."""
    try:
        lot = lot_service.create_production_lot(
            db,
            caliber=caliber,
            machine_no=machine_no,
            shift=shift,
            quantity=quantity,
            operator=current_user,
            source=LotSource.OCR,
            defect_quantity=defect_quantity,
            revision_number=revision_number,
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


@router.post(
    "/extract",
    response_model=DocumentExtractionResult,
    summary="Adım 1: Evrak fotoğrafını AI ile tarar, sonucu döner (henüz lot/Excel oluşturmaz)",
)
def extract_document(
    file: UploadFile = File(..., description="JPG/PNG/PDF evrak fotoğrafı"),
    current_user: User = Depends(require_lot_operator),
    provider: OCRProvider = Depends(get_ocr_provider),
) -> DocumentExtractionResult:
    """Mobil akışın 1. adımı: kullanıcı fotoğrafı çeker/seçer, bu endpoint
    yalnızca AI ile okuyup yapılandırılmış veriyi döner. Kullanıcı bu veriyi
    (Adım 2'de) inceleyip düzenledikten sonra `/finalize` ile kaydeder."""
    image_bytes = _read_and_validate_upload(file)
    try:
        return ocr_service.extract_document_data(
            image_bytes=image_bytes, mime_type=file.content_type, provider=provider
        )
    except OCRExtractionError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post(
    "/finalize",
    response_model=OCRProcessResult,
    status_code=status.HTTP_201_CREATED,
    summary="Adım 3: İncelenip (gerekirse düzenlenen) OCR verisinden lot + Excel oluşturur",
)
def finalize_document(
    payload: OCRFinalizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lot_operator),
) -> OCRProcessResult:
    """Mobil akışın 3. adımı: Adım 2'de kullanıcının tabloda kontrol edip
    gerekirse düzenlediği (Revizyon No dahil) veriyi alır, kalıcı bir
    `ProductionLot` kaydı ve indirilebilir bir Excel dosyası üretir."""
    return _finalize_lot_and_excel(
        db,
        extraction=payload,
        machine_no=payload.machine_no,
        shift=payload.shift,
        caliber=payload.caliber,
        quantity=payload.quantity,
        defect_quantity=payload.defect_quantity or 0,
        revision_number=payload.revision_number,
        current_user=current_user,
    )


@router.post(
    "/process-document",
    response_model=OCRProcessResult,
    status_code=status.HTTP_201_CREATED,
    summary="(Tek adım) Dolum/duruş kağıdı fotoğrafını AI ile okuyup anında lot + Excel oluşturur",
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
    revision_number_override: int | None = Form(
        default=None,
        ge=1,
        le=99,
        description="Revizyon No / Revizyon Sayısı; AI okuyamazsa veya belirtilmemişse elle girilir (varsayılan 1)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lot_operator),
    provider: OCRProvider = Depends(get_ocr_provider),
) -> OCRProcessResult:
    """Sadece Admin, Merkez veya Fabrika rolündeki kullanıcılar evrak
    yükleyip lot oluşturabilir (Depo rolü üretim başlatamaz).

    Not: Mobil/tablet arayüzü artık ara inceleme adımı sunan `/extract` +
    `/finalize` ikilisini kullanır; bu endpoint geriye dönük uyumluluk ve
    programatik/toplu entegrasyonlar için korunmuştur."""
    image_bytes = _read_and_validate_upload(file)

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
    revision_number = (
        revision_number_override
        if revision_number_override is not None
        else (extraction.revision_number or 1)
    )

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

    return _finalize_lot_and_excel(
        db,
        extraction=extraction,
        machine_no=machine_no,
        shift=shift,
        caliber=caliber,
        quantity=quantity,
        defect_quantity=extraction.defect_quantity or 0,
        revision_number=revision_number,
        current_user=current_user,
    )
