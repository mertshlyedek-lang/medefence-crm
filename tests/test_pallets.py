"""Paletleme (Palletizing) modülü testleri.

Akış: Kalite Kontrol (KK, Admin/Merkez) bir Palet İş Emri tanımlar (Lot +
Koli Adedi reçetesi). Saha çalışanı (Fabrika/Depo/Admin/Merkez) koli
barkodu okutur; yalnızca reçeteye uyan okutmalar kabul edilir ve sayaçları
artırır. Reçete tam eşleşmeyle tamamlanınca iş emri otomatik biter.
"""
from app.models.user import UserRole
from tests.conftest import auth_headers, make_user


def _generate_lot(client, headers, **overrides):
    payload = {"caliber": "9x19mm", "machine_no": "M-50", "shift": "X", "quantity": 1000}
    payload.update(overrides)
    response = client.post("/api/v1/lots/generate", json=payload, headers=headers)
    assert response.status_code == 201
    return response.json()["lot_number"]


def _create_work_order(client, kk_headers, *, pallet_number, allocations, notes=None):
    return client.post(
        "/api/v1/pallets/work-orders",
        json={"pallet_number": pallet_number, "allocations": allocations, "notes": notes},
        headers=kk_headers,
    )


# ---------------------------------------------------------------------
# KK Palet İş Emri Tanımlama
# ---------------------------------------------------------------------
def test_kk_can_create_work_order_with_lot_allocations(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika1", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk1", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-51")
    lot_b = _generate_lot(client, auth_headers(fabrika), machine_no="M-52")

    response = _create_work_order(
        client,
        auth_headers(kk),
        pallet_number="PLT-104",
        allocations=[
            {"lot_number": lot_a, "allowed_box_count": 20},
            {"lot_number": lot_b, "allowed_box_count": 10},
        ],
    )

    assert response.status_code == 201
    body = response.json()
    assert body["pallet_number"] == "PLT-104"
    assert body["status"] == "planlandi"
    assert body["created_by_username"] == "plt_kk1"
    assert body["total_required_boxes"] == 30
    assert body["total_scanned_boxes"] == 0
    assert body["progress_percent"] == 0.0
    lots_in_body = {a["lot_number"] for a in body["allocations"]}
    assert lots_in_body == {lot_a, lot_b}


def test_non_kk_role_cannot_create_work_order(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika2", role=UserRole.FABRIKA)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-53")

    response = _create_work_order(
        client,
        auth_headers(fabrika),
        pallet_number="PLT-105",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 5}],
    )

    assert response.status_code == 403


def test_duplicate_pallet_number_is_rejected(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika3", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk2", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-54")

    first = _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-106",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 5}],
    )
    assert first.status_code == 201

    second = _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-106",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 3}],
    )
    assert second.status_code == 409


def test_unknown_lot_number_in_allocation_returns_422(client, db_session):
    kk = make_user(db_session, username="plt_kk3", role=UserRole.MERKEZ)

    response = _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-107",
        allocations=[{"lot_number": "HICBIR-LOT-YOK", "allowed_box_count": 5}],
    )

    assert response.status_code == 422


def test_duplicate_lot_within_same_request_is_rejected(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika4", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk4", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-55")

    response = _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-108",
        allocations=[
            {"lot_number": lot_a, "allowed_box_count": 5},
            {"lot_number": lot_a, "allowed_box_count": 3},
        ],
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------
# Saha Çalışanı Dizim Modu — Koli Okutma
# ---------------------------------------------------------------------
def test_scan_accepts_box_within_recipe_and_increments_counter(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika5", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk5", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-56")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-200",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 3}],
    )

    response = client.post(
        "/api/v1/pallets/work-orders/PLT-200/scan",
        json={"barcode": lot_a},
        headers=auth_headers(fabrika),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["accepted"] is True
    assert body["resolved_lot_number"] == lot_a
    assert body["rejection_reason"] is None
    work_order = body["work_order"]
    assert work_order["status"] == "diziliyor"
    assert work_order["started_by_username"] == "plt_fabrika5"
    assert work_order["started_at"] is not None
    allocation = next(a for a in work_order["allocations"] if a["lot_number"] == lot_a)
    assert allocation["scanned_box_count"] == 1
    assert allocation["remaining_box_count"] == 2
    assert allocation["is_complete"] is False


def test_scan_rejects_lot_not_in_recipe(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika6", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk6", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-57")
    lot_b = _generate_lot(client, auth_headers(fabrika), machine_no="M-58")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-201",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 3}],
    )

    response = client.post(
        "/api/v1/pallets/work-orders/PLT-201/scan",
        json={"barcode": lot_b},
        headers=auth_headers(fabrika),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["accepted"] is False
    assert body["rejection_reason"] == "lot_not_allowed"
    allocation = next(a for a in body["work_order"]["allocations"] if a["lot_number"] == lot_a)
    assert allocation["scanned_box_count"] == 0


def test_scan_rejects_unknown_barcode(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika7", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk7", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-59")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-202",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 3}],
    )

    response = client.post(
        "/api/v1/pallets/work-orders/PLT-202/scan",
        json={"barcode": "TAMAMEN-GECERSIZ-BARKOD-999"},
        headers=auth_headers(fabrika),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["accepted"] is False
    assert body["rejection_reason"] == "lot_not_found"
    assert body["resolved_lot_number"] is None


def test_scan_rejects_when_quota_exceeded(client, db_session):
    """Lot-A kotası (1 koli) dolduktan sonra tekrar okutulursa reddedilmeli;
    iş emrinin tamamı henüz bitmediği için (Lot-B hâlâ eksik) durum
    'work_order_not_active' değil, spesifik olarak 'quota_exceeded' olmalı."""
    fabrika = make_user(db_session, username="plt_fabrika8", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk8", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-60")
    lot_b = _generate_lot(client, auth_headers(fabrika), machine_no="M-60b")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-203",
        allocations=[
            {"lot_number": lot_a, "allowed_box_count": 1},
            {"lot_number": lot_b, "allowed_box_count": 5},
        ],
    )

    first = client.post(
        "/api/v1/pallets/work-orders/PLT-203/scan",
        json={"barcode": lot_a},
        headers=auth_headers(fabrika),
    )
    assert first.json()["accepted"] is True
    assert first.json()["work_order"]["status"] == "diziliyor"  # Lot-B hala eksik

    second = client.post(
        "/api/v1/pallets/work-orders/PLT-203/scan",
        json={"barcode": lot_a},
        headers=auth_headers(fabrika),
    )
    assert second.status_code == 200
    body = second.json()
    assert body["accepted"] is False
    assert body["rejection_reason"] == "quota_exceeded"
    assert body["work_order"]["status"] == "diziliyor"
    allocation = next(a for a in body["work_order"]["allocations"] if a["lot_number"] == lot_a)
    assert allocation["scanned_box_count"] == 1  # ikinci okutma sayaci ARTIRMADI


