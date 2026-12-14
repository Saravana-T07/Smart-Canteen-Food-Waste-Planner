from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.tables import ForecastResult, ManagerOverride, MenuItem, User
from app.services.audit import log_audit
from app.services.optimization import evaluate_preparation_economics


router = APIRouter(prefix="/overrides", tags=["Module 10: Manager Overrides"])


class OverrideCreateRequest(BaseModel):
    forecast_result_id: int
    override_type: str = Field(pattern="^(forecast|preparation_qty)$")
    new_value: float = Field(ge=0)
    reason: str = Field(min_length=3, max_length=500)


@router.get("")
def list_overrides(
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rows = (
        db.query(ManagerOverride, MenuItem)
        .join(MenuItem, ManagerOverride.menu_item_id == MenuItem.id)
        .options(joinedload(ManagerOverride.manager))
        .order_by(ManagerOverride.created_at.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        {
            "id": ov.id,
            "forecast_result_id": ov.forecast_result_id,
            "target_date": ov.target_date.isoformat(),
            "meal_slot": ov.meal_slot,
            "menu_item_id": item.id,
            "item_name": item.name,
            "override_type": ov.override_type,
            "previous_value": ov.previous_value,
            "new_value": ov.new_value,
            "reason": ov.reason,
            "manager_email": ov.manager.email if ov.manager else "manager",
            "created_at": ov.created_at.isoformat(),
        }
        for ov, item in rows
    ]


@router.post("", status_code=201)
def apply_override(
    payload: OverrideCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    fc = db.query(ForecastResult).filter(ForecastResult.id == payload.forecast_result_id).first()
    if not fc:
        raise HTTPException(status_code=404, detail="Forecast result not found.")
    item = db.query(MenuItem).filter(MenuItem.id == fc.menu_item_id).first()

    if payload.override_type == "forecast":
        prev_val = float(fc.predicted_demand)
        fc.predicted_demand = round(float(payload.new_value), 2)
        fc.censoring_adjusted_demand = fc.predicted_demand
        econ = evaluate_preparation_economics(
            predicted_demand=fc.predicted_demand,
            uncertainty_std=fc.uncertainty_std,
            menu_item=item,
            policy_code=fc.policy_code,
        )
        fc.recommended_prep_qty = econ["recommended_prep_qty"]
        fc.effective_prep_qty = econ["recommended_prep_qty"]
    else:
        prev_val = float(fc.effective_prep_qty)
        fc.effective_prep_qty = int(round(payload.new_value))
        econ = evaluate_preparation_economics(
            predicted_demand=fc.predicted_demand,
            uncertainty_std=fc.uncertainty_std,
            menu_item=item,
            policy_code=fc.policy_code,
            custom_prep_qty=fc.effective_prep_qty,
        )

    fc.expected_waste_units = econ["expected_waste_units"]
    fc.expected_waste_cost_inr = econ["expected_waste_cost_inr"]
    fc.expected_lost_sale_cost_inr = econ["expected_lost_sale_cost_inr"]
    fc.expected_revenue_inr = econ["expected_revenue_inr"]
    fc.expected_net_profit_inr = econ["expected_net_profit_inr"]
    fc.data_origin = "override"

    ov = ManagerOverride(
        forecast_result_id=fc.id,
        target_date=fc.target_date,
        meal_slot=fc.meal_slot,
        menu_item_id=fc.menu_item_id,
        override_type=payload.override_type,
        previous_value=prev_val,
        new_value=float(payload.new_value),
        reason=payload.reason.strip(),
        manager_id=current_user.id,
    )
    db.add(ov)
    db.flush()

    log_audit(
        db,
        action="MANAGER_OVERRIDE_APPLIED",
        entity_type="forecast_results",
        entity_id=str(fc.id),
        user_id=current_user.id,
        details={
            "item": item.name,
            "override_type": payload.override_type,
            "previous_value": prev_val,
            "new_value": payload.new_value,
            "reason": payload.reason.strip(),
        },
    )
    db.commit()
    db.refresh(ov)
    return {
        "override_id": ov.id,
        "forecast_result_id": fc.id,
        "item_name": item.name,
        "override_type": ov.override_type,
        "previous_value": ov.previous_value,
        "new_value": ov.new_value,
        "effective_prep_qty": fc.effective_prep_qty,
        "predicted_demand": fc.predicted_demand,
        "data_origin": fc.data_origin,
        "reason": ov.reason,
        "created_at": ov.created_at.isoformat(),
    }
