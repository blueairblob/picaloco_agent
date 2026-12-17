# picaloco_agent

A minimal downloadable Windows tool for the RAT volunteer/admin at the
FileMaker Pro desktop. Not a rewrite of `filemaker_sync` — it wraps its
scripts, unmodified, behind a small window with seven actions.

**0.3.0 (2026-12-15): new look.** The window is now a sidebar app styled
like the picaloco website: pages **Sync · Images · Connections ·
Registration · About**, and a theme menu (System · Light · Dark · Bespoke
(RAT), saved in `config.json`). It is a React UI shown by pywebview in an
Edge WebView2 window. The actions below are unchanged; only where they live
moved: Config → **Connections**; Check Sync / Sync → **Sync**; Upload
Images, Open Export Folder and Clear Local Image Cache → **Images**;
`Help → Registration...` → **Registration**. Design:
`docs/superpowers/specs/2026-12-15-modern-ui-design.md`.

1. **Set/Config** — the FileMaker connection (Database Name, User, Password,
   DSN). Nothing about `oci`'s host/user/schema themselves is user-editable.
   The **Registration Key** that unlocks the Supabase/`oci` side (see
   "Secrets" below) lives in its own `Help → Registration...` dialog, not
   here — a one-time, set-and-forget value that doesn't need permanent
   space on the tab the admin looks at every time. Until one's set (and no
   local dev fallback is present), `Sync`/`Upload Images` show as disabled
   with a tooltip explaining why; `Check Sync` stays clickable regardless
   since it's read-only and just fails informatively without one.
2. **Create / Update ODBC DSN** — writes the Windows ODBC DSN directly via
   the registry, so the admin never opens ODBC Data Source Administrator.
3. **Test FileMaker Connection** — runs in an isolated subprocess
   (`workers/fmp_test_worker.py`), not in-process — FileMaker's ODBC driver
   is known-fragile and can crash hard enough to take a naive caller down
   with it (confirmed live).
4. **Test Supabase Connection** — resolves the real password via the
   registration key first (see "Secrets"), using a role scoped to exactly
   what the sync needs (see `create_agent_role.sql`), not the
   `filemaker_sync` migration superuser.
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

- `src/app.py` — entry point: opens the pywebview window (Edge WebView2 on
  Windows) and wires it to the bridge.
- `src/bridge.py` — `Api`, exposed to the page as `window.pywebview.api`:
  one method per button. Slow work runs on a thread and reports back
  through events (`connections`, `registration`, `busy`, `status`, `log`,
  `toast`). Tested with pytest (`tests/`, runs in WSL:
  `.venv/bin/python -m pytest`).
- `src/summaries.py` — the end-of-run summary text (moved unchanged from
  the old Tkinter `main.py`).
- `ui/` — the React + Vite + Tailwind 4 UI. Colour tokens are **copied**
  from `picaloco_web/src/index.css` (not imported, so the site can't break
  this build). Outside pywebview it falls back to an in-memory mock
  backend (`ui/src/lib/mockAgent.ts`), so `cd ui && npm run dev` works in
  WSL with no FileMaker. On Windows, against the real backend:
  `set PICALOCO_UI_DEV_URL=http://localhost:5173 && python src\app.py`.
  Tests: `cd ui && npx vitest run`. On `/mnt/d` the dev server needs
  `CHOKIDAR_USEPOLLING=1` to see file changes.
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
- `src/local_config.py` — what the admin configures on this install: the
  FileMaker connection, plus a registration key (see "Secrets"). Stored in
  `%LOCALAPPDATA%\PicalocoAgent\config.json`.
- `src/target_config.py` — the hardcoded `oci` side: host/user/schema are
  literals; both the DB password and Storage access are now resolved
  dynamically via the registration key (never a literal in source),
  falling back to the old build-time mechanism only for local dev
  convenience — see the file's own docstring and "Secrets" below.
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
  in-process (`pyodbc`, `dotenv`; Test Supabase is an HTTPS call — not `psycopg2`/`pandas`/`sqlalchemy`).
