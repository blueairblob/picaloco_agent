"""target_config after the switch to sync over Supabase REST: no database password, no
service key, nothing secret. Only the public URL, the public anon key, and the volunteer's
registration key (from local config)."""
import subprocess
from pathlib import Path

import local_config
import target_config

SRC = Path(__file__).resolve().parent.parent / "src"


def test_no_password_code_left():
    for name in ("ensure_password", "has_password", "_fetch_password_via_registration",
                 "ACTIVATION_URL", "TARGET", "_dev_fallback_pwd"):
        assert not hasattr(target_config, name), name
    hits = subprocess.run(["grep", "-rln", "--include=*.py", "_secret", str(SRC)],
                          capture_output=True, text=True).stdout.split()
    assert hits == []


def test_public_endpoint_only():
    assert target_config.SUPABASE_URL == "https://huey.taila2eeb2.ts.net"
    assert target_config.ANON_KEY.count(".") == 2  # a JWT; public by design (the website ships it)


def test_access_follows_registration_key():
    assert not target_config.has_credential_source()
    assert not target_config.has_storage_access()
    local_config.save_registration_key("  k-1234 ")
    assert target_config.registration_key() == "k-1234"
    assert target_config.has_credential_source() and target_config.has_storage_access()


def test_check_key_without_key():
    ok, detail = target_config.check_key()
    assert not ok and "registration key" in detail.lower()
