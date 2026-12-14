from datetime import date, timedelta

from app.models.tables import MenuItem
from app.services.censoring import detect_stockout_censoring, estimate_true_demand_for_record, recompute_censoring_estimates
from app.services.csv_handler import upsert_sale_record
from app.services.validation import compute_data_quality_summary, validate_sale_equation


def test_reconciliation_validation_fr01():
    ok, status, _ = validate_sale_equation(120, 110, 10)
    assert ok is True
    assert status == "valid"

    ok_bad, status_bad, notes_bad = validate_sale_equation(120, 105, 10)
    assert ok_bad is False
    assert status_bad == "mismatch"
    assert "mismatch" in notes_bad.lower()

    ok_closure, status_closure, _ = validate_sale_equation(0, 0, 0, day_type="Closure", notes="Unusual closure day")
    assert ok_closure is True
    assert status_closure == "closure"


def test_at01_stockout_censoring_never_assumes_observed_equals_demand(db_session):
    """AT-01: Best-selling item sells out early (Prepared=100, Sold=100, Leftover=0).
    System must detect censoring and estimate true demand > 100.
    """
    biryani = db_session.query(MenuItem).filter(MenuItem.name == "Chicken Biryani").first()
    assert biryani is not None

    start = date(2026, 11, 1)
    # Insert 5 uncensored days with strong demand around 95-105
    for idx, (prep, sold) in enumerate([(120, 96), (120, 99), (120, 102), (125, 104), (125, 108)]):
        upsert_sale_record(
            db_session,
            service_date=start + timedelta(days=idx),
            meal_slot="Lunch",
            menu_item=biryani,
            location="Chennai",
            source_type="College Canteens",
            source_name="Chennai Test Log",
            units_prepared=prep,
            units_sold=sold,
            leftover_units=prep - sold,
            temperature_c=30.0,
            rainfall_mm=0.0,
        )

    # Censored day: Prepared = 100, Sold = 100, Leftover = 0 (early sell-out)
    censored_sale = upsert_sale_record(
        db_session,
        service_date=start + timedelta(days=5),
        meal_slot="Lunch",
        menu_item=biryani,
        location="Chennai",
        source_type="College Canteens",
        source_name="Chennai Test Log",
        units_prepared=100,
        units_sold=100,
        leftover_units=0,
        temperature_c=30.5,
        rainfall_mm=0.0,
        notes="Sold out early at 1:15 PM",
    )
    recompute_censoring_estimates(db_session, location="Chennai")
    db_session.commit()
    db_session.refresh(censored_sale)

    assert detect_stockout_censoring(100, 100, 0, "Sold out early") is True
    assert censored_sale.is_stockout_censored is True
    assert censored_sale.estimated_true_demand > 100.0
    assert censored_sale.estimated_lost_demand > 0.0

    # Also verify pure function directly when no prior history exists
    est, lost = estimate_true_demand_for_record(100, 100, True, [], sellout_rate=0.25)
    assert est > 100.0
    assert lost == round(est - 100.0, 2)


def test_data_quality_score_drops_on_mismatch(db_session):
    idli = db_session.query(MenuItem).filter(MenuItem.name == "Idli").first()
    upsert_sale_record(
        db_session,
        service_date=date(2026, 11, 1),
        meal_slot="Breakfast",
        menu_item=idli,
        location="Chennai",
        source_type="College Canteens",
        source_name="Chennai Test Log",
        units_prepared=150,
        units_sold=140,
        leftover_units=10,
        temperature_c=29.0,
        rainfall_mm=0.0,
    )
    upsert_sale_record(
        db_session,
        service_date=date(2026, 11, 2),
        meal_slot="Breakfast",
        menu_item=idli,
        location="Chennai",
        source_type="College Canteens",
        source_name="Chennai Test Log",
        units_prepared=150,
        units_sold=120,
        leftover_units=10,  # mismatch by 20
        temperature_c=29.0,
        rainfall_mm=0.0,
    )
    db_session.commit()
    summary = compute_data_quality_summary(db_session, location="Chennai")
    assert summary["total_records"] == 2
    assert summary["invalid_records"] == 1
    assert summary["data_quality_score"] < 100.0
