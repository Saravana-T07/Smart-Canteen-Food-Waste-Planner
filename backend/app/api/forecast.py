from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.tables import DailySale, ForecastResult, MenuItem, ModelVersion, User
from app.services.censoring import get_stockout_warnings, recompute_censoring_estimates
from app.services.forecasting import (
    cleanup_untrained_and_duplicate_forecasts,
    generate_forecasts,
    get_trained_item_ids,
    train_and_compare_models,
)


router = APIRouter(prefix="/forecast", tags=["Modules 4 & 5: Forecasting & Stock-Out Censoring"])


class TrainRequest(BaseModel):
    location: Optional[str] = None


class GenerateForecastRequest(BaseModel):
    target_date: Optional[date] = None
    location: str = "Chennai"
    policy_code: str = "BALANCED"
    meal_slot: Optional[str] = None
    menu_item_id: Optional[int] = None
    model_version_id: Optional[int] = None


@router.post("/train")
def train_models(
    payload: TrainRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    try:
        return train_and_compare_models(
            db=db,
            location=payload.location if payload.location != "All" else None,
            user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/models")
def list_model_versions(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    models = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc(), ModelVersion.rmse.asc()).limit(24).all()
    return [
        {
            "id": m.id,
            "model_name": m.model_name,
            "model_type": m.model_type,
            "version_tag": m.version_tag,
            "training_rows": m.training_rows,
            "date_range_start": m.date_range_start.isoformat() if m.date_range_start else None,
            "date_range_end": m.date_range_end.isoformat() if m.date_range_end else None,
            "mae": m.mae,
            "rmse": m.rmse,
            "mape": m.mape,
            "r2_score": m.r2_score,
            "is_best": m.is_best,
            "hyperparameters": m.hyperparameters_json,
            "trained_at": m.trained_at.isoformat(),
        }
        for m in models
    ]


@router.post("/generate")
def run_forecast_generation(
    payload: GenerateForecastRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    target = payload.target_date or (date.today() + timedelta(days=1))
    try:
        rows = generate_forecasts(
            db=db,
            target_date=target,
            location=payload.location,
            policy_code=payload.policy_code,
            meal_slot_filter=payload.meal_slot,
            menu_item_id_filter=payload.menu_item_id,
            model_version_id=payload.model_version_id,
            trigger_reason="manual_forecast",
            user_id=current_user.id,
        )
        return {"target_date": target.isoformat(), "location": payload.location, "count": len(rows), "forecasts": rows}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/meta")
def get_forecast_meta(
    location: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    loc_filter = location if location and location != "All" else None
    trained_ids = get_trained_item_ids(db, location=loc_filter)
    trained_items = (
        db.query(MenuItem)
        .filter(MenuItem.id.in_(trained_ids))
        .order_by(MenuItem.id.asc())
        .all()
        if trained_ids
        else []
    )
    rec_q = db.query(DailySale).filter(DailySale.validation_status != "closure")
    if loc_filter:
        rec_q = rec_q.filter(DailySale.location == loc_filter)
    total_records = rec_q.count()

    fc_q = db.query(ForecastResult.target_date)
    if loc_filter:
        fc_q = fc_q.filter(ForecastResult.location == loc_filter)
    if trained_ids:
        fc_q = fc_q.filter(ForecastResult.menu_item_id.in_(trained_ids))
    latest_fc = fc_q.order_by(ForecastResult.target_date.desc()).first()

    return {
        "unique_trained_items": len(trained_ids),
        "trained_item_ids": trained_ids,
        "trained_item_names": [m.name for m in trained_items],
        "total_training_records": total_records,
        "active_target_date": latest_fc[0].isoformat() if latest_fc else None,
    }


@router.get("/results")
def list_forecast_results(
    target_date: Optional[date] = None,
    location: Optional[str] = None,
    meal_slot: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    loc_filter = location if location and location != "All" else None
    trained_ids = get_trained_item_ids(db, location=loc_filter)
    if not trained_ids:
        return []

    cleanup_untrained_and_duplicate_forecasts(db, location=loc_filter)
    db.commit()

    q = (
        db.query(ForecastResult, MenuItem, ModelVersion)
        .join(MenuItem, ForecastResult.menu_item_id == MenuItem.id)
        .join(ModelVersion, ForecastResult.model_version_id == ModelVersion.id)
        .filter(ForecastResult.menu_item_id.in_(trained_ids))
    )
    if loc_filter:
        q = q.filter(ForecastResult.location == loc_filter)
    if meal_slot and meal_slot != "All":
        q = q.filter(ForecastResult.meal_slot == meal_slot)

    effective_date = target_date
    if effective_date is None:
        latest_row = q.order_by(ForecastResult.target_date.desc()).first()
        if not latest_row:
            return []
        effective_date = latest_row[0].target_date

    q = q.filter(ForecastResult.target_date == effective_date)
    rows = q.order_by(ForecastResult.id.desc()).all()

    # Guarantee strictly one forecast row per unique trained menu_item_id
    deduped = []
    seen_item_ids = set()
    for fc, item, mv in rows:
        if item.id in seen_item_ids:
            continue
        seen_item_ids.add(item.id)
        deduped.append((fc, item, mv))

    deduped.sort(key=lambda tup: tup[1].id)
    return [
        {
            "id": fc.id,
            "target_date": fc.target_date.isoformat(),
            "meal_slot": fc.meal_slot,
            "menu_item_id": item.id,
            "item_name": item.name,
            "category": item.category,
            "location": fc.location,
            "model_name": mv.model_name,
            "model_version": mv.version_tag,
            "predicted_demand": fc.predicted_demand,
            "censoring_adjusted_demand": fc.censoring_adjusted_demand,
            "lower_bound": fc.lower_bound,
            "upper_bound": fc.upper_bound,
            "uncertainty_std": fc.uncertainty_std,
            "recommended_prep_qty": fc.recommended_prep_qty,
            "effective_prep_qty": fc.effective_prep_qty,
            "safety_stock": fc.safety_stock,
            "policy_code": fc.policy_code,
            "expected_waste_units": fc.expected_waste_units,
            "expected_waste_cost_inr": fc.expected_waste_cost_inr,
            "expected_lost_sale_cost_inr": fc.expected_lost_sale_cost_inr,
            "expected_revenue_inr": fc.expected_revenue_inr,
            "expected_net_profit_inr": fc.expected_net_profit_inr,
            "data_origin": fc.data_origin,
            "trigger_reason": fc.trigger_reason,
            "unit_cost_inr": item.unit_cost_inr,
            "selling_price_inr": item.selling_price_inr,
            "shortage_penalty_inr": item.shortage_penalty_inr,
            "waste_penalty_inr": item.waste_penalty_inr,
            "shelf_life_hours": item.shelf_life_hours,
        }
        for fc, item, mv in deduped
    ]


@router.get("/stockout-warnings")
def stockout_warnings(
    location: Optional[str] = None,
    recompute: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if recompute:
        recompute_censoring_estimates(db, location=location)
        db.commit()
    return {"warnings": get_stockout_warnings(db, location=location)}
