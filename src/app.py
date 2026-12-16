"""
app.py — picaloco_agent's entry point: opens the window and hands it the
bridge.

The window is a pywebview window showing the React UI built from ../ui
(bundled as ui_dist when frozen). On Windows pywebview uses Edge WebView2
("edgechromium"), which ships with Windows 10/11 and is bootstrapped by the
installer where missing -- so no browser engine is bundled here.

Every action lives in bridge.Api; this file only wires Api's emit() to the
window (Python -> JS events) and exposes Api as window.pywebview.api
(JS -> Python calls). See docs/superpowers/specs/2026-12-15-modern-ui-design.md.
"""
from __future__ import annotations
import json
import os
import sys
import threading
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bridge import Api, Emit

WINDOW_TITLE = "Picaloco Agent"
WINDOW_SIZE = (900, 600)
WINDOW_MIN_SIZE = (760, 520)

# Characters that must not appear raw inside a JS string handed to
# evaluate_js: "<" (so "</script>" can't end anything), ">" and "&" for good
# measure, and the two line separators JSON allows but older JS parsers don't.
_JS_UNSAFE = {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026",
              " ": "\\u2028", " ": "\\u2029"}


def _to_js_literal(value) -> str:
    text = json.dumps(value, ensure_ascii=False)
    for ch, esc in _JS_UNSAFE.items():
        text = text.replace(ch, esc)
    return text


def make_emit(evaluate_js: Callable[[str], object]) -> Emit:
    """An Emit that delivers each event to window.__agent.emit in the page.
    Silently a no-op until the UI has installed window.__agent."""
    def emit(event: str, payload: dict) -> None:
        js = (f"window.__agent && window.__agent.emit("
              f"{_to_js_literal(event)}, {_to_js_literal(payload)})")
        try:
            evaluate_js(js)
        except Exception:
            # The window can be closing while a worker thread finishes;
            # losing that last event is harmless.
            pass
    return emit


class EventPump:
    """Delivers emits to the page without blocking the caller.

    pywebview's evaluate_js waits for the page to answer, and the bridge emits
    from the thread that reads a sync's subprocess output -- one round-trip per
    log line would slow the sync itself (Debug mode logs every few rows). So
    emit() only queues; a background thread sends everything queued, in order,
    as ONE evaluate_js call roughly every 50 ms."""

    INTERVAL = 0.05

    def __init__(self, evaluate_js: Callable[[str], object], *, start_thread: bool = True):
        self._evaluate_js = evaluate_js
        self._lock = threading.Lock()
        self._pending: list[str] = []
        self._wake = threading.Event()
        if start_thread:
            threading.Thread(target=self._run, daemon=True).start()

    def emit(self, event: str, payload: dict) -> None:
        js = (f"window.__agent && window.__agent.emit("
              f"{_to_js_literal(event)}, {_to_js_literal(payload)})")
        with self._lock:
            self._pending.append(js)
        self._wake.set()

    def flush(self) -> None:
        with self._lock:
            batch, self._pending = self._pending, []
        if not batch:
            return
        try:
            self._evaluate_js(";\n".join(batch))
        except Exception:
            # The window can be closing (or not loaded yet); losing these is harmless.
            pass

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            threading.Event().wait(self.INTERVAL)  # let a burst of lines accumulate
            self.flush()


WEBVIEW2_CLIENT_KEY = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
_WEBVIEW2_KEYS = (("HKLM", "SOFTWARE\\WOW6432Node\\" + WEBVIEW2_CLIENT_KEY),
                  ("HKCU", "Software\\" + WEBVIEW2_CLIENT_KEY))


def _read_pv(hive: str, key: str) -> Optional[str]:
    import winreg
    root = winreg.HKEY_LOCAL_MACHINE if hive == "HKLM" else winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, "pv")[0]
    except OSError:
        return None


def webview2_installed(read_pv: Callable[[str, str], Optional[str]] = _read_pv) -> bool:
    """Same check as installer.iss's WebView2Installed(). Without WebView2,
    pywebview silently falls back to the IE11 engine, which can't run the UI
    and shows a blank window -- so check first and say so instead."""
    for hive, key in _WEBVIEW2_KEYS:
        version = read_pv(hive, key)
        if version and version != "0.0.0.0":
            return True
    return False


WEBVIEW2_MISSING = (
    "Picaloco Agent needs the Microsoft Edge WebView2 Runtime, which isn't installed "
    "on this computer.\n\nRe-run the Picaloco Agent installer while connected to the "
    "internet (it installs WebView2 automatically), or install it from "
    "https://go.microsoft.com/fwlink/p/?LinkId=2124703 and start the agent again."
)


def ui_entry() -> str:
    """What the window loads: a dev server URL when PICALOCO_UI_DEV_URL is
    set, the bundled build when frozen, else ../ui/dist from the source tree."""
    dev_url = os.environ.get("PICALOCO_UI_DEV_URL")
    if dev_url:
        return dev_url
    if getattr(sys, "frozen", False):
        # PyInstaller --onedir puts --add-data files under _internal/,
        # which is what sys._MEIPASS points at.
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        return str(base / "ui_dist" / "index.html")
    return str(Path(__file__).resolve().parent.parent / "ui" / "dist" / "index.html")


def main() -> None:
    if sys.platform == "win32" and not webview2_installed():
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, WEBVIEW2_MISSING, WINDOW_TITLE, 0x10)  # MB_ICONERROR
        return

    import webview

    holder: dict = {}
    pump = EventPump(lambda js: holder["window"].evaluate_js(js) if "window" in holder else None)
    api = Api(pump.emit)
    holder["window"] = webview.create_window(
        WINDOW_TITLE, ui_entry(), js_api=api,
        width=WINDOW_SIZE[0], height=WINDOW_SIZE[1], min_size=WINDOW_MIN_SIZE,
    )
    if sys.platform == "win32":
        webview.start(gui="edgechromium")
    else:
        webview.start()  # dev only; the agent itself is Windows-only


if __name__ == "__main__":
    main()
