"""Yönetici dashboard'u için konsolide analiz/ortalamalar servisi.

Yüzlerce Excel/evrak dosyasını tek tek incelemek yerine, `production_lots`
tablosundaki verilerden (manuel, OCR ya da Excel içe aktarma kaynaklı fark
etmeksizin) tek bir ekranda gösterilebilecek canlı özet metrikler üretir:

    a) Ortalama & Toplam Üretim
    b) Fire / Iskarta Analizi (en çok hata veren ilk 3 makine dahil)
    c) OCR ile okunan evraklardan konsolide ortam (nem/sıcaklık) ortalamaları
    d) Duruş/operatör notu özeti (en sık nedenler + en son notlar)

Basit sum/avg/count/group-by sorguları doğrudan veritabanı seviyesinde
(SQLAlchemy `func`) çalıştırılır (SQLite ve PostgreSQL'de ortak, dialekt
bağımsız); yalnızca günlük/haftalık/aylık dönemlere gruplama (`get_machine_stats`)
Python tarafında yapılır, çünkü haftalık/aylık "period" hesaplaması
veritabanları arasında taşınabilir değildir.
"""
from __future__ import annotations

import io
from collections import Counter, defaultdict
from datetime import date
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.production_lot import CaliberEnum, ProductionLot
from app.schemas.dashboard import (
    DashboardPeriod,
    DashboardSummary,
    DefectSummary,
    DowntimeReasonStat,
    EnvironmentalSummary,
    MachineDefectStat,
    MachineStatRow,
    ProductionSummary,
    RecentOperatorNote,
)

Granularity = Literal["daily", "weekly", "monthly"]


