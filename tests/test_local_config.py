import json

import pytest

import local_config


def test_default_theme_is_system():
    assert local_config.load()["theme"] == "system"


def test_save_theme_roundtrip():
    local_config.save_theme("bespoke")
    assert local_config.load()["theme"] == "bespoke"


def test_save_theme_rejects_unknown():
    with pytest.raises(ValueError):
        local_config.save_theme("neon")


def test_save_preserves_theme():
    local_config.save_theme("dark")
    local_config.save("rat", "u", "p", "DB")
    assert local_config.load()["theme"] == "dark"


def test_save_theme_preserves_key():
    local_config.save("rat", "u", "p", "MyDB")
    local_config.save_registration_key("K")
    local_config.save_theme("light")
    cfg = local_config.load()
    assert cfg["registration_key"] == "K"
    assert cfg["fmp_database"] == "MyDB"


def test_load_bad_theme_falls_back():
    local_config.config_path().write_text(json.dumps({"theme": "neon"}), encoding="utf-8")
    assert local_config.load()["theme"] == "system"
