#!/usr/bin/env python3
"""
run_api_sync.py -- incremental sync for a volunteer PC with no database access.

The same sync as run_incremental_sync.py, split at the network boundary:

  On this PC (FileMaker is only here):
    1. skinny-scan FileMaker; read the manifest and rat.catalog's image_nos through the agent
       API; classify new / changed / repaired; find images missing from Storage
    2. stop here if there is nothing to do, or for --dry-run (no job is created)
    3. extract the delta (and the 4 small reference tables in full) to JSON lines
    4. open a sync job, upload the rows in batches of 500, ask for the load
    5. poll the job; on done, write the rejects report locally and sync the images

  On the server (scripts/sync_worker.py): rebuild staging from the uploaded rows, load,
  verify against rat.catalog, advance the manifest for exactly the verified rows.

The last stdout line is the same JSON summary run_incremental_sync.py prints, because
picaloco_agent's summaries.py parses it.

Environment (set by picaloco_agent): RAT_SUPABASE_URL, RAT_SUPABASE_ANON_KEY,
RAT_AGENT_REGISTRATION_KEY. This script sets RAT_SYNC_MODE=api for itself and every
subprocess, so none of them tries a direct database connection.

Design: picaloco_agent/docs/superpowers/specs/2026-12-17-rest-sync-design.md
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db_sync_manifest as dsm
from agent_api_client import KEY_REJECTED_MESSAGE, AgentApiError, KeyRejected, SyncBusy

FAILED_MESSAGE = "Sync failed on the server; nothing was marked as synced."
BATCH_ROWS = 500
POLL_SECONDS = 3
REFERENCE_TABLES = "ratbuilders,ratroutes,ratcollections,prompts"


# ----------------------------------------------------------------------------------------
# Reads through the API
# ----------------------------------------------------------------------------------------
def read_manifest(client) -> dict:
    """The manifest in PgManifest.read_all()'s shape: {image_no: {rowmodid, row_hash}}."""
    return {r["image_no"]: {"rowmodid": dsm.as_int(r["fm_rowmodid"]), "row_hash": r["row_hash"]}
            for r in client.paged("agent_get_manifest")}


def read_catalog_image_nos(client) -> set:
    return {r["image_no"] for r in client.paged("agent_get_catalog_image_nos")}


# ----------------------------------------------------------------------------------------
# Staging upload
# ----------------------------------------------------------------------------------------
def iter_batches(path: Path, size: int = BATCH_ROWS):
    """(table, first_seq, rows) batches of at most `size` rows from a --out-jsonl file, with a
    running seq per table. Streams the file: a full re-sync never sits in memory at once."""
    seq: dict = {}
    table, rows = None, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            if rows and (item["table"] != table or len(rows) == size):
                yield table, seq.get(table, 0), rows
                seq[table] = seq.get(table, 0) + len(rows)
                rows = []
            table = item["table"]
            rows.append(item["row"])
    if rows:
        yield table, seq.get(table, 0), rows


