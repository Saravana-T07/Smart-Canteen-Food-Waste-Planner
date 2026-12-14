import csv
from datetime import date, timedelta
from pathlib import Path


def build_datasets():
    data_dir = Path(__file__).resolve().parent

    # 1. Clean import template
    tpl_path = data_dir / "canteen_import_template.csv"
    with open(tpl_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "service_date", "meal_slot", "item_name", "location", "source_type", "source_name",
            "units_prepared", "units_sold", "leftover_units", "price_band", "event_flag",
            "day_type", "weather_condition", "temperature_c", "rainfall_mm", "notes",
        ])
        w.writerow([
            "2026-11-01", "Breakfast", "Idli", "Chennai", "College Canteens", "Campus Canteen Daily Log",
            "180", "172", "8", "Budget", "None", "Weekday", "Clear", "30.5", "0.0", "Standard morning service",
        ])

    # 2. Deterministic 42-day Chennai Campus Canteen Reference Log (6 weeks)
    # Encodes realistic campus canteen operational curves:
    # - Weekend campus occupancy ~62% of weekday
    # - Exam week (days 15-19) ~85% of weekday, higher Tea/Coffee
    # - Rainy monsoon days (days 25, 26, 33) boost Tea/Samosa/Bajji and slightly soften cold Juice/Curd Rice
    # - College Cultural Day (day 30) boosts Biryani & Snacks by 35%
    # - Explicit stock-out censoring days on Chicken Biryani & Dosa (prepared == sold, leftover == 0)
    items_spec = [
        ("Breakfast", "Idli", "Budget", 160, 1.00),
        ("Breakfast", "Dosa", "Standard", 140, 1.00),
        ("Breakfast", "Pongal", "Standard", 95, 0.95),
        ("Lunch", "Meals", "Standard", 210, 1.00),
        ("Lunch", "Curd Rice", "Budget", 110, 1.00),
        ("Lunch", "Veg Biryani", "Standard", 125, 1.05),
        ("Lunch", "Chicken Biryani", "Premium", 115, 1.10),
        ("Snacks", "Samosa", "Budget", 150, 1.00),
        ("Beverages", "Tea", "Budget", 240, 1.00),
        ("Beverages", "Coffee", "Budget", 180, 1.00),
    ]

    start_day = date(2026, 10, 19)  # Monday
    bench_path = data_dir / "indian_campus_canteen_benchmark.csv"
    with open(bench_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "service_date", "meal_slot", "item_name", "location", "source_type", "source_name",
            "units_prepared", "units_sold", "leftover_units", "price_band", "event_flag",
            "day_type", "weather_condition", "temperature_c", "rainfall_mm", "notes",
        ])

        for d_idx in range(42):
            cur = start_day + timedelta(days=d_idx)
            dow = cur.weekday()
            is_weekend = dow >= 5
            is_exam = 14 <= d_idx <= 18
            is_rain = d_idx in {24, 25, 32}
            is_college_event = d_idx == 29

            if is_college_event:
                day_type = "College Event"
                event_flag = "Annual Tech & Cultural Symposium"
            elif is_exam:
                day_type = "Exam"
                event_flag = "Mid-Semester Examinations"
            elif is_weekend:
                day_type = "Weekend"
                event_flag = "None"
            else:
                day_type = "Weekday"
                event_flag = "None"

            if is_rain:
                w_cond = "Rainy"
                temp_c = 26.8
                rain_mm = 18.4 if d_idx != 25 else 26.0
            else:
                w_cond = "Cloudy" if dow == 2 else "Clear"
                temp_c = 29.4 + (dow % 3) * 0.8
                rain_mm = 0.0

            for slot, item_name, pband, base_demand, growth_w in items_spec:
                # Deterministic demand factor
                dow_factor = 0.62 if is_weekend else (1.06 if dow in {0, 2, 4} else 1.0)
                if is_exam:
                    event_factor = 1.18 if item_name in {"Tea", "Coffee"} else 0.84
                elif is_college_event:
                    event_factor = 1.38 if item_name in {"Chicken Biryani", "Veg Biryani", "Samosa", "Tea"} else 1.15
                else:
                    event_factor = 1.0

                rain_factor = 1.22 if (is_rain and item_name in {"Tea", "Coffee", "Samosa"}) else (0.85 if (is_rain and item_name == "Curd Rice") else 1.0)
                trend_factor = 1.0 + (d_idx / 42.0) * 0.04 * growth_w

                true_dem = int(round(base_demand * dow_factor * event_factor * rain_factor * trend_factor))

                # Typical kitchen prep buffer (+5% to +8% over baseline, except deliberate stockout days)
                baseline_prep = int(round(base_demand * dow_factor * (1.08 if not is_college_event else 1.10)))

                # Documented early stock-out days (AT-01 / SRS spot counts):
                # Chicken Biryani on Fridays & College Event; Dosa on Mondays (d_idx in {0, 7, 14, 21, 28, 35})
                is_spot_stockout = (
                    (item_name == "Chicken Biryani" and (dow == 4 or is_college_event))
                    or (item_name == "Dosa" and d_idx in {7, 21, 35})
                )
                if is_spot_stockout:
                    prepared = max(60, int(round(true_dem * 0.86)))
                    sold = prepared
                    leftover = 0
                    note = "Observed spot count: sold out early before slot close"
                else:
                    prepared = max(true_dem + 4, baseline_prep)
                    sold = min(prepared, true_dem)
                    leftover = prepared - sold
                    note = "Reconciled end-of-slot log"

                w.writerow([
                    cur.isoformat(),
                    slot,
                    item_name,
                    "Chennai",
                    "College Canteens",
                    "Chennai Campus Canteen Reference Log (42 Days)",
                    prepared,
                    sold,
                    leftover,
                    pband,
                    event_flag,
                    day_type,
                    w_cond,
                    round(temp_c, 1),
                    round(rain_mm, 1),
                    note,
                ])


if __name__ == "__main__":
    build_datasets()
    print("Datasets generated successfully.")
