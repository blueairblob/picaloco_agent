"""
build_exe.py -- builds the distributable picaloco_agent.

Two genuinely different things get bundled, for a reason (see
src/sync_runner.py's module docstring for the full explanation):

1. PyInstaller freezes src/main.py -- the GUI itself -- into PicalocoAgent.exe
   plus a sibling _internal/ folder (--onedir, not --onefile -- see below).
   It needs pyodbc/psycopg2/dotenv baked in (Test FileMaker/Test Supabase run
   in-process), but deliberately NOT pandas/sqlalchemy -- those are only used
   inside the vendored scripts, which never run inside this frozen exe at all.
2. build/runtime/ -- a real, separate, portable Python (the official
   "embeddable package"), with pyodbc/psycopg2-binary/pandas/sqlalchemy/
   python-dotenv/openpyxl installed into its OWN Lib/site-packages (confirmed via
   PYTHONNOUSERSITE=1 -- pip will silently "already satisfy" from the
   machine's normal per-user site-packages otherwise, which defeats the
   entire point of a portable runtime). vendor/scripts/*.py are run through
   THIS interpreter at runtime, never through the frozen exe's own
   sys.executable (which can't run an arbitrary script -- it's not a general
   interpreter).

Run from this repo's root, using the same native Windows Python that has
pyinstaller installed (see requirements.txt):
    python.exe build_exe.py
Expects build/runtime/ to already exist (see README for how it was built --
not automated here since it's a one-time, rarely-changing setup, not
something to redo on every build).

--onedir, not --onefile (changed 2026-09-12): a real install (this dev
machine, Norton) had the whole installed app vanish -- no folder, no
uninstall registry entry, nothing -- after the wizard reported a normal
completion. Most likely Norton auto-quarantining the unsigned exe post-
install, not an Inno Setup failure. --onefile self-extracts to a %TEMP%
staging dir and executes from there on every launch, which is exactly the
"dropper" shape AV heuristics key on; --onedir ships the exe already
sitting next to its own files (a bigger install footprint -- an
_internal/ folder alongside the exe -- but no runtime self-extraction) and
is the standard mitigation for this class of false positive. Not a
guaranteed fix -- if Norton's detection turns out to be a generic
"unsigned executable" signature rather than the self-extraction behaviour
specifically, this alone won't clear it; check Norton's own
History/Quarantine for the actual detection name before assuming this
closes the issue.
"""
import PyInstaller.__main__
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
BUILD_DIR = REPO_ROOT / "build"
RUNTIME_DIR = BUILD_DIR / "runtime"
DIST_APP_DIR = REPO_ROOT / "dist" / "PicalocoAgent"


def build_gui_exe():
    if not RUNTIME_DIR.exists():
        raise SystemExit(f"{RUNTIME_DIR} doesn't exist -- build the embeddable runtime first (see README).")

    args = [
        str(REPO_ROOT / "src" / "main.py"),
        "--name=PicalocoAgent",
        "--onedir",
        "--windowed",
        "--paths", str(REPO_ROOT / "src"),
        "--hidden-import=pyodbc",
        "--hidden-import=psycopg2",
        "--hidden-import=dotenv",
        "--clean",
        "--noconfirm",
        "--distpath", str(REPO_ROOT / "dist" / "_pyinstaller"),
        "--workpath", str(BUILD_DIR / "pyinstaller_work"),
        "--specpath", str(BUILD_DIR),
    ]
    print("Building PicalocoAgent.exe with PyInstaller...")
    PyInstaller.__main__.run(args)


def assemble_dist():
    """Lay out the final distributable folder: the frozen exe (+ its
    --onedir _internal/ support folder), the portable runtime, and the
    vendored scripts (config.toml/logs are NOT shipped -- generated fresh
    into this same folder on first real run)."""
    if DIST_APP_DIR.exists():
        shutil.rmtree(DIST_APP_DIR)
    DIST_APP_DIR.mkdir(parents=True)

    # --onedir output lands in its own named subfolder, not loose files
    # directly under --distpath -- distinct from --onefile's single exe.
    pyinstaller_out = REPO_ROOT / "dist" / "_pyinstaller" / "PicalocoAgent"
    shutil.copy2(pyinstaller_out / "PicalocoAgent.exe", DIST_APP_DIR / "PicalocoAgent.exe")
    shutil.copytree(pyinstaller_out / "_internal", DIST_APP_DIR / "_internal")

    shutil.copytree(RUNTIME_DIR, DIST_APP_DIR / "runtime")

    vendor_scripts_src = REPO_ROOT / "vendor" / "scripts"
    vendor_dst = DIST_APP_DIR / "vendor"
    vendor_dst.mkdir()
    shutil.copytree(vendor_scripts_src, vendor_dst / "scripts",
                     ignore=shutil.ignore_patterns("__pycache__"))

    # workers/ -- isolated-subprocess scripts (currently just the FileMaker
    # connection test) run through the bundled runtime, same reasoning as
    # vendor/scripts: needs to exist as real files, not PyInstaller-frozen.
    shutil.copytree(REPO_ROOT / "workers", DIST_APP_DIR / "workers",
                     ignore=shutil.ignore_patterns("__pycache__"))

    print(f"Assembled: {DIST_APP_DIR}")


if __name__ == "__main__":
    build_gui_exe()
    assemble_dist()
    print("\nDone. Next: run the Inno Setup script (installer.iss) to produce the .exe installer.")
