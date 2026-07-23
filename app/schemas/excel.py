"""Excel import/export servisiyle ilgili Pydantic şemaları."""
from pydantic import BaseModel, Field


class ExcelImportError(BaseModel):
    """Toplu Excel içe aktarma sırasında tek bir satırda oluşan hata."""

    row: int = Field(description="Excel dosyasındaki satır numarası (başlık dahil)")
    message: str


class ExcelImportResult(BaseModel):
    """`POST /excel/import` yanıtı: toplam/başarılı/başarısız satır sayıları
    ve oluşturulan lot numaraları. Kısmi başarı (partial success) desteklenir:
    hatalı satırlar atlanır, geçerli satırlar veritabanına işlenir."""

    total_rows: int
    success_count: int
    failed_count: int
    created_lot_numbers: list[str]
    errors: list[ExcelImportError]
