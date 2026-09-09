"""
local_config.py — the ONLY thing the volunteer/admin ever configures: the
FileMaker side. Stored in %LOCALAPPDATA%\\PicalocoAgent\\config.json (falls
back to a local ./local_data/ folder off-Windows, for dev/testing under WSL).

The Supabase/oci side is intentionally NOT here — see target_config.py.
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
}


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
    return merged


def save(fmp_dsn: str, fmp_user: str, fmp_pwd: str, fmp_database: str = "") -> None:
    data = {"fmp_dsn": fmp_dsn, "fmp_user": fmp_user, "fmp_pwd": fmp_pwd, "fmp_database": fmp_database}
    config_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def is_configured() -> bool:
    cfg = load()
    return bool(cfg.get("fmp_dsn"))
