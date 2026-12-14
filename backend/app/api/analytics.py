from collections import defaultdict
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.tables import DailySale, ForecastResult, ManagerOverride, MenuItem, ModelVersion, User
from app.services.censoring import get_stockout_warnings
from app.services.validation import compute_data_quality_summary


router = APIRouter(prefix="/analytics", tags=["Module 11: Analytics Dashboard"])


@router.get("/dashboard")
def get_dashboard_analytics(
    location: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(DailySale, MenuItem).join(MenuItem, DailySale.menu_item_id == MenuItem.id)
    if location and location != "All":
        q = q.filter(DailySale.location == location)
    sales_rows = q.order_by(DailySale.service_date.asc()).all()

    total_prepared = sum(s.units_prepared for s, _ in sales_rows)
    total_sold = sum(s.units_sold for s, _ in sales_rows)
    total_leftover = sum(s.leftover_units for s, _ in sales_rows)
    total_revenue = sum(s.units_sold * item.selling_price_inr for s, item in sales_rows)
    total_prod_cost = sum(s.units_prepared * item.unit_cost_inr for s, item in sales_rows)
    total_waste_cost = sum(
        s.leftover_units * (item.unit_cost_inr + item.waste_penalty_inr) for s, item in sales_rows
    )
    net_profit = total_revenue - total_prod_cost - sum(
        s.leftover_units * item.waste_penalty_inr for s, item in sales_rows
    )
    waste_pct = round((total_leftover / total_prepared * 100.0), 2) if total_prepared > 0 else 0.0

    # Daily trend series (Historical + Forecast overlay)
    by_date = defaultdict(lambda: {"prepared": 0, "sold": 0, "leftover": 0, "true_demand": 0.0, "revenue": 0.0, "waste_cost": 0.0})
    sources_map = {}
    collection_dates = []
    for s, item in sales_rows:
        dkey = s.service_date.isoformat()
        by_date[dkey]["prepared"] += s.units_prepared
        by_date[dkey]["sold"] += s.units_sold
        by_date[dkey]["leftover"] += s.leftover_units
        by_date[dkey]["true_demand"] += s.estimated_true_demand or s.units_sold
        by_date[dkey]["revenue"] += s.units_sold * item.selling_price_inr
        by_date[dkey]["waste_cost"] += s.leftover_units * (item.unit_cost_inr + item.waste_penalty_inr)
        sources_map[(s.source_type, s.source_name, s.location)] = s.collected_at.isoformat() if s.collected_at else dkey
        collection_dates.append(s.service_date)

    demand_trends = [
        {
            "date": dkey,
            "prepared": vals["prepared"],
            "sold": vals["sold"],
            "leftover": vals["leftover"],
            "estimated_true_demand": round(vals["true_demand"], 1),
            "revenue_inr": round(vals["revenue"], 2),
            "waste_cost_inr": round(vals["waste_cost"], 2),
            "data_origin": "historical",
        }
        for dkey, vals in sorted(by_date.items())
    ]

    # Item performance (Top selling & Low performing)
    by_item = defaultdict(lambda: {"sold": 0, "prepared": 0, "leftover": 0, "revenue": 0.0, "censored_days": 0})
    for s, item in sales_rows:
        bucket = by_item[item.name]
        bucket["sold"] += s.units_sold
        bucket["prepared"] += s.units_prepared
        bucket["leftover"] += s.leftover_units
        bucket["revenue"] += s.units_sold * item.selling_price_inr
        bucket["censored_days"] += 1 if s.is_stockout_censored else 0

    item_perf = [
        {
            "item_name": name,
            "units_sold": v["sold"],
            "units_prepared": v["prepared"],
            "leftover_units": v["leftover"],
            "waste_pct": round(v["leftover"] / v["prepared"] * 100.0, 2) if v["prepared"] > 0 else 0.0,
            "revenue_inr": round(v["revenue"], 2),
            "censored_days": v["censored_days"],
        }
        for name, v in by_item.items()
    ]
    top_selling = sorted(item_perf, key=lambda x: x["units_sold"], reverse=True)[:7]
    low_performing = sorted(item_perf, key=lambda x: (x["waste_pct"], -x["units_sold"]), reverse=True)[:7]

    # Forecast summary & accuracy
    best_model = (
        db.query(ModelVersion)
        .filter(ModelVersion.is_best.is_(True))
        .order_by(ModelVersion.trained_at.desc())
        .first()
    )
    fc_q = db.query(ForecastResult, MenuItem).join(MenuItem, ForecastResult.menu_item_id == MenuItem.id)
    if location and location != "All":
        fc_q = fc_q.filter(ForecastResult.location == location)
    forecasts = fc_q.order_by(ForecastResult.target_date.desc()).limit(50).all()

    forecast_trend = defaultdict(lambda: {"predicted": 0.0, "recommended_prep": 0, "effective_prep": 0, "has_override": False})
    for fc, _ in forecasts:
        dkey = fc.target_date.isoformat()
        forecast_trend[dkey]["predicted"] += fc.predicted_demand
        forecast_trend[dkey]["recommended_prep"] += fc.recommended_prep_qty
        forecast_trend[dkey]["effective_prep"] += fc.effective_prep_qty
        if fc.data_origin == "override":
            forecast_trend[dkey]["has_override"] = True

    quality = compute_data_quality_summary(db, location=location)
    stockout_warnings = get_stockout_warnings(db, location=location, limit=10)
    overrides_count = db.query(ManagerOverride).count()

    return {
        "kpis": {
            "total_records": len(sales_rows),
            "total_units_prepared": total_prepared,
            "total_units_sold": total_sold,
            "total_leftover_units": total_leftover,
            "total_revenue_inr": round(total_revenue, 2),
            "total_waste_cost_inr": round(total_waste_cost, 2),
            "estimated_net_profit_inr": round(net_profit, 2),
            "waste_percentage": waste_pct,
            "data_quality_score": quality["data_quality_score"],
            "censored_stockout_count": quality["censored_stockout_records"],
            "manager_overrides_count": overrides_count,
            "forecast_accuracy_pct": round(max(0.0, 100.0 - best_model.mape), 2) if best_model else None,
        },
        "best_model": (
            {
                "model_name": best_model.model_name,
                "version_tag": best_model.version_tag,
                "mae": best_model.mae,
                "rmse": best_model.rmse,
                "mape": best_model.mape,
                "r2_score": best_model.r2_score,
                "trained_at": best_model.trained_at.isoformat(),
            }
            if best_model
            else None
        ),
        "demand_trends": demand_trends,
        "forecast_trends": [
            {
                "date": dkey,
                "predicted_demand": round(v["predicted"], 1),
                "recommended_prep_qty": v["recommended_prep"],
                "effective_prep_qty": v["effective_prep"],
                "data_origin": "override" if v["has_override"] else "forecast",
            }
            for dkey, v in sorted(forecast_trend.items())
        ],
        "top_selling_items": top_selling,
        "low_performing_items": low_performing,
        "stockout_warnings": stockout_warnings,
        "data_quality": quality,
        "provenance": {
            "sources": [
                {
                    "source_type": st,
                    "source_name": sn,
                    "location": loc,
                    "last_collected_at": cat,
                }
                for (st, sn, loc), cat in sources_map.items()
            ],
            "date_range_start": min(collection_dates).isoformat() if collection_dates else None,
            "date_range_end": max(collection_dates).isoformat() if collection_dates else None,
        },
    }
