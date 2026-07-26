"""AI destekli fotoğraftan tablo ve el yazısı okuma motoru.

Operatörlerin gün sonunda elle doldurduğu "dolum/duruş kağıdı" formlarının
fotoğrafını (JPG/PNG) veya PDF'ini alıp GPT-4o Vision ya da Google Gemini
gibi bir görsel dil modeline göndererek yapılandırılmış (JSON) veri olarak
ayrıştırır: makine no, vardiya, tarih, kalibre, miktar, barut/kapsül lot
numaraları, ortam sıcaklık/nem değerleri, operatör duruş notları ve
belgedeki tüm tablo satırları.

Sağlayıcı (provider) soyutlaması:
    `OCRProvider` protokolü tek bir `extract(...)` metodu tanımlar ve ham
    (string) JSON döner. Böylece:
    - Gerçek ortamda `.env` içindeki `OCR_PROVIDER` ayarına göre
      `OpenAIVisionProvider` (GPT-4o) veya `GeminiVisionProvider` kullanılır.
    - Testlerde ağ çağrısı yapmadan, FastAPI `dependency_overrides` ile
      sahte (fake) bir provider enjekte edilebilir.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import date
from typing import Any, Protocol

from fastapi import HTTPException, status

from app.core.config import settings
from app.models.production_lot import CaliberEnum, ShiftEnum
from app.schemas.ocr import DocumentExtractionResult


class OCRExtractionError(Exception):
    """AI sağlayıcısından geçerli/ayrıştırılabilir bir sonuç alınamadığında
    fırlatılır."""


class OCRProvider(Protocol):
    """Görsel dil modeli (vision) sağlayıcıları için ortak arayüz."""

    def extract(self, *, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        """Görseli ve prompt'u modele gönderip ham JSON metnini (string) döner."""
        ...


class OpenAIVisionProvider:
    """OpenAI GPT-4o (Vision) tabanlı OCR sağlayıcısı."""

    def __init__(self, api_key: str, model: str = "gpt-4o") -> None:
        self._api_key = api_key
        self._model = model

    def extract(self, *, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        from openai import OpenAI  # gecikmeli import: paket sadece gerçekten çağrılınca yüklenir

        client = OpenAI(api_key=self._api_key)
        b64_image = base64.b64encode(image_bytes).decode("utf-8")
        response = client.chat.completions.create(
            model=self._model,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{b64_image}"},
                        },
                    ],
                }
            ],
        )
        return response.choices[0].message.content or "{}"


_GEMINI_REST_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
_GEMINI_REST_TIMEOUT_SECONDS = 90


