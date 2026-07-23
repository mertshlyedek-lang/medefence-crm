"""Excel toplu import/export servisi testleri."""
import io

import pandas as pd
import pytest

from app.models.excel_log import ExcelLog, ExcelLogStatus, ExcelOperationType
from app.models.production_lot import ProductionLot
from app.models.user import UserRole
from tests.conftest import auth_headers, make_user


def _build_import_file(rows: list[dict]) -> bytes:
    df = pd.DataFrame(rows)
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    buffer.seek(0)
    return buffer.getvalue()


def test_import_excel_bulk_inserts_valid_rows(client, db_session):
    operator = make_user(db_session, username="fabrika_import1", role=UserRole.FABRIKA)
    file_bytes = _build_import_file(
        [
            {
                "lot_number": "",
                "caliber": "9x19mm",
                "machine_no": "M-40",
                "shift": "X",
                "quantity": 1000,
                "production_date": "2026-07-20",
                "status": "uretimde",
            },
            {
                "lot_number": "MANUEL-9999",
                "caliber": "7.62x39mm",
                "machine_no": "M-41",
                "shift": "Y",
                "quantity": 500,
                "production_date": "2026-07-21",
                "status": "",
            },
        ]
    )

    response = client.post(
        "/api/v1/excel/import",
        files={"file": ("toplu_uretim.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rows"] == 2
    assert body["success_count"] == 2
    assert body["failed_count"] == 0
    assert "MANUEL-9999" in body["created_lot_numbers"]

    lots = db_session.query(ProductionLot).all()
    assert len(lots) == 2
    assert {lot.source.value for lot in lots} == {"excel_import"}

    logs = db_session.query(ExcelLog).filter(ExcelLog.operation_type == ExcelOperationType.IMPORT).all()
    assert len(logs) == 1
    assert logs[0].status == ExcelLogStatus.SUCCESS
    assert logs[0].row_count == 2


def test_import_excel_partial_success_reports_row_errors(client, db_session):
    operator = make_user(db_session, username="fabrika_import2", role=UserRole.FABRIKA)
    file_bytes = _build_import_file(
        [
            {
                "lot_number": "",
                "caliber": "9x19mm",
                "machine_no": "M-42",
                "shift": "X",
                "quantity": 100,
                "production_date": "2026-07-20",
            },
            {
                "lot_number": "",
                "caliber": "GECERSIZ_KALIBRE",
                "machine_no": "M-43",
                "shift": "X",
                "quantity": 50,
                "production_date": "2026-07-20",
            },
        ]
    )

    response = client.post(
        "/api/v1/excel/import",
        files={"file": ("karma.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rows"] == 2
    assert body["success_count"] == 1
    assert body["failed_count"] == 1
    assert body["errors"][0]["row"] == 3  # 2. veri satırı (başlık + 1. satır sonrası)

    assert db_session.query(ProductionLot).count() == 1


def test_import_excel_missing_required_columns_returns_error(client, db_session):
    operator = make_user(db_session, username="fabrika_import3", role=UserRole.FABRIKA)
    file_bytes = _build_import_file([{"caliber": "9x19mm", "quantity": 10}])

    response = client.post(
        "/api/v1/excel/import",
        files={"file": ("eksik.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers(operator),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rows"] == 0
    assert body["success_count"] == 0
    assert len(body["errors"]) == 1
    assert "Eksik zorunlu sütun" in body["errors"][0]["message"]


def test_import_excel_forbidden_for_depo_role(client, db_session):
    depo = make_user(db_session, username="depo_import1", role=UserRole.DEPO)
    file_bytes = _build_import_file([{"caliber": "9x19mm"}])

    response = client.post(
        "/api/v1/excel/import",
        files={"file": ("x.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers(depo),
    )
    assert response.status_code == 403


def test_export_excel_returns_valid_xlsx_and_logs_operation(client, db_session):
    operator = make_user(db_session, username="fabrika_export1", role=UserRole.FABRIKA)
    headers = auth_headers(operator)
    client.post(
        "/api/v1/lots/generate",
        json={"caliber": "9x19mm", "machine_no": "M-50", "shift": "X", "quantity": 25},
        headers=headers,
    )

    response = client.get("/api/v1/excel/export?machine_no=M-50", headers=headers)

    assert response.status_code == 200
    assert (
        response.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in response.headers["content-disposition"]

    df = pd.read_excel(io.BytesIO(response.content), engine="openpyxl")
    assert len(df) == 1
    assert df.iloc[0]["Makine No"] == "M-50"

    logs = db_session.query(ExcelLog).filter(ExcelLog.operation_type == ExcelOperationType.EXPORT).all()
    assert len(logs) == 1
    assert logs[0].status == ExcelLogStatus.SUCCESS


def test_export_excel_visible_to_all_roles(client, db_session):
    depo = make_user(db_session, username="depo_export1", role=UserRole.DEPO)
    response = client.get("/api/v1/excel/export", headers=auth_headers(depo))
    assert response.status_code == 200
