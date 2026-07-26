"""`GeminiVisionProvider`'ın Gemini REST API'sine (google-generativeai SDK'sı
KULLANMADAN) doğrudan `requests` ile HTTP POST attığını doğrulayan testler.

Arka plan: `google-generativeai` SDK'sının gRPC istemcisi, bazı barındırma
bölgelerinden (örn. Render) `google.api_core.exceptions.FailedPrecondition:
400 User location is not supported for the API use` hatası veriyordu. REST
API'ye geçiş bu SDK/gRPC kaynaklı bölge kısıtlamasını ortadan kaldırır.

Bu testler gerçek bir ağ çağrısı yapmaz; `requests.post` mock'lanır.
"""
import json as json_module

import pytest
import requests

from app.services.ocr_service import GeminiVisionProvider, OCRExtractionError


class _FakeResponse:
    def __init__(self, *, status_code: int, json_data: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text or (json_module.dumps(json_data) if json_data is not None else "")

    def json(self):
        if self._json_data is None:
            raise ValueError("no JSON body")
        return self._json_data


def test_extract_calls_gemini_rest_endpoint_not_sdk(monkeypatch):
    """SDK (google.generativeai) hiç import edilmeden, doğrudan REST
    endpoint'ine POST atılmalı."""
    captured = {}

    def fake_post(url, params=None, json=None, timeout=None):
        captured["url"] = url
        captured["params"] = params
        captured["json"] = json
        captured["timeout"] = timeout
        return _FakeResponse(
            status_code=200,
            json_data={
                "candidates": [
                    {"content": {"parts": [{"text": '{"machine_no": "M-12"}'}]}}
                ]
            },
        )

    monkeypatch.setattr(requests, "post", fake_post)

    provider = GeminiVisionProvider(api_key="test-key", model="gemini-flash-latest")
    result = provider.extract(image_bytes=b"fake-image-bytes", mime_type="image/jpeg", prompt="oku")

    assert result == '{"machine_no": "M-12"}'
    assert captured["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
    )
    assert captured["params"] == {"key": "test-key"}
    assert captured["timeout"] is not None

    payload = captured["json"]
    part_texts = [p for p in payload["contents"][0]["parts"] if "text" in p]
    inline_parts = [p for p in payload["contents"][0]["parts"] if "inline_data" in p]
    assert part_texts[0]["text"] == "oku"
    assert inline_parts[0]["inline_data"]["mime_type"] == "image/jpeg"
    assert payload["generationConfig"] == {"response_mime_type": "application/json"}

    # google-generativeai SDK'sının bu süreçte hiç import edilmediğini
    # (gRPC istemcisinin devreye girmediğini) doğrula.
    import sys

    assert "google.generativeai" not in sys.modules


def test_extract_sends_base64_encoded_image(monkeypatch):
    import base64

    captured = {}

    def fake_post(url, params=None, json=None, timeout=None):
        captured["json"] = json
        return _FakeResponse(
            status_code=200,
            json_data={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]},
        )

    monkeypatch.setattr(requests, "post", fake_post)

    provider = GeminiVisionProvider(api_key="test-key")
    provider.extract(image_bytes=b"\xff\xd8\xff\xe0raw", mime_type="image/jpeg", prompt="x")

    inline_data = captured["json"]["contents"][0]["parts"][1]["inline_data"]["data"]
    assert base64.b64decode(inline_data) == b"\xff\xd8\xff\xe0raw"


def test_extract_raises_ocr_error_on_non_200_status(monkeypatch):
    """Render'da yaşanan '400 User location is not supported' gibi bir hata
    HTTP seviyesinde anlaşılır bir OCRExtractionError'a çevrilmeli."""

    def fake_post(url, params=None, json=None, timeout=None):
        return _FakeResponse(
            status_code=400,
            json_data={"error": {"message": "User location is not supported for the API use."}},
        )

    monkeypatch.setattr(requests, "post", fake_post)

    provider = GeminiVisionProvider(api_key="test-key")
    with pytest.raises(OCRExtractionError, match="User location is not supported"):
        provider.extract(image_bytes=b"x", mime_type="image/jpeg", prompt="p")


def test_extract_raises_ocr_error_on_network_failure(monkeypatch):
    def fake_post(url, params=None, json=None, timeout=None):
        raise requests.exceptions.ConnectionError("bağlantı koptu")

    monkeypatch.setattr(requests, "post", fake_post)

    provider = GeminiVisionProvider(api_key="test-key")
    with pytest.raises(OCRExtractionError, match="istek gönderilemedi"):
        provider.extract(image_bytes=b"x", mime_type="image/jpeg", prompt="p")


def test_extract_raises_ocr_error_when_no_candidates_returned(monkeypatch):
    """Örn. içerik güvenlik filtresine takıldığında Gemini 'candidates'
    döndürmeyebilir; bu durum sessizce None döndürmek yerine anlaşılır bir
    hataya çevrilmeli."""

    def fake_post(url, params=None, json=None, timeout=None):
        return _FakeResponse(
            status_code=200,
            json_data={"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}},
        )

    monkeypatch.setattr(requests, "post", fake_post)

    provider = GeminiVisionProvider(api_key="test-key")
    with pytest.raises(OCRExtractionError, match="SAFETY"):
        provider.extract(image_bytes=b"x", mime_type="image/jpeg", prompt="p")


def test_extract_raises_ocr_error_on_invalid_json_response(monkeypatch):
    def fake_post(url, params=None, json=None, timeout=None):
        return _FakeResponse(status_code=200, json_data=None, text="not json")

    monkeypatch.setattr(requests, "post", fake_post)

    provider = GeminiVisionProvider(api_key="test-key")
    with pytest.raises(OCRExtractionError):
        provider.extract(image_bytes=b"x", mime_type="image/jpeg", prompt="p")
