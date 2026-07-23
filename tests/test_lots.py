"""Otomatik lot üretim motoru ve izlenebilirlik endpoint testleri.

Lot numarası formatı: [MAKİNE_KODU][VARDİYA][GÜNLÜK_SIRA][YIL_SON_HANESİ][AY][GÜN]
örn. "12Y1260723" -> Makine kodu 12, Akşam (Y), 1. lot, 2026-07-23.
"""
from datetime import date

from app.models.user import UserRole
from tests.conftest import auth_headers, make_user

TODAY = date.today()
DATE_SUFFIX = f"{TODAY.year % 10}{TODAY.month:02d}{TODAY.day:02d}"


def test_generate_lot_returns_expected_number_format(client, db_session):
    operator = make_user(db_session, username="fabrika1", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-12", "shift": "Y", "quantity": 5000},
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["lot_number"] == f"12Y1{DATE_SUFFIX}"
    assert body["status"] == "uretimde"
    assert body["operator_id"] == str(operator.id)
    assert body["machine_no"] == "M-12"
    assert body["shift"] == "Y"
    assert body["quantity"] == 5000


def test_generate_lot_defaults_quantity_to_zero(client, db_session):
    operator = make_user(db_session, username="fabrika_defaultqty", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-01", "shift": "X"},
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    assert response.json()["quantity"] == 0


def test_lot_sequence_increments_per_machine_and_shift(client, db_session):
    operator = make_user(db_session, username="fabrika2", role=UserRole.FABRIKA)
    headers = auth_headers(operator)

    r1 = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "5.56x45mm", "machine_no": "M-3", "shift": "Y", "quantity": 100},
        headers=headers,
    )
    r2 = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "5.56x45mm", "machine_no": "M-3", "shift": "Y", "quantity": 100},
        headers=headers,
    )
    # Farklı bir vardiya -> bağımsız sayaç, tekrar 1'den başlar.
    r3 = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "5.56x45mm", "machine_no": "M-3", "shift": "X", "quantity": 100},
        headers=headers,
    )
    # Farklı bir makine -> bağımsız sayaç, tekrar 1'den başlar.
    r4 = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "5.56x45mm", "machine_no": "M-4", "shift": "Y", "quantity": 100},
        headers=headers,
    )

    assert r1.json()["lot_number"] == f"3Y1{DATE_SUFFIX}"
    assert r2.json()["lot_number"] == f"3Y2{DATE_SUFFIX}"
    assert r3.json()["lot_number"] == f"3X1{DATE_SUFFIX}"
    assert r4.json()["lot_number"] == f"4Y1{DATE_SUFFIX}"


def test_generate_lot_with_non_numeric_machine_no_returns_422(client, db_session):
    operator = make_user(db_session, username="fabrika_badmachine", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "MAKINE", "shift": "X", "quantity": 1},
        headers=auth_headers(operator),
    )

    assert response.status_code == 422


def test_generate_lot_forbidden_for_depo_role(client, db_session):
    depo_user = make_user(db_session, username="depo1", role=UserRole.DEPO)

    response = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-3", "shift": "X", "quantity": 10},
        headers=auth_headers(depo_user),
    )

    assert response.status_code == 403


def test_generate_lot_allowed_for_merkez_and_admin(client, db_session):
    merkez_user = make_user(db_session, username="merkez_gen", role=UserRole.MERKEZ)
    admin_user = make_user(db_session, username="admin_gen", role=UserRole.ADMIN)

    for user in (merkez_user, admin_user):
        response = client.post(
            "/api/v1/lots/generate",
            json={"caliber": "12.7x99mm", "machine_no": "M-5", "shift": "X", "quantity": 1},
            headers=auth_headers(user),
        )
        assert response.status_code == 201


def test_list_lots_with_caliber_filter(client, db_session):
    operator = make_user(db_session, username="fabrika3", role=UserRole.FABRIKA)
    headers = auth_headers(operator)
    client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-9", "shift": "X", "quantity": 1},
        headers=headers,
    )
    client.post(
        "/api/v1/lots/generate",
        json={"caliber": "7.62x39mm", "machine_no": "M-9", "shift": "X", "quantity": 1},
        headers=headers,
    )

    response = client.get("/api/v1/lots/?caliber=9x19mm", headers=headers)

    assert response.status_code == 200
    lots = response.json()
    assert len(lots) >= 1
    assert all(lot["caliber"] == "9x19mm" for lot in lots)


def test_list_lots_with_machine_and_shift_filter(client, db_session):
    operator = make_user(db_session, username="fabrika_filter", role=UserRole.FABRIKA)
    headers = auth_headers(operator)
    client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-77", "shift": "Y", "quantity": 1},
        headers=headers,
    )
    client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-88", "shift": "X", "quantity": 1},
        headers=headers,
    )

    response = client.get("/api/v1/lots/?machine_no=M-77&shift=Y", headers=headers)

    assert response.status_code == 200
    lots = response.json()
    assert len(lots) == 1
    assert lots[0]["machine_no"] == "M-77"
    assert lots[0]["shift"] == "Y"


def test_list_lots_visible_to_all_roles(client, db_session):
    depo_user = make_user(db_session, username="depo_viewer", role=UserRole.DEPO)
    response = client.get("/api/v1/lots/", headers=auth_headers(depo_user))
    assert response.status_code == 200


def test_lot_traceability_returns_operator_details(client, db_session):
    operator = make_user(db_session, username="fabrika4", role=UserRole.FABRIKA)
    headers = auth_headers(operator)
    gen_response = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "12.7x99mm", "machine_no": "M-77", "shift": "X", "quantity": 20},
        headers=headers,
    )
    lot_number = gen_response.json()["lot_number"]

    response = client.get(f"/api/v1/lots/{lot_number}/traceability", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["lot_number"] == lot_number
    assert body["operator_username"] == "fabrika4"
    assert body["operator_full_name"] == "Fabrika4 Test"
    assert body["machine_no"] == "M-77"
    assert body["shift"] == "X"


def test_lot_traceability_not_found_returns_404(client, db_session):
    operator = make_user(db_session, username="fabrika5", role=UserRole.FABRIKA)

    response = client.get(
        "/api/v1/lots/9999999999999/traceability",
        headers=auth_headers(operator),
    )

    assert response.status_code == 404
