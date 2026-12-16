from summaries import summarize_sync, summarize_upload


def test_sync_dry_run_up_to_date():
    assert summarize_sync(['{"dry_run": true, "delta": 0}']) == \
        "Check complete — up to date, nothing to sync"


def test_sync_dry_run_delta():
    assert summarize_sync(['{"dry_run": true, "delta": 5, "missing_images": 2}']) == \
        "Check complete — 5 row(s) would sync, 2 image(s) missing from Storage"


def test_sync_finished():
    lines = ["noise", '{"verified": 15, "real_changes": 3, "rejected": 1}']
    assert summarize_sync(lines) == (
        "Finished — 15 row(s) synced (3 real change(s)) — 1 rejected, "
        "see the rejects report in the export folder")


def test_sync_no_json():
    assert summarize_sync(["x"]) == "Finished"


def test_upload_nothing_missing():
    assert summarize_upload(["Nothing missing from oci Storage"]) == \
        "Finished — up to date, nothing to upload"


def test_upload_counts():
    line = "Done. uploaded=3 skipped(existing)=0 known_invalid_key=46 failed=0"
    assert summarize_upload([line]) == (
        "Finished — 3 image(s) uploaded (46 known data issue(s) skipped, not new — "
        "see the report in the export folder)")


def test_upload_failed():
    line = "Done. uploaded=1 skipped(existing)=0 known_invalid_key=0 failed=2"
    assert summarize_upload([line]) == "Finished with problems — 1 uploaded, 2 failed"
