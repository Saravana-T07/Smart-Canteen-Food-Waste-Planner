import io
from datetime import date
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.models.tables import DailySale, MenuItem, User
from app.services.audit import log_audit
from app.services.censoring import recompute_censoring_estimates
from app.services.csv_handler import (
    clear_training_dataset,
    export_sales_csv_bytes,
    generate_csv_template_bytes,
    import_csv_dataframe,
    upsert_sale_record,
)
from app.services.forecasting import refresh_forecasts_after_data_change
from app.services.validation import compute_data_quality_summary


router = APIRouter(prefix="/data", tags=["Modules 2 & 3: Data Collection & Validation"])


class DailyEntryCreate(BaseModel):
    service_date: date
    meal_slot: str
    menu_item_id: int
    location: str = "Chennai"
    source_type: str = "College Canteens"
    source_name: str = "Canteen Daily Log"
    units_prepared: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    leftover_units: int = Field(ge=0)
    price_band: Optional[str] = None
    event_flag: str = "None"
    day_type: str = "Weekday"
    weather_condition: str = "Clear"
    temperature_c: Optional[float] = None
    rainfall_mm: Optional[float] = 0.0
    notes: Optional[str] = None


class DailyEntryUpdate(BaseModel):
    units_prepared: Optional[int] = Field(default=None, ge=0)
    units_sold: Optional[int] = Field(default=None, ge=0)
    leftover_units: Optional[int] = Field(default=None, ge=0)
    price_band: Optional[str] = None
    event_flag: Optional[str] = None
    day_type: Optional[str] = None
    weather_condition: Optional[str] = None
    temperature_c: Optional[float] = None
    rainfall_mm: Optional[float] = None
    notes: Optional[str] = None


def _serialize_sale(sale: DailySale, item: MenuItem) -> dict:
    return {
        "id": sale.id,
        "service_date": sale.service_date.isoformat(),
        "meal_slot": sale.meal_slot,
        "menu_item_id": item.id,
        "item_name": item.name,
        "category": item.category,
        "location": sale.location,
        "source_type": sale.source_type,
        "source_name": sale.source_name,
        "units_prepared": sale.units_prepared,
        "units_sold": sale.units_sold,
        "leftover_units": sale.leftover_units,
        "price_band": sale.price_band,
        "event_flag": sale.event_flag,
        "day_type": sale.day_type,
        "weather_condition": sale.weather_condition,
        "temperature_c": sale.temperature_c,
        "rainfall_mm": sale.rainfall_mm,
        "is_reconciled": sale.is_reconciled,
        "validation_status": sale.validation_status,
        "validation_notes": sale.validation_notes,
        "is_stockout_censored": sale.is_stockout_censored,
        "estimated_true_demand": sale.estimated_true_demand,
        "estimated_lost_demand": sale.estimated_lost_demand,
        "data_origin": sale.data_origin,
        "notes": sale.notes,
        "collected_at": sale.collected_at.isoformat() if sale.collected_at else None,
    }


