"""
local_config.py — what the volunteer/admin configures on this specific
install: the FileMaker side, plus (as of the activation-gate work,
2026-09-11) a registration key. Stored in
%LOCALAPPDATA%\\PicalocoAgent\\config.json (falls back to a local
./local_data/ folder off-Windows, for dev/testing under WSL).

The Supabase/oci side's non-secret details (host/user/schema) are still
hardcoded in target_config.py, not here -- only the registration key that
unlocks the real password lives in this file. See target_config.py's own
docstring for the full activation-gate design.
"""
from __future__ import annotations
import json
import os
from pathlib import Path

APP_DIR_NAME = "PicalocoAgent"


def config_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        d = Path(base) / APP_DIR_NAME
    else:
        # Non-Windows (dev/testing under WSL) — keep it local to the repo.
        d = Path(__file__).resolve().parent.parent / "local_data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    return config_dir() / "config.json"


# The ODBC DSN's own name is an internal implementation detail (an
# arbitrary label), not something the admin needs to see or choose --
# fixed, not user-facing. What actually varies per install is the FileMaker
# file name itself ("Database" below).
DSN_NAME = "rat"

DEFAULTS = {
    "fmp_dsn": DSN_NAME,
    "fmp_user": "train",
    "fmp_pwd": "",
    "fmp_database": "RATcatalogue",  # the FileMaker file name -- ODBC DSN's "Database" setting
    "registration_key": "",  # exchanged for the real DB password -- see target_config.py
    "theme": "system",  # UI colour theme; one of THEMES (matches picaloco_web's own themes)
}

THEMES = ("system", "light", "dark", "bespoke")


def load() -> dict:
    p = config_path()
    if not p.exists():
        return dict(DEFAULTS)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return dict(DEFAULTS)
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in data.items() if k in DEFAULTS})
    if merged.get("theme") not in THEMES:
        merged["theme"] = DEFAULTS["theme"]
    return merged


def save(fmp_dsn: str, fmp_user: str, fmp_pwd: str, fmp_database: str = "",
         registration_key: str | None = None, theme: str | None = None) -> None:
    # registration_key defaults to whatever's already saved, not "" -- the FileMaker "Save" button
    # and the Activation "Save Key" button are separate actions in the GUI; neither should silently
    # blank out the other's value.
    # theme follows the same rule: saving FileMaker details must not reset the UI theme.
    saved = load()
    if registration_key is None:
        registration_key = saved.get("registration_key", "")
    if theme is None:
        theme = saved.get("theme", DEFAULTS["theme"])
    data = {
        "fmp_dsn": fmp_dsn, "fmp_user": fmp_user, "fmp_pwd": fmp_pwd, "fmp_database": fmp_database,
        "registration_key": registration_key, "theme": theme,
    }
    config_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def save_registration_key(registration_key: str) -> None:
    cfg = load()
    save(cfg["fmp_dsn"], cfg["fmp_user"], cfg["fmp_pwd"], cfg["fmp_database"], registration_key)


def save_theme(theme: str) -> None:
    if theme not in THEMES:
        raise ValueError(f"Unknown theme {theme!r}; expected one of {', '.join(THEMES)}")
    cfg = load()
    save(cfg["fmp_dsn"], cfg["fmp_user"], cfg["fmp_pwd"], cfg["fmp_database"],
         cfg["registration_key"], theme)


def is_configured() -> bool:
    cfg = load()
    return bool(cfg.get("fmp_dsn"))
