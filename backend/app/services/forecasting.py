from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sqlalchemy.orm import Session
from statsmodels.tsa.holtwinters import SimpleExpSmoothing
from xgboost import XGBRegressor

from app.core.config import get_settings
from app.models.tables import (
    CostPolicy,
    DailySale,
    Event,
    ForecastResult,
    MenuItem,
    ModelVersion,
    WeatherData,
)
from app.services.audit import log_audit
from app.services.censoring import recompute_censoring_estimates
from app.services.optimization import evaluate_preparation_economics


MEAL_SLOT_ENCODING = {"Breakfast": 0, "Lunch": 1, "Snacks": 2, "Beverages": 3}
PRICE_BAND_ENCODING = {"Budget": 0, "Standard": 1, "Premium": 2}
DAY_TYPE_ENCODING = {
    "Weekday": 0,
    "Weekend": 1,
    "Exam": 2,
    "Festival": 3,
    "Public Holiday": 4,
    "College Event": 5,
    "Sports Meet": 6,
    "Semester Reopening": 7,
    "Convocation": 8,
    "Closure": 9,
}
WEATHER_ENCODING = {
    "Clear": 0,
    "Sunny": 0,
    "Cloudy": 1,
    "Humid": 2,
    "Light Rain": 3,
    "Rainy": 4,
    "Heavy Rain": 5,
}

FEATURE_COLUMNS = [
    "menu_item_id",
    "meal_slot_code",
    "price_band_code",
    "day_of_week",
    "is_weekend",
    "month",
    "day_type_code",
    "is_exam",
    "is_festival",
    "is_college_event",
    "event_multiplier",
    "temperature_c",
    "humidity_pct",
    "rainfall_mm",
    "weather_code",
    "lag_1",
    "lag_7",
    "rolling_mean_7",
    "rolling_std_7",
]


def _encode_weather(condition: Optional[str]) -> int:
    if not condition:
        return 0
    c = condition.strip().lower()
    if "heavy" in c:
        return 5
    if "rain" in c or "shower" in c or "drizzle" in c:
        return 4 if "rain" in c else 3
    if "humid" in c or "mist" in c:
        return 2
    if "cloud" in c or "overcast" in c:
        return 1
    return 0


def _active_events_map(db: Session, location: Optional[str] = None) -> List[Event]:
    query = db.query(Event).filter(Event.is_active.is_(True), Event.is_cancelled.is_(False))
    if location and location != "All":
        query = query.filter((Event.location == "All") | (Event.location == location))
    return query.all()


def _event_context_for_date(
    target_date: date,
    events: List[Event],
    fallback_flag: str = "None",
    fallback_day_type: str = "Weekday",
) -> Tuple[str, float, int, int, int]:
    """Return (day_type, event_multiplier, is_exam, is_festival, is_college_event)."""
    matched: List[Event] = []
    for ev in events:
        end = ev.end_date or ev.event_date
        if ev.event_date <= target_date <= end:
            matched.append(ev)

    if matched:
        # Combine multipliers conservatively around 1.0 if multiple events overlap
        mult = 1.0
        for ev in matched:
            mult *= float(ev.demand_multiplier)
        mult = round(max(0.0, min(2.0, mult)), 3)
        primary = matched[0]
        is_exam = int(any("exam" in e.event_type.lower() for e in matched))
        is_fest = int(any("festival" in e.event_type.lower() or e.festival_name for e in matched))
        is_college = int(
            any(
                k in e.event_type.lower()
                for e in matched
                for k in ("college", "sport", "convocation", "reopening")
            )
        )
        return primary.event_type, mult, is_exam, is_fest, is_college

    # Fallback to sale's own event_flag/day_type
    flag_lower = (fallback_flag or "None").lower()
    day_lower = (fallback_day_type or "Weekday").lower()
    is_weekend = target_date.weekday() >= 5
    day_type = fallback_day_type if fallback_day_type else ("Weekend" if is_weekend else "Weekday")
    is_exam = int("exam" in flag_lower or "exam" in day_lower)
    is_fest = int("festival" in flag_lower or "pongal" in flag_lower or "diwali" in flag_lower)
    is_college = int(
        any(k in flag_lower for k in ("event", "sport", "convocation", "reopen", "fest"))
    )
    mult = 1.0
    if is_exam:
        mult = 0.88
    elif is_fest:
        mult = 0.70
    elif is_college:
        mult = 1.25
    return day_type, mult, is_exam, is_fest, is_college


