"""AI destekli evrak okuma (OCR) endpoint testleri.

Gerçek GPT-4o / Gemini API çağrısı yapılmaz; `get_ocr_provider` FastAPI
dependency'si, testler için ağ erişimi gerektirmeyen sahte (fake) bir
sağlayıcıyla değiştirilir (`app.dependency_overrides`).
"""
import base64
import io
import json

import pandas as pd
import pytest

from app.main import app
from app.models.production_lot import ProductionLot
from app.models.user import UserRole
from app.services.ocr_service import OCRExtractionError, get_ocr_provider
from tests.conftest import auth_headers, make_user

_SAMPLE_JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"0" * 32  # gerçekçi olmayan ama boş olmayan JPEG başlığı


class _FakeOCRProvider:
    def __init__(self, response_payload: dict | None = None, raw_text: str | None = None):
        self._raw_text = raw_text if raw_text is not None else json.dumps(response_payload or {})

    def extract(self, *, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        return self._raw_text


_FULL_EXTRACTION_PAYLOAD = {
    "machine_no": "M-21",
    "shift": "Akşam",
    "production_date": "2026-07-22",
    "caliber": "9x19mm",
    "quantity": 4500,
    "gunpowder_lot_no": "BRT-2026-0045",
    "primer_lot_no": "KPS-2026-0012",
    "ambient_temperature_c": 24.5,
    "ambient_humidity_percent": 46.2,
    "operator_notes": "Makine 14:20-14:35 arası bakım nedeniyle durdu.",
    "table_rows": [
        {"Saat": "08:00", "Adet": 500, "Açıklama": "Normal üretim"},
        {"Saat": "09:00", "Adet": 480, "Açıklama": "Normal üretim"},
    ],
    "confidence_warnings": [],
}


@pytest.fixture()
def override_ocr_provider():
    """Testler bitince dependency override'ı temizleyen yardımcı fixture."""

    def _apply(provider):
        app.dependency_overrides[get_ocr_provider] = lambda: provider

    yield _apply
    app.dependency_overrides.pop(get_ocr_provider, None)


def test_process_document_creates_lot_and_excel(client, db_session, override_ocr_provider):
    override_ocr_provider(_FakeOCRProvider(_FULL_EXTRACTION_PAYLOAD))
    operator = make_user(db_session, username="fabrika_ocr1", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/process-document",
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()

    lot = body["lot"]
    assert lot["machine_no"] == "M-21"
    assert lot["shift"] == "Y"
    assert lot["caliber"] == "9x19mm"
    assert lot["quantity"] == 4500
    assert lot["source"] == "ocr"
    assert lot["gunpowder_lot_no"] == "BRT-2026-0045"
    assert lot["primer_lot_no"] == "KPS-2026-0012"
    assert lot["ambient_temperature_c"] == pytest.approx(24.5)
    assert lot["ambient_humidity_percent"] == pytest.approx(46.2)
    assert "bakım" in lot["operator_notes"]

    extraction = body["extraction"]
    assert extraction["shift_raw"] == "Akşam"
    assert extraction["table_rows"] == _FULL_EXTRACTION_PAYLOAD["table_rows"]

    assert body["excel_file_name"] == f"{lot['lot_number']}_evrak.xlsx"
    excel_bytes = base64.b64decode(body["excel_file_base64"])
    assert excel_bytes[:2] == b"PK"  # xlsx dosyaları ZIP tabanlıdır

    df = pd.read_excel(io.BytesIO(excel_bytes), sheet_name="Evrak Bilgileri", engine="openpyxl")
    assert (df["Alan"] == "Barut Lot No").any()

    db_lot = db_session.query(ProductionLot).filter_by(lot_number=lot["lot_number"]).one()
    assert db_lot.gunpowder_lot_no == "BRT-2026-0045"


def test_process_document_rejects_unsupported_content_type(client, db_session, override_ocr_provider):
    override_ocr_provider(_FakeOCRProvider(_FULL_EXTRACTION_PAYLOAD))
    operator = make_user(db_session, username="fabrika_ocr2", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/process-document",
        files={"file": ("form.txt", b"hello", "text/plain")},
        headers=auth_headers(operator),
    )
    assert response.status_code == 415


def test_process_document_missing_critical_fields_returns_422(client, db_session, override_ocr_provider):
    override_ocr_provider(_FakeOCRProvider({"operator_notes": "sadece not var"}))
    operator = make_user(db_session, username="fabrika_ocr3", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/process-document",
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )
    assert response.status_code == 422


def test_process_document_uses_overrides_when_ai_fields_missing(client, db_session, override_ocr_provider):
    override_ocr_provider(_FakeOCRProvider({"operator_notes": "AI makine no okuyamadı"}))
    operator = make_user(db_session, username="fabrika_ocr4", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/process-document",
        data={
            "machine_no_override": "M-99",
            "shift_override": "X",
            "caliber_override": "9x19mm",
            "quantity_override": "10",
        },
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["lot"]["machine_no"] == "M-99"
    assert body["lot"]["shift"] == "X"
    assert body["lot"]["quantity"] == 10


def test_process_document_invalid_json_returns_502(client, db_session, override_ocr_provider):
    override_ocr_provider(_FakeOCRProvider(raw_text="bu bir json degil"))
    operator = make_user(db_session, username="fabrika_ocr5", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/process-document",
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )
    assert response.status_code == 502


def test_process_document_forbidden_for_depo_role(client, db_session, override_ocr_provider):
    override_ocr_provider(_FakeOCRProvider(_FULL_EXTRACTION_PAYLOAD))
    depo = make_user(db_session, username="depo_ocr1", role=UserRole.DEPO)

    response = client.post(
        "/api/v1/ocr/process-document",
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(depo),
    )
    assert response.status_code == 403


def test_extract_endpoint_returns_extraction_without_creating_lot(
    client, db_session, override_ocr_provider
):
    """Adım 1: `/ocr/extract` yalnızca AI ile okur, DB'ye hiçbir şey yazmaz
    (lot oluşturmaz, Excel üretmez)."""
    override_ocr_provider(_FakeOCRProvider(_FULL_EXTRACTION_PAYLOAD))
    operator = make_user(db_session, username="fabrika_extract1", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/extract",
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["machine_no"] == "M-21"
    assert body["shift"] == "Y"
    assert body["caliber"] == "9x19mm"
    assert body["quantity"] == 4500
    assert "lot" not in body

    assert db_session.query(ProductionLot).count() == 0


def test_extract_endpoint_parses_revision_number_from_text(client, db_session, override_ocr_provider):
    payload = dict(_FULL_EXTRACTION_PAYLOAD, revision_number="Rev-02")
    override_ocr_provider(_FakeOCRProvider(payload))
    operator = make_user(db_session, username="fabrika_extract2", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/extract",
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 200
    assert response.json()["revision_number"] == 2


def test_finalize_endpoint_creates_lot_and_excel_from_reviewed_data(client, db_session):
    """Adım 3: kullanıcı Adım 2'de düzenlediği veriyi (JSON) gönderir;
    `/ocr/finalize` bundan bir lot ve Excel üretir. Revizyon No verilirse
    hem lot kaydına hem de lot numarasına yansımalıdır."""
    operator = make_user(db_session, username="fabrika_finalize1", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/finalize",
        json={
            "machine_no": "M-40",
            "shift": "X",
            "caliber": "9x19mm",
            "quantity": 3000,
            "defect_quantity": 12,
            "revision_number": 2,
            "gunpowder_lot_no": "BRT-9",
            "primer_lot_no": "KPS-9",
            "ambient_temperature_c": 22.1,
            "ambient_humidity_percent": 40.0,
            "operator_notes": "Adım 2'de düzeltildi.",
            "table_rows": [{"Saat": "10:00", "Adet": 300}],
        },
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()
    lot = body["lot"]
    assert lot["machine_no"] == "M-40"
    assert lot["quantity"] == 3000
    assert lot["defect_quantity"] == 12
    assert lot["revision_number"] == 2
    assert lot["lot_number"].endswith("-R02")
    assert lot["source"] == "ocr"

    excel_bytes = base64.b64decode(body["excel_file_base64"])
    assert excel_bytes[:2] == b"PK"

    db_lot = db_session.query(ProductionLot).filter_by(lot_number=lot["lot_number"]).one()
    assert db_lot.revision_number == 2
    assert db_lot.defect_quantity == 12


def test_finalize_endpoint_requires_critical_fields(client, db_session):
    """`machine_no`/`shift`/`caliber`/`quantity` Pydantic seviyesinde
    zorunludur; eksikse 422 döner (AI okuyamadıysa kullanıcı Adım 2'de
    doldurmak zorundadır)."""
    operator = make_user(db_session, username="fabrika_finalize2", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/finalize",
        json={"quantity": 100},
        headers=auth_headers(operator),
    )

    assert response.status_code == 422


def test_finalize_endpoint_forbidden_for_depo_role(client, db_session):
    depo = make_user(db_session, username="depo_finalize1", role=UserRole.DEPO)

    response = client.post(
        "/api/v1/ocr/finalize",
        json={"machine_no": "M-41", "shift": "X", "caliber": "9x19mm", "quantity": 10},
        headers=auth_headers(depo),
    )

    assert response.status_code == 403


def test_process_document_respects_revision_number_override(client, db_session, override_ocr_provider):
    """Geriye dönük uyumlu tek adımlı akışta da revizyon no override edilebilmeli."""
    override_ocr_provider(_FakeOCRProvider(_FULL_EXTRACTION_PAYLOAD))
    operator = make_user(db_session, username="fabrika_ocr_rev", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/ocr/process-document",
        data={"revision_number_override": "3"},
        files={"file": ("form.jpg", _SAMPLE_JPEG_BYTES, "image/jpeg")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["lot"]["revision_number"] == 3
    assert body["lot"]["lot_number"].endswith("-R03")


def test_get_ocr_provider_returns_503_without_api_key(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "OCR_PROVIDER", "openai")

    with pytest.raises(Exception) as exc_info:
        get_ocr_provider()
    assert "503" in str(exc_info.value) or "OPENAI_API_KEY" in str(exc_info.value)
