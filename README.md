# Smart Canteen Food Waste Planner (SRS ML-05)

An AI/ML-powered canteen operations, demand forecasting, stock-out censoring detection, and preparation cost optimization web application built for real Indian canteens across Chennai, Bengaluru, Hyderabad, Mumbai, Delhi, Coimbatore, and Salem.

## Architecture & Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Shadcn-style UI primitives, Recharts, Framer Motion, Lucide Icons
- **Backend:** FastAPI (Python), SQLAlchemy 2.0, JWT + bcrypt RBAC, OpenAPI/Swagger (`/docs`)
- **Database:** PostgreSQL 16 (13 normalized tables in `backend/postgres/schema.sql`) with SQLite dev fallback
- **ML & Optimization:** Pandas, NumPy, SciPy, Scikit-Learn (Random Forest), XGBoost, StatsModels (Exponential Smoothing), Seasonal Moving Average, Truncated-Normal Censoring Estimator, Newsvendor Cost Optimizer
- **Reports:** ReportLab (4 PDF reports) & OpenPyXL (3 Excel workbooks)
- **Deployment:** Docker & Docker Compose (`postgres`, `backend`, `frontend` Nginx)

## Implemented SRS Modules

1. **Admin Authentication & RBAC:** JWT auth, bcrypt hashing, role management (`admin`, `manager`, `operator`, `viewer`), audit logs.
2. **Data Collection & CSV System:** Daily entry CRUD, bulk entry, CSV import/export, standardized template (`backend/data/canteen_import_template.csv`), and optional 42-day Chennai Campus Canteen Reference Log (`backend/data/indian_campus_canteen_benchmark.csv`).
3. **Data Validation (FR-01):** Enforces `prepared = sold + leftover`, detects missing metadata/closure days, computes Data Quality Score.
4. **Forecasting Engine (FR-02):** Compares Seasonal Moving Average, Exponential Smoothing, Random Forest Regressor, and XGBoost Regressor using chronological holdout split (MAE, RMSE, MAPE, R²) and selects the best model.
5. **Stock-Out Censoring Detection (FR-03 / AT-01):** Identifies early sell-outs (`prepared = sold`) and estimates unconstrained true demand & lost demand using truncated-normal conditional expectation.
6. **Smart Preparation Recommendation:** Next-day/slot/event predictions, safety stock, confidence range, expected waste & net profit under NFR-01 shelf-life safety caps.
7. **Cost Optimization Simulator (FR-04 / AT-03):** Compares Conservative, Balanced, and Aggressive policies with live shortage/waste penalty sliders.
8. **Event & Festival Management (AT-02):** Built-in Indian festival calendar (Pongal, Diwali, Holi, Eid, Navratri, Christmas, Onam, Tamil New Year) + campus events; cancelling/updating events automatically recalculates forecasts.
9. **Weather Integration:** OpenWeatherMap API integration + manual weather logging feeding directly into ML features.
10. **Manager Override (FR-05):** Manual forecast or preparation quantity overrides with mandatory reason & immutable audit log.
11. **Analytics Dashboard:** Revenue, waste percentage, demand vs true demand trends, top/low items, forecast accuracy, and dataset source/collection date provenance.
12. **Report Generation:** PDF reports (Forecast, Inventory, Waste, Cost) and Excel exports (Daily Sales, Monthly Summary, ML Predictions).

## Quick Start

Run both backend (FastAPI on port `8000`) and frontend (Vite on port `5173`) together from the project root:

```bash
npm run start_all
```

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Docker and detailed local development instructions.
