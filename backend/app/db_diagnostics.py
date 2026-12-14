"""CLI diagnostic tool to verify DATABASE_URL parsing, DNS resolution,
PostgreSQL/SQLAlchemy connection, and SELECT 1 without exposing secrets.

Usage (from backend/ directory):
    python -m app.db_diagnostics
"""
import json
import sys

from app.core.database import run_database_diagnostics


def main() -> int:
    try:
        diag = run_database_diagnostics()
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 1

    print(json.dumps(diag, indent=2))
    ok = bool(
        diag.get("scheme_valid")
        and diag.get("hostname_present")
        and diag.get("dns_ok")
        and diag.get("connection_ok")
        and diag.get("select_1_ok")
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
