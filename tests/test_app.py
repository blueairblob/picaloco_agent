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


def test_webview2_installed_checks_both_hives():
    seen = []

    def reader(hive, key):
        seen.append(hive)
        return {"HKLM": "", "HKCU": "131.0.2903.70"}[hive]
    assert app.webview2_installed(reader) is True
    assert seen == ["HKLM", "HKCU"]


def test_webview2_missing_when_no_version():
    assert app.webview2_installed(lambda hive, key: None) is False
    assert app.webview2_installed(lambda hive, key: "0.0.0.0") is False


def test_event_pump_does_not_block_and_coalesces_in_order():
    calls = []
    pump = app.EventPump(calls.append, start_thread=False)
    pump.emit("log", {"line": "a"})
    pump.emit("log", {"line": "b"})
    pump.emit("busy", {"busy": False})
    assert calls == []          # emit() never calls evaluate_js on the caller's thread
    pump.flush()
    assert len(calls) == 1
    js = calls[0]
    assert js.index('"a"') < js.index('"b"') < js.index('"busy"')
    pump.flush()
    assert len(calls) == 1      # nothing left to send
