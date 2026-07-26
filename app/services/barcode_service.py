"""Koli etiketi (barkod / QR) üretim servisi.

Tasarım netliği (Paletleme modülü ile ilişkisi):
    Sistem, saha çalışanının okuttuğu koli barkodunu DOĞRUDAN bir Lot
    Numarasıyla (örn. "1Y260723" veya "1Y260723-R02") eşleştirir — bkz.
    `pallet_service._resolve_lot_number_from_barcode`. Her koli için ayrı,
    benzersiz bir "koli kimliği"/QR kaydı YOKTUR. Bu nedenle bir lota ait
    tüm kolilerin etiketi BİREBİR AYNI barkod/QR görselidir (Lot
    Numarasını kodlar); N adet koli için aynı etiketten N kopya basılır.

    Bu modül, o etiketin görselini (PNG) üretir; kaç kopya basılacağı
    tamamen istemci (yazdırma arayüzü) tarafında belirlenir.
"""
from __future__ import annotations

import io


class UnsupportedBarcodeSymbologyError(ValueError):
    """Desteklenmeyen bir `symbology` (barkod türü) istendiğinde fırlatılır."""


def generate_lot_label_png(lot_number: str, *, symbology: str = "code128") -> bytes:
    """Verilen Lot Numarasını kodlayan bir etiket görseli (PNG bayt dizisi)
    üretir.

    - `symbology="code128"` (varsayılan): Fiziksel USB/Bluetooth el
      tipi barkod okuyucularıyla (klavye emülasyonu + otomatik Enter)
      uyumlu, alfasayısal Code128 çizgisel barkodu (barkodun altında okunur
      metin olarak Lot Numarası da basılır).
    - `symbology="qr"`: Tablet/telefon kamerasıyla okutmak için QR kod.
    """
    normalized = (symbology or "code128").strip().lower()
    if normalized == "qr":
        return _generate_qr_png(lot_number)
    if normalized == "code128":
        return _generate_code128_png(lot_number)
    raise UnsupportedBarcodeSymbologyError(
        f"Desteklenmeyen barkod türü: '{symbology}'. Geçerli değerler: 'code128', 'qr'."
    )


def _generate_code128_png(value: str) -> bytes:
    import barcode as barcode_lib
    from barcode.writer import ImageWriter

    code128 = barcode_lib.get("code128", value, writer=ImageWriter())
    buffer = io.BytesIO()
    code128.write(
        buffer,
        options={
            "write_text": True,
            "module_height": 12.0,
            "font_size": 9,
            "text_distance": 3,
            "quiet_zone": 4.0,
        },
    )
    return buffer.getvalue()


def _generate_qr_png(value: str) -> bytes:
    import qrcode

    image = qrcode.make(value)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
