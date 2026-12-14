def test_login_whitespace_case_and_error_handling(client):
    import os

    admin_pwd = os.environ.get("ADMIN_PASSWORD", "Admin@SmartCanteen2026")
    # Whitespace & uppercase in email should still authenticate cleanly
    ok_resp = client.post(
        "/api/auth/login",
        json={"email": "  Admin@SmartCanteen.in  ", "password": admin_pwd},
    )
    assert ok_resp.status_code == 200
    token = ok_resp.json()["access_token"]

    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@smartcanteen.in"

    bad_resp = client.post(
        "/api/auth/login",
        json={"email": "admin@smartcanteen.in", "password": "wrongpassword"},
    )
    assert bad_resp.status_code == 401
    assert isinstance(bad_resp.json()["detail"], str)


def test_end_to_end_api_flows_and_reports(client, admin_headers):
    # Healthcheck
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    # Template CSV download
    tpl = client.get("/api/data/template")
    assert tpl.status_code == 200
    assert "units_prepared" in tpl.text

    # Import benchmark CSV via API
    imp = client.post("/api/data/import-benchmark", headers=admin_headers)
    assert imp.status_code == 200
    assert imp.json()["imported_rows"] == 420

    # Train models via API
    tr = client.post("/api/forecast/train", headers=admin_headers, json={"location": "Chennai"})
    assert tr.status_code == 200
    assert len(tr.json()["models"]) == 4

    # Generate forecast via API
    gen = client.post(
        "/api/forecast/generate",
        headers=admin_headers,
        json={"location": "Chennai", "policy_code": "BALANCED"},
    )
    assert gen.status_code == 200
    assert gen.json()["count"] > 0

    # Log weather manually via API
    w_resp = client.post(
        "/api/weather",
        headers=admin_headers,
        json={
            "location": "Chennai",
            "weather_date": "2026-12-13",
            "meal_slot": "Lunch",
            "temperature_c": 29.5,
            "humidity_pct": 74.0,
            "rainfall_mm": 6.2,
            "weather_condition": "Light Rain",
        },
    )
    assert w_resp.status_code == 201

    # Analytics Dashboard
    dash = client.get("/api/analytics/dashboard?location=Chennai", headers=admin_headers)
    assert dash.status_code == 200
    djson = dash.json()
    assert djson["kpis"]["total_records"] == 420
    assert djson["kpis"]["data_quality_score"] == 100.0
    assert len(djson["provenance"]["sources"]) >= 1

    # All 4 PDF reports
    for rtype in ["forecast", "inventory", "waste", "cost"]:
        pdf = client.get(f"/api/reports/pdf/{rtype}?location=Chennai", headers=admin_headers)
        assert pdf.status_code == 200
        assert pdf.content[:4] == b"%PDF"

    # All 3 Excel exports
    for etype in ["daily_sales", "monthly_summary", "ml_predictions"]:
        xlsx = client.get(f"/api/reports/excel/{etype}?location=Chennai", headers=admin_headers)
        assert xlsx.status_code == 200
        assert xlsx.content[:2] == b"PK"