def catalogue_rows(path: Path, image_nos: set) -> dict:
    """{image_no: row} from the extract file, for the local rejects report."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                img = item["row"].get("image_no")
                if item["table"] == "ratcatalogue" and img in image_nos:
                    out[img] = item["row"]
    return out


def _cancel(client, job_id) -> None:
    try:
        client.rpc("agent_cancel", {"job_id": job_id})
    except Exception as e:  # best-effort: a stale job is cleared by the next begin anyway
        print(f"(could not cancel sync job: {e})")


# ----------------------------------------------------------------------------------------
# The run
# ----------------------------------------------------------------------------------------
def run(args, cfg: dict, *, client, scan_records, run_script, list_existing_images,
        sleep=time.sleep) -> int:
    report = dsm.Report()
    report.line("Incremental sync (API mode)")
    report.line(f"Run at {dsm.NOW.isoformat()}")

    # 1. Scan + diff.
    by_image, unkeyed, dups = dsm.build_scan(scan_records())
    manifest = read_manifest(client)
    result = dsm.classify_sync(by_image, unkeyed, dups, manifest)
    catalog = read_catalog_image_nos(client)
    already_covered = set(result["new"]) | set(result["changed"])
    repaired = sorted((set(manifest) & set(by_image)) - catalog - already_covered)
    delta = result["new"] + result["changed"] + repaired
    report.kv("new:", len(result["new"]))
    report.kv("changed:", len(result["changed"]))
    report.kv("repaired (in manifest, missing from rat.catalog):", len(repaired))
    report.kv("delta (new+changed+repaired):", len(delta))

    import upload_images_oci
    try:
        missing_raw = upload_images_oci.compute_missing_image_nos_api(
            client, list_existing_images, catalog_image_nos=catalog)
    except (Exception, SystemExit) as e:  # best-effort, as in run_incremental_sync.py
        print(f"(missing-images check skipped: {e})")
        missing_raw = []
    missing_images = sorted(set(missing_raw) & set(by_image))
    report.kv("images missing from Storage:", len(missing_images))

    counts = {"new": len(result["new"]), "changed": len(result["changed"])}
    if not delta and not missing_images:
        report.line("Nothing to do.")
        print(json.dumps({**counts, "repaired": 0, "delta": 0, "missing_images": 0, "verified": 0,
                          "rejected": 0, "false_positives": 0, "real_changes": 0,
                          "manifest_advanced": 0}))
        return 0
    if args.dry_run:
        report.line(f"--dry-run: would sync {len(delta)} row(s) and {len(missing_images)} "
                    f"missing image(s), stopping here.")
        print(json.dumps({**counts, "repaired": len(repaired), "delta": len(delta),
                          "missing_images": len(missing_images), "dry_run": True}))
        return 0

    debug_flag = ["--debug"] if args.debug else []
    summary = {**counts, "repaired": len(repaired), "delta": len(delta),
               "missing_images": len(missing_images), "verified": 0, "rejected": 0,
               "false_positives": 0, "repaired_verified": 0, "real_changes": 0,
               "manifest_advanced": 0, "images_uploaded": 0, "quarantine_report": None}
    verified: list = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cat_file, ref_file = tmp / "ratcatalogue.jsonl", tmp / "reference.jsonl"
        if delta:
            # 3. Extract to JSON lines.
            nos_file = tmp / "delta.txt"
            nos_file.write_text("\n".join(delta), encoding="utf-8")
            run_script(["filemaker_extract.py", "--db-exp", "--ddl", "--dml",
                        "--tables-to-export", "ratcatalogue", "--image-nos-file", str(nos_file),
                        "--out-jsonl", str(cat_file)] + debug_flag, "filemaker_extract.py (delta)")
            run_script(["filemaker_extract.py", "--db-exp", "--ddl", "--dml",
                        "--tables-to-export", REFERENCE_TABLES,
                        "--out-jsonl", str(ref_file)] + debug_flag,
                       "filemaker_extract.py (reference tables)")

            # 4. Open the job and upload the rows.
            job_spec = {"delta": delta, "repaired": repaired,
                        "by_image": {img: {"rowid": str(by_image[img]["rowid"]),
                                           "rowmodid": dsm.as_int(by_image[img]["rowmodid"])}
                                     for img in delta},
                        "counts": {**counts, "missing_images": len(missing_images)}}
            try:
                job_id = client.rpc("agent_begin_sync", {"delta": job_spec})
            except SyncBusy as e:
                print(str(e))
                return 1
            except KeyRejected:
                print(KEY_REJECTED_MESSAGE)
                return 1

            try:
                staged = 0
                for path in (cat_file, ref_file):
                    if not path.exists():
                        continue
                    for table, first_seq, rows in iter_batches(path):
                        client.rpc("agent_stage_rows", {"job_id": job_id, "table_name": table,
                                                        "first_seq": first_seq, "rows": rows})
                        staged += len(rows)
                report.kv("rows uploaded:", staged)
                client.rpc("agent_request_load", {"job_id": job_id})
            except (AgentApiError, OSError) as e:
                _cancel(client, job_id)
                print(KEY_REJECTED_MESSAGE if isinstance(e, KeyRejected)
                      else f"Upload stopped ({e}); nothing was marked as synced.")
                return 1

            # 5. Wait for the server's load.
            shown: list = []
            while True:
                try:
                    job = client.rpc("agent_get_job", {"job_id": job_id})
                except KeyRejected:
                    print(KEY_REJECTED_MESSAGE)
                    return 1
                tail = (job.get("log_tail") or "").splitlines()
                new_lines = tail[len(shown):] if tail[:len(shown)] == shown else tail
                for line in new_lines:
                    print(line)
                shown = tail
                if job["status"] == "done":
                    break
                if job["status"] == "failed" or job.get("stale"):
                    if job.get("stale"):
                        print("The sync server stopped responding.")
                    print(FAILED_MESSAGE)
                    return 1
                sleep(POLL_SECONDS)

            res = job.get("result") or {}
            verified = list(res.get("verified_image_nos") or [])
            rejected = set(res.get("rejected_image_nos") or [])
            for k in ("verified", "rejected", "false_positives", "repaired_verified",
                      "real_changes", "manifest_advanced"):
                summary[k] = res.get(k, summary[k])
            if res.get("data_fix") is not None:
                summary["data_fix"] = res["data_fix"]
            report.kv("verified (committed to rat.catalog):", summary["verified"])
            if rejected:
                report.kv("rejected/quarantined (not advanced):", len(rejected))
                from run_incremental_sync import write_quarantine_report
                summary["quarantine_report"] = write_quarantine_report(
                    catalogue_rows(cat_file, rejected), rejected, by_image, cfg, run_id=job_id)
                if summary["quarantine_report"]:
                    report.line("Quarantine report (for FileMaker-side correction): "
                                f"{summary['quarantine_report']}")

        # 6. Images: this run's verified rows plus anything still missing from Storage.
        images_to_sync = sorted(set(verified) | set(missing_images))
        if images_to_sync:
            img_file = tmp / "images.txt"
            img_file.write_text("\n".join(images_to_sync), encoding="utf-8")
            try:
                run_script(["filemaker_extract.py", "--get-images", "--image-nos-file", str(img_file)]
                           + debug_flag, "filemaker_extract.py (images, delta)")
                run_script(["upload_images_oci.py", "--image-nos", ",".join(images_to_sync), "--force"]
                           + debug_flag, "upload_images_oci.py (images, delta)")
                summary["images_uploaded"] = len(images_to_sync)
                report.kv("images extracted + uploaded:", len(images_to_sync))
            except SystemExit as e:
                report.line(f"WARNING: image sync step failed, catalog sync itself is unaffected: {e}")

    print(json.dumps(summary, default=str))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Incremental sync through the agent API (no database access)")
    ap.add_argument("--config", default="config.toml")
    ap.add_argument("--dry-run", action="store_true", help="scan+diff only; create no job")
    ap.add_argument("--debug", action="store_true", help="pass --debug to every subprocess")
    # Accepted so the agent can call this exactly as it calls run_incremental_sync.py.
    ap.add_argument("--target-profile", help="ignored in API mode")
    ap.add_argument("--user-id", help="ignored in API mode (the server's loader sets it)")
    # FileMaker scan overrides, as in run_incremental_sync.py.
    ap.add_argument("--dsn"); ap.add_argument("--user"); ap.add_argument("--pwd")
    ap.add_argument("--table", default="ratcatalogue")
    ap.add_argument("--key-col", default="image_no")
    ap.add_argument("--from-snapshot", help="scan a snapshot instead of live FileMaker (offline test)")
    args = ap.parse_args()

    os.environ["RAT_SYNC_MODE"] = "api"
    from agent_api_client import client_from_env
    import upload_images_oci
    from sync_load import run_subprocess

    cfg = dsm.load_toml(args.config) if os.path.exists(args.config) else {}
    client = client_from_env()
    storage = cfg.get("storage", {})
    registration_key = os.environ["RAT_AGENT_REGISTRATION_KEY"].strip()

    def list_existing_images():
        return upload_images_oci.list_dest_objects(
            storage.get("public_url", ""), storage.get("bucket", ""), {}, debug=args.debug,
            registration_key=registration_key, relay_base=upload_images_oci.AGENT_RELAY_BASE)

    try:
        return run(args, cfg, client=client,
                   scan_records=lambda: dsm.get_current_scan(dsm.Report(), args, cfg),
                   run_script=run_subprocess, list_existing_images=list_existing_images)
    except KeyRejected:
        print(KEY_REJECTED_MESSAGE)
        return 1


if __name__ == "__main__":
    sys.exit(main())
