"""
build_exe.py -- builds the distributable picaloco_agent.

Two genuinely different things get bundled, for a reason (see
src/sync_runner.py's module docstring for the full explanation):

0. ui/ (React + Vite) is built to ui/dist first -- needs Node/npm on the
   BUILD machine only; the installed app has no Node at run time. The built
   files are bundled as data (ui_dist/, under _internal/) and shown by
   pywebview in an Edge WebView2 window (see src/app.py).
1. PyInstaller freezes src/app.py -- the window + bridge -- into PicalocoAgent.exe
   plus a sibling _internal/ folder (--onedir, not --onefile -- see below).
   It needs pyodbc/dotenv baked in (Test FileMaker runs in-process; Test Supabase is an
   HTTPS call through vendor/scripts/agent_api_client.py), but deliberately NOT pandas/sqlalchemy -- those are only used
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
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
BUILD_DIR = REPO_ROOT / "build"
RUNTIME_DIR = BUILD_DIR / "runtime"
DIST_APP_DIR = REPO_ROOT / "dist" / "PicalocoAgent"
UI_DIR = REPO_ROOT / "ui"
UI_DIST = UI_DIR / "dist"
PYI_WORK_DIR = BUILD_DIR / "pyinstaller_work"

# Modules that must never be frozen into a distributed exe. src/_secret.py holds
# the real picaloco_agent DB password for local dev runs; a build made on a
# machine that has it would otherwise bundle it (PyInstaller follows the
# `from _secret import ...` in target_config.py), and anyone could extract it
# from the installer. This happened once (v0.3.0-rc1, deleted 2026-12-16).
NEVER_BUNDLE = ("_secret",)


def bundled_secrets(work_dir: Path) -> list[str]:
    """Names from NEVER_BUNDLE listed in the tables of what actually ships
    (PYZ = frozen modules, PKG/COLLECT = files in the exe and _internal/)
    under work_dir. Analysis-*.toc is skipped on purpose: it also holds the
    --exclude-module list, where the name appearing is the good case.
    Empty list = clean."""
    found = set()
    shipped = [t for pat in ("PYZ-*.toc", "PKG-*.toc", "COLLECT-*.toc")
               for t in work_dir.glob(f"**/{pat}")]
    for toc in shipped:
        text = toc.read_text(encoding="utf-8", errors="replace")
        for name in NEVER_BUNDLE:
            if f"'{name}'" in text:
                found.add(name)
    return sorted(found)


def build_ui():
    """npm ci + npm run build in ui/. shell=True so Windows finds npm.cmd."""
    print("Building the UI (ui/ -> ui/dist)...")
    subprocess.run("npm ci", cwd=UI_DIR, shell=True, check=True)
    subprocess.run("npm run build", cwd=UI_DIR, shell=True, check=True)
    if not (UI_DIST / "index.html").exists():
        raise SystemExit("ui/dist missing -- is Node installed?")


def pyinstaller_args() -> list[str]:
    return [
        str(REPO_ROOT / "src" / "app.py"),
        "--name=PicalocoAgent",
        "--onedir",
        "--windowed",
        "--paths", str(REPO_ROOT / "src"),
        "--hidden-import=pyodbc",
        # target_config loads vendor/scripts/agent_api_client.py by path at run time, so
        # PyInstaller can't see its imports: bundle the stdlib modules it uses.
        "--hidden-import=urllib.request",
        "--hidden-import=urllib.error",
        "--hidden-import=json",
        "--hidden-import=dotenv",
        # pywebview's Windows backend (Edge WebView2 via pythonnet).
        "--hidden-import=webview",
        "--hidden-import=clr_loader",
        "--hidden-import=pythonnet",
        "--collect-all=webview",
        *[f"--exclude-module={m}" for m in NEVER_BUNDLE],
        # The built React UI; lands in _internal/ui_dist (= sys._MEIPASS/ui_dist).
        "--add-data", f"{UI_DIST}{';' if sys.platform == 'win32' else ':'}ui_dist",
        "--clean",
        "--noconfirm",
        "--distpath", str(REPO_ROOT / "dist" / "_pyinstaller"),
        "--workpath", str(PYI_WORK_DIR),
        "--specpath", str(BUILD_DIR),
    ]


def build_gui_exe():
    if not RUNTIME_DIR.exists():
        raise SystemExit(f"{RUNTIME_DIR} doesn't exist -- build the embeddable runtime first (see README).")

    args = pyinstaller_args()
    print("Building PicalocoAgent.exe with PyInstaller...")
    import PyInstaller.__main__
    PyInstaller.__main__.run(args)
    leaked = bundled_secrets(PYI_WORK_DIR)
    if leaked:
        raise SystemExit(f"REFUSING TO SHIP: {leaked} got bundled into the exe. "
                         "Do not distribute anything from dist/.")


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
    build_ui()
    build_gui_exe()
    assemble_dist()
    print("\nDone. Next: run the Inno Setup script (installer.iss) to produce the .exe installer.")