def _apply_common_filters(
    stmt,
    *,
    date_from: date | None,
    date_to: date | None,
    machine_no: str | None,
    caliber: CaliberEnum | None,
):
    """Dashboard endpoint'lerinin ortak filtrelerini (tarih aralığı, makine,
    kalibre) bir SQLAlchemy `select` ifadesine ekler."""
    if date_from is not None:
        stmt = stmt.where(ProductionLot.production_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(ProductionLot.production_date <= date_to)
    if machine_no is not None:
        stmt = stmt.where(ProductionLot.machine_no == machine_no)
    if caliber is not None:
        stmt = stmt.where(ProductionLot.caliber == caliber)
    return stmt


def get_dashboard_summary(
    db: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    machine_no: str | None = None,
    caliber: CaliberEnum | None = None,
    top_defective_machines_limit: int = 3,
    top_downtime_reasons_limit: int = 5,
    recent_notes_limit: int = 10,
) -> DashboardSummary:
    """Yönetici ekranındaki tüm KPI kartlarını tek bir yanıt olarak üretir."""
    filters = dict(date_from=date_from, date_to=date_to, machine_no=machine_no, caliber=caliber)

    # --- a) Ortalama & Toplam Üretim ---
    lot_count, total_quantity, total_defect_quantity, active_machine_count = db.execute(
        _apply_common_filters(
            select(
                func.count(ProductionLot.id),
                func.coalesce(func.sum(ProductionLot.quantity), 0),
                func.coalesce(func.sum(ProductionLot.defect_quantity), 0),
                func.count(func.distinct(ProductionLot.machine_no)),
            ),
            **filters,
        )
    ).one()

    production = ProductionSummary(
        total_quantity=int(total_quantity),
        total_lot_count=int(lot_count),
        active_machine_count=int(active_machine_count),
        average_quantity_per_machine=(
            round(total_quantity / active_machine_count, 2) if active_machine_count else 0.0
        ),
    )

    # --- b) Fire / Iskarta Analizi ---
    lot_rate_rows = db.execute(
        _apply_common_filters(
            select(ProductionLot.quantity, ProductionLot.defect_quantity).where(
                ProductionLot.quantity > 0
            ),
            **filters,
        )
    ).all()
    per_lot_rates = [defect / qty * 100 for qty, defect in lot_rate_rows if qty]
    average_lot_defect_rate_percent = (
        round(sum(per_lot_rates) / len(per_lot_rates), 2) if per_lot_rates else 0.0
    )
    total_defect_rate_percent = (
        round(total_defect_quantity / total_quantity * 100, 2) if total_quantity else 0.0
    )

    machine_rows = db.execute(
        _apply_common_filters(
            select(
                ProductionLot.machine_no,
                func.coalesce(func.sum(ProductionLot.quantity), 0),
                func.coalesce(func.sum(ProductionLot.defect_quantity), 0),
            ).group_by(ProductionLot.machine_no),
            **filters,
        )
    ).all()
    machine_defect_stats = [
        MachineDefectStat(
            machine_no=m_no,
            total_quantity=int(qty),
            total_defect_quantity=int(defect),
            defect_rate_percent=round((defect / qty * 100) if qty else 0.0, 2),
        )
        for m_no, qty, defect in machine_rows
    ]
    machine_defect_stats.sort(key=lambda s: s.defect_rate_percent, reverse=True)

    defects = DefectSummary(
        total_defect_quantity=int(total_defect_quantity),
        total_defect_rate_percent=total_defect_rate_percent,
        average_lot_defect_rate_percent=average_lot_defect_rate_percent,
        top_defective_machines=machine_defect_stats[:top_defective_machines_limit],
    )

    # --- c) Çevresel Koşul Ortalamaları (OCR kaynaklı) ---
    avg_temp, temp_count, avg_humidity, humidity_count = db.execute(
        _apply_common_filters(
            select(
                func.avg(ProductionLot.ambient_temperature_c),
                func.count(ProductionLot.ambient_temperature_c),
                func.avg(ProductionLot.ambient_humidity_percent),
                func.count(ProductionLot.ambient_humidity_percent),
            ),
            **filters,
        )
    ).one()
    environment = EnvironmentalSummary(
        average_temperature_c=round(avg_temp, 2) if avg_temp is not None else None,
        average_humidity_percent=round(avg_humidity, 2) if avg_humidity is not None else None,
        temperature_sample_count=int(temp_count or 0),
        humidity_sample_count=int(humidity_count or 0),
    )

    # --- d) Duruş ve Operatör Notları Özeti ---
    # Not: sıklık analizi, notların birebir (exact-match) metnine göre
    # yapılır. Serbest metin olduğundan iki farklı ama anlamca benzer not
    # ayrı sayılabilir; daha ileri bir sürümde NLP tabanlı kümeleme
    # eklenebilir. Şimdilik operatörlerin genelde standart/kısa ifadeler
    # kullandığı varsayımıyla pratik ve şeffaf bir yaklaşımdır.
    all_notes = [
        note
        for (note,) in db.execute(
            _apply_common_filters(
                select(ProductionLot.operator_notes).where(
                    ProductionLot.operator_notes.is_not(None)
                ),
                **filters,
            )
        ).all()
        if note and note.strip()
    ]
    note_counter = Counter(all_notes)
    common_downtime_reasons = [
        DowntimeReasonStat(note=note, occurrence_count=count)
        for note, count in note_counter.most_common(top_downtime_reasons_limit)
    ]

    recent_lots = (
        db.execute(
            _apply_common_filters(
                select(ProductionLot)
                .where(ProductionLot.operator_notes.is_not(None))
                .options(joinedload(ProductionLot.operator))
                .order_by(ProductionLot.updated_at.desc())
                .limit(recent_notes_limit),
                **filters,
            )
        )
        .unique()
        .scalars()
        .all()
    )
    recent_operator_notes = [
        RecentOperatorNote(
            lot_number=lot.lot_number,
            machine_no=lot.machine_no,
            operator_username=lot.operator.username if lot.operator else None,
            production_date=lot.production_date,
            updated_at=lot.updated_at,
            note=lot.operator_notes,
        )
        for lot in recent_lots
        if lot.operator_notes and lot.operator_notes.strip()
    ]

    return DashboardSummary(
        period=DashboardPeriod(
            date_from=date_from,
            date_to=date_to,
            machine_no=machine_no,
            caliber=caliber.value if caliber else None,
        ),
        production=production,
        defects=defects,
        environment=environment,
        common_downtime_reasons=common_downtime_reasons,
        recent_operator_notes=recent_operator_notes,
    )


def _period_label(production_date: date, granularity: Granularity) -> str:
    if granularity == "daily":
        return production_date.isoformat()
    if granularity == "weekly":
        iso_year, iso_week, _ = production_date.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    if granularity == "monthly":
        return f"{production_date.year}-{production_date.month:02d}"
    raise ValueError(f"Geçersiz granularity: {granularity!r} (daily/weekly/monthly olmalı)")


def get_machine_stats(
    db: Session,
    *,
    granularity: Granularity = "daily",
    date_from: date | None = None,
    date_to: date | None = None,
    machine_no: str | None = None,
    caliber: CaliberEnum | None = None,
) -> list[MachineStatRow]:
    """Makine bazlı günlük/haftalık/aylık üretim ve hata kıyaslama verilerini
    döner (makine no + dönem etiketine göre sıralı)."""
    rows = db.execute(
        _apply_common_filters(
            select(
                ProductionLot.machine_no,
                ProductionLot.production_date,
                ProductionLot.quantity,
                ProductionLot.defect_quantity,
            ),
            date_from=date_from,
            date_to=date_to,
            machine_no=machine_no,
            caliber=caliber,
        )
    ).all()

    buckets: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"quantity": 0, "defect_quantity": 0, "lot_count": 0}
    )
    for m_no, production_date, quantity, defect_quantity in rows:
        key = (m_no, _period_label(production_date, granularity))
        bucket = buckets[key]
        bucket["quantity"] += quantity or 0
        bucket["defect_quantity"] += defect_quantity or 0
        bucket["lot_count"] += 1

    stats = [
        MachineStatRow(
            machine_no=m_no,
            period_label=period_label,
            lot_count=data["lot_count"],
            total_quantity=data["quantity"],
            total_defect_quantity=data["defect_quantity"],
            defect_rate_percent=round(
                (data["defect_quantity"] / data["quantity"] * 100) if data["quantity"] else 0.0, 2
            ),
        )
        for (m_no, period_label), data in buckets.items()
    ]
    stats.sort(key=lambda s: (s.machine_no, s.period_label))
    return stats