class GeminiVisionProvider:
    """Google Gemini (Vision) tabanlı OCR sağlayıcısı.

    Bilinçli tasarım kararı: `google-generativeai` SDK'sı (gRPC tabanlı)
    yerine Gemini REST API'sine (`generativelanguage.googleapis.com`)
    doğrudan `requests` ile HTTP POST isteği atılır. SDK'nın gRPC istemcisi
    bazı barındırma (hosting) bölgelerinden (örn. Render'ın bazı bölge
    sunucuları) `google.api_core.exceptions.FailedPrecondition: 400 User
    location is not supported for the API use` hatası veriyordu; REST
    API'ye geçmek bu gRPC/SDK kaynaklı bölge kısıtlamasını tamamen ortadan
    kaldırır (REST API, standart HTTPS istekleri olarak farklı bölge
    kontrollerine tabidir ve SDK'nın gRPC istemcisindeki bölge tespiti bu
    yolla devre dışı kalır).
    """

    def __init__(self, api_key: str, model: str = "gemini-flash-latest") -> None:
        self._api_key = api_key
        self._model = model

    def extract(self, *, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        import requests

        url = f"{_GEMINI_REST_BASE_URL}/{self._model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": base64.b64encode(image_bytes).decode("utf-8"),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {"response_mime_type": "application/json"},
        }

        try:
            response = requests.post(
                url,
                params={"key": self._api_key},
                json=payload,
                timeout=_GEMINI_REST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise OCRExtractionError(
                f"Gemini REST API'sine istek gönderilemedi: {exc}"
            ) from exc

        if response.status_code != 200:
            # Google, hata gövdesini genellikle {"error": {"message": ...}} olarak döner.
            detail = response.text
            try:
                detail = response.json().get("error", {}).get("message", detail)
            except (ValueError, AttributeError):
                pass
            raise OCRExtractionError(
                f"Gemini REST API hata döndürdü (HTTP {response.status_code}): {detail}"
            )

        return self._parse_response_text(response)

    @staticmethod
    def _parse_response_text(response: "requests.Response") -> str:
        try:
            data = response.json()
        except ValueError as exc:
            raise OCRExtractionError(
                f"Gemini REST API yanıtı geçerli bir JSON değil: {exc}"
            ) from exc

        candidates = data.get("candidates") or []
        if not candidates:
            block_reason = (data.get("promptFeedback") or {}).get("blockReason")
            reason_note = f" (blockReason: {block_reason})" if block_reason else ""
            raise OCRExtractionError(
                f"Gemini REST API yanıtında 'candidates' bulunamadı{reason_note}."
            )

        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        return text or "{}"


def get_ocr_provider() -> OCRProvider:
    """`.env` ayarlarına (`OCR_PROVIDER`) göre uygun AI sağlayıcısını döner.

    FastAPI dependency olarak kullanılır; testlerde
    `app.dependency_overrides[get_ocr_provider]` ile sahte bir provider'a
    kolayca değiştirilebilir. Gerekli API anahtarı tanımlı değilse 503
    döner (kod çökmez, anlaşılır bir hata mesajı verir).
    """
    provider_name = (settings.OCR_PROVIDER or "openai").lower()

    if provider_name == "gemini":
        if not settings.GEMINI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GEMINI_API_KEY tanımlı değil. Lütfen .env dosyasını kontrol edin.",
            )
        return GeminiVisionProvider(
            api_key=settings.GEMINI_API_KEY, model=settings.OCR_MODEL or "gemini-flash-latest"
        )

    if not settings.OPENAI_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OPENAI_API_KEY tanımlı değil. Lütfen .env dosyasını kontrol edin.",
        )
    return OpenAIVisionProvider(api_key=settings.OPENAI_API_KEY, model=settings.OCR_MODEL or "gpt-4o")


_EXTRACTION_PROMPT = """\
Sen bir mühimmat (mermi) fabrikasında kullanılan, el yazısıyla doldurulmuş
"Dolum/Duruş Kağıdı" formlarını okuyan uzman bir belge analiz asistanısın.

Sana verilen fotoğraftaki/PDF'teki belgeyi dikkatlice incele ve aşağıdaki
bilgileri EKSİKSİZ biçimde, SADECE geçerli bir JSON nesnesi olarak döndür.
El yazısı rakam ve harfleri en olası okumaya göre yorumla; emin olamadığın
alanlar için `confidence_warnings` listesine kısa bir açıklama ekle.

Beklenen JSON şeması:
{
  "machine_no": "<makine numarası, örn. 'M-12' ya da sadece '12'>",
  "shift": "<vardiya: 'Sabah' veya 'Akşam'>",
  "production_date": "<üretim tarihi, YYYY-MM-DD formatında>",
  "caliber": "<kalibre, örn. '9x19mm'>",
  "quantity": <üretilen/işlenen toplam miktar, tam sayı>,
  "defect_quantity": <fire/ıskarta (hatalı) adedi, tam sayı>,
  "revision_number": <belgede "Revizyon No" / "Rev No" / "Rev-XX" olarak belirtilmişse sayısal karşılığı (örn. "Rev-02" -> 2), yoksa null>,
  "gunpowder_lot_no": "<barut lot numarası>",
  "primer_lot_no": "<kapsül (mühimmat kapsülü) lot numarası>",
  "ambient_temperature_c": <ortam sıcaklığı, santigrat derece, ondalıklı sayı>,
  "ambient_humidity_percent": <ortam bağıl nemi, yüzde, ondalıklı sayı>,
  "operator_notes": "<operatör tarafından yazılan duruş/arıza/gözlem notları>",
  "table_rows": [
    { "<sütun_başlığı_1>": "<değer>", "<sütun_başlığı_2>": "<değer>" }
  ],
  "confidence_warnings": ["<belirsiz veya okunaksız alanlar hakkında kısa notlar>"]
}

Kurallar:
- Formdaki TÜM tablo satırlarını, sütun başlıklarını olduğu gibi anahtar
  olarak kullanarak `table_rows` içine ekle (şablon değişebilir; gördüğün
  sütunları birebir kullan).
- Hiçbir alanı uydurma; bilgi formda yoksa veya okunamıyorsa `null` bırak
  ve `confidence_warnings` içine not düş.
- Yanıtında JSON dışında hiçbir metin (açıklama, markdown vb.) olmasın.
"""


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _safe_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _safe_revision_number(value: Any) -> int | None:
    """`revision_number` alanını esnek biçimde ayrıştırır: hem düz sayı
    (2), hem de "Rev-02", "Rev 2", "Revizyon: 3" gibi metinsel biçimleri
    kabul eder (yalnızca içindeki rakamları alır)."""
    if value is None or value == "":
        return None
    number = _safe_int(value)
    if number is not None:
        return number

    digits = re.findall(r"\d+", str(value))
    if not digits:
        return None
    try:
        return int(digits[0])
    except ValueError:
        return None


