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

## 3. Running Automated Tests & SRS Acceptance Verification
```bash
pytest backend/tests -v
```
This runs unit tests and acceptance tests **AT-01**, **AT-02**, and **AT-03**, plus end-to-end API, CSV, PDF, and Excel verification.
