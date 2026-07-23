"""Yönetici dashboard'u / konsolide analiz servisi testleri."""
from datetime import date, timedelta

import pandas as pd
import pytest

from app.models.production_lot import (
    CaliberEnum,
    LotSource,
    LotStatus,
    ProductionLot,
    ShiftEnum,
)
from app.models.user import UserRole
from tests.conftest import auth_headers, make_user

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)


def _make_lot(
    db_session,
    *,
    lot_number: str,
    machine_no: str = "M-1",
    quantity: int = 100,
    defect_quantity: int = 0,
    production_date: date = TODAY,
    caliber: CaliberEnum = CaliberEnum.CAL_9X19,
    shift: ShiftEnum = ShiftEnum.SABAH,
    status: LotStatus = LotStatus.URETIMDE,
    operator=None,
    ambient_temperature_c: float | None = None,
    ambient_humidity_percent: float | None = None,
    operator_notes: str | None = None,
    source: LotSource = LotSource.MANUEL,
) -> ProductionLot:
    lot = ProductionLot(
        lot_number=lot_number,
        caliber=caliber,
        quantity=quantity,
        defect_quantity=defect_quantity,
        production_date=production_date,
        machine_no=machine_no,
        shift=shift,
        status=status,
        source=source,
        operator_id=operator.id if operator else None,
        ambient_temperature_c=ambient_temperature_c,
        ambient_humidity_percent=ambient_humidity_percent,
        operator_notes=operator_notes,
    )
    db_session.add(lot)
    db_session.commit()
    db_session.refresh(lot)
    return lot


def test_summary_forbidden_for_fabrika_and_depo(client, db_session):
    fabrika = make_user(db_session, username="fabrika_dash1", role=UserRole.FABRIKA)
    depo = make_user(db_session, username="depo_dash1", role=UserRole.DEPO)

    for user in (fabrika, depo):
        response = client.get("/api/v1/dashboard/summary", headers=auth_headers(user))
        assert response.status_code == 403


def test_summary_production_and_defect_totals(client, db_session):
    merkez = make_user(db_session, username="merkez_dash1", role=UserRole.MERKEZ)
    operator = make_user(db_session, username="fabrika_dash2", role=UserRole.FABRIKA)
    _make_lot(db_session, lot_number="D1", machine_no="M-1", quantity=1000, defect_quantity=50, operator=operator)
    _make_lot(db_session, lot_number="D2", machine_no="M-2", quantity=500, defect_quantity=100, operator=operator)

    response = client.get("/api/v1/dashboard/summary", headers=auth_headers(merkez))

    assert response.status_code == 200
    body = response.json()
    assert body["production"]["total_quantity"] == 1500
    assert body["production"]["total_lot_count"] == 2
    assert body["production"]["active_machine_count"] == 2
    assert body["production"]["average_quantity_per_machine"] == pytest.approx(750.0)

    assert body["defects"]["total_defect_quantity"] == 150
    # (50+100) / (1000+500) * 100 = 10.0
    assert body["defects"]["total_defect_rate_percent"] == pytest.approx(10.0)
    # ortalama lot oranı: (5% + 20%) / 2 = 12.5%
    assert body["defects"]["average_lot_defect_rate_percent"] == pytest.approx(12.5)


def test_summary_top_defective_machines_ordering(client, db_session):
    merkez = make_user(db_session, username="merkez_dash2", role=UserRole.MERKEZ)
    _make_lot(db_session, lot_number="T1", machine_no="M-10", quantity=100, defect_quantity=1)   # 1%
    _make_lot(db_session, lot_number="T2", machine_no="M-20", quantity=100, defect_quantity=30)  # 30%
    _make_lot(db_session, lot_number="T3", machine_no="M-30", quantity=100, defect_quantity=10)  # 10%
    _make_lot(db_session, lot_number="T4", machine_no="M-40", quantity=100, defect_quantity=50)  # 50%

    response = client.get("/api/v1/dashboard/summary", headers=auth_headers(merkez))

    assert response.status_code == 200
    top = response.json()["defects"]["top_defective_machines"]
    assert len(top) == 3
    assert [m["machine_no"] for m in top] == ["M-40", "M-20", "M-30"]


def test_summary_environmental_averages(client, db_session):
    merkez = make_user(db_session, username="merkez_dash3", role=UserRole.MERKEZ)
    _make_lot(
        db_session, lot_number="E1", ambient_temperature_c=20.0, ambient_humidity_percent=40.0
    )
    _make_lot(
        db_session, lot_number="E2", ambient_temperature_c=30.0, ambient_humidity_percent=60.0
    )
    _make_lot(db_session, lot_number="E3")  # ortam verisi yok

    response = client.get("/api/v1/dashboard/summary", headers=auth_headers(merkez))

    assert response.status_code == 200
    env = response.json()["environment"]
    assert env["average_temperature_c"] == pytest.approx(25.0)
    assert env["average_humidity_percent"] == pytest.approx(50.0)
    assert env["temperature_sample_count"] == 2
    assert env["humidity_sample_count"] == 2