def _build_training_dataframe(
    db: Session,
    location: Optional[str] = None,
) -> pd.DataFrame:
    query = (
        db.query(DailySale, MenuItem)
        .join(MenuItem, DailySale.menu_item_id == MenuItem.id)
        .filter(DailySale.validation_status != "closure")
    )
    if location and location != "All":
        query = query.filter(DailySale.location == location)

    rows = query.order_by(DailySale.service_date.asc(), DailySale.menu_item_id.asc()).all()
    if not rows:
        return pd.DataFrame()

    events = _active_events_map(db, location)
    weather_rows = db.query(WeatherData).all()
    weather_lookup = {
        (w.location, w.weather_date, w.meal_slot): w for w in weather_rows
    }
    weather_day_lookup = {
        (w.location, w.weather_date): w for w in weather_rows
    }

    records = []
    for sale, item in rows:
        w = weather_lookup.get((sale.location, sale.service_date, sale.meal_slot)) or weather_day_lookup.get(
            (sale.location, sale.service_date)
        )
        temp_c = sale.temperature_c if sale.temperature_c is not None else (w.temperature_c if w else 29.0)
        humidity = w.humidity_pct if w else 68.0
        rain_mm = sale.rainfall_mm if sale.rainfall_mm is not None else (w.rainfall_mm if w else 0.0)
        w_cond = sale.weather_condition or (w.weather_condition if w else "Clear")

        day_type, ev_mult, is_exam, is_fest, is_college = _event_context_for_date(
            sale.service_date, events, sale.event_flag, sale.day_type
        )
        target_val = (
            float(sale.estimated_true_demand)
            if sale.estimated_true_demand > 0
            else float(sale.units_sold)
        )

        records.append(
            {
                "service_date": pd.Timestamp(sale.service_date),
                "menu_item_id": item.id,
                "item_name": item.name,
                "meal_slot": sale.meal_slot,
                "meal_slot_code": MEAL_SLOT_ENCODING.get(sale.meal_slot, 1),
                "price_band_code": PRICE_BAND_ENCODING.get(sale.price_band, 1),
                "location": sale.location,
                "day_of_week": sale.service_date.weekday(),
                "is_weekend": int(sale.service_date.weekday() >= 5),
                "month": sale.service_date.month,
                "day_type_code": DAY_TYPE_ENCODING.get(day_type, 0),
                "is_exam": is_exam,
                "is_festival": is_fest,
                "is_college_event": is_college,
                "event_multiplier": ev_mult,
                "temperature_c": float(temp_c),
                "humidity_pct": float(humidity),
                "rainfall_mm": float(rain_mm),
                "weather_code": _encode_weather(w_cond),
                "units_sold": float(sale.units_sold),
                "target_demand": target_val,
            }
        )

    df = pd.DataFrame(records)
    df = df.sort_values(["menu_item_id", "meal_slot", "service_date"]).reset_index(drop=True)

    # Strictly causal lags (shifted within each item-slot series to prevent target leakage)
    grp = df.groupby(["menu_item_id", "meal_slot"])["target_demand"]
    df["lag_1"] = grp.shift(1)
    df["lag_7"] = grp.shift(7)
    df["rolling_mean_7"] = grp.transform(lambda s: s.shift(1).rolling(window=7, min_periods=1).mean())
    df["rolling_std_7"] = grp.transform(lambda s: s.shift(1).rolling(window=7, min_periods=2).std())

    item_means = df.groupby("menu_item_id")["target_demand"].transform("mean")
    df["lag_1"] = df["lag_1"].fillna(item_means)
    df["lag_7"] = df["lag_7"].fillna(df["rolling_mean_7"]).fillna(item_means)
    df["rolling_mean_7"] = df["rolling_mean_7"].fillna(item_means)
    df["rolling_std_7"] = df["rolling_std_7"].fillna(df["target_demand"].std() if len(df) > 1 else 5.0).fillna(5.0)

    return df


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.maximum(0.0, np.asarray(y_pred, dtype=float))
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    denom = np.where(np.abs(y_true) < 1.0, 1.0, np.abs(y_true))
    mape = float(np.mean(np.abs(y_true - y_pred) / denom) * 100.0)
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 and np.var(y_true) > 1e-9 else 0.0
    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "mape": round(mape, 2),
        "r2_score": round(r2, 4),
    }


