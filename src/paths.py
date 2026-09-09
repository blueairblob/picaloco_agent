"""paths.py — where things live, frozen or not. Shared by sync_runner.py and
connections.py so this resolution logic exists in exactly one place."""
from __future__ import annotations
import sys
from pathlib import Path


def app_dir() -> Path:
    """Directory containing the running app: the frozen .exe's own folder
    when packaged, or this repo's root when running from source."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
