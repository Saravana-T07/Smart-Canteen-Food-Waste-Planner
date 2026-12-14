import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote, unquote

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from sqlalchemy.engine import make_url


BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parent


def is_render_runtime() -> bool:
    return (
        os.getenv("RENDER", "").strip().lower() == "true"
        or bool(os.getenv("RENDER_SERVICE_ID", "").strip())
        or bool(os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip())
    )


def detect_environment() -> str:
    """Resolve runtime environment safely for local and Render deployments."""
    if is_render_runtime():
        return "production"
    return os.getenv("ENVIRONMENT", "").strip().lower() or "development"


# Only load local .env files outside Render so local config never overrides cloud settings
if not is_render_runtime():
    load_dotenv(REPO_ROOT / ".env", override=False)
    load_dotenv(BASE_DIR / ".env", override=False)


def normalize_database_url(
    raw_url: Optional[str],
    environment: Optional[str] = None,
) -> str:
    """Normalize and validate DATABASE_URL for SQLAlchemy + psycopg 3.

    - Converts Render/Heroku 'postgres://' and standard 'postgresql://' to 'postgresql+psycopg://'
    - Strips accidental surrounding whitespace or quotes
    - Preserves special characters in credentials safely
    - Rejects missing DATABASE_URL or SQLite fallback in production
    """
    env_name = (environment or detect_environment()).strip().lower()

    if raw_url is None or not raw_url.strip():
        if env_name == "production":
            raise ValueError(
                "DATABASE_URL environment variable is required in production "
                "(copy the active Render PostgreSQL Internal or External Database URL)."
            )
        return f"sqlite:///{(BASE_DIR / 'smart_canteen.db').as_posix()}"

    cleaned = raw_url.strip().strip('"').strip("'").strip()
    if not cleaned:
        raise ValueError("DATABASE_URL is empty after stripping whitespace/quotes.")

    if cleaned.startswith("sqlite"):
        if env_name == "production":
            raise ValueError(
                "SQLite cannot be used in production. Configure DATABASE_URL with a valid Render PostgreSQL URL."
            )
        return cleaned

    # Normalize scheme prefix before parsing so SQLAlchemy uses psycopg 3 driver
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql+psycopg2://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql+psycopg2://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]

    try:
        parsed = make_url(cleaned)
    except Exception as exc:
        if "://" in cleaned and "@" in cleaned:
            scheme, rest = cleaned.split("://", 1)
            userinfo, hostpart = rest.rsplit("@", 1)
            if ":" in userinfo:
                user, pwd = userinfo.split(":", 1)
                safe_user = quote(unquote(user), safe="")
                safe_pwd = quote(unquote(pwd), safe="")
                rebuilt = f"{scheme}://{safe_user}:{safe_pwd}@{hostpart}"
                parsed = make_url(rebuilt)
                cleaned = rebuilt
            else:
                raise ValueError(f"Invalid DATABASE_URL format: {exc}") from exc
        else:
            raise ValueError(f"Invalid DATABASE_URL format: {exc}") from exc

    if not parsed.drivername.startswith("postgresql"):
        raise ValueError(
            f"Unsupported database scheme '{parsed.drivername}'. Expected PostgreSQL (postgresql+psycopg)."
        )
    if not parsed.host:
        raise ValueError("DATABASE_URL is missing a PostgreSQL hostname.")
    if parsed.port is not None and not (1 <= parsed.port <= 65535):
        raise ValueError("DATABASE_URL contains an invalid PostgreSQL port.")
    if not parsed.database:
        raise ValueError("DATABASE_URL is missing a PostgreSQL database name.")

    if parsed.drivername != "postgresql+psycopg":
        parsed = parsed.set(drivername="postgresql+psycopg")
        cleaned = parsed.render_as_string(hide_password=False)

    return cleaned


def redact_database_url(raw_url: str) -> Dict[str, Any]:
    """Return non-sensitive connection metadata for logging and diagnostics.
    NEVER includes the database password or full connection string.
    """
    try:
        parsed = make_url(raw_url)
        is_sqlite = parsed.drivername.startswith("sqlite")
        return {
            "driver": parsed.drivername,
            "is_postgres": parsed.drivername.startswith("postgresql"),
            "is_sqlite": is_sqlite,
            "host": "local-file" if is_sqlite else (parsed.host or ""),
            "port": None if is_sqlite else (parsed.port or 5432),
            "database": parsed.database or "",
            "safe_target": (
                f"sqlite:///{parsed.database}"
                if is_sqlite
                else f"{parsed.drivername}://***@{parsed.host}:{parsed.port or 5432}/{parsed.database or ''}"
            ),
        }
    except Exception:
        return {
            "driver": "unknown",
            "is_postgres": False,
            "is_sqlite": False,
            "host": "",
            "port": None,
            "database": "",
            "safe_target": "<unparseable DATABASE_URL>",
        }


def _default_cors_origins() -> List[str]:
    return [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://localhost:80",
        ).split(",")
        if origin.strip()
    ]


class Settings(BaseModel):
    app_name: str = "Smart Canteen Food Waste Planner"
    app_version: str = "1.0.0"
    api_prefix: str = "/api"
    environment: str = Field(default_factory=detect_environment)
    is_render: bool = Field(default_factory=is_render_runtime)

    database_url_configured: bool = Field(
        default_factory=lambda: bool(os.getenv("DATABASE_URL", "").strip())
    )
    database_url: str = Field(
        default_factory=lambda: normalize_database_url(
            os.getenv("DATABASE_URL"), environment=detect_environment()
        )
    )

    jwt_secret_key: str = Field(
        default_factory=lambda: (
            os.getenv("JWT_SECRET_KEY", "").strip()
            if detect_environment() == "production"
            else (
                os.getenv("JWT_SECRET_KEY", "").strip()
                or "dev-only-smart-canteen-jwt-secret-key-minimum-64-characters-long-2026"
            )
        )
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(
        default_factory=lambda: int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
    )

    admin_email: str = Field(
        default_factory=lambda: (os.getenv("ADMIN_EMAIL", "").strip() or "admin@smartcanteen.in")
    )
    admin_password: str = Field(
        default_factory=lambda: (
            os.getenv("ADMIN_PASSWORD", "").strip()
            if detect_environment() == "production"
            else (os.getenv("ADMIN_PASSWORD", "").strip() or "Admin@SmartCanteen2026")
        )
    )
    admin_full_name: str = Field(
        default_factory=lambda: os.getenv("ADMIN_FULL_NAME", "Canteen System Administrator")
    )

    openweather_api_key: str = Field(
        default_factory=lambda: os.getenv("OPENWEATHER_API_KEY", "")
    )
    openweather_base_url: str = Field(
        default_factory=lambda: os.getenv(
            "OPENWEATHER_BASE_URL",
            "https://api.openweathermap.org/data/2.5/weather",
        )
    )

    cors_origins: List[str] = Field(default_factory=_default_cors_origins)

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
    if settings.environment == "production":
        if not settings.jwt_secret_key:
            raise RuntimeError("JWT_SECRET_KEY is required in production.")
        if not os.getenv("ADMIN_PASSWORD", "").strip():
            raise RuntimeError("ADMIN_PASSWORD is required in production.")
    settings.ml_artifacts_dir.mkdir(parents=True, exist_ok=True)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
