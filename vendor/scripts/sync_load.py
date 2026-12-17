"""
sync_load.py -- the load -> verify -> advance half of an incremental sync.

Moved verbatim (behaviour unchanged) out of run_incremental_sync.py so two callers share it:

  - run_incremental_sync.py: the direct-DB sync (a PC on the Tailscale network, or this repo
    run by hand). Extracts straight into rat_migration staging, then calls this.
  - sync_worker.py: the server-side worker for picaloco_agent's sync over Supabase REST. The
    agent uploads extracted rows as JSON; the worker rebuilds staging from them, then calls
    this. See picaloco_agent/docs/superpowers/specs/2026-12-17-rest-sync-design.md.

Steps (numbering as in run_incremental_sync.py's FLOW):
  3. run the unmodified loader (db_dml_loader.py --mode migration_schema)
  4. verify against rat.catalog directly -- DB truth, not the loader's exit code
  5. compare each verified row's freshly-extracted row_hash with the manifest's
  6. advance the manifest for exactly the verified set (mark_loaded)
  +  refresh loco number/name suggestions for the verified rows (best-effort)

The quarantine report for rejected rows stays with the caller: the direct-DB path writes it
on the server's disk, the agent path writes it on the volunteer's PC.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db_sync_manifest as dsm

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_subprocess(script_args, label):
    """Run a sibling script the same way gui/gui_operations.py does -- a
    plain subprocess, not an import, since both target scripts rely on
    module-level globals set up through their own __main__ block."""
    cmd = [sys.executable, os.path.join(REPO_ROOT, "scripts", script_args[0])] + script_args[1:]
    print(f"--- {label} ---")
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=REPO_ROOT)
    if result.returncode != 0:
        raise SystemExit(f"{label} failed (exit {result.returncode})")


def fetch_staging_rows(conn, mig_schema: str, image_nos: list) -> dict:
    """Read rat_migration.ratcatalogue's just-extracted rows for these
    image_nos, keyed by image_no, for row_hash() comparison."""
    with conn.cursor() as c:
        c.execute(f'SELECT * FROM {mig_schema}.ratcatalogue WHERE image_no = ANY(%s)', (image_nos,))
        cols = [d[0] for d in c.description]
        return {row[cols.index('image_no')]: dict(zip(cols, row)) for row in c.fetchall()}


def fetch_verified(conn, image_nos: list) -> set:
    """Which of the attempted image_nos actually landed in rat.catalog --
    DB truth, not an assumption from the loader's return value."""
    with conn.cursor() as c:
        c.execute('SELECT image_no FROM rat.catalog WHERE image_no = ANY(%s)', (image_nos,))
        return {row[0] for row in c.fetchall()}


class ConnManifest(dsm.PgManifest):
    """PgManifest over a connection the caller already holds (the worker's), instead of
    opening its own. Only .cnxn is needed by read_all()/mark_loaded()."""

    def __init__(self, conn):
        self.cnxn = conn


def default_loader(user_id: str, profile: str):
    """Step 3 as run_incremental_sync.py has always run it."""
    def run():
        run_subprocess([
            "db_dml_loader.py", "--mode", "migration_schema",
            "--export-path", "unused", "--user-id", user_id, "--target-profile", profile,
        ], "db_dml_loader.py")
    return run


def default_loco_refresh(cfg: dict, profile: str, config_path: str, run_id: str):
    """Loco number/name suggestions for the verified rows. Runs on its OWN connection
    (the extractor's run() rolls back / may leave the connection aborted, which must
    never touch the manifest's)."""
    def refresh(verified: list) -> dict:
        import extract_loco_fields
        import reject_log
        fix_conn = None
        try:
            fix_conn = reject_log.open_connection(cfg, profile)
            out = extract_loco_fields.run(fix_conn, sorted(verified), dry_run=False)
            ap = out.get("apply") or {}
            return {"rows": out["rows"], "inserted": ap.get("inserted", 0),
                    "refreshed": ap.get("refreshed", 0), "rechecks": ap.get("rechecks", 0)}
        except Exception:
            try:
                reject_log.log_crash("run_incremental_sync.py", config_path=config_path,
                                     target_profile=profile, run_id=run_id)
            except Exception:
                pass
            raise
        finally:
            if fix_conn is not None:
                try:
                    fix_conn.close()
                except Exception:
                    pass
    return refresh


