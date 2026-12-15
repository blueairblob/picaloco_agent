from types import SimpleNamespace

import local_config
from fakes import make_api


def configured():
    local_config.save("rat", "u", "p", "DB")


def runner(**kw):
    base = dict(run_sync=lambda dry_run, on_line=None, debug=False: 0,
                run_upload_images=lambda on_line=None, debug=False: 0,
                image_cache_stats=lambda: (0, 0), clear_image_cache=lambda: None)
    base.update(kw)
    return SimpleNamespace(**base)


def target(storage=True, pw=(True, "")):
    return SimpleNamespace(has_credential_source=lambda: True,
                           has_storage_access=lambda: storage,
                           ensure_password=lambda force=False: pw)


def test_run_sync_event_sequence():
    configured()
    calls = {}

    def run_sync(dry_run, on_line=None, debug=False):
        calls.update(dry_run=dry_run, debug=debug)
        on_line("line one")
        on_line('{"verified": 2, "real_changes": 2}')
        return 0
    api, rec, _ = make_api(sync_runner=runner(run_sync=run_sync), target_config=target())
    assert api.run_action("sync", True) == {"started": True}
    assert calls == {"dry_run": False, "debug": True}
    assert rec.names() == ["busy", "status", "log", "log", "log", "log", "status", "busy"]
    assert rec.events[0] == ("busy", {"busy": True, "label": "Sync"})
    assert rec.events[1] == ("status", {"tone": "running", "text": "⏳ Running Sync..."})
    assert rec.events[2] == ("log", {"line": "--- Sync starting ---"})
    assert rec.events[5] == ("log", {"line": "--- finished (exit 0) ---"})
    assert rec.events[6] == ("status", {"tone": "ok",
                                        "text": "✓ Finished — 2 row(s) synced (2 real change(s))"})
    assert rec.events[-1] == ("busy", {"busy": False})
    assert api.get_state()["busy"] is False


def test_check_sync_is_dry_run():
    configured()
    seen = []
    api, rec, _ = make_api(sync_runner=runner(
        run_sync=lambda dry_run, on_line=None, debug=False: seen.append(dry_run) or 0),
        target_config=target())
    api.run_action("check", False)
    assert seen == [True]
    assert rec.events[0] == ("busy", {"busy": True, "label": "Check Sync"})


def test_run_action_refuses_while_busy():
    configured()
    pending = []
    api, _, _ = make_api(spawn=pending.append, target_config=target())
    assert api.run_action("sync", False) == {"started": True}
    assert api.run_action("upload", False) == {"started": False, "reason": "Already running."}
    pending[0]()
    assert api.run_action("sync", False) == {"started": True}


def test_run_action_exception_clears_busy():
    configured()

    def boom(dry_run, on_line=None, debug=False):
        raise RuntimeError("x")
    api, rec, _ = make_api(sync_runner=runner(run_sync=boom), target_config=target())
    api.run_action("sync", False)
    assert ("log", {"line": "ERROR: x"}) in rec.events
    statuses = rec.of("status")
    assert statuses[-1] == {"tone": "error", "text": "✗ Sync failed — see Output below"}
    assert rec.events[-1] == ("busy", {"busy": False})
    assert api.get_state()["busy"] is False


def test_nonzero_exit_reports_code():
    configured()
    api, rec, _ = make_api(sync_runner=runner(run_sync=lambda d, on_line=None, debug=False: 3),
                           target_config=target())
    api.run_action("sync", False)
    assert rec.of("status")[-1] == {"tone": "error",
                                    "text": "✗ Sync failed (exit 3) — see Output below"}


def test_run_action_requires_config():
    api, rec, _ = make_api(target_config=target())
    local_config.save("rat", "u", "p", "")
    assert api.run_action("sync", False) == {
        "started": False, "reason": "Set and save your FileMaker details first."}
    assert rec.events == []


def test_upload_requires_storage_access():
    configured()
    api, _, _ = make_api(target_config=target(storage=False))
    assert api.run_action("upload", False) == {
        "started": False,
        "reason": "No registration key set and this build has no Storage access baked in — "
                  "set a registration key on the Registration page."}


def test_upload_runs_and_summarises():
    configured()

    def up(on_line=None, debug=False):
        on_line("Nothing missing from oci Storage")
        return 0
    api, rec, _ = make_api(sync_runner=runner(run_upload_images=up), target_config=target())
    api.run_action("upload", False)
    assert rec.of("status")[-1] == {"tone": "ok",
                                    "text": "✓ Finished — up to date, nothing to upload"}


def test_password_failure_reports_detail():
    configured()
    api, rec, _ = make_api(target_config=target(pw=(False, "revoked")))
    api.run_action("sync", False)
    assert ("log", {"line": "ERROR: revoked"}) in rec.events
    assert rec.of("status")[-1] == {"tone": "error", "text": "✗ Sync failed — revoked"}
    assert rec.events[-1] == ("busy", {"busy": False})


def test_unknown_kind_refused():
    configured()
    api, _, _ = make_api(target_config=target())
    assert api.run_action("nope", False)["started"] is False


def test_image_cache_stats():
    api, _, _ = make_api(sync_runner=runner(image_cache_stats=lambda: (3, 5 * 1024 * 1024)))
    assert api.image_cache_stats() == {"count": 3, "mb": 5}


def test_clear_image_cache_toast():
    api, rec, _ = make_api(sync_runner=runner(image_cache_stats=lambda: (3, 5 * 1024 * 1024)))
    api.clear_image_cache()
    assert rec.of("toast") == [{"tone": "ok", "text": "Freed 5 MB."}]


def test_clear_image_cache_failure():
    def fail():
        raise OSError("locked")
    api, rec, _ = make_api(sync_runner=runner(image_cache_stats=lambda: (1, 1), clear_image_cache=fail))
    api.clear_image_cache()
    assert rec.of("toast") == [{"tone": "error", "text": "Failed: locked"}]


def test_open_export_folder_ok(isolated_config_dir):
    opened = []
    api, _, _ = make_api(open_folder=opened.append)
    assert api.open_export_folder() == {"ok": True}
    assert opened[0].name == "export" and opened[0].is_dir()


def test_open_export_folder_error():
    def fail(p):
        raise OSError("no explorer")
    api, _, _ = make_api(open_folder=fail)
    r = api.open_export_folder()
    assert r["ok"] is False
    assert r["message"].startswith("Couldn't open ") and r["message"].endswith(": no explorer")
