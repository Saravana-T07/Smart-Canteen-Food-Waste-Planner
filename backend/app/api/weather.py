from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.tables import User, WeatherData
from app.services.audit import log_audit
from app.services.weather import fetch_openweather_for_city, upsert_weather_record


router = APIRouter(prefix="/weather", tags=["Module 9: Weather Integration"])


class WeatherCreate(BaseModel):
    location: str = "Chennai"
    weather_date: date
    meal_slot: str = "All"
    temperature_c: float = Field(ge=-5.0, le=55.0)
    humidity_pct: float = Field(ge=0.0, le=100.0, default=65.0)
    rainfall_mm: float = Field(ge=0.0, le=500.0, default=0.0)
    weather_condition: str = "Clear"


class OpenWeatherFetchRequest(BaseModel):
    location: str = "Chennai"
    target_date: Optional[date] = None
    meal_slot: str = "All"


@router.get("")
def list_weather(
    location: Optional[str] = None,
    limit: int = 60,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(WeatherData)
    if location and location != "All":
        q = q.filter(WeatherData.location == location)
    rows = q.order_by(WeatherData.weather_date.desc()).limit(min(limit, 200)).all()
    return [
        {
            "id": w.id,
            "location": w.location,
            "weather_date": w.weather_date.isoformat(),
            "meal_slot": w.meal_slot,
            "temperature_c": w.temperature_c,
            "humidity_pct": w.humidity_pct,
            "rainfall_mm": w.rainfall_mm,
            "weather_condition": w.weather_condition,
            "source": w.source,
            "fetched_at": w.fetched_at.isoformat(),
        }
        for w in rows
    ]


@router.post("", status_code=201)
def log_weather_manual(
    payload: WeatherCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    rec = upsert_weather_record(
        db,
        location=payload.location,
        weather_date=payload.weather_date,
        meal_slot=payload.meal_slot,
        temperature_c=payload.temperature_c,
        humidity_pct=payload.humidity_pct,
        rainfall_mm=payload.rainfall_mm,
        weather_condition=payload.weather_condition,
        source="manual",
    )
    log_audit(
        db,
        action="WEATHER_LOGGED",
        entity_type="weather_data",
        entity_id=str(rec.id),
        user_id=current_user.id,
        details={"location": rec.location, "date": rec.weather_date.isoformat(), "temp": rec.temperature_c},
    )
    db.commit()
    return {
        "id": rec.id,
        "location": rec.location,
        "weather_date": rec.weather_date.isoformat(),
        "meal_slot": rec.meal_slot,
        "temperature_c": rec.temperature_c,
        "humidity_pct": rec.humidity_pct,
        "rainfall_mm": rec.rainfall_mm,
        "weather_condition": rec.weather_condition,
        "source": rec.source,
    }


@router.post("/fetch-openweather")
def fetch_openweather(
    payload: OpenWeatherFetchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "operator")),
):
    try:
        res = fetch_openweather_for_city(
            db=db,
            location=payload.location,
            target_date=payload.target_date,
            meal_slot=payload.meal_slot,
        )
        if res["status"] == "ok":
            log_audit(
                db,
                action="OPENWEATHER_FETCHED",
                entity_type="weather_data",
                user_id=current_user.id,
                details={"location": payload.location},
            )
            db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