def load_verify_advance(store, cfg: dict, profile: str, *, delta: list, repaired: list,
                        by_image: dict, manifest: dict, user_id: str, run_id: str, report,
                        config_path: str = "config.toml", run_loader=None,
                        refresh_loco=None) -> dict:
    """Steps 3-6 plus the loco refresh for one sync's delta.

    store:    the manifest store (dsm.PgManifest, or ConnManifest over an open connection);
              its .cnxn is used for the verify/staging reads and mark_loaded() for step 6.
    delta:    image_nos extracted this run (new + changed + repaired).
    by_image: this run's skinny scan, {image_no: {"rowid", "rowmodid"}}, for mark_loaded.
    manifest: the manifest as read before the run, {image_no: {"row_hash", ...}}.

    Returns verified/rejected lists, the summary counts, the loco summary, and the staging
    rows for the WHOLE delta (rejected rows need theirs for the caller's quarantine report).
    """
    run_loader = run_loader or default_loader(user_id, profile)
    refresh_loco = refresh_loco or default_loco_refresh(cfg, profile, config_path, run_id)
    conn = store.cnxn

    # 3. Load (unmodified entry point; reads whatever's now in staging).
    run_loader()

    # 4. Verify against rat.catalog directly, and 5. row-hash compare against
    # what's now in staging (exactly this run's freshly-extracted delta rows).
    mig_schema = cfg["database"]["target"]["schema"][cfg["database"]["target"]["mig_schema"]]
    verified = fetch_verified(conn, delta)
    # Fetch staging data for the WHOLE delta, not just verified -- rejected
    # rows need their full freshly-extracted row too, for the quarantine
    # report (row_hash() below only ever looks up verified rows,
    # unaffected by fetching the wider set).
    staging_rows = fetch_staging_rows(conn, mig_schema, delta)

    rejected = set(delta) - verified
    report.kv("verified (committed to rat.catalog):", len(verified))
    if rejected:
        report.kv("rejected/quarantined (not advanced):", len(rejected))

    # 6. Advance the manifest for exactly the verified set.
    repaired_set = set(repaired)
    mark: dict = {}
    false_positives = 0
    repaired_verified = 0
    for img in verified:
        new_hash = dsm.row_hash(staging_rows.get(img, {}))
        old_hash = manifest.get(img, {}).get("row_hash")
        if img in repaired_set:
            # Content is expected to match (FileMaker never changed) --
            # the row was just missing from the target, not stale. Kept
            # out of false_positives so the two don't get conflated in
            # the summary: one means "harmless re-verify," the other
            # means "we just restored a deleted row."
            repaired_verified += 1
        elif old_hash is not None and old_hash == new_hash:
            false_positives += 1
        mark[img] = {
            "rowid": by_image[img]["rowid"],
            "rowmodid": by_image[img]["rowmodid"],
            "row_hash": new_hash,
        }
    store.mark_loaded(mark)

    # Best-effort: never fails the sync.
    try:
        loco_summary = refresh_loco(sorted(verified))
        if loco_summary:
            report.kv("loco fields refreshed:", loco_summary.get("refreshed"))
    except Exception as e:
        loco_summary = {"error": str(e)}
        report.line(f"WARNING: loco field extraction failed, sync itself is unaffected: {e}")

    real_changes = len(verified) - false_positives - repaired_verified
    report.kv("repaired (restored to rat.catalog):", repaired_verified)
    report.kv("false positives (ROWMODID moved, content didn't):", false_positives)
    report.kv("real changes:", real_changes)
    report.line("")
    report.line(f"Manifest advanced for {len(mark)} row(s).")

    return {
        "verified": sorted(verified),
        "rejected": sorted(rejected),
        "false_positives": false_positives,
        "repaired_verified": repaired_verified,
        "real_changes": real_changes,
        "manifest_advanced": len(mark),
        "loco": loco_summary,
        "staging_rows": staging_rows,
    }