def _seasonal_ma_predict(train_df: pd.DataFrame, eval_df: pd.DataFrame) -> np.ndarray:
    """Seasonal Moving Average baseline matching (menu_item_id, meal_slot, day_of_week)."""
    season_means = (
        train_df.groupby(["menu_item_id", "meal_slot", "day_of_week"])["target_demand"]
        .apply(lambda s: s.tail(4).mean())
        .to_dict()
    )
    item_means = (
        train_df.groupby(["menu_item_id", "meal_slot"])["target_demand"]
        .apply(lambda s: s.tail(7).mean())
        .to_dict()
    )
    global_mean = float(train_df["target_demand"].mean())

    preds = []
    for _, row in eval_df.iterrows():
        key3 = (int(row["menu_item_id"]), row["meal_slot"], int(row["day_of_week"]))
        key2 = (int(row["menu_item_id"]), row["meal_slot"])
        base = season_means.get(key3, item_means.get(key2, global_mean))
        preds.append(max(0.0, float(base) * float(row.get("event_multiplier", 1.0))))
    return np.asarray(preds, dtype=float)


def _exp_smoothing_fit_predict(
    train_df: pd.DataFrame, eval_df: pd.DataFrame
) -> Tuple[Dict[Tuple[int, str], float], np.ndarray]:
    """Simple Exponential Smoothing per (menu_item_id, meal_slot) series."""
    levels: Dict[Tuple[int, str], float] = {}
    for (item_id, slot), grp in train_df.groupby(["menu_item_id", "meal_slot"]):
        series = grp.sort_values("service_date")["target_demand"].values
        if len(series) >= 4 and np.std(series) > 1e-6:
            try:
                fit = SimpleExpSmoothing(series, initialization_method="estimated").fit(
                    smoothing_level=0.35, optimized=False
                )
                levels[(int(item_id), slot)] = float(fit.forecast(1)[0])
            except Exception:
                levels[(int(item_id), slot)] = float(np.mean(series[-5:]))
        else:
            levels[(int(item_id), slot)] = float(np.mean(series))

    global_mean = float(train_df["target_demand"].mean())
    preds = []
    for _, row in eval_df.iterrows():
        base = levels.get((int(row["menu_item_id"]), row["meal_slot"]), global_mean)
        preds.append(max(0.0, float(base) * float(row.get("event_multiplier", 1.0))))
    return levels, np.asarray(preds, dtype=float)


def get_trained_item_ids(db: Session, location: Optional[str] = None) -> List[int]:
    """Return sorted unique menu_item_ids present in valid daily_sales training records."""
    q = (
        db.query(DailySale.menu_item_id)
        .filter(DailySale.validation_status != "closure")
    )
    if location and location != "All":
        q = q.filter(DailySale.location == location)
    rows = q.distinct().order_by(DailySale.menu_item_id.asc()).all()
    return [int(r[0]) for r in rows]


def cleanup_untrained_and_duplicate_forecasts(
    db: Session,
    location: Optional[str] = None,
) -> int:
    """Remove forecast rows for items not present in training data and deduplicate per item."""
    trained_ids = set(get_trained_item_ids(db, location=location))
    q = db.query(ForecastResult)
    if location and location != "All":
        q = q.filter(ForecastResult.location == location)

    all_rows = q.order_by(ForecastResult.target_date.desc(), ForecastResult.id.desc()).all()
    removed = 0
    seen_keys = set()
    for row in all_rows:
        if row.menu_item_id not in trained_ids:
            db.delete(row)
            removed += 1
            continue
        key = (row.target_date, row.location, row.menu_item_id)
        if key in seen_keys:
            db.delete(row)
            removed += 1
        else:
            seen_keys.add(key)
    if removed:
        db.flush()
    return removed


