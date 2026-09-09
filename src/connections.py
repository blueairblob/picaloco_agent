"""
connections.py — the two "Test" buttons.

test_target() is a plain in-process connect-and-close -- psycopg2 fails
cleanly on a bad connection, nothing more needed.

test_filemaker() deliberately is NOT in-process (see its own docstring) --
FileMaker's ODBC driver is known-fragile, and a failed connect attempt can
crash the driver hard enough to take the whole calling process with it, not
just raise a catchable exception. Confirmed live: closing FileMaker Pro then
clicking Test crashed the entire GUI when this ran in-process.
"""
from __future__ import annotations
import subprocess
from target_config import TARGET
from paths import app_dir
from sync_runner import worker_python


def test_filemaker(dsn: str, user: str, pwd: str) -> tuple[bool, str]:
    """Runs the actual pyodbc.connect() in workers/fmp_test_worker.py, an
    isolated subprocess -- so a driver-level crash only kills that
    subprocess, never the GUI itself."""
    worker = app_dir() / "workers" / "fmp_test_worker.py"
    try:
        result = subprocess.run(
            [worker_python(), str(worker), dsn, user, pwd],
            capture_output=True, text=True, timeout=25,
        )
    except subprocess.TimeoutExpired:
        return False, "Connection attempt timed out (driver may be hung — is FileMaker Pro open?)"
    except Exception as e:
        return False, f"Could not launch connection test: {e}"

    out = result.stdout.strip()
    if out.startswith("OK|"):
        return True, out[3:]
    if out.startswith("FAIL|"):
        return False, out[5:]
    # No parseable OK|/FAIL| line -- the subprocess crashed or exited
    # abnormally. Exactly the scenario this isolation exists to survive.
    detail = (result.stderr or out or f"exit code {result.returncode}").strip()
    return False, f"Connection test crashed (driver issue — is FileMaker Pro open?): {detail[:200]}"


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
