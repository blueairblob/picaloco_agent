import json
import re

import app


def test_make_emit_escapes_payload():
    captured = []
    emit = app.make_emit(captured.append)
    original = 'C:\\x "q" </script>\n\u2028end & <b>'
    emit("log", {"line": original})
    js = captured[0]
    assert "</script>" not in js and "<" not in js and "\u2028" not in js
    m = re.fullmatch(r'window\.__agent && window\.__agent\.emit\("log", (.*)\)', js)
    assert m, js
    assert json.loads(m.group(1)) == {"line": original}


def test_ui_entry_dev_url(monkeypatch):
    monkeypatch.setenv("PICALOCO_UI_DEV_URL", "http://localhost:5173")
    assert app.ui_entry() == "http://localhost:5173"


def test_ui_entry_source_tree(monkeypatch):
    monkeypatch.delenv("PICALOCO_UI_DEV_URL", raising=False)
    entry = app.ui_entry()
    assert entry.replace("\\", "/").endswith("ui/dist/index.html")
