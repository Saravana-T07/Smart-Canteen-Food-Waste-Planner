from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
from app.core.database import Base, SessionLocal, engine
from app.services.seed import seed_reference_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_reference_data(db)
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
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }
