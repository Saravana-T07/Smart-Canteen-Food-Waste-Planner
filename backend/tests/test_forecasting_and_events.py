from datetime import date
from pathlib import Path

import pandas as pd

from app.models.tables import Event
from app.services.csv_handler import import_csv_dataframe
from app.services.forecasting import generate_forecasts, train_and_compare_models


def test_four_models_train_compare_and_at02_event_cancellation(client, admin_headers, db_session):
    """Trains all 4 required models on the 42-day Chennai reference log, verifies metrics,
    and executes AT-02: cancelling a planned event automatically adjusts forecast & prep advice.
    """
    bench_csv = Path(__file__).resolve().parents[1] / "data" / "indian_campus_canteen_benchmark.csv"
    df = pd.read_csv(bench_csv)
    import_res = import_csv_dataframe(db_session, df, default_location="Chennai")
    assert import_res["imported_rows"] == 420
    assert import_res["reconciliation_mismatches"] == 0
    assert import_res["censored_rows_detected"] > 0

    train_res = train_and_compare_models(db_session, location="Chennai")
    assert len(train_res["models"]) == 4
    model_types = {m["model_type"] for m in train_res["models"]}
    assert model_types == {"seasonal_ma", "exponential_smoothing", "random_forest", "xgboost"}
    assert sum(1 for m in train_res["models"] if m["is_best"]) == 1
    for m in train_res["models"]:
        assert m["mae"] >= 0
        assert m["rmse"] >= 0

    target_day = date(2026, 12, 2)
    # Create a major College Event (+45% demand) on target_day
    create_ev = client.post(
        "/api/events",
        headers=admin_headers,
        json={
            "title": "Inter-College Cultural Fest",
            "event_type": "College Event",
            "event_date": target_day.isoformat(),
            "location": "Chennai",
            "demand_multiplier": 1.45,
        },
    )
    assert create_ev.status_code == 201
    event_id = create_ev.json()["event"]["id"]
    assert create_ev.json()["recalculated_forecasts_count"] > 0

    # Ensure forecasts generated with event active reflect boosted demand
    fc_active = generate_forecasts(db_session, target_date=target_day, location="Chennai")
    biryani_active = next(r for r in fc_active if r["item_name"] == "Chicken Biryani")

    # AT-02: Cancel the planned event via API; forecasts must automatically recalculate downward
    cancel_resp = client.post(f"/api/events/{event_id}/cancel", headers=admin_headers)
    assert cancel_resp.status_code == 200
    cancel_data = cancel_resp.json()
    assert cancel_data["event"]["is_cancelled"] is True
    assert cancel_data["recalculated_forecasts_count"] > 0

    biryani_cancelled = next(
        r for r in cancel_data["forecasts"] if r["item_name"] == "Chicken Biryani"
    )
    assert biryani_cancelled["trigger_reason"] == "event_cancelled"
    assert biryani_cancelled["predicted_demand"] < biryani_active["predicted_demand"]
    assert biryani_cancelled["recommended_prep_qty"] < biryani_active["recommended_prep_qty"]
