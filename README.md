# picaloco_agent

A minimal downloadable Windows tool for the RAT volunteer/admin at the
FileMaker Pro desktop. Not a rewrite of `filemaker_sync` — it wraps its
scripts, unmodified, behind a small window with seven actions:

1. **Set/Config** — the FileMaker connection (Database Name, User, Password,
   DSN). Nothing about the Supabase/`oci` side is user-editable.
2. **Create / Update ODBC DSN** — writes the Windows ODBC DSN directly via
   the registry, so the admin never opens ODBC Data Source Administrator.
3. **Test FileMaker Connection** — runs in an isolated subprocess
   (`workers/fmp_test_worker.py`), not in-process — FileMaker's ODBC driver
   is known-fragile and can crash hard enough to take a naive caller down
   with it (confirmed live).
4. **Test Supabase Connection** — against a target baked into the build,
   using a role scoped to exactly what the sync needs (see
   `create_agent_role.sql`), not the `filemaker_sync` migration superuser.
5. **Check Sync** — dry-run scan/diff, shows what *would* change, touches
   nothing.
6. **Sync** — the real delta sync (extract the delta, load, verify, advance
   the manifest), **plus its images**: `run_incremental_sync.py` now
   extracts and force-uploads exactly the verified new+changed `image_no`s'
   photos as its own last step — a new record gets metadata and image
   together, a changed record gets its image re-pulled and re-pushed
   unconditionally (there's no cheap way to tell from the row alone whether
   the *picture* changed, so every verified row's image refreshes; still
   proportional, bounded by the delta, not the whole catalog). Best-effort —
   a flaky image upload logs a warning but doesn't fail the sync, since the
   catalog data is already committed by then.
7. **Upload Images** — a backfill/disaster-recovery pass, gap-scoped rather
   than a full catalog walk: first checks `rat.catalog` against `oci`
   Storage's own bucket listing (a Postgres query + a Storage list call, no
   FileMaker involved) to find exactly which `image_no`s are missing, then
   pulls and uploads only those from FileMaker. On a healthy system that's
   just the handful of permanently-quarantined `InvalidKey` rows (see
   `upload_images_oci.py`'s `InvalidKeyError`), so this is now usually fast
   — only slow when there's a real backlog (first run, after a large gap,
   or after clearing the local cache). Not needed for routine syncing any
   more now that action 6 handles each sync's own images; this is for
   catching up anything that fell outside that path, or disaster recovery.

## Why this exists

Full context: `filemaker_sync/devlog/worksheet.md` Session 18. Short version:
the client's FileMaker desktop is a single, remote, volunteer-operated
machine, and the admin doesn't want to be on-site (or remoted in) for routine
sync work. This is deliberately the smallest useful thing — no websocket, no
remote control, no auth, no background service. A fuller remote-agent system
is a separate, much bigger piece of work; this is not that.

## Architecture

- `src/` — the app itself (`main.py` is the entry point, a two-tab Tkinter
  window: Config and Action).
- `vendor/scripts/` — unmodified copies of `filemaker_sync/scripts/{env_secrets,
  filemaker_extract,db_dml_loader,db_sync_manifest,run_incremental_sync,
  upload_images_oci}.py`. Kept unmodified deliberately: re-vendoring a bugfix
  is a straight file copy, not a merge. Nested under `scripts/` (not flat) to
  match `filemaker_sync`'s own layout — several of these scripts compute
  their own `REPO_ROOT` as `dirname(dirname(__file__))` and then reach for a
  sibling `scripts/` folder to shell out to each other; flattening this
  silently breaks that.
- `workers/` — small standalone scripts run in their own isolated subprocess,
  for operations risky enough to want OS-level crash isolation from the GUI
  (currently just the FileMaker connection test).
- `src/paths.py` — where things live, frozen or not (shared by
  `sync_runner.py` and `connections.py`).
- `src/sync_runner.py` — regenerates `vendor/config.toml` from
  `local_config`/`target_config` before every run (**with the real FileMaker
  password**, not a placeholder — nested subprocess calls the vendored
  scripts make to each other read it from there, not from any CLI arg passed
  at the top level), and drives the vendored scripts as subprocesses through
  `worker_python()` — the bundled runtime when frozen, whatever's already
  running this when not. See its own module docstring for why a frozen exe
  can't just use `sys.executable` directly (it isn't a general interpreter).