def build_consolidated_report_excel(
    summary: DashboardSummary, machine_stats: list[MachineStatRow]
) -> bytes:
    """Konsolide özet + makine kıyaslama verilerini, gömülü bir bar grafiği
    içeren çok sayfalı bir `.xlsx` dosyasına dönüştürür."""
    import pandas as pd
    from openpyxl.chart import BarChart, Reference

    kpi_rows = [
        ("Toplam Üretim (adet)", summary.production.total_quantity),
        ("Toplam Lot Sayısı", summary.production.total_lot_count),
        ("Aktif Makine Sayısı", summary.production.active_machine_count),
        ("Makine Başına Ortalama Üretim", summary.production.average_quantity_per_machine),
        ("Toplam Fire/Iskarta Adedi", summary.defects.total_defect_quantity),
        ("Toplam Fire Oranı (%)", summary.defects.total_defect_rate_percent),
        ("Ortalama Lot Fire Oranı (%)", summary.defects.average_lot_defect_rate_percent),
        ("Ortalama Sıcaklık (°C)", summary.environment.average_temperature_c or "-"),
        ("Ortalama Nem (%)", summary.environment.average_humidity_percent or "-"),
    ]
    kpi_df = pd.DataFrame(kpi_rows, columns=["Metrik", "Değer"])

    top_defective_df = pd.DataFrame(
        [
            {
                "Makine No": m.machine_no,
                "Toplam Üretim": m.total_quantity,
                "Toplam Fire": m.total_defect_quantity,
                "Fire Oranı (%)": m.defect_rate_percent,
            }
            for m in summary.defects.top_defective_machines
        ]
    )

    downtime_df = pd.DataFrame(
        [
            {"Not": r.note, "Tekrar Sayısı": r.occurrence_count}
            for r in summary.common_downtime_reasons
        ]
    )

    recent_notes_df = pd.DataFrame(
        [
            {
                "Lot No": n.lot_number,
                "Makine No": n.machine_no,
                "Operatör": n.operator_username or "",
                "Üretim Tarihi": n.production_date.isoformat(),
                "Not": n.note,
            }
            for n in summary.recent_operator_notes
        ]
    )

    machine_stats_df = pd.DataFrame(
        [
            {
                "Makine No": row.machine_no,
                "Dönem": row.period_label,
                "Lot Sayısı": row.lot_count,
                "Toplam Üretim": row.total_quantity,
                "Toplam Fire": row.total_defect_quantity,
                "Fire Oranı (%)": row.defect_rate_percent,
            }
            for row in machine_stats
        ]
    )

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        kpi_df.to_excel(writer, sheet_name="Özet (KPI)", index=False)
        if not top_defective_df.empty:
            top_defective_df.to_excel(writer, sheet_name="En Çok Hata Veren Makineler", index=False)
        if not downtime_df.empty:
            downtime_df.to_excel(writer, sheet_name="Sık Karşılaşılan Duruşlar", index=False)
        if not recent_notes_df.empty:
            recent_notes_df.to_excel(writer, sheet_name="Son Operatör Notları", index=False)
        if not machine_stats_df.empty:
            machine_stats_df.to_excel(writer, sheet_name="Makine İstatistikleri", index=False)

            # Makine bazlı toplam üretimi karşılaştıran basit bir çubuk grafik.
            worksheet = writer.sheets["Makine İstatistikleri"]
            chart = BarChart()
            chart.title = "Makine Bazlı Toplam Üretim"
            chart.y_axis.title = "Adet"
            chart.x_axis.title = "Makine / Dönem"
            data_ref = Reference(
                worksheet,
                min_col=4,  # "Toplam Üretim" sütunu
                min_row=1,
                max_row=len(machine_stats_df) + 1,
            )
            categories_ref = Reference(
                worksheet, min_col=1, min_row=2, max_row=len(machine_stats_df) + 1
            )
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(categories_ref)
            worksheet.add_chart(chart, f"H2")

    buffer.seek(0)
    return buffer.getvalue()