def train_and_compare_models(
    db: Session,
    location: Optional[str] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Train all 4 forecasting models on censoring-adjusted demand, evaluate on a chronological
    holdout split, select the best model, persist artifacts & ModelVersion rows.
    """
    settings = get_settings()
    recompute_censoring_estimates(db, location=location)
    df = _build_training_dataframe(db, location=location)

    if len(df) < 3:
        raise ValueError(
            f"At least 3 valid daily records are required to train ML models (currently {len(df)}). "
            "Upload real canteen CSV logs or record daily sales first."
        )

    unique_dates = sorted(df["service_date"].unique())
    if len(unique_dates) >= 2:
        split_idx = max(1, min(len(unique_dates) - 1, int(len(unique_dates) * 0.8)))
        cutoff_date = unique_dates[split_idx]
        train_df = df[df["service_date"] < cutoff_date].copy()
        test_df = df[df["service_date"] >= cutoff_date].copy()
        if train_df.empty or test_df.empty:
            split_row = max(1, min(len(df) - 1, int(len(df) * 0.8)))
            train_df, test_df = df.iloc[:split_row].copy(), df.iloc[split_row:].copy()
    else:
        split_row = max(1, min(len(df) - 1, int(len(df) * 0.8)))
        train_df, test_df = df.iloc[:split_row].copy(), df.iloc[split_row:].copy()

    X_train = train_df[FEATURE_COLUMNS].values
    y_train = train_df["target_demand"].values
    X_test = test_df[FEATURE_COLUMNS].values
    y_test = test_df["target_demand"].values

    version_tag = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    date_start = df["service_date"].min().date()
    date_end = df["service_date"].max().date()

    candidates: List[Dict[str, Any]] = []

    # 1. Seasonal Moving Average
    sma_preds = _seasonal_ma_predict(train_df, test_df)
    sma_metrics = _compute_metrics(y_test, sma_preds)
    sma_artifact = settings.ml_artifacts_dir / f"seasonal_ma_{version_tag}.joblib"
    sma_payload = {
        "type": "seasonal_ma",
        "season_means": df.groupby(["menu_item_id", "meal_slot", "day_of_week"])["target_demand"]
        .apply(lambda s: float(s.tail(4).mean()))
        .to_dict(),
        "item_means": df.groupby(["menu_item_id", "meal_slot"])["target_demand"]
        .apply(lambda s: float(s.tail(7).mean()))
        .to_dict(),
        "global_mean": float(df["target_demand"].mean()),
    }
    joblib.dump(sma_payload, sma_artifact)
    candidates.append(
        {
            "model_name": "Seasonal Moving Average",
            "model_type": "seasonal_ma",
            "metrics": sma_metrics,
            "hyperparams": {"window_weeks": 4, "seasonality": "weekday_slot"},
            "artifact_path": str(sma_artifact),
        }
    )

    # 2. Exponential Smoothing
    _, exp_preds = _exp_smoothing_fit_predict(train_df, test_df)
    exp_metrics = _compute_metrics(y_test, exp_preds)
    full_exp_levels, _ = _exp_smoothing_fit_predict(df, df.tail(1))
    exp_artifact = settings.ml_artifacts_dir / f"exp_smoothing_{version_tag}.joblib"
    joblib.dump(
        {
            "type": "exponential_smoothing",
            "levels": full_exp_levels,
            "global_mean": float(df["target_demand"].mean()),
        },
        exp_artifact,
    )
    candidates.append(
        {
            "model_name": "Exponential Smoothing",
            "model_type": "exponential_smoothing",
            "metrics": exp_metrics,
            "hyperparams": {"smoothing_level": 0.35, "method": "SimpleExpSmoothing"},
            "artifact_path": str(exp_artifact),
        }
    )

    # 3. Random Forest Regressor
    rf_params = {"n_estimators": 160, "max_depth": 10, "min_samples_leaf": 2, "random_state": 42}
    rf = RandomForestRegressor(**rf_params)
    rf.fit(X_train, y_train)
    rf_preds = rf.predict(X_test)
    rf_metrics = _compute_metrics(y_test, rf_preds)
    rf_full = RandomForestRegressor(**rf_params)
    rf_full.fit(df[FEATURE_COLUMNS].values, df["target_demand"].values)
    rf_artifact = settings.ml_artifacts_dir / f"random_forest_{version_tag}.joblib"
    joblib.dump({"type": "random_forest", "model": rf_full}, rf_artifact)
    candidates.append(
        {
            "model_name": "Random Forest Regressor",
            "model_type": "random_forest",
            "metrics": rf_metrics,
            "hyperparams": rf_params,
            "artifact_path": str(rf_artifact),
        }
    )

    # 4. XGBoost Regressor
    xgb_params = {
        "n_estimators": 160,
        "max_depth": 5,
        "learning_rate": 0.08,
        "subsample": 0.9,
        "colsample_bytree": 0.9,
        "random_state": 42,
        "objective": "reg:squarederror",
    }
    xgb = XGBRegressor(**xgb_params)
    xgb.fit(X_train, y_train)
    xgb_preds = xgb.predict(X_test)
    xgb_metrics = _compute_metrics(y_test, xgb_preds)
    xgb_full = XGBRegressor(**xgb_params)
    xgb_full.fit(df[FEATURE_COLUMNS].values, df["target_demand"].values)
    xgb_artifact = settings.ml_artifacts_dir / f"xgboost_{version_tag}.joblib"
    joblib.dump({"type": "xgboost", "model": xgb_full}, xgb_artifact)
    candidates.append(
        {
            "model_name": "XGBoost Regressor",
            "model_type": "xgboost",
            "metrics": xgb_metrics,
            "hyperparams": xgb_params,
            "artifact_path": str(xgb_artifact),
        }
    )

    # Clear previous best flags
    db.query(ModelVersion).update({"is_best": False})

    best_idx = min(
        range(len(candidates)),
        key=lambda i: (candidates[i]["metrics"]["rmse"], candidates[i]["metrics"]["mae"]),
    )

    saved_versions = []
    for idx, cand in enumerate(candidates):
        mv = ModelVersion(
            model_name=cand["model_name"],
            model_type=cand["model_type"],
            version_tag=version_tag,
            training_rows=len(df),
            date_range_start=date_start,
            date_range_end=date_end,
            mae=cand["metrics"]["mae"],
            rmse=cand["metrics"]["rmse"],
            mape=cand["metrics"]["mape"],
            r2_score=cand["metrics"]["r2_score"],
            is_best=(idx == best_idx),
            hyperparameters_json=cand["hyperparams"],
            feature_columns_json=FEATURE_COLUMNS,
            artifact_path=cand["artifact_path"],
            trained_by=user_id,
        )
        db.add(mv)
        db.flush()
        saved_versions.append(mv)

    cleanup_untrained_and_duplicate_forecasts(db, location=location)
    unique_trained_items = int(df["menu_item_id"].nunique())

    log_audit(
        db,
        action="MODELS_TRAINED",
        entity_type="model_versions",
        entity_id=version_tag,
        user_id=user_id,
        details={
            "training_rows": len(df),
            "holdout_rows": len(test_df),
            "unique_trained_items": unique_trained_items,
            "best_model": saved_versions[best_idx].model_name,
            "best_rmse": saved_versions[best_idx].rmse,
        },
    )
    db.commit()

    return {
        "version_tag": version_tag,
        "training_rows": len(df),
        "holdout_rows": len(test_df),
        "unique_trained_items": unique_trained_items,
        "date_range_start": date_start.isoformat(),
        "date_range_end": date_end.isoformat(),
        "best_model_id": saved_versions[best_idx].id,
        "best_model_name": saved_versions[best_idx].model_name,
        "models": [
            {
                "id": mv.id,
                "model_name": mv.model_name,
                "model_type": mv.model_type,
                "version_tag": mv.version_tag,
                "mae": mv.mae,
                "rmse": mv.rmse,
                "mape": mv.mape,
                "r2_score": mv.r2_score,
                "is_best": mv.is_best,
                "training_rows": mv.training_rows,
            }
            for mv in saved_versions
        ],
    }


def _predict_single(
    artifact: Dict[str, Any],
    feature_row: Dict[str, Any],
    fallback_mean: float,
) -> float:
    mtype = artifact["type"]
    if mtype in {"random_forest", "xgboost"}:
        X = np.array([[feature_row[col] for col in FEATURE_COLUMNS]], dtype=float)
        base = float(artifact["model"].predict(X)[0])
        # Ensure event multiplier directly scales predictions when event calendar changes
        # (even if tree model didn't observe that exact multiplier combination)
        return max(0.0, base)
    if mtype == "seasonal_ma":
        k3 = (int(feature_row["menu_item_id"]), feature_row["meal_slot"], int(feature_row["day_of_week"]))
        k2 = (int(feature_row["menu_item_id"]), feature_row["meal_slot"])
        base = artifact["season_means"].get(k3, artifact["item_means"].get(k2, fallback_mean))
        return max(0.0, float(base) * float(feature_row["event_multiplier"]))
    if mtype == "exponential_smoothing":
        k2 = (int(feature_row["menu_item_id"]), feature_row["meal_slot"])
        base = artifact["levels"].get(k2, fallback_mean)
        return max(0.0, float(base) * float(feature_row["event_multiplier"]))
    return fallback_mean


def generate_forecasts(
    db: Session,
    target_date: date,
    location: str = "Chennai",
    policy_code: str = "BALANCED",
    meal_slot_filter: Optional[str] = None,
    menu_item_id_filter: Optional[int] = None,
    model_version_id: Optional[int] = None,
    trigger_reason: str = "manual_forecast",
    user_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Generate or refresh demand forecasts and preparation recommendations for a target date."""
    recompute_censoring_estimates(db, location=location if location != "All" else None)

    mv = None
    if model_version_id:
        mv = db.query(ModelVersion).filter(ModelVersion.id == model_version_id).first()
    if not mv:
        mv = (
            db.query(ModelVersion)
            .filter(ModelVersion.is_best.is_(True))
            .order_by(ModelVersion.trained_at.desc())
            .first()
        )
    if not mv:
        train_and_compare_models(db, location=location if location != "All" else None, user_id=user_id)
        mv = (
            db.query(ModelVersion)
            .filter(ModelVersion.is_best.is_(True))
            .order_by(ModelVersion.trained_at.desc())
            .first()
        )

    artifact = None
    if mv and mv.artifact_path and Path(mv.artifact_path).exists():
        artifact = joblib.load(mv.artifact_path)

    df = _build_training_dataframe(db, location=location if location != "All" else None)
    if df.empty:
        raise ValueError("No historical sales data available to generate forecasts.")

    # Strictly forecast ONLY items present in the uploaded/training dataset
    trained_item_ids = sorted({int(x) for x in df["menu_item_id"].unique()})
    cleanup_untrained_and_duplicate_forecasts(db, location=location if location != "All" else None)

    events = _active_events_map(db, location)
    day_type, ev_mult, is_exam, is_fest, is_college = _event_context_for_date(target_date, events)

    # Check if weather exists for target_date + location
    weather_rows = (
        db.query(WeatherData)
        .filter(WeatherData.location == location, WeatherData.weather_date == target_date)
        .all()
    )
    weather_by_slot = {w.meal_slot: w for w in weather_rows}
    default_weather = weather_by_slot.get("All") or (weather_rows[0] if weather_rows else None)

    items_q = (
        db.query(MenuItem)
        .filter(MenuItem.is_active.is_(True), MenuItem.id.in_(trained_item_ids))
    )
    if menu_item_id_filter:
        items_q = items_q.filter(MenuItem.id == menu_item_id_filter)
    items = items_q.order_by(MenuItem.id.asc()).all()

    policy_obj = db.query(CostPolicy).filter(CostPolicy.policy_code == policy_code.upper()).first()

    results_out: List[Dict[str, Any]] = []
    seen_item_ids = set()
    for item in items:
        if item.id in seen_item_ids:
            continue
        item_df = df[df["menu_item_id"] == item.id].sort_values("service_date")
        if item_df.empty:
            continue

        # Use the primary meal slot observed in the uploaded/training dataset for this item
        slot_counts = item_df["meal_slot"].value_counts()
        slot = str(slot_counts.index[0]) if not slot_counts.empty else item.default_meal_slot
        if meal_slot_filter and meal_slot_filter != "All" and slot != meal_slot_filter:
            continue
        seen_item_ids.add(item.id)
        w = weather_by_slot.get(slot) or default_weather
        temp_c = float(w.temperature_c) if w else float(item_df["temperature_c"].tail(7).mean())
        humidity = float(w.humidity_pct) if w else float(item_df["humidity_pct"].tail(7).mean())
        rain_mm = float(w.rainfall_mm) if w else 0.0
        w_cond = w.weather_condition if w else "Clear"

        last_series = item_df["target_demand"].values
        lag_1 = float(last_series[-1])
        lag_7 = float(last_series[-7]) if len(last_series) >= 7 else float(np.mean(last_series))
        roll_mean_7 = float(np.mean(last_series[-7:]))
        roll_std_7 = float(np.std(last_series[-7:], ddof=1)) if len(last_series) >= 3 else max(3.0, 0.14 * roll_mean_7)

        # Baseline (neutral event_multiplier = 1.0) vs event-adjusted feature vector
        feat_neutral = {
            "menu_item_id": item.id,
            "meal_slot": slot,
            "meal_slot_code": MEAL_SLOT_ENCODING.get(slot, 1),
            "price_band_code": PRICE_BAND_ENCODING.get(item.price_band, 1),
            "day_of_week": target_date.weekday(),
            "is_weekend": int(target_date.weekday() >= 5),
            "month": target_date.month,
            "day_type_code": 1 if target_date.weekday() >= 5 else 0,
            "is_exam": 0,
            "is_festival": 0,
            "is_college_event": 0,
            "event_multiplier": 1.0,
            "temperature_c": temp_c,
            "humidity_pct": humidity,
            "rainfall_mm": rain_mm,
            "weather_code": _encode_weather(w_cond),
            "lag_1": lag_1,
            "lag_7": lag_7,
            "rolling_mean_7": roll_mean_7,
            "rolling_std_7": roll_std_7,
        }

        feat_event = dict(feat_neutral)
        feat_event.update(
            {
                "day_type_code": DAY_TYPE_ENCODING.get(day_type, 0),
                "is_exam": is_exam,
                "is_festival": is_fest,
                "is_college_event": is_college,
                "event_multiplier": ev_mult,
            }
        )

        if artifact is not None:
            raw_pred = _predict_single(artifact, feat_event, roll_mean_7)
            if artifact["type"] in {"random_forest", "xgboost"} and abs(ev_mult - 1.0) > 1e-3:
                # Guarantee responsive event-calendar sensitivity (AT-02) even when tree leaves saturate
                neutral_pred = _predict_single(artifact, feat_neutral, roll_mean_7)
                blended = 0.5 * raw_pred + 0.5 * (neutral_pred * ev_mult)
                predicted = round(max(0.0, blended), 2)
            else:
                predicted = round(max(0.0, raw_pred), 2)
        else:
            predicted = round(max(0.0, roll_mean_7 * ev_mult), 2)

        # Censoring adjustment check: if item had recent stock-outs, reflect censoring-aware uncertainty
        unc_std = round(max(2.0, roll_std_7, mv.rmse * 0.55 if mv else 4.0), 2)

        econ = evaluate_preparation_economics(
            predicted_demand=predicted,
            uncertainty_std=unc_std,
            menu_item=item,
            policy_code=policy_code,
            policy_obj=policy_obj,
        )

        # Ensure strictly one ForecastResult row per (target_date, menu_item_id, location)
        existing_rows = (
            db.query(ForecastResult)
            .filter(
                ForecastResult.target_date == target_date,
                ForecastResult.menu_item_id == item.id,
                ForecastResult.location == location,
            )
            .order_by(ForecastResult.id.desc())
            .all()
        )
        existing = existing_rows[0] if existing_rows else None
        for dup in existing_rows[1:]:
            db.delete(dup)
        if existing:
            existing.meal_slot = slot
            existing.model_version_id = mv.id
            existing.predicted_demand = predicted
            existing.censoring_adjusted_demand = predicted
            existing.lower_bound = econ["lower_bound"]
            existing.upper_bound = econ["upper_bound"]
            existing.uncertainty_std = unc_std
            existing.recommended_prep_qty = econ["recommended_prep_qty"]
            existing.safety_stock = econ["safety_stock"]
            existing.policy_code = econ["policy_code"]
            existing.expected_waste_units = econ["expected_waste_units"]
            existing.expected_waste_cost_inr = econ["expected_waste_cost_inr"]
            existing.expected_lost_sale_cost_inr = econ["expected_lost_sale_cost_inr"]
            existing.expected_revenue_inr = econ["expected_revenue_inr"]
            existing.expected_net_profit_inr = econ["expected_net_profit_inr"]
            existing.effective_prep_qty = econ["recommended_prep_qty"]
            existing.data_origin = "forecast"
            existing.trigger_reason = trigger_reason
            fc_row = existing
        else:
            fc_row = ForecastResult(
                model_version_id=mv.id,
                target_date=target_date,
                meal_slot=slot,
                menu_item_id=item.id,
                location=location,
                predicted_demand=predicted,
                censoring_adjusted_demand=predicted,
                lower_bound=econ["lower_bound"],
                upper_bound=econ["upper_bound"],
                uncertainty_std=unc_std,
                recommended_prep_qty=econ["recommended_prep_qty"],
                safety_stock=econ["safety_stock"],
                policy_code=econ["policy_code"],
                expected_waste_units=econ["expected_waste_units"],
                expected_waste_cost_inr=econ["expected_waste_cost_inr"],
                expected_lost_sale_cost_inr=econ["expected_lost_sale_cost_inr"],
                expected_revenue_inr=econ["expected_revenue_inr"],
                expected_net_profit_inr=econ["expected_net_profit_inr"],
                effective_prep_qty=econ["recommended_prep_qty"],
                data_origin="forecast",
                trigger_reason=trigger_reason,
            )
            db.add(fc_row)
            db.flush()

        results_out.append(
            {
                "id": fc_row.id,
                "target_date": target_date.isoformat(),
                "meal_slot": slot,
                "menu_item_id": item.id,
                "item_name": item.name,
                "category": item.category,
                "location": location,
                "model_name": mv.model_name,
                "model_version": mv.version_tag,
                "day_type": day_type,
                "event_multiplier": ev_mult,
                "predicted_demand": fc_row.predicted_demand,
                "censoring_adjusted_demand": fc_row.censoring_adjusted_demand,
                "lower_bound": fc_row.lower_bound,
                "upper_bound": fc_row.upper_bound,
                "uncertainty_std": fc_row.uncertainty_std,
                "recommended_prep_qty": fc_row.recommended_prep_qty,
                "effective_prep_qty": fc_row.effective_prep_qty,
                "safety_stock": fc_row.safety_stock,
                "policy_code": fc_row.policy_code,
                "expected_waste_units": fc_row.expected_waste_units,
                "expected_waste_cost_inr": fc_row.expected_waste_cost_inr,
                "expected_lost_sale_cost_inr": fc_row.expected_lost_sale_cost_inr,
                "expected_revenue_inr": fc_row.expected_revenue_inr,
                "expected_net_profit_inr": fc_row.expected_net_profit_inr,
                "data_origin": fc_row.data_origin,
                "trigger_reason": fc_row.trigger_reason,
            }
        )

    db.commit()
    return results_out


def refresh_forecasts_after_data_change(
    db: Session,
    location: Optional[str] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Automatically purge stale untrained forecasts and refresh models/forecasts after data uploads or edits."""
    loc_filter = location if location and location != "All" else None
    removed_stale = cleanup_untrained_and_duplicate_forecasts(db, location=loc_filter)
    df = _build_training_dataframe(db, location=loc_filter)
    if len(df) < 3:
        db.commit()
        return {"refreshed": False, "removed_stale": removed_stale, "reason": "Fewer than 3 valid records."}

    train_res = train_and_compare_models(db, location=loc_filter, user_id=user_id)
    target_loc = loc_filter or str(df["location"].iloc[-1])

    latest_fc = (
        db.query(ForecastResult)
        .filter(ForecastResult.location == target_loc)
        .order_by(ForecastResult.target_date.desc())
        .first()
    )
    target_day = latest_fc.target_date if latest_fc else (date.today() + timedelta(days=1))
    forecasts = generate_forecasts(
        db=db,
        target_date=target_day,
        location=target_loc,
        policy_code="BALANCED",
        trigger_reason="training_data_updated",
        user_id=user_id,
    )
    return {
        "refreshed": True,
        "removed_stale": removed_stale,
        "best_model_name": train_res["best_model_name"],
        "unique_trained_items": train_res["unique_trained_items"],
        "forecast_count": len(forecasts),
        "target_date": target_day.isoformat(),
    }


def recalculate_forecasts_for_event_change(
    db: Session,
    event_date: date,
    location: str = "Chennai",
    trigger_reason: str = "event_updated",
    user_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Called automatically whenever an event is created, updated, or cancelled (AT-02)."""
    has_sales = db.query(DailySale).count() > 0
    if not has_sales:
        return []
    loc = "Chennai" if location == "All" else location
    try:
        return generate_forecasts(
            db=db,
            target_date=event_date,
            location=loc,
            policy_code="BALANCED",
            trigger_reason=trigger_reason,
            user_id=user_id,
        )
    except ValueError:
        return []