- `build_exe.py` — builds `ui/` (needs Node/npm on the build machine only),
  then PyInstaller for the window (bundling `ui/dist` as `ui_dist`), then
  assembles `dist/PicalocoAgent/` (exe + `runtime/` + `vendor/` + `workers/`).
- `installer.iss` — also installs Edge WebView2 when a machine lacks it.
  Put Microsoft's Evergreen bootstrapper at
  `assets/MicrosoftEdgeWebview2Setup.exe` before compiling (download:
  https://go.microsoft.com/fwlink/p/?LinkId=2124703; not committed). If
  it's missing the installer still compiles, just without that fallback.

## Secrets

**DB password (2026-09-11, the activation gate) — no longer baked into the
`.exe` at all.** The admin enters a **registration key** via `Help →
Registration...`, which gets POSTed to `picaloco_web`'s `api/agent-auth.ts`
(a small Vercel
serverless function backed by a Postgres table, `rat_migration.
agent_licenses`, that the admin controls directly). If the key is valid
and not revoked, that function returns the real password; `target_config.
ensure_password()` caches it in memory for the rest of that run. Revoking
a key is one `UPDATE`, no new release needed — this is *why* this exists:
it's what makes the installer safe to hand out via a plain weblink instead
of a gated download (see `picaloco_web/DEVOPS.md` §11 for the full design
and setup). If no registration key is configured at all, it falls back to
the OLD mechanism below — kept ONLY for local dev convenience; a real
distributed `.exe` built after this change simply won't have `_secret.py`,
so that path is naturally inert there.

**Storage `service_role` key (2026-09-12) — now relayed the same way as the
DB password, not baked in.** `upload_images_oci.py` (vendored, gained an
opt-in `--registration-key` mode) routes every Storage call through
`picaloco_web`'s `api/agent-storage-upload.ts`/`agent-storage-list.ts`
instead of talking to Storage directly; `sync_runner.py` passes the same
registration key through as `RAT_AGENT_REGISTRATION_KEY`.
`target_config.has_storage_access()` gates the Upload Images button on
this (replacing the old `has_service_key()`, which previously blocked
Upload Images entirely on any real distributed install regardless of
registration key — the actual gap this closes). **This key was always a
materially bigger risk than the DB password** — Supabase's `service_role`
key bypasses RLS across the entire database and Storage, not just images,
and there's no narrower "Storage-only" credential available in this
project — so closing it mattered more than the DB password did. The old
build-time mechanism (`src/_secret.py`'s `PICALOCO_AGENT_SERVICE_KEY`, or
the matching env var) still works, but ONLY as a local-dev fallback when no
registration key is configured, mirroring the DB password's own fallback —
see `picaloco_web/DEVOPS.md` §11 for the full design.

## Status

Live-tested end-to-end against real `oci`/FileMaker under the real scoped
role — connections, `Check Sync`, a real extract+load cycle, ODBC DSN
create/verify, and the FileMaker-crash isolation fix (reproduced against a
genuinely closed FileMaker Pro, confirmed fixed).

**Norton false-positive is a real, confirmed, standing problem — `--onedir`
did NOT fix it, only `--onefile` was ruled out as the specific cause.**
Timeline (2026-09-12, all on the dev machine): the first `--onefile` install
vanished entirely post-install (no `%LOCALAPPDATA%\Programs\PicalocoAgent`,
no uninstall registry entry, despite a normal wizard finish) — Norton
auto-quarantining an unsigned exe after the fact, not an Inno Setup bug.
Switched to `--onedir` (removes the %TEMP%-self-extraction-on-every-launch
shape AV heuristics most commonly key on) and rebuilt. **Norton quarantined
the `--onedir` build too, on its very first install attempt** — confirmed
by the user directly, not inferred. Had to clear Norton's quarantine before
a second install attempt would stick. So the detection isn't specific to
`--onefile`'s self-extraction behaviour; it's a broader "unsigned/unknown
PyInstaller-built exe" heuristic that `--onedir` alone doesn't clear.
**Why "Norton keeps forgetting" isn't a Norton bug:** PyInstaller embeds
build-specific bytes (timestamps, absolute paths) into the output, so every
rebuild is a *different file* by hash — any quarantine-clear or exclusion
granted for one build has no bearing on the next. There is no cumulative
trust being built across dev iterations; this will recur on every fresh
build until either the same rebuilt binary is signed or a durable,
path-based Norton exclusion is configured on whichever machine runs it.
`--onedir` is kept anyway (smaller `PicalocoAgent.exe`, no runtime
self-extraction — a real improvement on its own merits), but it does not
by itself solve distributing this to a RAT volunteer's own machine, where
nobody will be around to walk them through clearing a quarantine. **Code
signing (a real, currently unbudgeted cost) is the only mitigation that
would actually generalize across machines/rebuilds** — see Session 22
(continued) in `filemaker_sync/devlog/worksheet.md` for the fuller
discussion of options.

Outstanding:

1. **Upload Images live-tested end-to-end (2026-09-09)** and now gap-scoped
   (see action 7 above) rather than the original full-catalog walk — the
   live run correctly found and reported the 46 permanently-quarantined
   `InvalidKey` image_nos (see `upload_images_oci.py`'s `InvalidKeyError`)
   as the only gap, finishing cleanly (exit 0) instead of the old always-red
   "failed" result.
2. ~~Not yet repackaged~~ **Done 2026-09-12** — see Status paragraph above.
3. **Installer confirmed installed and running on the dev machine
   (2026-09-12), after clearing Norton's quarantine** — the app itself
   works once past that; the AV problem is the real open item, tracked
   separately (see Status paragraph above), not this packaging mechanics
   item. `installer.iss` packages `dist/PicalocoAgent/` as-is: per-user
   install (`PrivilegesRequired=lowest`, default dir
   `%LOCALAPPDATA%\Programs\PicalocoAgent`), no admin rights requested,
   because nothing this app does needs them — the ODBC DSN it writes is a
   User DSN under `HKCU` (`src/odbc_setup.py`) and `vendor/config.toml`/
   `vendor/logs/` are written next to the exe on every run
   (`sync_runner.py`). Compile with:
   `"C:\Users\si_wh\AppData\Local\Programs\Inno Setup 6\ISCC.exe" installer.iss`
   (or wherever Inno Setup actually landed — `winget`'s install path isn't
   fixed across machines; also check `C:\Program Files (x86)\Inno Setup 6\`)
   — needs `dist\PicalocoAgent\` to already exist (run `build_exe.py`
   first).
4. **Thumbnail size gap** (see Upload Images above) — new images upload at
   full size (~13KB) rather than the historical thumbnail size (~5.6KB);
   there's no live thumbnail-generation step anywhere in this pipeline today.
5. **Activation gate live-tested end-to-end (2026-09-11/12), including a
   real click-through of the actual running GUI** (`C:\Python313\python.exe
   .\src\main.py`, not just module-level calls) — registration key entered
   and accepted, `Sync`/`Upload Images` correctly went from disabled to
   enabled, `Test Supabase Connection` went green. Took real live debugging
   to get there — see `devlog/worksheet.md` Session 19 and
   `picaloco_web/DEVOPS.md` §11 for the full trace (wrong Postgres schema,
   missing `service_role` grants, a stale placeholder password, a
   role/config password mismatch).
6. **Storage `service_role` relay live-tested end-to-end (2026-09-12,
   `filemaker_sync` Session 21)** — the same vendored `upload_images_oci.py`
   `--registration-key` mode, run directly against real `oci`/Vercel: the
   list relay paginated the full 141k-object bucket correctly, an upload
   succeeded and was verified present in Storage, and a fresh backtick
   `InvalidKeyError` case correctly landed in `rat_migration.reject_log` via
   the relay path. Confirmed from `filemaker_sync`'s own CLI, not yet
   through a click-through of this app's actual GUI — that's a smaller gap
   than item 5's, since it's the identical vendored code path either way.