@router.get("/entries")
def list_entries(
    location: Optional[str] = None,
    meal_slot: Optional[str] = None,
    menu_item_id: Optional[int] = None,
    validation_status: Optional[str] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(DailySale, MenuItem).join(MenuItem, DailySale.menu_item_id == MenuItem.id)
    if location and location != "All":
        q = q.filter(DailySale.location == location)
    if meal_slot and meal_slot != "All":
        q = q.filter(DailySale.meal_slot == meal_slot)
    if menu_item_id:
        q = q.filter(DailySale.menu_item_id == menu_item_id)
    if validation_status and validation_status != "All":
        q = q.filter(DailySale.validation_status == validation_status)

    rows = q.order_by(DailySale.service_date.desc(), DailySale.id.desc()).limit(min(limit, 1000)).all()
    return [_serialize_sale(sale, item) for sale, item in rows]


@router.post("/entries", status_code=201)
def create_entry(
    payload: DailyEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    item = db.query(MenuItem).filter(MenuItem.id == payload.menu_item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found.")

    sale = upsert_sale_record(
        db=db,
        service_date=payload.service_date,
        meal_slot=payload.meal_slot,
        menu_item=item,
        location=payload.location,
        source_type=payload.source_type,
        source_name=payload.source_name,
        units_prepared=payload.units_prepared,
        units_sold=payload.units_sold,
        leftover_units=payload.leftover_units,
        price_band=payload.price_band,
        event_flag=payload.event_flag,
        day_type=payload.day_type,
        weather_condition=payload.weather_condition,
        temperature_c=payload.temperature_c,
        rainfall_mm=payload.rainfall_mm,
        notes=payload.notes,
        user_id=current_user.id,
        data_origin="actual",
    )
    recompute_censoring_estimates(db, location=payload.location)
    log_audit(
        db,
        action="DAILY_ENTRY_SAVED",
        entity_type="daily_sales",
        entity_id=str(sale.id),
        user_id=current_user.id,
        details={
            "item": item.name,
            "date": payload.service_date.isoformat(),
            "prepared": payload.units_prepared,
            "sold": payload.units_sold,
            "leftover": payload.leftover_units,
            "validation_status": sale.validation_status,
        },
    )
    db.commit()
    refresh_forecasts_after_data_change(db, location=payload.location, user_id=current_user.id)
    db.refresh(sale)
    return _serialize_sale(sale, item)


@router.post("/entries/bulk", status_code=201)
def bulk_create_entries(
    entries: List[DailyEntryCreate],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    saved_count = 0
    mismatch_count = 0
    for entry in entries:
        item = db.query(MenuItem).filter(MenuItem.id == entry.menu_item_id).first()
        if not item:
            continue
        sale = upsert_sale_record(
            db=db,
            service_date=entry.service_date,
            meal_slot=entry.meal_slot,
            menu_item=item,
            location=entry.location,
            source_type=entry.source_type,
            source_name=entry.source_name,
            units_prepared=entry.units_prepared,
            units_sold=entry.units_sold,
            leftover_units=entry.leftover_units,
            price_band=entry.price_band,
            event_flag=entry.event_flag,
            day_type=entry.day_type,
            weather_condition=entry.weather_condition,
            temperature_c=entry.temperature_c,
            rainfall_mm=entry.rainfall_mm,
            notes=entry.notes,
            user_id=current_user.id,
            data_origin="actual",
        )
        saved_count += 1
        if not sale.is_reconciled:
            mismatch_count += 1
    recompute_censoring_estimates(db)
    log_audit(
        db,
        action="BULK_ENTRIES_SAVED",
        entity_type="daily_sales",
        user_id=current_user.id,
        details={"saved_count": saved_count, "mismatch_count": mismatch_count},
    )
    db.commit()
    refresh_forecasts_after_data_change(db, user_id=current_user.id)
    return {"saved_count": saved_count, "reconciliation_mismatches": mismatch_count}


@router.put("/entries/{entry_id}")
def update_entry(
    entry_id: int,
    payload: DailyEntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    sale = db.query(DailySale).filter(DailySale.id == entry_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Daily entry not found.")
    item = db.query(MenuItem).filter(MenuItem.id == sale.menu_item_id).first()

    updated = upsert_sale_record(
        db=db,
        service_date=sale.service_date,
        meal_slot=sale.meal_slot,
        menu_item=item,
        location=sale.location,
        source_type=sale.source_type,
        source_name=sale.source_name,
        units_prepared=payload.units_prepared if payload.units_prepared is not None else sale.units_prepared,
        units_sold=payload.units_sold if payload.units_sold is not None else sale.units_sold,
        leftover_units=payload.leftover_units if payload.leftover_units is not None else sale.leftover_units,
        price_band=payload.price_band if payload.price_band is not None else sale.price_band,
        event_flag=payload.event_flag if payload.event_flag is not None else sale.event_flag,
        day_type=payload.day_type if payload.day_type is not None else sale.day_type,
        weather_condition=payload.weather_condition if payload.weather_condition is not None else sale.weather_condition,
        temperature_c=payload.temperature_c if payload.temperature_c is not None else sale.temperature_c,
        rainfall_mm=payload.rainfall_mm if payload.rainfall_mm is not None else sale.rainfall_mm,
        notes=payload.notes if payload.notes is not None else sale.notes,
        user_id=current_user.id,
        data_origin=sale.data_origin,
    )
    recompute_censoring_estimates(db, location=sale.location)
    log_audit(
        db,
        action="DAILY_ENTRY_UPDATED",
        entity_type="daily_sales",
        entity_id=str(entry_id),
        user_id=current_user.id,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    refresh_forecasts_after_data_change(db, location=sale.location, user_id=current_user.id)
    db.refresh(updated)
    return _serialize_sale(updated, item)


@router.delete("/entries/{entry_id}")
def delete_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    sale = db.query(DailySale).filter(DailySale.id == entry_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Daily entry not found.")
    sale_loc = sale.location
    db.delete(sale)
    log_audit(
        db,
        action="DAILY_ENTRY_DELETED",
        entity_type="daily_sales",
        entity_id=str(entry_id),
        user_id=current_user.id,
    )
    db.commit()
    refresh_forecasts_after_data_change(db, location=sale_loc, user_id=current_user.id)
    return {"status": "deleted", "id": entry_id}


@router.delete("/clear")
def clear_dataset(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    clear_training_dataset(db, user_id=current_user.id)
    db.commit()
    return {"status": "cleared"}


@router.post("/import-csv")
async def import_csv(
    file: UploadFile = File(...),
    source_type: str = Form("College Canteens"),
    source_name: str = Form("Uploaded Canteen CSV"),
    location: str = Form("Chennai"),
    replace_existing: bool = Form(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    raw = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw))
        result = import_csv_dataframe(
            db=db,
            df=df,
            default_source_type=source_type,
            default_source_name=source_name,
            default_location=location,
            user_id=current_user.id,
            replace_existing=replace_existing,
            auto_refresh_forecasts=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}")
    return result


@router.post("/import-benchmark")
def import_benchmark_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    """Imports the transparent, deterministic 42-day Chennai Campus Canteen Reference Log
    from backend/data/indian_campus_canteen_benchmark.csv when explicitly requested by the user.
    """
    settings = get_settings()
    csv_path = settings.data_dir / "indian_campus_canteen_benchmark.csv"
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail="Reference benchmark CSV file not found.")
    df = pd.read_csv(csv_path)
    result = import_csv_dataframe(
        db=db,
        df=df,
        default_source_type="College Canteens",
        default_source_name="Chennai Campus Canteen Reference Log (42 Days)",
        default_location="Chennai",
        user_id=current_user.id,
    )
    return result


@router.get("/template")
def download_csv_template():
    content = generate_csv_template_bytes()
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=smart_canteen_import_template.csv"},
    )


@router.get("/export-csv")
def export_csv(
    location: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    content = export_sales_csv_bytes(db, location=location)
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=smart_canteen_sales_export.csv"},
    )


@router.get("/quality")
def get_data_quality(
    location: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return compute_data_quality_summary(db, location=location)
