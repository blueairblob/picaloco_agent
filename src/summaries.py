"""
summaries.py — turns a finished action's captured output lines into the one
friendly status line shown when it ends. Moved verbatim from the old Tkinter
main.py (App._summarize_result / App._summarize_upload_result) so the new UI
shows exactly the same wording.
"""
from __future__ import annotations
import json
import re


def summarize_sync(lines: list[str]) -> str:
    summary = {}
    for line in reversed(lines):
        try:
            summary = json.loads(line)
            break
        except (ValueError, TypeError):
            continue
    if not summary:
        return "Finished"
    repaired = summary.get("repaired", 0)
    repaired_note = f", {repaired} repaired (missing from target)" if repaired else ""
    # Checked every run now, independent of the catalog delta -- a record
    # can be stable in rat.catalog while its photo has never uploaded
    # (e.g. a permanently-quarantined InvalidKey image_no), and this is
    # the only place left that would still notice and report it.
    missing_images = summary.get("missing_images", 0)
    images_note = f", {missing_images} image(s) missing from Storage" if missing_images else ""
    if summary.get("dry_run"):
        delta = summary.get("delta", 0)
        if not delta and not missing_images:
            return "Check complete — up to date, nothing to sync"
        return f"Check complete — {delta} row(s) would sync{repaired_note}{images_note}"
    verified = summary.get("verified")
    if verified is not None:
        real_changes = summary.get("real_changes", 0)
        rejected = summary.get("rejected", 0)
        rejected_note = (f" — {rejected} rejected, see the rejects report in the export folder"
                          if rejected else "")
        if not verified and not rejected and not missing_images:
            return "Finished — up to date, nothing to sync"
        return f"Finished — {verified} row(s) synced ({real_changes} real change(s){repaired_note}){images_note}{rejected_note}"
    return "Finished"

def summarize_upload(lines: list[str]) -> str:
    # sync_runner.run_upload_images() logs this directly and returns early
    # (exit 0) when step 1's Postgres/Storage diff finds nothing missing --
    # the common case, and now the fast path instead of a multi-hour no-op.
    for line in reversed(lines):
        if "Nothing missing from oci Storage" in line:
            return "Finished — up to date, nothing to upload"

    # Otherwise, upload_images_oci.py's own final line from step 3, e.g.
    # "Done. uploaded=3 skipped(existing)=0 known_invalid_key=46 failed=0"
    # known_invalid_key is a known, permanent data-quality issue (a handful of
    # image_nos with a character Supabase Storage rejects, see
    # filemaker_sync/devlog/worksheet.md Session 16) -- it always reproduces
    # the same way and is deliberately NOT counted as a failure, so it
    # doesn't read as "something's wrong" on an otherwise-healthy run.
    pattern = re.compile(r"uploaded=(\d+)\s+skipped\(existing\)=(\d+)\s+known_invalid_key=(\d+)\s+failed=(\d+)")
    for line in reversed(lines):
        m = pattern.search(line)
        if m:
            uploaded, skipped, known_invalid, failed = m.groups()
            if failed != "0":
                return f"Finished with problems — {uploaded} uploaded, {failed} failed"
            suffix = (f" ({known_invalid} known data issue(s) skipped, not new — "
                      f"see the report in the export folder)" if known_invalid != "0" else "")
            if uploaded == "0":
                return f"Finished — no new images to upload{suffix}"
            return f"Finished — {uploaded} image(s) uploaded{suffix}"
    return "Finished"
