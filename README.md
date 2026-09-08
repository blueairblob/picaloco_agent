# picaloco_agent

A minimal downloadable Windows tool for the RAT volunteer/admin at the
FileMaker Pro desktop. Not a rewrite of `filemaker_sync` — it wraps four of
its scripts, unmodified, behind a small five-button window:

1. **Set/Config** — the FileMaker connection only (DSN, user, password).
   Nothing about the Supabase/`oci` side is user-editable.
2. **Test FileMaker Connection**
3. **Test Supabase Connection** — against a target baked into the build,
   using a role scoped to exactly what the sync needs (see
   `create_agent_role.sql`), not the `filemaker_sync` migration superuser.
4. **Check Sync** — dry-run scan/diff, shows what *would* change, touches
   nothing.
5. **Sync** — the real delta sync (extract the delta, load, verify, advance
   the manifest).

## Why this exists

Full context: `filemaker_sync/devlog/worksheet.md` Session 18. Short version:
the client's FileMaker desktop is a single, remote, volunteer-operated
machine, and the admin doesn't want to be on-site (or remoted in) for routine
sync work. This is deliberately the smallest useful thing — no websocket, no
remote control, no auth, no background service. A fuller remote-agent system
is a separate, much bigger piece of work; this is not that.

## Architecture

- `src/` — the app itself (`main.py` is the entry point).
- `vendor/` — unmodified copies of `filemaker_sync/scripts/{env_secrets,
  filemaker_extract,db_dml_loader,db_sync_manifest,run_incremental_sync}.py`.
  Kept unmodified deliberately: re-vendoring a bugfix is a straight file copy,
  not a merge. `sync_runner.py` drives `run_incremental_sync.py` as a
  subprocess (same reasoning as `filemaker_sync`'s own GUI — these scripts
  rely on module-level globals set up through their own `__main__` block,
  making direct import fragile).
- `src/local_config.py` — the only thing the admin configures, stored in
  `%LOCALAPPDATA%\PicalocoAgent\config.json`.
- `src/target_config.py` — the hardcoded `oci` side. The password is never a
  literal in source — see the file's docstring and "Secrets" below.
- `create_agent_role.sql` — run once against live `oci` to create the scoped
  `picaloco_agent` Postgres role this app authenticates as.

## Secrets

`target_config.py` resolves the target DB password from (in order): a local,
gitignored `src/_secret.py` (`PICALOCO_AGENT_DB_PWD = "..."`), or the
`PICALOCO_AGENT_DB_PWD` environment variable. Neither ever gets committed —
`_secret.py` is in `.gitignore`. This is how the "hardcoded" requirement is
satisfied without repeating `filemaker_sync`'s one password-leaked-in-a-commit
incident: the secret only ever exists on the machine doing the release build,
baked into the distributed `.exe` at that point, never in git history.

## Status

Source-complete, not yet packaged or live-tested. Outstanding before this is
actually usable:

1. Run `create_agent_role.sql` against `oci` (needs a human — DDL/role
   creation is auto-blocked for Claude against live infra).
2. Put the resulting password in a local `.env` or `src/_secret.py`.
3. Live-test all five buttons from a real Windows box with FileMaker Pro
   open (this was built and syntax-checked, but never run end-to-end —
   the connection/sync logic has not been exercised against the real scoped
   role yet).
4. Package with PyInstaller + Inno Setup into a distributable installer
   (`build_exe.py` not written yet — `filemaker_sync/scripts/build_exe.py`
   is a starting template but looks stale/unverified, adapt with care).
   Packaging note: PyInstaller's `--onefile` mode means `sys.executable`
   inside the frozen app *is* the app itself, not a general Python
   interpreter — `sync_runner.py`'s `subprocess.run([sys.executable, ...])`
   call works fine unfrozen (dev/testing) but will need an argv-based
   dispatch trick (or a bundled portable Python) once actually frozen. Not
   solved yet, flagged here so it isn't a surprise.
