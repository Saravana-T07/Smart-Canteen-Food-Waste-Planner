from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.tables import CostPolicy, ForecastResult, MenuItem, User
from app.services.audit import log_audit
from app.services.optimization import evaluate_preparation_economics, simulate_three_policies


router = APIRouter(prefix="/optimization", tags=["Modules 6 & 7: Preparation & Cost Simulator"])


class SimulateRequest(BaseModel):
    menu_item_id: int
    predicted_demand: Optional[float] = Field(default=None, gt=0)
    uncertainty_std: Optional[float] = Field(default=None, ge=0)
    custom_shortage_penalty: Optional[float] = Field(default=None, ge=0)
    custom_waste_penalty: Optional[float] = Field(default=None, ge=0)
    persist_shortage_penalty: bool = False
    forecast_result_id: Optional[int] = None
    apply_policy_code: Optional[str] = None


@router.get("/policies")
def list_cost_policies(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    policies = db.query(CostPolicy).order_by(CostPolicy.id.asc()).all()
    return [
        {
            "id": p.id,
            "policy_code": p.policy_code,
            "name": p.name,
            "description": p.description,
            "waste_cost_weight": p.waste_cost_weight,
            "shortage_penalty_weight": p.shortage_penalty_weight,
            "target_service_level": p.target_service_level,
            "safety_stock_z": p.safety_stock_z,
            "is_default": p.is_default,
        }
        for p in policies
    ]


@router.post("/simulate")
def simulate_cost_policies(
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.query(MenuItem).filter(MenuItem.id == payload.menu_item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found.")

    fc_row = None
    if payload.forecast_result_id:
        fc_row = db.query(ForecastResult).filter(ForecastResult.id == payload.forecast_result_id).first()
    else:
        fc_row = (
            db.query(ForecastResult)
            .filter(ForecastResult.menu_item_id == item.id)
            .order_by(ForecastResult.target_date.desc())
            .first()
        )

    pred_demand = payload.predicted_demand or (fc_row.predicted_demand if fc_row else 80.0)
    unc_std = payload.uncertainty_std or (fc_row.uncertainty_std if fc_row else max(5.0, 0.15 * pred_demand))

    # AT-03: Persist updated shortage penalty if manager commits the change, and recompute forecast row
    if payload.persist_shortage_penalty and payload.custom_shortage_penalty is not None:
        old_penalty = item.shortage_penalty_inr
        item.shortage_penalty_inr = float(payload.custom_shortage_penalty)
        log_audit(
            db,
            action="SHORTAGE_PENALTY_UPDATED",
            entity_type="menu_items",
            entity_id=str(item.id),
            user_id=current_user.id,
            details={
                "item": item.name,
                "previous_shortage_penalty_inr": old_penalty,
                "new_shortage_penalty_inr": item.shortage_penalty_inr,
            },
        )

    policies = db.query(CostPolicy).all()
    simulation = simulate_three_policies(
        predicted_demand=pred_demand,
        uncertainty_std=unc_std,
        menu_item=item,
        policies=policies,
        custom_shortage_penalty=payload.custom_shortage_penalty,
        custom_waste_penalty=payload.custom_waste_penalty,
    )

    if fc_row and (payload.persist_shortage_penalty or payload.apply_policy_code):
        chosen_code = (payload.apply_policy_code or fc_row.policy_code or "BALANCED").upper()
        policy_obj = next((p for p in policies if p.policy_code.upper() == chosen_code), None)
        econ = evaluate_preparation_economics(
            predicted_demand=fc_row.predicted_demand,
            uncertainty_std=fc_row.uncertainty_std,
            menu_item=item,
            policy_code=chosen_code,
            policy_obj=policy_obj,
            custom_shortage_penalty=payload.custom_shortage_penalty,
            custom_waste_penalty=payload.custom_waste_penalty,
        )
        fc_row.policy_code = econ["policy_code"]
        fc_row.recommended_prep_qty = econ["recommended_prep_qty"]
        fc_row.safety_stock = econ["safety_stock"]
        fc_row.expected_waste_units = econ["expected_waste_units"]
        fc_row.expected_waste_cost_inr = econ["expected_waste_cost_inr"]
        fc_row.expected_lost_sale_cost_inr = econ["expected_lost_sale_cost_inr"]
        fc_row.expected_revenue_inr = econ["expected_revenue_inr"]
        fc_row.expected_net_profit_inr = econ["expected_net_profit_inr"]
        if fc_row.data_origin != "override":
            fc_row.effective_prep_qty = econ["recommended_prep_qty"]

    if payload.persist_shortage_penalty or payload.apply_policy_code:
        db.commit()

    return simulation
