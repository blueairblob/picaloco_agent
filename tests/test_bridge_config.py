from types import SimpleNamespace

import local_config
from fakes import make_api


def test_get_state_initial():
    api, _, _ = make_api()
    s = api.get_state()
    assert s["theme"] == "system"
    assert s["busy"] is False
    assert s["version"] == "0.3.0"
    assert s["config"]["fmp_dsn"] == "rat"
    assert set(s["connections"]) == {"filemaker", "odbc", "supabase"}
    assert all(c["ok"] is None for c in s["connections"].values())
    assert s["connections"]["odbc"]["detail"] == "Not checked"
    assert s["registered"] is False and s["storage_access"] is False


def test_save_config_strips_and_saves():
    api, _, _ = make_api()
    r = api.save_config(" MyDB ", " bob ", " pw ", " ")
    assert r == {"ok": True, "message": "FileMaker connection details saved."}
    cfg = local_config.load()
    assert cfg["fmp_database"] == "MyDB"
    assert cfg["fmp_user"] == "bob"
    assert cfg["fmp_pwd"] == " pw "  # passwords are not stripped (as before)
    assert cfg["fmp_dsn"] == "rat"


def test_setup_odbc_requires_database():
    called = []
    odbc = SimpleNamespace(get_dsn_config=lambda d: None,
                           create_or_update_dsn=lambda d, db: called.append(1) or (True, ""))
    api, _, _ = make_api(odbc_setup=odbc)
    r = api.setup_odbc("  ", "u", "p", "rat")
    assert r == {"ok": False, "message": "Enter the FileMaker Database Name first."}
    assert called == []


def test_setup_odbc_success_saves_and_checks():
    api, rec, _ = make_api()
    r = api.setup_odbc("MyDB", "u", "p", "rat")
    assert r == {"ok": True, "message": "DSN ready"}
    assert local_config.load()["fmp_database"] == "MyDB"
    assert rec.of("connections")[-1]["odbc"]["ok"] is True


def test_check_odbc_missing_dsn():
    odbc = SimpleNamespace(get_dsn_config=lambda d: None, create_or_update_dsn=None)
    api, rec, _ = make_api(odbc_setup=odbc)
    result = api.check_odbc("rat")
    expected = {"ok": False,
                "detail": 'No DSN named "rat" found -- use "Create / Update ODBC DSN".'}
    assert result["odbc"] == expected
    assert rec.of("connections")[-1]["odbc"] == expected


def test_check_odbc_found():
    api, _, _ = make_api()
    assert api.check_odbc("rat")["odbc"] == {
        "ok": True, "detail": 'DSN "rat" -> Database=DB, Server=localhost'}


def test_test_filemaker_emits_testing_then_result():
    conns = SimpleNamespace(test_filemaker=lambda d, u, p: (False, "boom"),
                            test_target=lambda: (True, ""))
    api, rec, _ = make_api(connections=conns)
    api.test_filemaker("rat", "u", "p")
    events = rec.of("connections")
    assert len(events) == 2
    assert events[0]["filemaker"]["ok"] is None
    assert events[-1]["filemaker"] == {"ok": False, "detail": "boom"}


def test_test_supabase_result():
    api, rec, _ = make_api()
    api.test_supabase()
    assert rec.of("connections")[-1]["supabase"] == {"ok": True, "detail": "Connected"}


def test_save_registration_key_empty_clears():
    api, rec, _ = make_api()
    assert api.save_registration_key("   ") == {"status": "cleared", "message": "Key cleared."}
    assert rec.of("registration") == []


def test_save_registration_key_bad():
    target = SimpleNamespace(has_credential_source=lambda: True,
                             has_storage_access=lambda: True,
                             ensure_password=lambda force=False: (False, "revoked"))
    api, rec, _ = make_api(target_config=target)
    r = api.save_registration_key(" K ")
    assert r == {"status": "checking", "message": "Checking key..."}
    assert local_config.load()["registration_key"] == "K"
    assert rec.of("registration")[-1] == {"ok": False, "message": "⚠ revoked", "registered": True}


def test_save_registration_key_good():
    target = SimpleNamespace(has_credential_source=lambda: True,
                             has_storage_access=lambda: True,
                             ensure_password=lambda force=False: (True, ""))
    api, rec, _ = make_api(target_config=target)
    api.save_registration_key("K")
    assert rec.of("registration")[-1] == {"ok": True, "message": "✓ Key accepted.", "registered": True}


def test_set_theme_valid_and_invalid():
    api, _, _ = make_api()
    assert api.set_theme("dark") == {"ok": True}
    assert local_config.load()["theme"] == "dark"
    r = api.set_theme("neon")
    assert r["ok"] is False and "neon" in r["message"]


def test_fresh_install_is_not_configured():
    api, _, _ = make_api()
    assert api.get_state()["configured"] is False
    api.save_config("RATcatalogue", "train", "", "rat")
    assert api.get_state()["configured"] is True
