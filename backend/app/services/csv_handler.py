import csv
import io
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.tables import DailyPreparation, DailySale, ForecastResult, MenuItem, WasteRecord
from app.services.audit import log_audit
from app.services.censoring import recompute_censoring_estimates
from app.services.forecasting import refresh_forecasts_after_data_change
from app.services.validation import sync_waste_record, validate_sale_equation


TEMPLATE_COLUMNS = [
    "service_date",
    "meal_slot",
    "item_name",
    "location",
    "source_type",
    "source_name",
    "units_prepared",
    "units_sold",
    "leftover_units",
    "price_band",
    "event_flag",
    "day_type",
    "weather_condition",
    "temperature_c",
    "rainfall_mm",
    "notes",
]


def generate_csv_template_bytes() -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(TEMPLATE_COLUMNS)
    # Single header-example comment/row showing valid schema format for Chennai Campus Canteen
    writer.writerow([
        "2026-11-01",
        "Breakfast",
        "Idli",
        "Chennai",
        "College Canteens",
        "Main Campus Canteen Daily Log",
        "180",
        "172",
        "8",
        "Budget",
        "None",
        "Weekday",
        "Clear",
        "30.5",
        "0.0",
        "Standard morning service",
    ])
    return buf.getvalue().encode("utf-8")


def export_sales_csv_bytes(db: Session, location: Optional[str] = None) -> bytes:
    query = (
        db.query(DailySale, MenuItem)
        .join(MenuItem, DailySale.menu_item_id == MenuItem.id)
        .order_by(DailySale.service_date.desc(), DailySale.id.desc())
    )
    if location and location != "All":
        query = query.filter(DailySale.location == location)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        TEMPLATE_COLUMNS
        + [
            "validation_status",
            "is_reconciled",
            "is_stockout_censored",
            "estimated_true_demand",
            "estimated_lost_demand",
            "data_origin",
            "collected_at",
        ]
    )
    for sale, item in query.all():
        writer.writerow([
            sale.service_date.isoformat(),
            sale.meal_slot,
            item.name,
            sale.location,
            sale.source_type,
            sale.source_name,
            sale.units_prepared,
            sale.units_sold,
            sale.leftover_units,
            sale.price_band,
            sale.event_flag,
            sale.day_type,
            sale.weather_condition,
            sale.temperature_c if sale.temperature_c is not None else "",
            sale.rainfall_mm if sale.rainfall_mm is not None else "",
            sale.notes or "",
            sale.validation_status,
            sale.is_reconciled,
            sale.is_stockout_censored,
            sale.estimated_true_demand,
            sale.estimated_lost_demand,
            sale.data_origin,
            sale.collected_at.isoformat() if sale.collected_at else "",
        ])
    return buf.getvalue().encode("utf-8")


def upsert_sale_record(
    db: Session,
    *,
    service_date: date,
    meal_slot: str,
    menu_item: MenuItem,
    location: str,
    source_type: str,
    source_name: str,
    units_prepared: int,
    units_sold: int,
    leftover_units: int,
    price_band: Optional[str] = None,
    event_flag: str = "None",
    day_type: str = "Weekday",
    weather_condition: str = "Clear",
    temperature_c: Optional[float] = None,
    rainfall_mm: Optional[float] = 0.0,
    notes: Optional[str] = None,
    user_id: Optional[int] = None,
    data_origin: str = "historical",
) -> DailySale:
    p_band = price_band or menu_item.price_band
    is_rec, val_status, val_notes = validate_sale_equation(
        units_prepared=units_prepared,
        units_sold=units_sold,
        leftover_units=leftover_units,
        day_type=day_type,
        weather_condition=weather_condition,
        price_band=p_band,
        notes=notes,
    )

    prep = (
        db.query(DailyPreparation)
        .filter(
            DailyPreparation.service_date == service_date,
            DailyPreparation.meal_slot == meal_slot,
            DailyPreparation.menu_item_id == menu_item.id,
            DailyPreparation.location == location,
        )
        .first()
    )
    if prep:
        prep.units_prepared = units_prepared
        prep.source_type = source_type
        prep.source_name = source_name
        prep.notes = notes
    else:
        prep = DailyPreparation(
            service_date=service_date,
            meal_slot=meal_slot,
            menu_item_id=menu_item.id,
            location=location,
            source_type=source_type,
            source_name=source_name,
            units_prepared=units_prepared,
            shelf_life_checked=True,
            notes=notes,
            created_by=user_id,
        )
        db.add(prep)
        db.flush()

    sale = (
        db.query(DailySale)
        .filter(
            DailySale.service_date == service_date,
            DailySale.meal_slot == meal_slot,
            DailySale.menu_item_id == menu_item.id,
            DailySale.location == location,
        )
        .first()
    )
    if sale:
        sale.preparation_id = prep.id
        sale.source_type = source_type
        sale.source_name = source_name
        sale.units_prepared = units_prepared
        sale.units_sold = units_sold
        sale.leftover_units = leftover_units
        sale.price_band = p_band
        sale.event_flag = event_flag
        sale.day_type = day_type
        sale.weather_condition = weather_condition
        sale.temperature_c = temperature_c
        sale.rainfall_mm = rainfall_mm
        sale.is_reconciled = is_rec
        sale.validation_status = val_status
        sale.validation_notes = val_notes
        sale.notes = notes
        sale.data_origin = data_origin
    else:
        sale = DailySale(
            preparation_id=prep.id,
            service_date=service_date,
            meal_slot=meal_slot,
            menu_item_id=menu_item.id,
            location=location,
            source_type=source_type,
            source_name=source_name,
            units_prepared=units_prepared,
            units_sold=units_sold,
            leftover_units=leftover_units,
            price_band=p_band,
            event_flag=event_flag,
            day_type=day_type,
            weather_condition=weather_condition,
            temperature_c=temperature_c,
            rainfall_mm=rainfall_mm,
            is_reconciled=is_rec,
            validation_status=val_status,
            validation_notes=val_notes,
            notes=notes,
            data_origin=data_origin,
            created_by=user_id,
        )
        db.add(sale)
        db.flush()

    sync_waste_record(db, sale, menu_item, user_id=user_id)
    return sale


