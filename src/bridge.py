"""
bridge.py — everything the web UI can ask the agent to do.

pywebview exposes an instance of Api to JavaScript as window.pywebview.api;
each public method here is one button or field in the UI. The methods are a
thin layer over the same modules the old Tkinter main.py used (local_config,
connections, odbc_setup, target_config, sync_runner) -- no behaviour lives
here that didn't live in main.py, only the plumbing changed.

Two rules keep the UI responsive and this class testable:

* Anything slow (a connection test, a sync, a registration-key check) runs
  through self._spawn (a daemon thread in production) and the method returns
  straight away. Results go back to the UI through self._emit(event, payload),
  which app.py wires to window.evaluate_js. Tests pass a recorder for emit and
  a synchronous spawn.
* Every return value and payload is plain JSON (dict/list/str/int/bool/None).

Events emitted (name -> payload):
  connections  {"filemaker"|"odbc"|"supabase": {"ok": bool|None, "detail": str}}
  registration {"ok": bool, "message": str, "registered": bool}
  busy         {"busy": bool, "label"?: str}
  status       {"tone": "running"|"ok"|"error", "text": str}
  log          {"line": str}
  toast        {"tone": "ok"|"error", "text": str}
"""
from __future__ import annotations
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Optional

from version import __version__

Emit = Callable[[str, dict], None]
Spawn = Callable[[Callable[[], None]], None]


@dataclass
class Deps:
    local_config: Any
    connections: Any
    odbc_setup: Any
    target_config: Any
    sync_runner: Any
    open_folder: Callable[[Path], None]


def default_deps() -> Deps:
    import local_config
    import connections
    import odbc_setup
    import target_config
    import sync_runner
    return Deps(local_config=local_config, connections=connections, odbc_setup=odbc_setup,
                target_config=target_config, sync_runner=sync_runner,
                open_folder=lambda p: os.startfile(p))  # Windows-only, same as this whole app


def _thread_spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, daemon=True).start()


class Api:
    def __init__(self, emit: Emit, *, deps: Optional[Deps] = None, spawn: Optional[Spawn] = None):
        self._emit = emit
        self._d = deps or default_deps()
        self._spawn = spawn or _thread_spawn
        self._lock = threading.Lock()
        self._busy = False
        self._conns: dict[str, dict] = {
            "filemaker": {"ok": None, "detail": "Not tested"},
            "odbc": {"ok": None, "detail": "Not checked"},
            "supabase": {"ok": None, "detail": "Not tested"},
        }

    # ------------------------------------------------------------ helpers
    def _dsn(self, dsn: str) -> str:
        return (dsn or "").strip() or self._d.local_config.DSN_NAME

    def _set_conn(self, key: str, ok: Optional[bool], detail: str) -> None:
        self._conns[key] = {"ok": ok, "detail": detail}
        self._emit("connections", self._connections())

    def _connections(self) -> dict:
        return {k: dict(v) for k, v in self._conns.items()}

    # -------------------------------------------------------------- state
    def get_state(self) -> dict:
        cfg = self._d.local_config.load()
        return {
            "version": __version__,
            "config": {
                "fmp_database": cfg["fmp_database"],
                "fmp_user": cfg["fmp_user"],
                "fmp_pwd": cfg["fmp_pwd"],
                "fmp_dsn": cfg["fmp_dsn"] or self._d.local_config.DSN_NAME,
            },
            "theme": cfg["theme"],
            "registered": bool(self._d.target_config.has_credential_source()),
            "storage_access": bool(self._d.target_config.has_storage_access()),
            "busy": self._busy,
            "connections": self._connections(),
        }

    # ------------------------------------------------------------- config
    def save_config(self, database: str, user: str, pwd: str, dsn: str) -> dict:
        self._d.local_config.save(self._dsn(dsn), (user or "").strip(), pwd or "",
                                  (database or "").strip())
        return {"ok": True, "message": "FileMaker connection details saved."}

    def set_theme(self, theme: str) -> dict:
        try:
            self._d.local_config.save_theme(theme)
        except ValueError as e:
            return {"ok": False, "message": str(e)}
        return {"ok": True}

    # --------------------------------------------------------------- ODBC
    def check_odbc(self, dsn: str) -> dict:
        dsn = self._dsn(dsn)
        try:
            existing = self._d.odbc_setup.get_dsn_config(dsn)
        except Exception as e:
            ok, detail = False, f"Could not check ODBC registry: {e}"
        else:
            if existing is None:
                ok, detail = False, (f'No DSN named "{dsn}" found -- '
                                     f'use "Create / Update ODBC DSN".')
            else:
                ok, detail = True, (f'DSN "{dsn}" -> '
                                    f'Database={existing.get("Database", "?")}, '
                                    f'Server={existing.get("Server", "?")}')
        self._set_conn("odbc", ok, detail)
        return self._connections()

    def setup_odbc(self, database: str, user: str, pwd: str, dsn: str) -> dict:
        dsn = self._dsn(dsn)
        database = (database or "").strip()
        if not database:
            return {"ok": False, "message": "Enter the FileMaker Database Name first."}
        ok, msg = self._d.odbc_setup.create_or_update_dsn(dsn, database)
        if ok:
            self._d.local_config.save(dsn, (user or "").strip(), pwd or "", database)
        self.check_odbc(dsn)
        return {"ok": bool(ok), "message": msg}

    # -------------------------------------------------------- connections
    def test_filemaker(self, dsn: str, user: str, pwd: str) -> None:
        dsn, user, pwd = self._dsn(dsn), (user or "").strip(), pwd or ""
        self._set_conn("filemaker", None, "Testing…")

        def work():
            try:
                ok, msg = self._d.connections.test_filemaker(dsn, user, pwd)
            except Exception as e:
                ok, msg = False, f"Could not run connection test: {e}"
            self._set_conn("filemaker", ok, msg)
        self._spawn(work)

    def test_supabase(self) -> None:
        self._set_conn("supabase", None, "Testing…")

        def work():
            try:
                ok, msg = self._d.connections.test_target()
            except Exception as e:
                ok, msg = False, f"{type(e).__name__}: {e}"
            self._set_conn("supabase", ok, msg)
        self._spawn(work)

    def refresh_all(self, dsn: str, user: str, pwd: str) -> None:
        self.test_filemaker(dsn, user, pwd)
        self.check_odbc(dsn)
        self.test_supabase()

    # ------------------------------------------------------- registration
    def registration_saved(self) -> bool:
        return bool(self._d.target_config.has_credential_source())

    def save_registration_key(self, key: str) -> dict:
        key = (key or "").strip()
        self._d.local_config.save_registration_key(key)
        if not key:
            return {"status": "cleared", "message": "Key cleared."}

        def work():
            try:
                ok, detail = self._d.target_config.ensure_password(force=True)
            except Exception as e:
                ok, detail = False, str(e)
            self._emit("registration", {
                "ok": bool(ok),
                "message": "✓ Key accepted." if ok else f"⚠ {detail}",
                "registered": bool(self._d.target_config.has_credential_source()),
            })
        self._spawn(work)
        return {"status": "checking", "message": "Checking key..."}
