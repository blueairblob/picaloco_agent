import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
VENDOR_SCRIPTS = SRC.parent / "vendor" / "scripts"
if str(VENDOR_SCRIPTS) not in sys.path:
    sys.path.append(str(VENDOR_SCRIPTS))


@pytest.fixture(autouse=True)
def isolated_config_dir(tmp_path, monkeypatch):
    """Every test gets its own %LOCALAPPDATA%, so config.json never leaks."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    return tmp_path