def build_consolidated_report_pdf(
    summary: DashboardSummary, machine_stats: list[MachineStatRow]
) -> bytes:
    """Konsolide özeti basit, tablo tabanlı bir PDF dökümü olarak üretir."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.5 * cm
    )
    story = [
        Paragraph("Medefence CRM & MES - Konsolide Yönetici Raporu", styles["Title"]),
        Spacer(1, 0.5 * cm),
    ]

    kpi_data = [["Metrik", "Değer"]] + [
        ["Toplam Üretim (adet)", str(summary.production.total_quantity)],
        ["Toplam Lot Sayısı", str(summary.production.total_lot_count)],
        ["Aktif Makine Sayısı", str(summary.production.active_machine_count)],
        ["Makine Başına Ortalama Üretim", str(summary.production.average_quantity_per_machine)],
        ["Toplam Fire Oranı (%)", str(summary.defects.total_defect_rate_percent)],
        ["Ortalama Lot Fire Oranı (%)", str(summary.defects.average_lot_defect_rate_percent)],
        ["Ortalama Sıcaklık (°C)", str(summary.environment.average_temperature_c or "-")],
        ["Ortalama Nem (%)", str(summary.environment.average_humidity_percent or "-")],
    ]
    story.append(Paragraph("Genel Özet", styles["Heading2"]))
    story.append(_styled_table(kpi_data))
    story.append(Spacer(1, 0.5 * cm))

    if summary.defects.top_defective_machines:
        story.append(Paragraph("En Çok Hata Veren İlk 3 Makine", styles["Heading2"]))
        rows = [["Makine No", "Toplam Üretim", "Toplam Fire", "Fire Oranı (%)"]] + [
            [m.machine_no, str(m.total_quantity), str(m.total_defect_quantity), str(m.defect_rate_percent)]
            for m in summary.defects.top_defective_machines
        ]
        story.append(_styled_table(rows))
        story.append(Spacer(1, 0.5 * cm))

    if summary.common_downtime_reasons:
        story.append(Paragraph("En Sık Karşılaşılan Duruş Nedenleri", styles["Heading2"]))
        rows = [["Not", "Tekrar Sayısı"]] + [
            [r.note[:80], str(r.occurrence_count)] for r in summary.common_downtime_reasons
        ]
        story.append(_styled_table(rows))
        story.append(Spacer(1, 0.5 * cm))

    if machine_stats:
        story.append(Paragraph("Makine İstatistikleri", styles["Heading2"]))
        rows = [["Makine No", "Dönem", "Lot Sayısı", "Toplam Üretim", "Fire Oranı (%)"]] + [
            [row.machine_no, row.period_label, str(row.lot_count), str(row.total_quantity), str(row.defect_rate_percent)]
            for row in machine_stats
        ]
        story.append(_styled_table(rows))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def _styled_table(rows: list[list[str]]):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    table = Table(rows, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e0f2fe")]),
            ]
        )
    )
    return table
