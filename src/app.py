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
from pathlib import Path
from typing import Callable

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
    import webview

    holder: dict = {}
    api = Api(make_emit(lambda js: holder["window"].evaluate_js(js) if "window" in holder else None))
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
