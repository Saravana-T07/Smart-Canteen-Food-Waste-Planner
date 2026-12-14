import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    analytics,
    auth,
    data_collection,
    events,
    forecast,
    menu,
    optimization,
    overrides,
    reports,
    weather,
)
from app.core.config import get_settings
from app.core.database import (
    Base,
    SessionLocal,
    engine,
    run_database_diagnostics,
    verify_database_connection_or_raise,
)
from app.services.seed import seed_reference_data


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("smart_canteen.startup")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting Smart Canteen API (environment=%s)...", get_settings().environment)
    verify_database_connection_or_raise(engine)
    Base.metadata.create_all(bind=engine, checkfirst=True)
    logger.info("Database schema verified (create_all checkfirst=True).")

    db = SessionLocal()
    try:
        seed_reference_data(db)
        logger.info("Reference data verified.")
    finally:
        db.close()
    yield


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Production-ready AI/ML Canteen Demand Forecasting, Stock-Out Censoring Detection, "
        "and Preparation Cost Optimization System (SRS ML-05)."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router_module in (
    auth.router,
    menu.router,
    data_collection.router,
    forecast.router,
    optimization.router,
    events.router,
    weather.router,
    overrides.router,
    analytics.router,
    reports.router,
):
    app.include_router(router_module, prefix=settings.api_prefix)


@app.get("/api/health", tags=["Health"])
def health_check():
    diag = run_database_diagnostics(engine)
    db_ok = bool(diag["connection_ok"] and diag["select_1_ok"])
    payload = {
        "status": "healthy" if db_ok else "unhealthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "connected" if db_ok else "unavailable",
        "database_driver": diag["driver"],
    }
    if not db_ok:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload)
    return payload


@app.get("/api/health/db", tags=["Health"])
def database_diagnostics():
    """Safe database diagnostics endpoint (never exposes credentials or full connection URL)."""
    diag = run_database_diagnostics(engine)
    code = (
        status.HTTP_200_OK
        if (diag["connection_ok"] and diag["select_1_ok"])
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=code, content=diag)
