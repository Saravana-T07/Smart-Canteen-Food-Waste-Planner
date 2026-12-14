import logging
import socket
from typing import Any, Dict, Generator, Optional, Tuple

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings, redact_database_url


logger = logging.getLogger("smart_canteen.database")


class Base(DeclarativeBase):
    pass


def _build_engine(database_url: Optional[str] = None) -> Engine:
    settings = get_settings()
    url = database_url or settings.database_url
    parsed = make_url(url)

    connect_args: Dict[str, Any] = {}
    engine_kwargs: Dict[str, Any] = {"pool_pre_ping": True}

    if parsed.drivername.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    else:
        # Render / managed PostgreSQL stability & timeout configuration for psycopg 3
        connect_args = {"connect_timeout": 10}
        host = parsed.host or ""
        query_params = dict(parsed.query)
        # External Render URLs (*.render.com) require SSL unless already specified in URL
        if host.endswith(".render.com") and "sslmode" not in query_params:
            connect_args["sslmode"] = "require"

        engine_kwargs.update(
            {
                "pool_recycle": 300,
                "pool_size": 5,
                "max_overflow": 10,
                "pool_timeout": 30,
            }
        )

    built_engine = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if parsed.drivername.startswith("sqlite"):
        @event.listens_for(built_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return built_engine


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_dns_resolution(host: str, port: int = 5432) -> Tuple[bool, str]:
    """Verify DNS resolution for a PostgreSQL hostname without exposing credentials."""
    if not host:
        return False, "Hostname is empty."
    try:
        socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return True, f"Resolved '{host}:{port}'."
    except socket.gaierror as exc:
        hint = (
            "If deploying on Render, verify that DATABASE_URL uses the active database's "
            "Internal Database URL (same region) or External Database URL (cross-region/external). "
            "Internal hostnames like 'dpg-...-a' fail DNS resolution if the database was deleted, "
            "recreated, or belongs to another region."
        )
        return False, f"DNS resolution failed for host '{host}:{port}' ({exc}). {hint}"


def run_database_diagnostics(target_engine: Optional[Engine] = None) -> Dict[str, Any]:
    """Run safe, secret-free database diagnostics covering URL, scheme, host, DNS, and SELECT 1."""
    settings = get_settings()
    active_engine = target_engine or engine
    url_str = active_engine.url.render_as_string(hide_password=False)
    meta = redact_database_url(url_str)

    result: Dict[str, Any] = {
        "database_url_env_set": settings.database_url_configured,
        "environment": settings.environment,
        "driver": meta["driver"],
        "is_postgres": meta["is_postgres"],
        "is_sqlite": meta["is_sqlite"],
        "scheme_valid": bool(meta["is_postgres"] or meta["is_sqlite"]),
        "hostname_present": bool(meta["host"]),
        "host": meta["host"],
        "port": meta["port"],
        "database": meta["database"],
        "safe_target": meta["safe_target"],
        "dns_ok": False,
        "dns_detail": "",
        "connection_ok": False,
        "select_1_ok": False,
        "error": None,
    }

    if meta["is_sqlite"]:
        result["dns_ok"] = True
        result["dns_detail"] = "Local SQLite file (DNS not applicable)."
    elif meta["is_postgres"]:
        dns_ok, dns_detail = check_dns_resolution(meta["host"], meta["port"] or 5432)
        result["dns_ok"] = dns_ok
        result["dns_detail"] = dns_detail
        if not dns_ok:
            result["error"] = dns_detail
            return result
    else:
        result["error"] = f"Invalid database scheme '{meta['driver']}'."
        return result

    try:
        with active_engine.connect() as conn:
            val = conn.execute(text("SELECT 1")).scalar()
            result["connection_ok"] = True
            result["select_1_ok"] = (val == 1)
    except Exception as exc:
        # Sanitize exception message just in case; SQLAlchemy OperationalError rarely includes passwords,
        # but never log the URL string.
        result["error"] = f"{type(exc).__name__}: {exc}"

    return result


def verify_database_connection_or_raise(target_engine: Optional[Engine] = None) -> Dict[str, Any]:
    """Perform startup diagnostics and raise a clear RuntimeError if the database is unreachable."""
    diag = run_database_diagnostics(target_engine=target_engine)
    logger.info(
        "Database target: %s (env=%s, DATABASE_URL_set=%s)",
        diag["safe_target"],
        diag["environment"],
        diag["database_url_env_set"],
    )

    if not diag["scheme_valid"] or not diag["hostname_present"]:
        msg = f"Database configuration invalid for {diag['safe_target']}: {diag.get('error')}"
        logger.error(msg)
        raise RuntimeError(msg)

    if not diag["dns_ok"]:
        logger.error("Database DNS check failed: %s", diag["dns_detail"])
        raise RuntimeError(diag["dns_detail"])

    if not diag["connection_ok"] or not diag["select_1_ok"]:
        msg = f"Database SELECT 1 connectivity check failed for {diag['safe_target']}: {diag.get('error')}"
        logger.error(msg)
        raise RuntimeError(msg)

    logger.info("Database connectivity verified (SELECT 1 succeeded).")
    return diag
