from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.tables import DailySale, MenuItem, WasteRecord


def validate_sale_equation(
    units_prepared: int,
    units_sold: int,
    leftover_units: int,
    day_type: str = "Weekday",
    weather_condition: str = "Clear",
    price_band: str = "Standard",
    notes: Optional[str] = None,
) -> Tuple[bool, str, str]:
    """Validate FR-01: prepared = sold + leftover (unless documented closure/disposal).
    Returns (is_reconciled, validation_status, validation_notes).
    """
    issues: List[str] = []

    if units_prepared < 0 or units_sold < 0 or leftover_units < 0:
        issues.append("Negative quantities are not permitted.")

    if units_sold > units_prepared:
        issues.append(
            f"units_sold ({units_sold}) exceeds units_prepared ({units_prepared})."
        )

    note_lower = (notes or "").lower()
    is_closure = day_type.lower() in {"closure", "closed", "unusual closure"} or "closure" in note_lower
    has_documented_disposal = "disposal" in note_lower or "spoilage" in note_lower or "donation" in note_lower

    diff = units_prepared - (units_sold + leftover_units)
    if is_closure and units_prepared == 0 and units_sold == 0 and leftover_units == 0:
        return True, "closure", "Documented unusual closure day (NFR-03)."

    if diff != 0:
        if has_documented_disposal:
            return (
                True,
                "documented_disposal",
                f"Variance of {diff} units explained by documented disposal/donation note.",
            )
        issues.append(
            f"Reconciliation mismatch: prepared ({units_prepared}) != sold ({units_sold}) + leftover ({leftover_units}), diff={diff}."
        )

    missing_fields = []
    if not weather_condition or weather_condition.strip().lower() in {"", "unknown", "na", "n/a"}:
        missing_fields.append("weather_condition")
    if not price_band or price_band.strip().lower() in {"", "unknown", "na", "n/a"}:
        missing_fields.append("price_band")
    if not day_type or day_type.strip().lower() in {"", "unknown", "na", "n/a"}:
        missing_fields.append("day_type")

    if issues:
        return False, "mismatch", " ".join(issues)

    if missing_fields:
        return True, "missing_metadata", f"Missing optional/metadata fields: {', '.join(missing_fields)}."

    return True, "valid", "Reconciled: prepared = sold + leftover."


def sync_waste_record(
    db: Session,
    sale: DailySale,
    menu_item: MenuItem,
    user_id: Optional[int] = None,
) -> None:
    existing = (
        db.query(WasteRecord)
        .filter(WasteRecord.daily_sales_id == sale.id)
        .first()
    )
    if sale.leftover_units <= 0:
        if existing:
            db.delete(existing)
        return

    waste_cost = round(
        sale.leftover_units * (menu_item.unit_cost_inr + menu_item.waste_penalty_inr),
        2,
    )
    if existing:
        existing.leftover_units = sale.leftover_units
        existing.waste_cost_inr = waste_cost
        existing.service_date = sale.service_date
        existing.meal_slot = sale.meal_slot
        existing.menu_item_id = sale.menu_item_id
        existing.location = sale.location
    else:
        db.add(
            WasteRecord(
                daily_sales_id=sale.id,
                service_date=sale.service_date,
                meal_slot=sale.meal_slot,
                menu_item_id=sale.menu_item_id,
                location=sale.location,
                leftover_units=sale.leftover_units,
                waste_cost_inr=waste_cost,
                disposal_reason="End-of-slot perishable disposal" if menu_item.is_perishable else "End-of-day leftover",
                recorded_by=user_id,
            )
        )


def compute_data_quality_summary(db: Session, location: Optional[str] = None) -> Dict[str, Any]:
    query = db.query(DailySale)
    if location and location != "All":
        query = query.filter(DailySale.location == location)
    rows = query.all()
    total = len(rows)
    if total == 0:
        return {
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "missing_data_records": 0,
            "closure_records": 0,
            "censored_stockout_records": 0,
            "data_quality_score": 100.0,
            "issues": [],
        }

    valid = sum(1 for r in rows if r.validation_status in {"valid", "documented_disposal"})
    invalid = sum(1 for r in rows if r.validation_status == "mismatch" or not r.is_reconciled)
    missing = sum(
        1
        for r in rows
        if r.validation_status == "missing_metadata"
        or r.temperature_c is None
        or r.rainfall_mm is None
    )
    closures = sum(1 for r in rows if r.validation_status == "closure")
    censored = sum(1 for r in rows if r.is_stockout_censored)

    penalty = (invalid * 1.0 + missing * 0.25) / total
    quality_score = round(max(0.0, min(100.0, (1.0 - penalty) * 100.0)), 2)

    issue_rows = [
        {
            "id": r.id,
            "service_date": r.service_date.isoformat(),
            "meal_slot": r.meal_slot,
            "menu_item_id": r.menu_item_id,
            "location": r.location,
            "units_prepared": r.units_prepared,
            "units_sold": r.units_sold,
            "leftover_units": r.leftover_units,
            "validation_status": r.validation_status,
            "validation_notes": r.validation_notes,
        }
        for r in rows
        if r.validation_status in {"mismatch", "missing_metadata"} or not r.is_reconciled
    ][:50]

    return {
        "total_records": total,
        "valid_records": valid,
        "invalid_records": invalid,
        "missing_data_records": missing,
        "closure_records": closures,
        "censored_stockout_records": censored,
        "data_quality_score": quality_score,
        "issues": issue_rows,
    }
