from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.stats import norm
from sqlalchemy.orm import Session

from app.models.tables import DailySale, MenuItem


def detect_stockout_censoring(
    units_prepared: int,
    units_sold: int,
    leftover_units: int,
    notes: Optional[str] = None,
) -> bool:
    """Detect whether observed sales are right-censored due to stock-out (FR-03 / AT-01).
    When prepared > 0 and (sold >= prepared or leftover == 0) or early sell-out is noted,
    observed sales cap true customer demand.
    """
    if units_prepared <= 0:
        return False
    note_lower = (notes or "").lower()
    early_sellout_flag = any(
        kw in note_lower
        for kw in ("sold out", "stock-out", "stockout", "early sell", "exhausted", "ran out")
    )
    return (units_sold >= units_prepared) or (leftover_units == 0 and units_sold > 0) or early_sellout_flag


def estimate_true_demand_for_record(
    units_prepared: int,
    units_sold: int,
    is_censored: bool,
    comparable_uncensored_sales: List[float],
    sellout_rate: float = 0.0,
) -> Tuple[float, float]:
    """Estimate unconstrained true demand when a stock-out censors observed sales.

    Uses right-censored truncated normal conditional expectation:
      E[D | D >= Q] = mu + sigma * phi(z) / (1 - Phi(z)), where z = (Q - mu) / sigma
    If comparable uncensored history is sparse or has mu <= Q with tiny variance,
    applies a disciplined statistical uplift proportional to sell-out frequency
    so that prepared=100, sold=100 never assumes true demand = 100.
    """
    if not is_censored:
        return float(units_sold), 0.0

    threshold = float(max(units_prepared, units_sold))
    min_uplift_floor = threshold * (1.10 + min(0.18, sellout_rate * 0.25))

    if len(comparable_uncensored_sales) >= 3:
        arr = np.asarray(comparable_uncensored_sales, dtype=float)
        mu = float(np.mean(arr))
        sigma = float(np.std(arr, ddof=1))
        sigma = max(sigma, max(3.0, 0.12 * max(mu, threshold)))

        z = (threshold - mu) / sigma
        survival = max(1e-4, float(1.0 - norm.cdf(z)))
        mills_ratio = float(norm.pdf(z)) / survival
        cond_exp = mu + sigma * mills_ratio
        estimated = max(cond_exp, min_uplift_floor)
    else:
        estimated = min_uplift_floor

    estimated = round(float(estimated), 2)
    lost_demand = round(max(0.0, estimated - float(units_sold)), 2)
    return estimated, lost_demand


def recompute_censoring_estimates(db: Session, location: Optional[str] = None) -> Dict[str, int]:
    """Re-evaluate stock-out censoring and estimated true/lost demand across daily_sales."""
    query = db.query(DailySale)
    if location and location != "All":
        query = query.filter(DailySale.location == location)
    sales = query.all()

    grouped_uncensored: Dict[Tuple[int, str, str], List[float]] = {}
    grouped_item_uncensored: Dict[Tuple[int, str], List[float]] = {}
    grouped_counts: Dict[Tuple[int, str], List[int]] = {}

    for s in sales:
        censored = detect_stockout_censoring(
            s.units_prepared, s.units_sold, s.leftover_units, s.notes
        )
        s.is_stockout_censored = censored
        item_slot = (s.menu_item_id, s.meal_slot)
        grouped_counts.setdefault(item_slot, [0, 0])
        grouped_counts[item_slot][0] += 1
        if censored:
            grouped_counts[item_slot][1] += 1
        elif s.units_sold > 0:
            grouped_uncensored.setdefault(
                (s.menu_item_id, s.meal_slot, s.day_type), []
            ).append(float(s.units_sold))
            grouped_item_uncensored.setdefault(item_slot, []).append(float(s.units_sold))

    censored_count = 0
    for s in sales:
        item_slot = (s.menu_item_id, s.meal_slot)
        total_cnt, cens_cnt = grouped_counts.get(item_slot, [1, 0])
        sellout_rate = cens_cnt / max(1, total_cnt)

        comparable = grouped_uncensored.get((s.menu_item_id, s.meal_slot, s.day_type), [])
        if len(comparable) < 3:
            comparable = grouped_item_uncensored.get(item_slot, [])

        true_demand, lost_demand = estimate_true_demand_for_record(
            units_prepared=s.units_prepared,
            units_sold=s.units_sold,
            is_censored=s.is_stockout_censored,
            comparable_uncensored_sales=comparable,
            sellout_rate=sellout_rate,
        )
        s.estimated_true_demand = true_demand
        s.estimated_lost_demand = lost_demand
        if s.is_stockout_censored:
            censored_count += 1

    db.flush()
    return {"processed_rows": len(sales), "censored_rows": censored_count}


def get_stockout_warnings(db: Session, location: Optional[str] = None, limit: int = 30) -> List[Dict]:
    query = (
        db.query(DailySale, MenuItem)
        .join(MenuItem, DailySale.menu_item_id == MenuItem.id)
        .filter(DailySale.is_stockout_censored.is_(True))
    )
    if location and location != "All":
        query = query.filter(DailySale.location == location)

    rows = query.order_by(DailySale.service_date.desc()).limit(limit).all()
    warnings = []
    for sale, item in rows:
        lost_rev = round(sale.estimated_lost_demand * max(0.0, item.selling_price_inr - item.unit_cost_inr), 2)
        warnings.append(
            {
                "sale_id": sale.id,
                "service_date": sale.service_date.isoformat(),
                "meal_slot": sale.meal_slot,
                "location": sale.location,
                "menu_item_id": item.id,
                "item_name": item.name,
                "category": item.category,
                "units_prepared": sale.units_prepared,
                "units_sold": sale.units_sold,
                "leftover_units": sale.leftover_units,
                "estimated_true_demand": sale.estimated_true_demand,
                "estimated_lost_demand": sale.estimated_lost_demand,
                "estimated_lost_margin_inr": lost_rev,
                "warning_level": "HIGH" if sale.estimated_lost_demand >= 15 else "MEDIUM",
                "message": (
                    f"Stock-out censored on {sale.service_date.isoformat()}: Prepared={sale.units_prepared}, "
                    f"Sold={sale.units_sold}. True demand estimated at {sale.estimated_true_demand:.1f} units "
                    f"(+{sale.estimated_lost_demand:.1f} hidden demand)."
                ),
            }
        )
    return warnings