def clear_training_dataset(db: Session, user_id: Optional[int] = None) -> None:
    """Clear existing sales/preparation/waste/forecast rows before replacing with a new dataset."""
    db.query(ForecastResult).delete()
    db.query(WasteRecord).delete()
    db.query(DailySale).delete()
    db.query(DailyPreparation).delete()
    log_audit(
        db,
        action="DATASET_CLEARED",
        entity_type="daily_sales",
        user_id=user_id,
    )
    db.flush()


def import_csv_dataframe(
    db: Session,
    df: pd.DataFrame,
    default_source_type: str = "College Canteens",
    default_source_name: str = "Uploaded Canteen CSV",
    default_location: str = "Chennai",
    user_id: Optional[int] = None,
    replace_existing: bool = False,
    auto_refresh_forecasts: bool = True,
) -> Dict[str, Any]:
    # Normalize flexible column aliases (supports SRS schema & template schema)
    rename_map = {
        "date": "service_date",
        "item_id": "item_name",
        "menu_item": "item_name",
        "prepared": "units_prepared",
        "quantity_prepared": "units_prepared",
        "sold": "units_sold",
        "quantity_sold": "units_sold",
        "leftover": "leftover_units",
        "quantity_leftover": "leftover_units",
        "weather": "weather_condition",
        "temp": "temperature_c",
        "temperature": "temperature_c",
        "rainfall": "rainfall_mm",
    }
    df = df.rename(columns={c: rename_map.get(c.strip().lower(), c.strip().lower()) for c in df.columns})

    required = {"service_date", "meal_slot", "item_name", "units_prepared", "units_sold", "leftover_units"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing_cols))}")

    if replace_existing:
        clear_training_dataset(db, user_id=user_id)

    items_by_name = {m.name.strip().lower(): m for m in db.query(MenuItem).all()}
    items_by_code = {m.item_code.strip().lower(): m for m in db.query(MenuItem).all()}

    imported = 0
    mismatches = 0
    errors: List[str] = []
    imported_locations = set()

    for idx, row in df.iterrows():
        try:
            raw_item = str(row["item_name"]).strip()
            item = items_by_name.get(raw_item.lower()) or items_by_code.get(raw_item.lower())
            if not item:
                errors.append(f"Row {idx + 1}: Unknown menu item '{raw_item}'.")
                continue

            s_date = pd.to_datetime(row["service_date"]).date()
            meal_slot = str(row["meal_slot"]).strip() or item.default_meal_slot
            prep_qty = int(float(row["units_prepared"]))
            sold_qty = int(float(row["units_sold"]))
            left_qty = int(float(row["leftover_units"]))

            sale = upsert_sale_record(
                db=db,
                service_date=s_date,
                meal_slot=meal_slot,
                menu_item=item,
                location=str(row.get("location") or default_location).strip(),
                source_type=str(row.get("source_type") or default_source_type).strip(),
                source_name=str(row.get("source_name") or default_source_name).strip(),
                units_prepared=prep_qty,
                units_sold=sold_qty,
                leftover_units=left_qty,
                price_band=str(row.get("price_band") or item.price_band).strip(),
                event_flag=str(row.get("event_flag") or "None").strip(),
                day_type=str(row.get("day_type") or ("Weekend" if s_date.weekday() >= 5 else "Weekday")).strip(),
                weather_condition=str(row.get("weather_condition") or "Clear").strip(),
                temperature_c=None if pd.isna(row.get("temperature_c")) or row.get("temperature_c") == "" else float(row["temperature_c"]),
                rainfall_mm=0.0 if pd.isna(row.get("rainfall_mm")) or row.get("rainfall_mm") == "" else float(row["rainfall_mm"]),
                notes=None if pd.isna(row.get("notes")) else str(row.get("notes")),
                user_id=user_id,
                data_origin="historical",
            )
            imported += 1
            imported_locations.add(str(row.get("location") or default_location).strip())
            if not sale.is_reconciled:
                mismatches += 1
        except Exception as exc:
            errors.append(f"Row {idx + 1}: {exc}")

    censor_stats = recompute_censoring_estimates(db)
    log_audit(
        db,
        action="CSV_IMPORTED",
        entity_type="daily_sales",
        entity_id=default_source_name,
        user_id=user_id,
        details={
            "imported_rows": imported,
            "reconciliation_mismatches": mismatches,
            "errors_count": len(errors),
            "censored_rows": censor_stats["censored_rows"],
            "replace_existing": replace_existing,
        },
    )
    db.commit()

    forecast_refresh = None
    if auto_refresh_forecasts and imported > 0:
        refresh_loc = next(iter(imported_locations)) if len(imported_locations) == 1 else None
        forecast_refresh = refresh_forecasts_after_data_change(
            db, location=refresh_loc, user_id=user_id
        )

    return {
        "imported_rows": imported,
        "reconciliation_mismatches": mismatches,
        "censored_rows_detected": censor_stats["censored_rows"],
        "errors": errors[:20],
        "forecast_refresh": forecast_refresh,
    }
