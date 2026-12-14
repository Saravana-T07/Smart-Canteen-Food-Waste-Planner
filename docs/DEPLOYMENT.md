# Deployment Guide — Smart Canteen Food Waste Planner

## 1. Docker Production Deployment (Recommended)

1. Copy `.env.example` to `.env` and update `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`, and optionally `OPENWEATHER_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Build and start PostgreSQL 16, FastAPI backend, and Nginx/React frontend:
   ```bash
   docker compose up -d --build
   ```
3. Access the services:
   - Frontend Dashboard: `http://localhost`
   - FastAPI Swagger Docs: `http://localhost:8000/docs`
   - PostgreSQL Database: `localhost:5432` (schema initialized from `backend/postgres/schema.sql`)

## 2. Local Development Setup (Windows / Linux / macOS)

### Start Both Backend & Frontend Together
From the repository root (`c:\M03_SmartCanteen`):
```bash
npm run start_all
```
This launches the FastAPI backend (`http://127.0.0.1:8000`, Swagger at `/docs`) and the Vite React frontend (`http://localhost:5173`) concurrently.

### Backend (FastAPI)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- Swagger UI: `http://127.0.0.1:8000/docs`
- Uses `DATABASE_URL` from environment if provided; otherwise defaults to local SQLite (`backend/smart_canteen.db`) for zero-setup development.

### Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
- Open `http://localhost:5173` (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

## 3. Render Cloud Deployment (FastAPI + Managed PostgreSQL)

### Service Settings (Render Web Service)
- **Root Directory:** `backend`
- **Runtime:** Python 3
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/api/health`
- **Database Diagnostics Endpoint:** `/api/health/db` (never exposes passwords)
- **CLI Diagnostics (from `backend/`):** `python -m app.db_diagnostics`

### Required Render Environment Variables
- `ENVIRONMENT=production`
- `DATABASE_URL=<the active Render PostgreSQL Internal or External Database URL>`
  - Use the **Internal Database URL** for the web service and database in the same Render region.
  - Use the **External Database URL** across regions or outside Render. External `.render.com` URLs use TLS automatically.
  - Never reuse a hostname such as `dpg-...-a` from logs or from a database that was deleted, recreated, expired, or suspended.
  - `postgres://`, `postgresql://`, and `postgresql+psycopg://` are normalized automatically. URL-encode passwords containing reserved characters; copying the exact Render URL is safest.
- `JWT_SECRET_KEY=<strong-random-secret>`
- `ADMIN_EMAIL=admin@smartcanteen.in`
- `ADMIN_PASSWORD=<strong-admin-password>`
- `CORS_ORIGINS=https://<your-frontend-domain>`
- `OPENWEATHER_API_KEY=<optional-key>`

### Required Frontend Render Environment Variable
Set the following when building the `smart-canteen-frontend` static service:
- `VITE_API_BASE_URL=https://smart-canteen-backend-l7ow.onrender.com`

The frontend app automatically resolves this origin to `${VITE_API_BASE_URL}/api`. Requests such as `/auth/login` therefore target the backend's `/api/auth/login` route. Setting `VITE_API_BASE_URL` to a value that already ends in `/api` is also supported.

Set the backend `CORS_ORIGINS` value to the exact frontend origin, for example:
```text
CORS_ORIGINS=https://smart-canteen-frontend.onrender.com
```
Do not include `/api`, `/docs`, or a trailing slash in `CORS_ORIGINS`.

### Repairing an Invalid Render Database URL
A DNS error for a `dpg-*` hostname means the configured hostname cannot be resolved. This is a Render configuration/resource problem, not a code defect that can substitute a valid hostname.

1. Open the active PostgreSQL service in the Render Dashboard and confirm it is **Available**.
2. Open **Connect** and copy the URL appropriate for the web service's region.
3. Open the `smart-canteen-backend` web service, then **Environment**.
4. Set `ENVIRONMENT=production` and replace `DATABASE_URL` with the exact copied URL. Do not add quotes or type a stale host.
5. Set `JWT_SECRET_KEY` and `ADMIN_PASSWORD` to strong secret values.
6. Save changes and manually deploy the backend.
7. Check `/api/health/db`; it must report `dns_ok`, `connection_ok`, and `select_1_ok` as `true`.

The blueprint in `render.yaml` intentionally does not select or create a database automatically. It requires `DATABASE_URL` to be entered in the dashboard, preventing a wrong or old database connection from being reused.

## 4. Running Automated Tests & SRS Acceptance Verification
```bash
pytest backend/tests -v
```
This runs unit tests and acceptance tests **AT-01**, **AT-02**, and **AT-03**, plus end-to-end API, CSV, PDF, and Excel verification.
