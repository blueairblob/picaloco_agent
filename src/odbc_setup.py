"""
odbc_setup.py — creates/verifies the FileMaker ODBC DSN itself, so the admin
never has to open Windows' ODBC Data Source Administrator by hand.

Windows-only (uses winreg) — imports are deliberately deferred into each
function body, not module-level, so this file can still be imported (just
not called) under non-Windows Python for dev/testing elsewhere in the app.

Registry shape confirmed live against a real working DSN on a real machine
(2026-09-08) rather than assumed from generic ODBC docs:
  HKCU\\SOFTWARE\\ODBC\\ODBC.INI\\ODBC Data Sources
      <dsn_name> = "FileMaker ODBC"          (REG_SZ -- the driver's display name)
  HKCU\\SOFTWARE\\ODBC\\ODBC.INI\\<dsn_name>
      Driver      = C:\\Windows\\system32\\fmodbc64.dll   (looked up, not hardcoded)
      Description = <dsn_name>
      Database    = <FileMaker filename, e.g. RATcatalogue>
      Server      = localhost
      Port        = ""
Note: this is a **User** DSN (HKCU), not a System DSN (HKLM) -- despite
filemaker_sync/CLAUDE.md's docs saying "System DSN", the real working DSN on
the machine this was verified against is HKCU. Matching that, not the docs.
"""
from __future__ import annotations

DRIVER_DISPLAY_NAME = "FileMaker ODBC"


def _driver_path() -> str:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                         rf"SOFTWARE\ODBC\ODBCINST.INI\{DRIVER_DISPLAY_NAME}") as key:
        value, _ = winreg.QueryValueEx(key, "Driver")
        return value


def driver_installed() -> bool:
    try:
        _driver_path()
        return True
    except OSError:
        return False


def get_dsn_config(dsn_name: str) -> dict | None:
    """Current registered settings for dsn_name, or None if it doesn't exist."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             rf"SOFTWARE\ODBC\ODBC.INI\{dsn_name}") as key:
            cfg = {}
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, i)
                    cfg[name] = value
                    i += 1
                except OSError:
                    break
            return cfg
    except FileNotFoundError:
        return None


def dsn_exists(dsn_name: str) -> bool:
    return get_dsn_config(dsn_name) is not None


def create_or_update_dsn(dsn_name: str, database: str, server: str = "localhost") -> tuple[bool, str]:
    """Create (or overwrite) the DSN. Returns (ok, message)."""
    import winreg

    if not driver_installed():
        return False, (f'"{DRIVER_DISPLAY_NAME}" ODBC driver is not installed on this machine '
                        f"— it ships with FileMaker Pro. Install/repair FileMaker Pro first.")

    try:
        driver = _driver_path()

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,
                                 r"SOFTWARE\ODBC\ODBC.INI\ODBC Data Sources") as key:
            winreg.SetValueEx(key, dsn_name, 0, winreg.REG_SZ, DRIVER_DISPLAY_NAME)

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,
                                 rf"SOFTWARE\ODBC\ODBC.INI\{dsn_name}") as key:
            winreg.SetValueEx(key, "Driver", 0, winreg.REG_SZ, driver)
            winreg.SetValueEx(key, "Description", 0, winreg.REG_SZ, dsn_name)
            winreg.SetValueEx(key, "Database", 0, winreg.REG_SZ, database)
            winreg.SetValueEx(key, "Server", 0, winreg.REG_SZ, server)
            winreg.SetValueEx(key, "Port", 0, winreg.REG_SZ, "")

        return True, f'DSN "{dsn_name}" -> Database={database}, Server={server}'
    except OSError as e:
        return False, f"{type(e).__name__}: {e}"
