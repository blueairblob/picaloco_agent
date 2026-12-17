"""sync_runner in API mode: the generated config.toml and the scripts' environment carry no
database or Storage credentials, and Check Sync / Sync run run_api_sync.py."""
import tomllib

import local_config
import sync_runner


def test_config_has_named_profile_and_no_credentials():
    local_config.save("rat", "train", "", "RATcatalogue")
    sync_runner.write_config()
    cfg = tomllib.loads(sync_runner.CONFIG_PATH.read_text(encoding="utf-8"))
    target = cfg["database"]["target"]
    # filemaker_extract.py logs dbt[active_profile]['name'][1] during --out-jsonl and --get-images.
    assert target["active_profile"] == "oci"
    assert target["oci"] == {"name": ["oci", "Picaloco server (agent API, no database access)"]}
    assert target["schema"] == ["rat_migration", "rat"]


def test_script_env_is_api_mode_without_secrets(monkeypatch):
    monkeypatch.setenv("RAT_TARGET_PWD_OCI", "left-over")
    local_config.save_registration_key("k-9999")
    env = sync_runner._base_env()
    assert env["RAT_SYNC_MODE"] == "api"
    assert env["RAT_AGENT_REGISTRATION_KEY"] == "k-9999"
    assert env["RAT_SUPABASE_URL"] == "https://huey.taila2eeb2.ts.net"
    assert "RAT_TARGET_PWD_OCI" not in env and "RAT_OCI_SERVICE_KEY" not in env


def test_sync_runs_run_api_sync(monkeypatch):
    local_config.save("rat", "train", "", "RATcatalogue")
    seen = []
    monkeypatch.setattr(sync_runner, "_run_worker", lambda cmd, on_line=None: seen.append(cmd) or 0)
    sync_runner.run_sync(dry_run=True)
    assert seen[0][1].endswith("run_api_sync.py") and "--dry-run" in seen[0]
