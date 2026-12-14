from datetime import date
from typing import Any, Dict, Optional

import requests
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.tables import WeatherData


CITY_QUERY_MAP = {
    "Chennai": "Chennai,IN",
    "Bengaluru": "Bengaluru,IN",
    "Hyderabad": "Hyderabad,IN",
    "Mumbai": "Mumbai,IN",
    "Delhi": "Delhi,IN",
    "Coimbatore": "Coimbatore,IN",
    "Salem": "Salem,IN",
}


def fetch_openweather_for_city(
    db: Session,
    location: str,
    target_date: Optional[date] = None,
    meal_slot: str = "All",
) -> Dict[str, Any]:
    settings = get_settings()
    if not settings.openweather_api_key:
        return {
            "status": "api_key_missing",
            "message": (
                "OPENWEATHER_API_KEY is not configured in environment variables. "
                "Set OPENWEATHER_API_KEY or log weather observations manually."
            ),
            "location": location,
        }

    q_city = CITY_QUERY_MAP.get(location, f"{location},IN")
    resp = requests.get(
        settings.openweather_base_url,
        params={
            "q": q_city,
            "appid": settings.openweather_api_key,
            "units": "metric",
        },
        timeout=10,
    )
    if resp.status_code != 200:
        raise ValueError(f"OpenWeather API error ({resp.status_code}): {resp.text[:200]}")

    payload = resp.json()
    main = payload.get("main", {})
    weather_list = payload.get("weather", [{}])
    rain_info = payload.get("rain", {})

    temp_c = float(main.get("temp", 29.0))
    humidity_pct = float(main.get("humidity", 65.0))
    rainfall_mm = float(rain_info.get("1h", rain_info.get("3h", 0.0)))
    cond_raw = weather_list[0].get("main", "Clear") if weather_list else "Clear"

    w_date = target_date or date.today()
    record = upsert_weather_record(
        db=db,
        location=location,
        weather_date=w_date,
        meal_slot=meal_slot,
        temperature_c=temp_c,
        humidity_pct=humidity_pct,
        rainfall_mm=rainfall_mm,
        weather_condition=cond_raw,
        source="openweather",
        raw_payload=payload,
    )
    return {
        "status": "ok",
        "message": f"Fetched live OpenWeather data for {location}.",
        "record": {
            "id": record.id,
            "location": record.location,
            "weather_date": record.weather_date.isoformat(),
            "meal_slot": record.meal_slot,
            "temperature_c": record.temperature_c,
            "humidity_pct": record.humidity_pct,
            "rainfall_mm": record.rainfall_mm,
            "weather_condition": record.weather_condition,
            "source": record.source,
            "fetched_at": record.fetched_at.isoformat(),
        },
    }


def upsert_weather_record(
    db: Session,
    *,
    location: str,
    weather_date: date,
    meal_slot: str = "All",
    temperature_c: float,
    humidity_pct: float = 65.0,
    rainfall_mm: float = 0.0,
    weather_condition: str = "Clear",
    source: str = "manual",
    raw_payload: Optional[Dict[str, Any]] = None,
) -> WeatherData:
    existing = (
        db.query(WeatherData)
        .filter(
            WeatherData.location == location,
            WeatherData.weather_date == weather_date,
            WeatherData.meal_slot == meal_slot,
        )
        .first()
    )
    if existing:
        existing.temperature_c = float(temperature_c)
        existing.humidity_pct = float(humidity_pct)
        existing.rainfall_mm = float(rainfall_mm)
        existing.weather_condition = weather_condition
        existing.source = source
        existing.raw_payload_json = raw_payload
        db.commit()
        db.refresh(existing)
        return existing

    rec = WeatherData(
        location=location,
        weather_date=weather_date,
        meal_slot=meal_slot,
        temperature_c=float(temperature_c),
        humidity_pct=float(humidity_pct),
        rainfall_mm=float(rainfall_mm),
        weather_condition=weather_condition,
        source=source,
        raw_payload_json=raw_payload,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