def _safe_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_date_safe(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    import pandas as pd

    # Önce ISO/varsayılan formatı (YYYY-MM-DD) dener, olmazsa gün-öncelikli
    # (DD.MM.YYYY gibi) formatlara geri düşer.
    for dayfirst in (False, True):
        try:
            return pd.to_datetime(value, dayfirst=dayfirst).date()
        except Exception:
            continue
    return None


def _normalize(text: str) -> str:
    return text.strip().lower().replace(" ", "")


_SHIFT_ALIASES: dict[str, ShiftEnum] = {
    _normalize(k): v
    for k, v in {
        "x": ShiftEnum.SABAH,
        "sabah": ShiftEnum.SABAH,
        "gunduz": ShiftEnum.SABAH,
        "gündüz": ShiftEnum.SABAH,
        "morning": ShiftEnum.SABAH,
        "y": ShiftEnum.AKSAM,
        "aksam": ShiftEnum.AKSAM,
        "akşam": ShiftEnum.AKSAM,
        "evening": ShiftEnum.AKSAM,
        "night": ShiftEnum.AKSAM,
    }.items()
}


def _normalize_shift(text: str | None) -> ShiftEnum | None:
    if not text:
        return None
    return _SHIFT_ALIASES.get(_normalize(text))


_CALIBER_ALIASES: dict[str, CaliberEnum] = {
    _normalize(k): v
    for k, v in {
        "9x19mm": CaliberEnum.CAL_9X19,
        "9x19": CaliberEnum.CAL_9X19,
        "9mm": CaliberEnum.CAL_9X19,
        "7.62x39mm": CaliberEnum.CAL_7_62X39,
        "7.62x39": CaliberEnum.CAL_7_62X39,
        "7.62x51mm": CaliberEnum.CAL_7_62X51,
        "7.62x51": CaliberEnum.CAL_7_62X51,
        "5.56x45mm": CaliberEnum.CAL_5_56X45,
        "5.56x45": CaliberEnum.CAL_5_56X45,
        "12.7x99mm": CaliberEnum.CAL_12_7X99,
        "12.7x99": CaliberEnum.CAL_12_7X99,
        "12gauge": CaliberEnum.CAL_12_GAUGE,
        "12_gauge": CaliberEnum.CAL_12_GAUGE,
    }.items()
}


def _normalize_caliber(text: str | None) -> CaliberEnum | None:
    if not text:
        return None
    key = _normalize(text)
    for member in CaliberEnum:
        if _normalize(member.value) == key:
            return member
    return _CALIBER_ALIASES.get(key)


def extract_document_data(
    *, image_bytes: bytes, mime_type: str, provider: OCRProvider
) -> DocumentExtractionResult:
    """Belge fotoğrafını/PDF'ini verilen AI sağlayıcısına gönderip
    yapılandırılmış bir `DocumentExtractionResult` döner.

    AI'ın döndürdüğü değerler her zaman güvenilir olmayabileceğinden
    (el yazısı, bozuk JSON, beklenmedik format), her alan savunmacı
    (defensive) biçimde ayrıştırılır: sorunlu bir alan tüm isteği
    başarısız kılmaz, `None` bırakılıp `confidence_warnings` içine not
    düşülür.
    """
    raw_text = provider.extract(image_bytes=image_bytes, mime_type=mime_type, prompt=_EXTRACTION_PROMPT)
    try:
        raw_data: dict[str, Any] = json.loads(raw_text)
        if not isinstance(raw_data, dict):
            raise ValueError("AI yanıtı bir JSON nesnesi (object) değil.")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise OCRExtractionError(f"AI yanıtı geçerli bir JSON olarak ayrıştırılamadı: {exc}") from exc

    warnings: list[str] = [str(w) for w in (raw_data.get("confidence_warnings") or [])]

    shift_raw = _clean_str(raw_data.get("shift"))
    shift = _normalize_shift(shift_raw)
    if shift_raw and shift is None:
        warnings.append(f"Vardiya bilgisi tanınamadı: '{shift_raw}'")

    caliber_raw = _clean_str(raw_data.get("caliber"))
    caliber = _normalize_caliber(caliber_raw)
    if caliber_raw and caliber is None:
        warnings.append(f"Kalibre bilgisi tanınamadı: '{caliber_raw}'")

    production_date_raw = raw_data.get("production_date")
    production_date = _parse_date_safe(production_date_raw)
    if production_date_raw and production_date is None:
        warnings.append(f"Üretim tarihi ayrıştırılamadı: '{production_date_raw}'")

    quantity_raw = raw_data.get("quantity")
    quantity = _safe_int(quantity_raw)
    if quantity_raw is not None and quantity_raw != "" and quantity is None:
        warnings.append(f"Miktar sayıya çevrilemedi: '{quantity_raw}'")

    defect_quantity_raw = raw_data.get("defect_quantity")
    defect_quantity = _safe_int(defect_quantity_raw)
    if defect_quantity_raw is not None and defect_quantity_raw != "" and defect_quantity is None:
        warnings.append(f"Fire/ıskarta adedi sayıya çevrilemedi: '{defect_quantity_raw}'")

    revision_number_raw = raw_data.get("revision_number")
    revision_number = _safe_revision_number(revision_number_raw)
    if revision_number_raw is not None and revision_number_raw != "" and revision_number is None:
        warnings.append(f"Revizyon no sayıya çevrilemedi: '{revision_number_raw}'")

    table_rows = raw_data.get("table_rows")
    if not isinstance(table_rows, list):
        table_rows = []

    return DocumentExtractionResult(
        machine_no=_clean_str(raw_data.get("machine_no")),
        shift_raw=shift_raw,
        shift=shift,
        production_date=production_date,
        caliber_raw=caliber_raw,
        caliber=caliber,
        quantity=quantity,
        defect_quantity=defect_quantity,
        revision_number=revision_number,
        gunpowder_lot_no=_clean_str(raw_data.get("gunpowder_lot_no")),
        primer_lot_no=_clean_str(raw_data.get("primer_lot_no")),
        ambient_temperature_c=_safe_float(raw_data.get("ambient_temperature_c")),
        ambient_humidity_percent=_safe_float(raw_data.get("ambient_humidity_percent")),
        operator_notes=_clean_str(raw_data.get("operator_notes")),
        table_rows=[row for row in table_rows if isinstance(row, dict)],
        confidence_warnings=warnings,
        raw_ai_response=raw_data,
    )
