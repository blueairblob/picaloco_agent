"""
target_config.py — the Supabase/oci side, hardcoded by design (the admin never
sees or edits this). Everything here is non-secret EXCEPT the password, which
is deliberately never a literal in this file (see below) so it can never end
up committed to source control — CLAUDE.md's "no secrets in commits" rule in
the sibling filemaker_sync repo exists because a DB password leaked into a
commit once and had to be rotated. Don't repeat that here.

Password resolution, in order:
  1. A local, gitignored `_secret.py` (PICALOCO_AGENT_DB_PWD = "...") — this is
     how build_exe.py bakes the real password into the distributed .exe. It
     only ever exists on the machine doing the build, never in git.
  2. The PICALOCO_AGENT_DB_PWD environment variable, loaded from a local
     gitignored `.env` (repo root) via python-dotenv if present — for local
     dev/testing without needing _secret.py at all. A real (already-exported)
     environment variable works too, .env or not.
  3. Empty string — Test Supabase Connection will fail loudly and say why,
     rather than silently misbehaving.

IMPORTANT: this must be a role scoped down to exactly what the sync pipeline
needs (rat_migration.* + rat.* read/write, nothing else, no DDL) — NOT the
migration superuser (postgres.default) filemaker_sync itself uses. This app
ships to a remote desktop outside continuous control; a scoped role keeps a
worst-case leak contained. See ../create_agent_role.sql for the exact
CREATE ROLE / GRANT statements — that SQL has to be run by a human against
live oci (DDL/GRANT gets auto-blocked for Claude), not generated here.

SERVICE_KEY (Storage upload, for the Upload Images action) is a materially
BIGGER risk than the scoped DB role above: Supabase's service_role key
bypasses RLS across the ENTIRE database and Storage, not just images -- there
is no narrower "Storage-only" credential in this project today. Baked in
here anyway, same build-time mechanism as the DB password, because
upload_images_oci.py (vendored unmodified) already requires it and building
a properly scoped alternative (a custom Storage RLS policy + a dedicated
JWT-issuing mechanism) is real, separate work, not something to improvise
silently. Flagged here deliberately -- if this app's risk posture ever gets
formally reviewed, this is the item to revisit first.
"""
from __future__ import annotations
import os
from pathlib import Path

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
    "pwd": _BAKED_PWD or os.environ.get("PICALOCO_AGENT_DB_PWD", ""),
    "service_key": _BAKED_SERVICE_KEY or os.environ.get("PICALOCO_AGENT_SERVICE_KEY", ""),
}


def has_password() -> bool:
    return bool(TARGET["pwd"])


def has_service_key() -> bool:
    return bool(TARGET["service_key"])