def test_summary_downtime_reasons_and_recent_notes(client, db_session):
    merkez = make_user(db_session, username="merkez_dash4", role=UserRole.MERKEZ)
    operator = make_user(db_session, username="fabrika_dash4", role=UserRole.FABRIKA)
    _make_lot(db_session, lot_number="N1", operator_notes="Kağıt sıkışması", operator=operator)
    _make_lot(db_session, lot_number="N2", operator_notes="Kağıt sıkışması", operator=operator)
    _make_lot(db_session, lot_number="N3", operator_notes="Elektrik kesintisi", operator=operator)
    _make_lot(db_session, lot_number="N4")  # not yok

    response = client.get("/api/v1/dashboard/summary", headers=auth_headers(merkez))

    assert response.status_code == 200
    body = response.json()
    reasons = {r["note"]: r["occurrence_count"] for r in body["common_downtime_reasons"]}
    assert reasons["Kağıt sıkışması"] == 2
    assert reasons["Elektrik kesintisi"] == 1
    assert len(body["recent_operator_notes"]) == 3
    assert all(n["operator_username"] == "fabrika_dash4" for n in body["recent_operator_notes"])


def test_summary_date_and_machine_filters(client, db_session):
    merkez = make_user(db_session, username="merkez_dash5", role=UserRole.MERKEZ)
    _make_lot(db_session, lot_number="F1", machine_no="M-5", quantity=200, production_date=TODAY)
    _make_lot(db_session, lot_number="F2", machine_no="M-6", quantity=300, production_date=YESTERDAY)

    response = client.get(
        f"/api/v1/dashboard/summary?date_from={TODAY.isoformat()}&machine_no=M-5",
        headers=auth_headers(merkez),
    )

    assert response.status_code == 200
    assert response.json()["production"]["total_quantity"] == 200


def test_machine_stats_daily_grouping(client, db_session):
    merkez = make_user(db_session, username="merkez_dash6", role=UserRole.MERKEZ)
    _make_lot(db_session, lot_number="G1", machine_no="M-7", quantity=100, defect_quantity=10, production_date=TODAY)
    _make_lot(db_session, lot_number="G2", machine_no="M-7", quantity=200, defect_quantity=20, production_date=TODAY)
    _make_lot(db_session, lot_number="G3", machine_no="M-7", quantity=50, defect_quantity=5, production_date=YESTERDAY)

    response = client.get(
        "/api/v1/dashboard/machine-stats?granularity=daily&machine_no=M-7",
        headers=auth_headers(merkez),
    )

    assert response.status_code == 200
    rows = {row["period_label"]: row for row in response.json()["rows"]}
    assert rows[TODAY.isoformat()]["total_quantity"] == 300
    assert rows[TODAY.isoformat()]["lot_count"] == 2
    assert rows[TODAY.isoformat()]["total_defect_quantity"] == 30
    assert rows[YESTERDAY.isoformat()]["total_quantity"] == 50


def test_machine_stats_forbidden_for_fabrika(client, db_session):
    fabrika = make_user(db_session, username="fabrika_dash5", role=UserRole.FABRIKA)
    response = client.get("/api/v1/dashboard/machine-stats", headers=auth_headers(fabrika))
    assert response.status_code == 403


def test_export_consolidated_report_xlsx(client, db_session):
    merkez = make_user(db_session, username="merkez_dash7", role=UserRole.MERKEZ)
    _make_lot(db_session, lot_number="R1", machine_no="M-8", quantity=100, defect_quantity=5)

    response = client.get(
        "/api/v1/dashboard/export-consolidated-report?format=xlsx", headers=auth_headers(merkez)
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.content[:2] == b"PK"

    excel_file = pd.ExcelFile(io_bytes(response.content))
    assert "Özet (KPI)" in excel_file.sheet_names


def test_export_consolidated_report_pdf(client, db_session):
    merkez = make_user(db_session, username="merkez_dash8", role=UserRole.MERKEZ)
    _make_lot(db_session, lot_number="R2", machine_no="M-9", quantity=100, defect_quantity=5)

    response = client.get(
        "/api/v1/dashboard/export-consolidated-report?format=pdf", headers=auth_headers(merkez)
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:4] == b"%PDF"


def io_bytes(content: bytes):
    import io

    return io.BytesIO(content)
