import io
from datetime import datetime, timezone
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.tables import DailySale, ForecastResult, ManagerOverride, MenuItem, ModelVersion, WasteRecord
from app.services.censoring import get_stockout_warnings
from app.services.validation import compute_data_quality_summary


def _build_pdf_table(title: str, subtitle: str, headers: list[str], rows: list[list[str]]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), rightMargin=24, leftMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>Smart Canteen Food Waste Planner — {title}</b>", styles["Title"]),
        Paragraph(
            f"{subtitle} | Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    data = [headers] + (rows if rows else [["No records available for the selected filter."] + [""] * (len(headers) - 1)])
    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()


def generate_pdf_report(db: Session, report_type: str, location: Optional[str] = None) -> bytes:
    rtype = report_type.lower()
    loc_label = location or "All Locations"

    if rtype == "forecast":
        q = db.query(ForecastResult, MenuItem).join(MenuItem, ForecastResult.menu_item_id == MenuItem.id)
        if location and location != "All":
            q = q.filter(ForecastResult.location == location)
        rows = []
        for fc, item in q.order_by(ForecastResult.target_date.desc(), MenuItem.id.asc()).limit(60).all():
            rows.append([
                fc.target_date.isoformat(),
                fc.location,
                fc.meal_slot,
                item.name,
                f"{fc.predicted_demand:.1f}",
                f"[{fc.lower_bound:.0f} - {fc.upper_bound:.0f}]",
                str(fc.recommended_prep_qty),
                str(fc.effective_prep_qty),
                fc.policy_code,
                fc.data_origin.upper(),
            ])
        return _build_pdf_table(
            "Demand Forecast Report",
            f"Scope: {loc_label}",
            ["Target Date", "Location", "Slot", "Item", "Forecast", "90% CI", "Rec Prep", "Effective Prep", "Policy", "Origin"],
            rows,
        )

    if rtype == "inventory":
        q = db.query(DailySale, MenuItem).join(MenuItem, DailySale.menu_item_id == MenuItem.id)
        if location and location != "All":
            q = q.filter(DailySale.location == location)
        quality = compute_data_quality_summary(db, location=location)
        rows = []
        for s, item in q.order_by(DailySale.service_date.desc()).limit(60).all():
            rows.append([
                s.service_date.isoformat(),
                s.location,
                s.meal_slot,
                item.name,
                str(s.units_prepared),
                str(s.units_sold),
                str(s.leftover_units),
                s.validation_status,
                "YES" if s.is_stockout_censored else "NO",
                f"{s.estimated_true_demand:.1f}",
            ])
        return _build_pdf_table(
            "Inventory & Reconciliation Report",
            f"Scope: {loc_label} | Data Quality Score: {quality['data_quality_score']}%",
            ["Date", "Location", "Slot", "Item", "Prepared", "Sold", "Leftover", "Status", "Censored", "Est True Demand"],
            rows,
        )

    if rtype == "waste":
        q = db.query(WasteRecord, MenuItem).join(MenuItem, WasteRecord.menu_item_id == MenuItem.id)
        if location and location != "All":
            q = q.filter(WasteRecord.location == location)
        rows = []
        for w, item in q.order_by(WasteRecord.service_date.desc()).limit(60).all():
            rows.append([
                w.service_date.isoformat(),
                w.location,
                w.meal_slot,
                item.name,
                str(w.leftover_units),
                f"INR {w.waste_cost_inr:.2f}",
                w.disposal_reason,
            ])
        return _build_pdf_table(
            "Food Waste Analysis Report",
            f"Scope: {loc_label}",
            ["Date", "Location", "Slot", "Item", "Leftover Units", "Waste Cost", "Disposal Reason"],
            rows,
        )

    if rtype == "cost":
        q = db.query(ForecastResult, MenuItem).join(MenuItem, ForecastResult.menu_item_id == MenuItem.id)
        if location and location != "All":
            q = q.filter(ForecastResult.location == location)
        rows = []
        for fc, item in q.order_by(ForecastResult.target_date.desc()).limit(60).all():
            prod_cost = fc.effective_prep_qty * item.unit_cost_inr
            rows.append([
                fc.target_date.isoformat(),
                item.name,
                fc.policy_code,
                str(fc.effective_prep_qty),
                f"INR {prod_cost:.2f}",
                f"INR {fc.expected_waste_cost_inr:.2f}",
                f"INR {fc.expected_lost_sale_cost_inr:.2f}",
                f"INR {fc.expected_revenue_inr:.2f}",
                f"INR {fc.expected_net_profit_inr:.2f}",
            ])
        return _build_pdf_table(
            "Cost Optimization & Profit Report",
            f"Scope: {loc_label}",
            ["Target Date", "Item", "Policy", "Prep Qty", "Prod Cost", "Exp Waste Cost", "Exp Lost-Sale Cost", "Exp Revenue", "Exp Net Profit"],
            rows,
        )

    raise ValueError(f"Unsupported PDF report type: {report_type}")


def generate_excel_export(db: Session, export_type: str, location: Optional[str] = None) -> bytes:
    etype = export_type.lower()
    wb = Workbook()
    ws = wb.active

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    def _style_header(sheet):
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font

    if etype == "daily_sales":
        ws.title = "Daily Sales Ledger"
        ws.append([
            "Service Date", "Location", "Meal Slot", "Menu Item", "Source Type", "Source Name",
            "Prepared", "Sold", "Leftover", "Validation Status", "Censored", "Est True Demand",
            "Est Lost Demand", "Day Type", "Event Flag", "Weather", "Temp (C)", "Rain (mm)",
        ])
        q = db.query(DailySale, MenuItem).join(MenuItem, DailySale.menu_item_id == MenuItem.id)
        if location and location != "All":
            q = q.filter(DailySale.location == location)
        for s, item in q.order_by(DailySale.service_date.desc()).all():
            ws.append([
                s.service_date.isoformat(), s.location, s.meal_slot, item.name, s.source_type, s.source_name,
                s.units_prepared, s.units_sold, s.leftover_units, s.validation_status, s.is_stockout_censored,
                s.estimated_true_demand, s.estimated_lost_demand, s.day_type, s.event_flag,
                s.weather_condition, s.temperature_c, s.rainfall_mm,
            ])
        _style_header(ws)

    elif etype == "monthly_summary":
        ws.title = "Monthly Summary"
        ws.append([
            "Month", "Location", "Menu Item", "Total Prepared", "Total Sold", "Total Leftover",
            "Waste %", "Revenue (INR)", "Waste Cost (INR)", "Censored Days",
        ])
        q = db.query(DailySale, MenuItem).join(MenuItem, DailySale.menu_item_id == MenuItem.id)
        if location and location != "All":
            q = q.filter(DailySale.location == location)
        agg = {}
        for s, item in q.all():
            key = (s.service_date.strftime("%Y-%m"), s.location, item.name, item.selling_price_inr, item.unit_cost_inr)
            bucket = agg.setdefault(key, [0, 0, 0, 0])
            bucket[0] += s.units_prepared
            bucket[1] += s.units_sold
            bucket[2] += s.leftover_units
            bucket[3] += 1 if s.is_stockout_censored else 0

        for (mon, loc, iname, sprice, ucost), (prep, sold, left, cens) in sorted(agg.items()):
            waste_pct = round((left / prep * 100.0), 2) if prep > 0 else 0.0
            ws.append([
                mon, loc, iname, prep, sold, left, waste_pct,
                round(sold * sprice, 2), round(left * ucost, 2), cens,
            ])
        _style_header(ws)

    elif etype == "ml_predictions":
        ws.title = "ML Predictions"
        ws.append([
            "Target Date", "Location", "Meal Slot", "Menu Item", "Model", "Predicted Demand",
            "Lower Bound", "Upper Bound", "Rec Prep", "Effective Prep", "Safety Stock",
            "Policy", "Exp Waste Cost (INR)", "Exp Net Profit (INR)", "Origin", "Trigger",
        ])
        q = (
            db.query(ForecastResult, MenuItem, ModelVersion)
            .join(MenuItem, ForecastResult.menu_item_id == MenuItem.id)
            .join(ModelVersion, ForecastResult.model_version_id == ModelVersion.id)
        )
        if location and location != "All":
            q = q.filter(ForecastResult.location == location)
        for fc, item, mv in q.order_by(ForecastResult.target_date.desc()).all():
            ws.append([
                fc.target_date.isoformat(), fc.location, fc.meal_slot, item.name, mv.model_name,
                fc.predicted_demand, fc.lower_bound, fc.upper_bound, fc.recommended_prep_qty,
                fc.effective_prep_qty, fc.safety_stock, fc.policy_code,
                fc.expected_waste_cost_inr, fc.expected_net_profit_inr, fc.data_origin, fc.trigger_reason,
            ])
        _style_header(ws)

        # Second sheet: Manager Overrides & Stockout Alerts
        ws2 = wb.create_sheet("Overrides & Stockouts")
        ws2.append(["Type", "Date", "Item", "Detail / Reason", "Previous", "New Value"])
        for ov, item in (
            db.query(ManagerOverride, MenuItem)
            .join(MenuItem, ManagerOverride.menu_item_id == MenuItem.id)
            .order_by(ManagerOverride.created_at.desc())
            .all()
        ):
            ws2.append(["Manager Override", ov.target_date.isoformat(), item.name, ov.reason, ov.previous_value, ov.new_value])
        for warn in get_stockout_warnings(db, location=location, limit=50):
            ws2.append(["Stockout Warning", warn["service_date"], warn["item_name"], warn["message"], warn["units_sold"], warn["estimated_true_demand"]])
        _style_header(ws2)

    else:
        raise ValueError(f"Unsupported Excel export type: {export_type}")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
