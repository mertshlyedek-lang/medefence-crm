"""Koli etiketi (barkod/QR) üretim endpoint'i testleri.

Tasarım: koli okutma mantığı barkodu doğrudan bir Lot Numarasıyla
eşleştirir (bkz. `pallet_service`); bu yüzden `/lots/{lot_number}/barcode`
her zaman o Lot Numarasını kodlayan tek bir görsel üretir — kaç koli
etiketi basılacağı istemci tarafında belirlenir.
"""
from app.models.user import UserRole
from tests.conftest import auth_headers, make_user


def _generate_lot(client, headers, **overrides):
    payload = {"caliber": "9x19mm", "machine_no": "M-70", "shift": "X", "quantity": 100}
    payload.update(overrides)
    response = client.post("/api/v1/lots/generate", json=payload, headers=headers)
    assert response.status_code == 201
    return response.json()["lot_number"]


def test_get_barcode_returns_png_image_by_default(client, db_session):
    fabrika = make_user(db_session, username="barcode_fabrika1", role=UserRole.FABRIKA)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    response = client.get(f"/api/v1/lots/{lot_number}/barcode", headers=auth_headers(fabrika))

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(response.content) > 100


def test_get_barcode_qr_format(client, db_session):
    fabrika = make_user(db_session, username="barcode_fabrika2", role=UserRole.FABRIKA)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    response = client.get(
        f"/api/v1/lots/{lot_number}/barcode?format=qr", headers=auth_headers(fabrika)
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_get_barcode_for_unknown_lot_returns_404(client, db_session):
    fabrika = make_user(db_session, username="barcode_fabrika3", role=UserRole.FABRIKA)

    response = client.get("/api/v1/lots/HICBIR-LOT-YOK/barcode", headers=auth_headers(fabrika))

    assert response.status_code == 404


def test_get_barcode_with_unsupported_format_returns_422(client, db_session):
    fabrika = make_user(db_session, username="barcode_fabrika4", role=UserRole.FABRIKA)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    response = client.get(
        f"/api/v1/lots/{lot_number}/barcode?format=pdf417", headers=auth_headers(fabrika)
    )

    assert response.status_code == 422


def test_barcode_encodes_lot_number_with_revision_suffix(client, db_session):
    """Revizyonlu lot numaraları (örn. '...-R02') da barkoda sorunsuz
    kodlanabilmeli — Code128 alfasayısal ve '-' karakterini destekler."""
    fabrika = make_user(db_session, username="barcode_fabrika5", role=UserRole.FABRIKA)
    lot_number = _generate_lot(client, auth_headers(fabrika), revision_number=2)
    assert lot_number.endswith("-R02")

    response = client.get(f"/api/v1/lots/{lot_number}/barcode", headers=auth_headers(fabrika))

    assert response.status_code == 200
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_any_authenticated_role_can_fetch_barcode(client, db_session):
    """Etiket yazdırma salt okunur bir işlemdir; tüm roller erişebilmeli."""
    fabrika = make_user(db_session, username="barcode_fabrika6", role=UserRole.FABRIKA)
    depo = make_user(db_session, username="barcode_depo1", role=UserRole.DEPO)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    response = client.get(f"/api/v1/lots/{lot_number}/barcode", headers=auth_headers(depo))

    assert response.status_code == 200
