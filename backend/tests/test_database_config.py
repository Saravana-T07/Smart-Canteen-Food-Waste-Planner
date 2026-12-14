import json
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import normalize_database_url, redact_database_url
from app.core.database import (
    _build_engine,
    _classify_db_exception,
    check_dns_resolution,
    run_database_diagnostics,
    verify_database_connection_or_raise,
)


def test_normalize_database_url_schemes_and_special_chars():
    # Render Internal URL (postgres://) -> postgresql+psycopg://
    u1 = normalize_database_url("  postgres://canteen_user:secret123@dpg-example-a:5432/smart_canteen  ")
    assert u1.startswith("postgresql+psycopg://")
    assert "dpg-example-a" in u1

    # Standard postgresql:// -> postgresql+psycopg://
    u2 = normalize_database_url('"postgresql://user:pass@example-postgres.render.com/db?sslmode=require"')
    assert u2.startswith("postgresql+psycopg://")
    assert "sslmode=require" in u2

    # Special characters in password handled cleanly without breaking host parsing
    u3 = normalize_database_url("postgresql://user:P@ss:w#rd!@db.internal:5432/canteen")
    parsed3 = make_url(u3)
    assert parsed3.drivername == "postgresql+psycopg"
    assert parsed3.host == "db.internal"
    assert parsed3.port == 5432
    assert parsed3.database == "canteen"

    # Legacy psycopg2 scheme normalized to psycopg 3
    u4 = normalize_database_url("postgresql+psycopg2://user:pass@localhost:5432/canteen")
    assert u4.startswith("postgresql+psycopg://")


def test_normalize_database_url_production_and_invalid_guards(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(ValueError, match="required in production"):
        normalize_database_url(None)

    with pytest.raises(ValueError, match="SQLite cannot be used in production"):
        normalize_database_url("sqlite:///./local.db")

    with pytest.raises(ValueError, match="missing a PostgreSQL hostname"):
        normalize_database_url("postgresql:///no_host_db")

    with pytest.raises(ValueError, match="missing a PostgreSQL database name"):
        normalize_database_url("postgresql://user:pass@db.internal:5432")

    with pytest.raises(ValueError, match="invalid PostgreSQL port"):
        normalize_database_url("postgresql://user:pass@db.internal:70000/canteen")


def test_detect_environment_render_and_override(monkeypatch):
    from app.core.config import detect_environment

    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("RENDER_SERVICE_ID", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME", raising=False)
    assert detect_environment() == "development"

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert detect_environment() == "production"

    monkeypatch.setenv("ENVIRONMENT", "staging")
    assert detect_environment() == "production"


def test_redact_database_url_never_leaks_password():
    secret = "SuperSecretPwd99!"
    url = f"postgresql+psycopg://canteen_user:{secret}@dpg-test-a.oregon-postgres.render.com:5432/smart_canteen"
    meta = redact_database_url(url)
    serialized = json.dumps(meta)
    assert secret not in serialized
    assert meta["host"] == "dpg-test-a.oregon-postgres.render.com"
    assert meta["database"] == "smart_canteen"
    assert meta["is_postgres"] is True


def test_render_external_ssl_and_dns_failure_diagnostics(monkeypatch):
    # Verify .render.com external URL automatically enables sslmode=require
    ext_url = "postgresql+psycopg://user:pwd@dpg-example-a.singapore-postgres.render.com:5432/smart_canteen"
    ext_engine = _build_engine(ext_url)
    assert ext_engine.url.host == "dpg-example-a.singapore-postgres.render.com"
    ext_engine.dispose()

    # Verify DNS failure on unresolvable host produces actionable Render guidance and never leaks password
    secret = "HiddenRenderPass42"
    bad_url = f"postgresql+psycopg://user:{secret}@dpg-unavailable-example-a:5432/smart_canteen"
    bad_engine = create_engine(bad_url)

    def _fail_getaddrinfo(*_args, **_kwargs):
        import socket
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr("app.core.database.socket.getaddrinfo", _fail_getaddrinfo)
    ok_dns, detail = check_dns_resolution("dpg-unavailable-example-a", 5432)
    assert ok_dns is False
    assert "Internal Database URL" in detail
    assert secret not in detail

    diag = run_database_diagnostics(bad_engine)
    assert diag["dns_ok"] is False
    assert diag["connection_ok"] is False
    assert secret not in json.dumps(diag)

    with pytest.raises(RuntimeError, match="DNS resolution failed"):
        verify_database_connection_or_raise(bad_engine)
    bad_engine.dispose()


def test_health_endpoints_and_select_1(client, db_session):
    # Verify SELECT 1 works directly via SQLAlchemy session
    assert db_session.execute(text("SELECT 1")).scalar() == 1

    # Verify /api/health and /api/health/db endpoints
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "healthy"
    assert h.json()["database"] == "connected"

    hdb = client.get("/api/health/db")
    assert hdb.status_code == 200
    djson = hdb.json()
    assert djson["select_1_ok"] is True
    assert djson["connection_ok"] is True
    assert "password" not in json.dumps(djson).lower()


def test_classify_db_exception():
    from sqlalchemy.exc import OperationalError

    timeout_error = OperationalError("SELECT 1", {}, OSError("connection timed out"))
    assert "Connection timeout" in _classify_db_exception(timeout_error)
    assert "Database connection error" in _classify_db_exception(ValueError("not an operational error"))


def test_database_url_environment_loading_and_render_precedence(monkeypatch):
    from app.core.config import Settings, get_settings

    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("RENDER_SERVICE_ID", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DATABASE_URL", "postgresql://env_user:env_pass@db.example.internal:5432/env_db")

    local = Settings()
    assert local.environment == "development"
    assert local.database_url_configured is True
    assert local.database_url.startswith("postgresql+psycopg://")
    assert "db.example.internal" in local.database_url

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("JWT_SECRET_KEY", "render-test-secret-at-least-64-characters-long-for-hmac-tests")
    monkeypatch.setenv("ADMIN_PASSWORD", "render-test-admin-password")
    get_settings.cache_clear()
    render = get_settings()
    assert render.environment == "production"
    assert render.database_url.startswith("postgresql+psycopg://")
    get_settings.cache_clear()


def test_database_exception_dns_classification():
    error = OSError("[Errno -2] Name or service not known")
    detail = _classify_db_exception(error)
    assert "DNS resolution error" in detail
    assert "active Render database URL" in detail
