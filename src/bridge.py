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

import summaries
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
            # False until FileMaker details have been saved once on this install --
            # load() fills in defaults (e.g. RATcatalogue), so the values can't tell.
            "configured": self._d.local_config.config_path().exists(),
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

    # ------------------------------------------------------------ actions
    _ACTIONS = {"check": "Check Sync", "sync": "Sync", "upload": "Upload Images"}

    def run_action(self, kind: str, debug: bool) -> dict:
        """Check Sync / Sync / Upload Images. Same guards, log lines and
        status wording as the old main.py's _run_action()."""
        label = self._ACTIONS.get(kind)
        if label is None:
            return {"started": False, "reason": f"Unknown action {kind!r}."}
        cfg_mod = self._d.local_config
        if not cfg_mod.is_configured() or not cfg_mod.load()["fmp_database"].strip():
            return {"started": False, "reason": "Set and save your FileMaker details first."}
        if kind == "upload" and not self._d.target_config.has_storage_access():
            return {"started": False,
                    "reason": "No registration key set and this build has no Storage access "
                              "baked in — set a registration key on the Registration page."}
        with self._lock:
            if self._busy:
                return {"started": False, "reason": "Already running."}
            self._busy = True

        debug = bool(debug)
        runner = self._d.sync_runner
        if kind == "upload":
            run_fn = lambda on_line: runner.run_upload_images(on_line=on_line, debug=debug)
            summarize = summaries.summarize_upload
        else:
            dry_run = kind == "check"
            run_fn = lambda on_line: runner.run_sync(dry_run, on_line=on_line, debug=debug)
            summarize = summaries.summarize_sync

        self._emit("busy", {"busy": True, "label": label})
        self._emit("status", {"tone": "running", "text": f"⏳ Running {label}..."})
        self._log(f"--- {label} starting ---")

        def work():
            lines: list[str] = []

            def capture(line: str) -> None:
                lines.append(line)
                self._log(line)
            try:
                # Resolving the password can mean a network call (the
                # activation gate), so it happens here, off the UI thread.
                ok, detail = self._d.target_config.ensure_password()
                if not ok:
                    self._log(f"ERROR: {detail}")
                    self._status("error", f"✗ {label} failed — {detail}")
                    return
                code = run_fn(capture)
                self._log(f"--- finished (exit {code}) ---")
                if code == 0:
                    self._status("ok", f"✓ {summarize(lines)}")
                else:
                    self._status("error", f"✗ {label} failed (exit {code}) — see Output below")
            except Exception as e:
                self._log(f"ERROR: {e}")
                self._status("error", f"✗ {label} failed — see Output below")
            finally:
                with self._lock:
                    self._busy = False
                self._emit("busy", {"busy": False})
        try:
            self._spawn(work)
        except Exception:
            with self._lock:
                self._busy = False
            self._emit("busy", {"busy": False})
            raise
        return {"started": True}

    def _log(self, line: str) -> None:
        self._emit("log", {"line": line})

    def _status(self, tone: str, text: str) -> None:
        self._emit("status", {"tone": tone, "text": text})

    # -------------------------------------------------------- image cache
    def image_cache_stats(self) -> dict:
        count, total_bytes = self._d.sync_runner.image_cache_stats()
        return {"count": int(count), "mb": int(f"{total_bytes / (1024 * 1024):.0f}")}

    def clear_image_cache(self) -> None:
        mb = self.image_cache_stats()["mb"]

        def work():
            try:
                self._d.sync_runner.clear_image_cache()
                self._emit("toast", {"tone": "ok", "text": f"Freed {mb} MB."})
            except Exception as e:
                self._emit("toast", {"tone": "error", "text": f"Failed: {e}"})
        self._spawn(work)

    def open_export_folder(self) -> dict:
        # Where the image cache AND any rejects_*.xlsx report land.
        folder = self._d.local_config.config_dir() / "export"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            self._d.open_folder(folder)
        except Exception as e:
            return {"ok": False, "message": f"Couldn't open {folder}: {e}"}
        return {"ok": True}
