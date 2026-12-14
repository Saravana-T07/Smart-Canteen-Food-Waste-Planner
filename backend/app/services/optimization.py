import math
from typing import Any, Dict, List, Optional

from scipy.stats import norm

from app.models.tables import CostPolicy, MenuItem


DEFAULT_POLICY_PARAMS = {
    "CONSERVATIVE": {
        "name": "Conservative (Low Waste)",
        "waste_cost_weight": 1.35,
        "shortage_penalty_weight": 0.75,
        "target_service_level": 0.70,
        "safety_stock_z": 0.524,
    },
    "BALANCED": {
        "name": "Balanced (Newsvendor Optimal)",
        "waste_cost_weight": 1.00,
        "shortage_penalty_weight": 1.00,
        "target_service_level": 0.85,
        "safety_stock_z": 1.036,
    },
    "AGGRESSIVE": {
        "name": "Aggressive (High Service Level)",
        "waste_cost_weight": 0.75,
        "shortage_penalty_weight": 1.45,
        "target_service_level": 0.95,
        "safety_stock_z": 1.645,
    },
}


def _normal_expected_shortage_and_waste(q: float, mu: float, sigma: float) -> tuple[float, float]:
    """Compute exact expected leftover (waste) and expected lost sales under N(mu, sigma^2)."""
    if sigma <= 1e-6:
        waste = max(0.0, q - mu)
        lost = max(0.0, mu - q)
        return waste, lost

    z = (q - mu) / sigma
    pdf_z = float(norm.pdf(z))
    cdf_z = float(norm.cdf(z))
    # E[(D - q)+] = sigma * (pdf(z) - z * (1 - cdf(z)))
    expected_lost = max(0.0, sigma * (pdf_z - z * (1.0 - cdf_z)))
    # E[(q - D)+] = (q - mu) + E[(D - q)+]
    expected_waste = max(0.0, (q - mu) + expected_lost)
    return expected_waste, expected_lost