- `src/local_config.py` — the only thing the admin configures, stored in
  `%LOCALAPPDATA%\PicalocoAgent\config.json`.
- `src/target_config.py` — the hardcoded `oci` side: DB password AND the
  Storage `service_role` key (needed for Upload Images). Neither is ever a
  literal in source — see the file's docstring and "Secrets" below.
- `create_agent_role.sql` — run once against live `oci` to create the scoped
  `picaloco_agent` Postgres role this app authenticates as. Owns exactly the
  5 `rat_migration` staging tables it drops/recreates; plain DML (no DELETE,
  no DDL) everywhere else, including the new `rat.sync_status` table.
- `build/runtime/` — a real, separate, portable Python (the official
  "embeddable package" from python.org) with `pyodbc`/`psycopg2-binary`/
  `pandas`/`sqlalchemy`/`tomli`/`python-dotenv`/`requests`/`tqdm`/`pillow`/
  `openpyxl` installed into its own isolated `Lib/site-packages` (verified with
  `PYTHONNOUSERSITE=1` — pip will otherwise silently "already satisfy" from
  the build machine's own per-user site-packages, defeating the entire point
  of a portable runtime). This is what the vendored scripts actually run
  under once frozen; the frozen GUI exe itself only bundles what it needs
  in-process (`pyodbc`, `psycopg2`, `dotenv` — not `pandas`/`sqlalchemy`).
- `build_exe.py` — PyInstaller for the GUI + assembles `dist/PicalocoAgent/`
  (exe + `runtime/` + `vendor/` + `workers/`).

## Secrets

`target_config.py` resolves two secrets, same mechanism for both (in order):
a local, gitignored `src/_secret.py` (`PICALOCO_AGENT_DB_PWD = "..."` /
`PICALOCO_AGENT_SERVICE_KEY = "..."`), or the matching environment variable
(loaded from a local gitignored `.env` via `python-dotenv` if present).
Neither ever gets committed. This is how the "hardcoded" requirement is
satisfied without repeating `filemaker_sync`'s one password-leaked-in-a-commit
incident: the secret only ever exists on the machine doing the release build,
baked into the distributed `.exe` at that point, never in git history.

**`PICALOCO_AGENT_SERVICE_KEY` is a materially bigger risk than the DB
password** — Supabase's `service_role` key bypasses RLS across the entire
database and Storage, not just images, and there's no narrower "Storage-only"
credential available in this project today. Baked in anyway because
`upload_images_oci.py` (vendored unmodified) already requires it — flagged
here deliberately as the first thing to revisit if this app's risk posture
is ever formally reviewed.

## Status

Live-tested end-to-end against real `oci`/FileMaker under the real scoped
role — connections, `Check Sync`, a real extract+load cycle, ODBC DSN
create/verify, and the FileMaker-crash isolation fix (reproduced against a
genuinely closed FileMaker Pro, confirmed fixed). Packaged once already
(PyInstaller + embeddable runtime assembled into `dist/PicalocoAgent/`,
confirmed launches) — not yet repackaged with the Upload Images/GUI-redesign
changes.

Outstanding:

1. **Upload Images live-tested end-to-end (2026-09-09)** and now gap-scoped
   (see action 7 above) rather than the original full-catalog walk — the
   live run correctly found and reported the 46 permanently-quarantined
   `InvalidKey` image_nos (see `upload_images_oci.py`'s `InvalidKeyError`)
   as the only gap, finishing cleanly (exit 0) instead of the old always-red
   "failed" result.
2. **Not yet repackaged** since the GUI redesign (tabs, ODBC setup, progress
   indicator, Upload Images) and everything vendored since — `dist/
   PicalocoAgent/` reflects an earlier version.
3. **Inno Setup installer not yet built** — Inno Setup itself is installed
   on the dev machine (`winget install JRSoftware.InnoSetup`), but no
   `.iss` script has been written yet; `build_exe.py` currently stops at the
   assembled `dist/PicalocoAgent/` folder.
4. **Thumbnail size gap** (see Upload Images above) — new images upload at
   full size (~13KB) rather than the historical thumbnail size (~5.6KB);
   there's no live thumbnail-generation step anywhere in this pipeline today.