def test_scan_resolves_barcode_with_box_sequence_suffix(client, db_session):
    """Gercek koli etiketleri Lot numarasina ek olarak koli sirasi da
    icerebilir (orn. '<LOT>-B001'). Sistem son ayiriciya gore Lot numarasini
    dogru cozumleyebilmeli."""
    fabrika = make_user(db_session, username="plt_fabrika9", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk9", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-61")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-204",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 2}],
    )

    response = client.post(
        "/api/v1/pallets/work-orders/PLT-204/scan",
        json={"barcode": f"{lot_a}-B001"},
        headers=auth_headers(fabrika),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["accepted"] is True
    assert body["resolved_lot_number"] == lot_a


def test_full_recipe_completion_marks_work_order_done(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika10", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk10", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-62")
    lot_b = _generate_lot(client, auth_headers(fabrika), machine_no="M-63")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-205",
        allocations=[
            {"lot_number": lot_a, "allowed_box_count": 2},
            {"lot_number": lot_b, "allowed_box_count": 1},
        ],
    )

    scan = lambda barcode: client.post(  # noqa: E731
        "/api/v1/pallets/work-orders/PLT-205/scan",
        json={"barcode": barcode},
        headers=auth_headers(fabrika),
    )

    r1 = scan(lot_a)
    assert r1.json()["accepted"] is True
    assert r1.json()["work_order"]["status"] == "diziliyor"

    r2 = scan(lot_a)
    assert r2.json()["accepted"] is True
    assert r2.json()["work_order"]["status"] == "diziliyor"  # lot_b henuz eksik

    r3 = scan(lot_b)
    assert r3.status_code == 200
    body = r3.json()
    assert body["accepted"] is True
    work_order = body["work_order"]
    assert work_order["status"] == "tamamlandi"
    assert work_order["completed_at"] is not None
    assert work_order["completed_by_username"] == "plt_fabrika10"
    assert work_order["total_scanned_boxes"] == work_order["total_required_boxes"] == 3
    assert work_order["progress_percent"] == 100.0

    # Tamamlanmış iş emrine yeni okutma denemesi reddedilmeli.
    r4 = scan(lot_a)
    assert r4.status_code == 200
    assert r4.json()["accepted"] is False
    assert r4.json()["rejection_reason"] == "work_order_not_active"


def test_depo_role_can_scan_but_not_create_work_order(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika11", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk11", role=UserRole.MERKEZ)
    depo = make_user(db_session, username="plt_depo1", role=UserRole.DEPO)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-64")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-206",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 5}],
    )

    create_attempt = _create_work_order(
        client, auth_headers(depo), pallet_number="PLT-207",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 1}],
    )
    assert create_attempt.status_code == 403

    scan_attempt = client.post(
        "/api/v1/pallets/work-orders/PLT-206/scan",
        json={"barcode": lot_a},
        headers=auth_headers(depo),
    )
    assert scan_attempt.status_code == 200
    assert scan_attempt.json()["accepted"] is True


def test_scan_on_nonexistent_pallet_returns_404(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika12", role=UserRole.FABRIKA)

    response = client.post(
        "/api/v1/pallets/work-orders/PLT-YOK/scan",
        json={"barcode": "HERHANGI"},
        headers=auth_headers(fabrika),
    )

    assert response.status_code == 404


def test_get_nonexistent_work_order_returns_404(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika13", role=UserRole.FABRIKA)

    response = client.get("/api/v1/pallets/work-orders/PLT-YOK", headers=auth_headers(fabrika))

    assert response.status_code == 404


def test_list_work_orders_filters_by_status(client, db_session):
    fabrika = make_user(db_session, username="plt_fabrika14", role=UserRole.FABRIKA)
    kk = make_user(db_session, username="plt_kk14", role=UserRole.MERKEZ)
    lot_a = _generate_lot(client, auth_headers(fabrika), machine_no="M-65")
    _create_work_order(
        client, auth_headers(kk), pallet_number="PLT-208",
        allocations=[{"lot_number": lot_a, "allowed_box_count": 5}],
    )

    response = client.get(
        "/api/v1/pallets/work-orders?status=planlandi", headers=auth_headers(fabrika)
    )
    assert response.status_code == 200
    numbers = {w["pallet_number"] for w in response.json()}
    assert "PLT-208" in numbers

    response_done = client.get(
        "/api/v1/pallets/work-orders?status=tamamlandi", headers=auth_headers(fabrika)
    )
    assert response_done.status_code == 200
    assert "PLT-208" not in {w["pallet_number"] for w in response_done.json()}
