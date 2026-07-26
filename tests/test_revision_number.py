"""Lot Üretim formu ve OCR akışına eklenen 'Revizyon No / Revizyon Sayısı'
alanı için testler.

Varsayılan davranış (revision_number=1) geriye dönük uyumlu olmalı (lot
numarası formatı değişmemeli); 1'den büyük bir revizyon verildiğinde hem
`ProductionLot.revision_number` alanına kaydedilmeli hem de üretilen lot
numarasının sonuna "-R{no:02d}" olarak eklenmelidir.
"""
from datetime import date

from app.models.production_lot import ProductionLot
from app.models.user import UserRole
from tests.conftest import auth_headers, make_user

TODAY = date.today()
DATE_SUFFIX = f"{TODAY.year % 10}{TODAY.month:02d}{TODAY.day:02d}"


def test_default_revision_number_is_one_and_lot_number_unchanged(client, db_session):
    operator = make_user(db_session, username="rev_default", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-30", "shift": "X", "quantity": 100},
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["revision_number"] == 1
    assert body["lot_number"] == f"30X1{DATE_SUFFIX}"
    assert "-R" not in body["lot_number"]


def test_explicit_revision_number_is_stored_and_suffixed_in_lot_number(client, db_session):
    operator = make_user(db_session, username="rev_explicit", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/lots/generate",
        json={
            "caliber": "9x19mm",
            "machine_no": "M-31",
            "shift": "X",
            "quantity": 200,
            "revision_number": 2,
        },
        headers=auth_headers(operator),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["revision_number"] == 2
    assert body["lot_number"] == f"31X1{DATE_SUFFIX}-R02"

    db_lot = db_session.query(ProductionLot).filter_by(lot_number=body["lot_number"]).one()
    assert db_lot.revision_number == 2


def test_revision_number_out_of_range_is_rejected(client, db_session):
    operator = make_user(db_session, username="rev_invalid", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/lots/generate",
        json={
            "caliber": "9x19mm",
            "machine_no": "M-32",
            "shift": "X",
            "quantity": 10,
            "revision_number": 0,
        },
        headers=auth_headers(operator),
    )

    assert response.status_code == 422


def test_lots_list_and_traceability_include_revision_number(client, db_session):
    operator = make_user(db_session, username="rev_trace", role=UserRole.FABRIKA)

    gen_response = client.post(
        "/api/v1/lots/generate",
        json={
            "caliber": "9x19mm",
            "machine_no": "M-33",
            "shift": "Y",
            "quantity": 50,
            "revision_number": 3,
        },
        headers=auth_headers(operator),
    )
    lot_number = gen_response.json()["lot_number"]

    trace_response = client.get(f"/api/v1/lots/{lot_number}/traceability", headers=auth_headers(operator))
    assert trace_response.status_code == 200
    assert trace_response.json()["revision_number"] == 3

    list_response = client.get("/api/v1/lots/", headers=auth_headers(operator))
    assert list_response.status_code == 200
    matching = [lot for lot in list_response.json() if lot["lot_number"] == lot_number]
    assert matching and matching[0]["revision_number"] == 3
