"""
connections.py — the two "Test" buttons. Direct, minimal connection checks;
deliberately not routed through the vendored scripts' heavier diagnostic
paths (filemaker_extract.py --info-only) since a plain connect-and-close is
all either button needs to answer "is this reachable right now."
"""
from __future__ import annotations
from target_config import TARGET


def test_filemaker(dsn: str, user: str, pwd: str) -> tuple[bool, str]:
    """Attempt a live FileMaker ODBC connection. Must run under native
    Windows Python (python.exe) -- WSL has no ODBC driver for this DSN."""
    try:
        import pyodbc
    except ImportError:
        return False, "pyodbc is not installed"

    conn_str = f"DSN={dsn};UID={user};PWD={pwd}"
    try:
        cnxn = pyodbc.connect(conn_str, timeout=15)
        cnxn.close()
        return True, f"Connected (DSN={dsn}, user={user})"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def test_target() -> tuple[bool, str]:
    """Attempt a live connection to oci using the app's hardcoded, scoped
    role. Works fine from WSL or Windows -- no ODBC involved."""
    try:
        import psycopg2
    except ImportError:
        return False, "psycopg2 is not installed"

    if not TARGET["pwd"]:
        return False, "No target password configured (see target_config.py / _secret.py)"

    try:
        cnxn = psycopg2.connect(
            host=TARGET["host"], port=TARGET["port"], dbname=TARGET["dbname"],
            user=TARGET["user"], password=TARGET["pwd"], connect_timeout=15,
        )
        with cnxn.cursor() as cur:
            cur.execute("select 1")
            cur.fetchone()
        cnxn.close()
        return True, f"Connected ({TARGET['user']}@{TARGET['host']})"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
