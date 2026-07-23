"""Lot durumu güncelleme (kalite kontrol onay/red, üretim akışı) testleri.

Akış: PLANLANDI -> URETIMDE -> KALITE_KONTROLDE -> ONAYLANDI/REDDEDILDI ->
SEVK_EDILDI. `/lots/generate` lotu doğrudan URETIMDE durumunda açar.
Kalite kararları (ONAYLANDI/REDDEDILDI) yalnızca Admin/Merkez rolündeki
kullanıcılar tarafından verilebilir.
"""
from app.models.user import UserRole
from tests.conftest import auth_headers, make_user


def _generate_lot(client, headers, **overrides):
    payload = {"caliber": "9x19mm", "machine_no": "M-30", "shift": "X", "quantity": 10}
    payload.update(overrides)
    response = client.post("/api/v1/lots/generate", json=payload, headers=headers)
    assert response.status_code == 201
    return response.json()["lot_number"]


def test_full_status_lifecycle_happy_path(client, db_session):
    fabrika = make_user(db_session, username="fabrika_status1", role=UserRole.FABRIKA)
    merkez = make_user(db_session, username="merkez_status1", role=UserRole.MERKEZ)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    r1 = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "kalite_kontrolde"},
        headers=auth_headers(fabrika),
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "kalite_kontrolde"

    r2 = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "onaylandi", "note": "Kalite testleri başarılı"},
        headers=auth_headers(merkez),
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "onaylandi"
    assert "Kalite testleri başarılı" in r2.json()["operator_notes"]

    r3 = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "sevk_edildi"},
        headers=auth_headers(merkez),
    )
    assert r3.status_code == 200
    assert r3.json()["status"] == "sevk_edildi"


def test_invalid_forward_transition_returns_409(client, db_session):
    fabrika = make_user(db_session, username="fabrika_status2", role=UserRole.FABRIKA)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    # URETIMDE -> ONAYLANDI doğrudan atlanamaz (KALITE_KONTROLDE gerekir).
    response = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "onaylandi"},
        headers=auth_headers(fabrika),
    )
    assert response.status_code == 409


def test_quality_decision_forbidden_for_fabrika_role(client, db_session):
    fabrika = make_user(db_session, username="fabrika_status3", role=UserRole.FABRIKA)
    headers = auth_headers(fabrika)
    lot_number = _generate_lot(client, headers)
    client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "kalite_kontrolde"},
        headers=headers,
    )

    response = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "onaylandi"},
        headers=headers,
    )
    assert response.status_code == 403


def test_rejected_lot_can_be_reworked(client, db_session):
    fabrika = make_user(db_session, username="fabrika_status4", role=UserRole.FABRIKA)
    admin = make_user(db_session, username="admin_status4", role=UserRole.ADMIN)
    headers = auth_headers(fabrika)
    lot_number = _generate_lot(client, headers)
    client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "kalite_kontrolde"},
        headers=headers,
    )

    reddet = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "reddedildi", "note": "Boyut toleransı dışında"},
        headers=auth_headers(admin),
    )
    assert reddet.status_code == 200
    assert reddet.json()["status"] == "reddedildi"

    rework = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "uretimde"},
        headers=headers,
    )
    assert rework.status_code == 200
    assert rework.json()["status"] == "uretimde"


def test_terminal_status_rejects_further_transitions(client, db_session):
    fabrika = make_user(db_session, username="fabrika_status5", role=UserRole.FABRIKA)
    merkez = make_user(db_session, username="merkez_status5", role=UserRole.MERKEZ)
    headers = auth_headers(fabrika)
    lot_number = _generate_lot(client, headers)
    client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "kalite_kontrolde"},
        headers=headers,
    )
    client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "onaylandi"},
        headers=auth_headers(merkez),
    )
    client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "sevk_edildi"},
        headers=auth_headers(merkez),
    )

    response = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "uretimde"},
        headers=auth_headers(merkez),
    )
    assert response.status_code == 409


def test_status_update_not_found_returns_404(client, db_session):
    merkez = make_user(db_session, username="merkez_status6", role=UserRole.MERKEZ)

    response = client.patch(
        "/api/v1/lots/9999999999999/status",
        json={"status": "onaylandi"},
        headers=auth_headers(merkez),
    )
    assert response.status_code == 404


def test_status_update_forbidden_for_depo_role(client, db_session):
    fabrika = make_user(db_session, username="fabrika_status7", role=UserRole.FABRIKA)
    depo = make_user(db_session, username="depo_status7", role=UserRole.DEPO)
    lot_number = _generate_lot(client, auth_headers(fabrika))

    response = client.patch(
        f"/api/v1/lots/{lot_number}/status",
        json={"status": "kalite_kontrolde"},
        headers=auth_headers(depo),
    )
    assert response.status_code == 403
