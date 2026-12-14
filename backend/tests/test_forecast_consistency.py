def test_forecasts_only_trained_items_no_duplicates_and_auto_refresh(client, admin_headers):
    """Verify:
    1. Uploading CSV with Idli, Dosa, Tea produces forecasts ONLY for Idli, Dosa, Tea.
    2. Total forecasted items == total unique trained items, with zero duplicate item IDs.
    3. Generating forecasts across multiple dates does not return duplicate rows.
    4. Uploading a replacement CSV (Pongal, Vada) automatically refreshes forecasts and drops old items.
    """
    csv_3_items = (
        "service_date,meal_slot,item_name,location,source_type,source_name,units_prepared,units_sold,leftover_units\n"
        "2026-11-01,Breakfast,Idli,Chennai,College Canteens,Test Log,150,140,10\n"
        "2026-11-01,Breakfast,Dosa,Chennai,College Canteens,Test Log,120,115,5\n"
        "2026-11-01,Beverages,Tea,Chennai,College Canteens,Test Log,200,190,10\n"
        "2026-11-02,Breakfast,Idli,Chennai,College Canteens,Test Log,160,152,8\n"
        "2026-11-02,Breakfast,Dosa,Chennai,College Canteens,Test Log,130,124,6\n"
        "2026-11-02,Beverages,Tea,Chennai,College Canteens,Test Log,210,198,12\n"
    )

    resp = client.post(
        "/api/data/import-csv",
        headers=admin_headers,
        files={"file": ("three_items.csv", csv_3_items.encode("utf-8"), "text/csv")},
        data={"location": "Chennai", "replace_existing": "true"},
    )
    assert resp.status_code == 200
    assert resp.json()["imported_rows"] == 6
    assert resp.json()["forecast_refresh"]["refreshed"] is True

    meta = client.get("/api/forecast/meta?location=Chennai", headers=admin_headers).json()
    assert meta["unique_trained_items"] == 3
    assert set(meta["trained_item_names"]) == {"Idli", "Dosa", "Tea"}

    # Generate forecasts for two different target dates and ensure no duplicate rows leak into /results
    client.post(
        "/api/forecast/generate",
        headers=admin_headers,
        json={"target_date": "2026-12-20", "location": "Chennai", "policy_code": "BALANCED"},
    )
    client.post(
        "/api/forecast/generate",
        headers=admin_headers,
        json={"target_date": "2026-12-21", "location": "Chennai", "policy_code": "BALANCED"},
    )

    results = client.get("/api/forecast/results?location=Chennai", headers=admin_headers).json()
    assert len(results) == meta["unique_trained_items"] == 3
    item_names = [r["item_name"] for r in results]
    item_ids = [r["menu_item_id"] for r in results]
    assert set(item_names) == {"Idli", "Dosa", "Tea"}
    assert len(item_ids) == len(set(item_ids))  # Zero duplicate item IDs
    for forbidden in ("Chicken Biryani", "Poori", "Coffee", "Meals"):
        assert forbidden not in item_names

    # Upload replacement CSV with only Pongal & Vada -> forecasts must auto-refresh to only those 2 items
    csv_2_items = (
        "service_date,meal_slot,item_name,location,source_type,source_name,units_prepared,units_sold,leftover_units\n"
        "2026-11-05,Breakfast,Pongal,Chennai,College Canteens,Test Log 2,90,85,5\n"
        "2026-11-05,Breakfast,Vada,Chennai,College Canteens,Test Log 2,110,104,6\n"
        "2026-11-06,Breakfast,Pongal,Chennai,College Canteens,Test Log 2,95,88,7\n"
        "2026-11-06,Breakfast,Vada,Chennai,College Canteens,Test Log 2,115,109,6\n"
    )
    resp2 = client.post(
        "/api/data/import-csv",
        headers=admin_headers,
        files={"file": ("two_items.csv", csv_2_items.encode("utf-8"), "text/csv")},
        data={"location": "Chennai", "replace_existing": "true"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["forecast_refresh"]["unique_trained_items"] == 2

    meta2 = client.get("/api/forecast/meta?location=Chennai", headers=admin_headers).json()
    results2 = client.get("/api/forecast/results?location=Chennai", headers=admin_headers).json()
    assert meta2["unique_trained_items"] == 2
    assert len(results2) == 2
    assert {r["item_name"] for r in results2} == {"Pongal", "Vada"}