def evaluate_preparation_economics(
    predicted_demand: float,
    uncertainty_std: float,
    menu_item: MenuItem,
    policy_code: str = "BALANCED",
    policy_obj: Optional[CostPolicy] = None,
    custom_shortage_penalty: Optional[float] = None,
    custom_waste_penalty: Optional[float] = None,
    custom_prep_qty: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute Newsvendor-based recommended prep quantity, safety stock, shelf-life safe cap,
    and full cost/profit economics for a given item, demand distribution, and cost policy.
    Satisfies FR-04, NFR-01 (food safety / shelf-life cap), NFR-02 (declared costs), and AT-03.
    """
    mu = max(1.0, float(predicted_demand))
    sigma = max(1.5, float(uncertainty_std) if uncertainty_std > 0 else 0.15 * mu)

    code = (policy_code or "BALANCED").upper()
    policy_defaults = DEFAULT_POLICY_PARAMS.get(code, DEFAULT_POLICY_PARAMS["BALANCED"])
    w_weight = policy_obj.waste_cost_weight if policy_obj else policy_defaults["waste_cost_weight"]
    s_weight = policy_obj.shortage_penalty_weight if policy_obj else policy_defaults["shortage_penalty_weight"]
    base_sl = policy_obj.target_service_level if policy_obj else policy_defaults["target_service_level"]
    policy_name = policy_obj.name if policy_obj else policy_defaults["name"]

    unit_cost = float(menu_item.unit_cost_inr)
    selling_price = float(menu_item.selling_price_inr)
    unit_margin = max(1.0, selling_price - unit_cost)
    shortage_pen = float(
        custom_shortage_penalty if custom_shortage_penalty is not None else menu_item.shortage_penalty_inr
    )
    waste_pen = float(
        custom_waste_penalty if custom_waste_penalty is not None else menu_item.waste_penalty_inr
    )

    # Effective Newsvendor underage (c_u) and overage (c_o) costs weighted by policy
    underage_cost = (unit_margin + shortage_pen) * s_weight
    overage_cost = (unit_cost + waste_pen) * w_weight
    critical_ratio = underage_cost / max(1e-6, underage_cost + overage_cost)

    # Blend analytical Newsvendor fractile with policy target service level for stability
    effective_service_level = min(0.985, max(0.50, 0.65 * critical_ratio + 0.35 * base_sl))
    z_opt = float(norm.ppf(effective_service_level))

    raw_recommended = mu + z_opt * sigma

    # NFR-01: Food-safety / shelf-life guardrail — perishable items with short shelf-life
    # cannot be batched far beyond 95th percentile single-slot demand to prevent unsafe holding.
    shelf_life_cap_multiplier = 1.45 if menu_item.shelf_life_hours <= 3.0 else (1.60 if menu_item.is_perishable else 2.0)
    shelf_life_max_qty = max(1, int(math.ceil(mu * shelf_life_cap_multiplier)))

    if custom_prep_qty is not None:
        recommended_qty = max(0, int(custom_prep_qty))
    else:
        recommended_qty = max(1, min(shelf_life_max_qty, int(math.ceil(raw_recommended))))

    safety_stock = max(0, recommended_qty - int(round(mu)))

    exp_waste_units, exp_lost_units = _normal_expected_shortage_and_waste(
        float(recommended_qty), mu, sigma
    )
    exp_sold_units = max(0.0, mu - exp_lost_units)

    production_cost = recommended_qty * unit_cost
    waste_disposal_cost = exp_waste_units * waste_pen
    total_waste_cost = exp_waste_units * (unit_cost + waste_pen)
    lost_sale_cost = exp_lost_units * (unit_margin + shortage_pen)
    expected_revenue = exp_sold_units * selling_price
    expected_net_profit = expected_revenue - production_cost - waste_disposal_cost - (exp_lost_units * shortage_pen)

    return {
        "policy_code": code,
        "policy_name": policy_name,
        "predicted_demand": round(mu, 2),
        "uncertainty_std": round(sigma, 2),
        "lower_bound": round(max(0.0, mu - 1.645 * sigma), 2),
        "upper_bound": round(mu + 1.645 * sigma, 2),
        "critical_ratio": round(critical_ratio, 4),
        "effective_service_level": round(effective_service_level, 4),
        "recommended_prep_qty": recommended_qty,
        "safety_stock": safety_stock,
        "shelf_life_cap_qty": shelf_life_max_qty,
        "shelf_life_hours": menu_item.shelf_life_hours,
        "expected_sold_units": round(exp_sold_units, 2),
        "expected_waste_units": round(exp_waste_units, 2),
        "expected_lost_units": round(exp_lost_units, 2),
        "production_cost_inr": round(production_cost, 2),
        "expected_waste_cost_inr": round(total_waste_cost, 2),
        "expected_lost_sale_cost_inr": round(lost_sale_cost, 2),
        "expected_revenue_inr": round(expected_revenue, 2),
        "expected_net_profit_inr": round(expected_net_profit, 2),
        "assumptions": {
            "unit_cost_inr": unit_cost,
            "selling_price_inr": selling_price,
            "shortage_penalty_inr": shortage_pen,
            "waste_penalty_inr": waste_pen,
            "shelf_life_hours": menu_item.shelf_life_hours,
        },
    }


def simulate_three_policies(
    predicted_demand: float,
    uncertainty_std: float,
    menu_item: MenuItem,
    policies: List[CostPolicy],
    custom_shortage_penalty: Optional[float] = None,
    custom_waste_penalty: Optional[float] = None,
) -> Dict[str, Any]:
    policy_map = {p.policy_code.upper(): p for p in policies}
    results = []
    for code in ["CONSERVATIVE", "BALANCED", "AGGRESSIVE"]:
        results.append(
            evaluate_preparation_economics(
                predicted_demand=predicted_demand,
                uncertainty_std=uncertainty_std,
                menu_item=menu_item,
                policy_code=code,
                policy_obj=policy_map.get(code),
                custom_shortage_penalty=custom_shortage_penalty,
                custom_waste_penalty=custom_waste_penalty,
            )
        )

    best_profit = max(results, key=lambda r: r["expected_net_profit_inr"])
    return {
        "menu_item_id": menu_item.id,
        "item_name": menu_item.name,
        "meal_slot": menu_item.default_meal_slot,
        "predicted_demand": round(predicted_demand, 2),
        "uncertainty_std": round(uncertainty_std, 2),
        "policies": results,
        "optimal_profit_policy": best_profit["policy_code"],
    }
