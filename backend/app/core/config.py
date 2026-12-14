import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseModel):
    app_name: str = "Smart Canteen Food Waste Planner"
    app_version: str = "1.0.0"
    api_prefix: str = "/api"
    environment: str = os.getenv("ENVIRONMENT", "development")

    database_url: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'smart_canteen.db').as_posix()}",
    )

    jwt_secret_key: str = os.getenv(
        "JWT_SECRET_KEY",
        "change-this-in-production-smart-canteen-jwt-secret-key-2026",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

    admin_email: str = os.getenv("ADMIN_EMAIL", "admin@smartcanteen.in")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "Admin@SmartCanteen2026")
    admin_full_name: str = os.getenv("ADMIN_FULL_NAME", "Canteen System Administrator")

    openweather_api_key: str = os.getenv("OPENWEATHER_API_KEY", "")
    openweather_base_url: str = os.getenv(
        "OPENWEATHER_BASE_URL",
        "https://api.openweathermap.org/data/2.5/weather",
    )

    cors_origins: List[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://localhost:80",
        ).split(",")
        if origin.strip()
    ]

    ml_artifacts_dir: Path = BASE_DIR / "ml_artifacts"
    data_dir: Path = BASE_DIR / "data"

    target_locations: List[str] = [
        "Chennai",
        "Bengaluru",
        "Hyderabad",
        "Mumbai",
        "Delhi",
        "Coimbatore",
        "Salem",
    ]
    allowed_sources: List[str] = [
        "College Canteens",
        "University Cafeterias",
        "Railway Station Food Courts",
        "Campus Messes",
        "Corporate Cafeterias",
        "Food Court Daily Sales Logs",
    ]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ml_artifacts_dir.mkdir(parents=True, exist_ok=True)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
