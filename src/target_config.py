"""
target_config.py — the Supabase/oci side. Host/user/schema are hardcoded by
design (the admin never sees or edits them) -- only the DB password is
resolved dynamically, and no longer baked into the distributed .exe at all.

ACTIVATION GATE (2026-09-11) -- password resolution, in order:
  1. A registration key configured in local_config (the admin enters this
     once via the GUI's Activation section) gets exchanged for the real
     password by POSTing to picaloco_web's api/agent-auth.ts -- a small
     Vercel serverless function backed by a Postgres table
     (rat_migration.agent_licenses) the admin controls directly. Revoking a
     key (one UPDATE, no redeploy) cuts off that install immediately. This
     is the real mechanism for any actual distributed install: the .exe
     ships inert, with no secret in it at all, safe to hand out via a plain
     weblink instead of a gated download. Full design/build history:
     picaloco_web/DEVOPS.md §11.
  2. No registration key configured at all: fall back to the OLD build-time
     mechanism -- a local, gitignored `_secret.py`
     (PICALOCO_AGENT_DB_PWD = "...") or the PICALOCO_AGENT_DB_PWD
     environment variable (loaded from a local gitignored `.env` via
     python-dotenv if present). Kept ONLY for local development convenience
     -- running from source without needing a live registration key. A real
     distributed .exe built after this change won't have _secret.py at all,
     so this path is naturally inert there; nothing to remember to strip out.

If a registration key IS configured but the exchange fails (revoked, bad
key, network error), that's a hard failure -- deliberately no silent
fallback to a baked secret, since that would defeat the entire point of a
revocable key.

TARGET['pwd'] starts empty and is populated by ensure_password(), not at
import time -- resolving it can now mean a network call, which shouldn't
happen as a side effect of merely importing this module. Call
ensure_password() before anything that reads TARGET['pwd']; has_password()
alone only reflects whatever's already cached, it never triggers a fetch.

SERVICE_KEY (Storage upload, for the Upload Images action) now follows the
SAME two-path model as the DB password above (2026-09-12):
  1. A registration key configured -> vendor/scripts/upload_images_oci.py's
     own --registration-key mode (resolved there via env var
     RAT_AGENT_REGISTRATION_KEY, set by sync_runner.py's _base_env()) routes
     every Storage call through picaloco_web's api/agent-storage-*.ts relay
     instead of talking to Storage directly -- service_key below is never
     read at all on this path. This is the real mechanism for any actual
     distributed install, matching the DB password: no service_role key
     ships in the .exe.
  2. No registration key configured: fall back to the OLD build-time
     mechanism below (_secret.py / PICALOCO_AGENT_SERVICE_KEY env) -- kept
     ONLY for local development convenience, exactly like _dev_fallback_pwd()
     above. A real distributed .exe has no _secret.py, so this is naturally
     inert there.
See picaloco_web/DEVOPS.md §11 for the relay's build/debug history.

IMPORTANT: the DB role behind all this must stay scoped down to exactly
what the sync pipeline needs (rat_migration.* + rat.* read/write, nothing
else, no DDL) -- NOT the migration superuser (postgres.default)
filemaker_sync itself uses. This app ships to a remote desktop outside
continuous control; a scoped role keeps a worst-case leak contained. See
../create_agent_role.sql for the exact CREATE ROLE / GRANT statements --
that SQL has to be run by a human against live oci (DDL/GRANT gets
auto-blocked for Claude), not generated here.
"""
from __future__ import annotations
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import local_config

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

try:
    from _secret import PICALOCO_AGENT_DB_PWD as _BAKED_PWD  # gitignored, build-time only
except ImportError:
    _BAKED_PWD = None

try:
    from _secret import PICALOCO_AGENT_SERVICE_KEY as _BAKED_SERVICE_KEY
except ImportError:
    _BAKED_SERVICE_KEY = None

ACTIVATION_URL = "https://picaloco-web.vercel.app/api/agent-auth"

TARGET = {
    "host": "huey.taila2eeb2.ts.net",
    "port": "5432",
    "dbname": "postgres",
    # Supavisor pooler needs the tenant-qualified form (same convention as
    # filemaker_sync's own postgres.default) -- the bare role name alone gets
    # "no tenant identifier provided" (ENOIDENTIFIER). Underlying role is
    # just "picaloco_agent" -- see create_agent_role.sql.
    "user": "picaloco_agent.default",
    "mig_schema": "rat_migration",
    "tgt_schema": "rat",
    "pwd": "",  # populated by ensure_password() -- see module docstring
    "service_key": _BAKED_SERVICE_KEY or os.environ.get("PICALOCO_AGENT_SERVICE_KEY", ""),
}


def _dev_fallback_pwd() -> str:
    return _BAKED_PWD or os.environ.get("PICALOCO_AGENT_DB_PWD", "")


def has_credential_source() -> bool:
    """Synchronous, no network call -- true if there's SOME way to get a
    password (a configured registration key, or the local dev fallback),
    without actually fetching/validating it. For a startup hint, not a
    real check -- a configured key can still turn out to be revoked."""
    key = local_config.load().get("registration_key", "").strip()
    return bool(key) or bool(_dev_fallback_pwd())


def _fetch_password_via_registration(key: str) -> tuple[str | None, str | None]:
    """POSTs to picaloco_web's activation gate. Returns (password, error) --
    exactly one is None."""
    try:
        req = urllib.request.Request(
            ACTIVATION_URL,
            data=json.dumps({"key": key}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        pwd = body.get("password")
        if not pwd:
            return None, "Activation server returned no password"
        return pwd, None
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8"))
            msg = body.get("error", str(e))
        except Exception:
            msg = str(e)
        return None, f"Registration key rejected: {msg}"
    except Exception as e:
        return None, f"Could not reach activation server: {e}"


def ensure_password(force: bool = False) -> tuple[bool, str]:
    """Populates TARGET['pwd'], caching it in memory for the rest of this
    run unless force=True. Returns (ok, detail) -- detail is an error
    message on failure, empty on success. Call this (not has_password())
    before anything that needs TARGET['pwd'] -- resolution can involve a
    network call now, so do this off the GUI thread."""
    if TARGET["pwd"] and not force:
        return True, ""

    key = local_config.load().get("registration_key", "").strip()
    if key:
        pwd, err = _fetch_password_via_registration(key)
        if pwd:
            TARGET["pwd"] = pwd
            return True, ""
        return False, err or "Unknown activation error"

    fallback = _dev_fallback_pwd()
    if fallback:
        TARGET["pwd"] = fallback
        return True, ""

    return False, "No registration key configured, and no local dev fallback available"


def has_password() -> bool:
    """True if a password is already cached. Does NOT trigger a fetch --
    call ensure_password() first if the fetch itself needs to happen."""
    return bool(TARGET["pwd"])


def has_storage_access() -> bool:
    """Synchronous, no network call -- true if there's SOME way for Upload
    Images to reach Storage (a configured registration key, relayed through
    picaloco_web, or the local dev fallback), mirroring
    has_credential_source() above. A configured key can still turn out to
    be revoked -- that's only discovered when upload_images_oci.py actually
    calls the relay."""
    key = local_config.load().get("registration_key", "").strip()
    return bool(key) or bool(TARGET["service_key"])
