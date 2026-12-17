"""
agent_api_client.py -- picaloco_agent's way into the database when it has no direct access.

A volunteer PC never holds a database password. It holds a registration key, swaps it at the
agent-token Edge Function for a short-lived JWT (role picaloco_agent, 1 hour), and calls the
agent_api.* functions through PostgREST (/rest/v1/rpc/<name>). Every function re-checks the
key on every call, so a revoked key stops working immediately.

Only the standard library is used, so the agent's bundled Python needs nothing extra.

Design: picaloco_agent/docs/superpowers/specs/2026-12-17-rest-sync-design.md
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Iterator

KEY_REJECTED_MESSAGE = "This registration key was rejected. Ask the Picaloco team for a new one."
REFRESH_WHEN_LEFT_SECONDS = 300
RETRY_BACKOFF_SECONDS = (1, 2, 4)
PAGE_SIZE = 1000
TIMEOUT_SECONDS = 60
REVOKED_DB_MESSAGE = "registration key revoked or unknown"


class AgentApiError(Exception):
    """An agent_api call failed. str() is the server's message where there is one."""


class KeyRejected(AgentApiError):
    """The registration key is unknown or revoked."""

    def __init__(self):
        super().__init__(KEY_REJECTED_MESSAGE)


class SyncBusy(AgentApiError):
    """Another PC holds the one-sync-at-a-time lock. str() is the server's message."""


class _Retryable(Exception):
    pass


class AgentApiClient:
    def __init__(self, base_url: str, anon_key: str, registration_key: str, *,
                 opener=urllib.request.urlopen, clock=time.time, sleep=time.sleep):
        self.base_url = base_url.rstrip("/")
        self._anon = anon_key
        self._key = registration_key.strip()
        self._open = opener
        self._clock = clock
        self._sleep = sleep
        self._token: str | None = None
        self._expires_at = 0.0

    # -- token ------------------------------------------------------------------------
    def token(self, *, force: bool = False) -> str:
        """The cached agent token, fetched again when under 300 s are left."""
        if force or self._token is None or self._expires_at - self._clock() < REFRESH_WHEN_LEFT_SECONDS:
            status, body = self._with_retries(lambda: self._post(
                "/functions/v1/agent-token", {"key": self._key},
                {"Authorization": f"Bearer {self._anon}"}))
            if status == 403:
                raise KeyRejected()
            if status != 200 or not isinstance(body, dict) or not body.get("token"):
                raise AgentApiError(_message(body) or f"agent-token failed (HTTP {status})")
            self._token = body["token"]
            self._expires_at = float(body.get("expires_at") or 0)
        return self._token

    # -- RPC ----------------------------------------------------------------------------
    def rpc(self, name: str, payload: dict) -> Any:
        """Call agent_api.<name>(**payload). Refreshes the token once on a 401 and resends the
        same payload (agent_stage_rows is idempotent per (job, table, seq), so a resend of a
        batch that already landed is harmless)."""
        for attempt in (1, 2):
            token = self.token(force=attempt == 2)
            status, body = self._with_retries(lambda: self._post(
                f"/rest/v1/rpc/{name}", payload,
                {"Authorization": f"Bearer {token}", "Content-Profile": "agent_api",
                 "Accept-Profile": "agent_api"}))
            if 200 <= status < 300:
                return body
            code = body.get("code") if isinstance(body, dict) else None
            msg = _message(body)
            if code == "42501" and REVOKED_DB_MESSAGE in (msg or ""):
                raise KeyRejected()
            if code == "55P03":
                raise SyncBusy(msg or "Another PC is syncing. Try again later.")
            if status == 401 and attempt == 1:
                continue
            raise AgentApiError(msg or f"{name} failed (HTTP {status})")
        raise AgentApiError(f"{name} failed: token refused twice")  # pragma: no cover

    def paged(self, name: str, **kw) -> Iterator[dict]:
        """Every row of a paged agent_api reader (after/lim, ordered by image_no)."""
        after = ""
        while True:
            page = self.rpc(name, {**kw, "after": after, "lim": PAGE_SIZE}) or []
            yield from page
            if len(page) < PAGE_SIZE:
                return
            after = page[-1]["image_no"]

    def license_hint(self) -> str:
        """The key's last 4 characters, for "Connected (API, key ...abcd)"."""
        return self._key[-4:]

    # -- transport --------------------------------------------------------------------
    def _post(self, path: str, payload: dict, headers: dict) -> tuple[int, Any]:
        req = urllib.request.Request(
            self.base_url + path, data=json.dumps(payload).encode("utf-8"), method="POST",
            headers={"apikey": self._anon, "Content-Type": "application/json",
                     "Accept": "application/json", **headers})
        try:
            with self._open(req, timeout=TIMEOUT_SECONDS) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise _Retryable(str(e)) from e
        body = json.loads(raw) if raw else None
        if status >= 500 and not (isinstance(body, dict) and body.get("code") == "55P03"):
            raise _Retryable(_message(body) or f"HTTP {status}")
        return status, body

    def _with_retries(self, call):
        for delay in RETRY_BACKOFF_SECONDS + (None,):
            try:
                return call()
            except _Retryable as e:
                if delay is None:
                    raise AgentApiError(f"server unreachable: {e}") from e
                self._sleep(delay)


def _message(body) -> str | None:
    if isinstance(body, dict):
        return body.get("message") or body.get("error")
    return None


def client_from_env() -> AgentApiClient:
    """Built from the environment the agent sets for its scripts. Never prints the keys."""
    url = os.environ.get("RAT_SUPABASE_URL", "").strip()
    anon = os.environ.get("RAT_SUPABASE_ANON_KEY", "").strip()
    key = os.environ.get("RAT_AGENT_REGISTRATION_KEY", "").strip()
    missing = [n for n, v in (("RAT_SUPABASE_URL", url), ("RAT_SUPABASE_ANON_KEY", anon),
                              ("RAT_AGENT_REGISTRATION_KEY", key)) if not v]
    if missing:
        raise SystemExit(f"API mode needs {', '.join(missing)} (not set)")
    return AgentApiClient(url, anon, key)
