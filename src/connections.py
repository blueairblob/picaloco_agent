"""
connections.py — the two "Test" buttons.

test_target() asks the server, over HTTPS, whether this install's registration
key is accepted (agent_api.agent_ping). No database connection, no Tailscale.

test_filemaker() deliberately is NOT in-process (see its own docstring) --
FileMaker's ODBC driver is known-fragile, and a failed connect attempt can
crash the driver hard enough to take the whole calling process with it, not
just raise a catchable exception. Confirmed live: closing FileMaker Pro then
clicking Test crashed the entire GUI when this ran in-process.
"""
from __future__ import annotations
import subprocess
import target_config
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
    """(ok, message) for the Supabase card: "Connected (API, key …abcd)", or the reason it
    failed (the exact rejected-key copy for a revoked or unknown key)."""
    ok, detail = target_config.check_key()
    if not ok:
        return False, detail
    return True, f"Connected (API, key …{target_config.registration_key()[-4:]})"
