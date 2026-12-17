"""
target_config.py — how the agent reaches the Picaloco database.

Since 0.4.0 the agent has NO database password and NO Storage service key, in the build or
anywhere on the PC. It talks to Supabase on huey over plain HTTPS (no Tailscale):

  registration key (entered once on the Registration page, kept in local_config)
    -> agent-token Edge Function: a short-lived token (1 hour), refreshed automatically
    -> agent_api.* functions through Supabase's REST API (sync, Check Sync, the Test button)
  registration key -> picaloco_web's Storage relay (Upload Images; unchanged)

Every agent_api function re-checks the key on each call, so revoking a key in
rat.agent_licenses stops that install immediately.

SUPABASE_URL and ANON_KEY are public by design: the anon key is the same one the picaloco
website ships to every browser, and it grants nothing on its own (the agent_api functions
refuse it). Design: docs/superpowers/specs/2026-12-17-rest-sync-design.md
"""
from __future__ import annotations

import importlib.util
import sys

import local_config
from paths import app_dir

SUPABASE_URL = "https://huey.taila2eeb2.ts.net"
ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoiYW5vbiIsImlzcyI6InN1cGFiYXNlIiwiaWF0IjoxNzg4MjA3NzgxLCJleHAiOjIxMDM1Njc3ODF9.XKJyz7ujbZrYBHGkjRRLhiDxQbr0lGrO7EQlgZ-rEm0"

NO_KEY_MESSAGE = "No registration key set — enter one on the Registration page."


def registration_key() -> str:
    return local_config.load().get("registration_key", "").strip()


def has_credential_source() -> bool:
    """True if a registration key is configured. No network call; the key can still turn
    out to be revoked, which check_key() finds out."""
    return bool(registration_key())


def has_storage_access() -> bool:
    """Upload Images goes through the Storage relay with the same registration key."""
    return has_credential_source()


def _client_module():
    """vendor/scripts/agent_api_client.py, the same file the sync scripts use. Loaded by
    path (not via sys.path) so vendor/scripts' own modules never shadow this app's."""
    mod = sys.modules.get("agent_api_client")
    if mod is None:
        path = app_dir() / "vendor" / "scripts" / "agent_api_client.py"
        spec = importlib.util.spec_from_file_location("agent_api_client", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["agent_api_client"] = mod
        spec.loader.exec_module(mod)
    return mod


def api_client():
    return _client_module().AgentApiClient(SUPABASE_URL, ANON_KEY, registration_key())


def check_key() -> tuple[bool, str]:
    """(ok, detail): asks the server whether the registration key is accepted (agent_ping).
    detail is a message for the volunteer on failure, empty on success. Network call: run
    it off the UI thread."""
    if not registration_key():
        return False, NO_KEY_MESSAGE
    mod = _client_module()
    try:
        api_client().rpc("agent_ping", {})
    except mod.AgentApiError as e:
        return False, str(e)
    return True, ""


def script_env() -> dict:
    """Environment for the vendored sync scripts: API mode, the public endpoint, and the
    volunteer's registration key. Nothing secret beyond the key itself."""
    return {
        "RAT_SYNC_MODE": "api",
        "RAT_SUPABASE_URL": SUPABASE_URL,
        "RAT_SUPABASE_ANON_KEY": ANON_KEY,
        "RAT_AGENT_REGISTRATION_KEY": registration_key(),
    }
