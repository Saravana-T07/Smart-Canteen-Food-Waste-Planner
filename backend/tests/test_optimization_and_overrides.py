from datetime import date
from pathlib import Path

import pandas as pd

from app.models.tables import CostPolicy, MenuItem
from app.services.csv_handler import import_csv_dataframe
from app.services.forecasting import generate_forecasts, train_and_compare_models
from app.services.optimization import simulate_three_policies


def test_at03_shortage_penalty_simulation_and_manager_override(client, admin_headers, db_session):
    """AT-03: Changing shortage penalty updates preparation quantity & expected cost trade-off.
    Also validates 3 policies (Conservative/Balanced/Aggressive), NFR-01 shelf-life cap,
    and Module 10 Manager Override audit logging.
    """
    dosa = db_session.query(MenuItem).filter(MenuItem.name == "Dosa").first()
    policies = db_session.query(CostPolicy).all()

    sim_low_penalty = simulate_three_policies(
        predicted_demand=120.0,
        uncertainty_std=18.0,
        menu_item=dosa,
        policies=policies,
        custom_shortage_penalty=5.0,
    )
    sim_high_penalty = simulate_three_policies(
        predicted_demand=120.0,
        uncertainty_std=18.0,
        menu_item=dosa,
        policies=policies,
        custom_shortage_penalty=120.0,
    )

    bal_low = next(p for p in sim_low_penalty["policies"] if p["policy_code"] == "BALANCED")
    bal_high = next(p for p in sim_high_penalty["policies"] if p["policy_code"] == "BALANCED")
    assert bal_high["recommended_prep_qty"] > bal_low["recommended_prep_qty"]
    assert bal_high["expected_lost_sale_cost_inr"] != bal_low["expected_lost_sale_cost_inr"]

    # Policy ordering: Conservative <= Balanced <= Aggressive
    cons = next(p for p in sim_low_penalty["policies"] if p["policy_code"] == "CONSERVATIVE")
    agg = next(p for p in sim_low_penalty["policies"] if p["policy_code"] == "AGGRESSIVE")
    assert cons["recommended_prep_qty"] <= bal_low["recommended_prep_qty"] <= agg["recommended_prep_qty"]
    # NFR-01 shelf-life safety cap check
    assert agg["recommended_prep_qty"] <= agg["shelf_life_cap_qty"]

    # Manager override integration test
    bench_csv = Path(__file__).resolve().parents[1] / "data" / "indian_campus_canteen_benchmark.csv"
    import_csv_dataframe(db_session, pd.read_csv(bench_csv), default_location="Chennai")
    train_and_compare_models(db_session, location="Chennai")
    forecasts = generate_forecasts(db_session, target_date=date(2026, 12, 3), location="Chennai")
    target_fc = forecasts[0]

    ov_resp = client.post(
        "/api/overrides",
        headers=admin_headers,
        json={
            "forecast_result_id": target_fc["id"],
            "override_type": "preparation_qty",
            "new_value": target_fc["recommended_prep_qty"] + 25,
            "reason": "Hostel alumni breakfast visit confirmed",
        },
    )
    assert ov_resp.status_code == 201
    ov_data = ov_resp.json()
    assert ov_data["data_origin"] == "override"
    assert ov_data["effective_prep_qty"] == target_fc["recommended_prep_qty"] + 25
    assert ov_data["previous_value"] == float(target_fc["recommended_prep_qty"])

    logs_resp = client.get("/api/auth/audit-logs", headers=admin_headers)
    assert logs_resp.status_code == 200
    assert any(l["action"] == "MANAGER_OVERRIDE_APPLIED" for l in logs_resp.json())
