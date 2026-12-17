import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_exe  # noqa: E402


def test_clean_build_reports_nothing(tmp_path):
    (tmp_path / "PicalocoAgent").mkdir()
    (tmp_path / "PicalocoAgent" / "PYZ-00.toc").write_text("[('target_config', 'x', 'PYMODULE')]")
    assert build_exe.bundled_secrets(tmp_path) == []


def test_bundled_secret_is_detected(tmp_path):
    (tmp_path / "PicalocoAgent").mkdir()
    (tmp_path / "PicalocoAgent" / "PYZ-00.toc").write_text("[('_secret', 'D:\\\\src\\\\_secret.py', 'PYMODULE')]")
    assert build_exe.bundled_secrets(tmp_path) == ["_secret"]


def test_secret_module_is_excluded_from_freeze():
    assert "_secret" in build_exe.NEVER_BUNDLE


def test_exclude_list_in_analysis_is_not_a_leak(tmp_path):
    (tmp_path / "PicalocoAgent").mkdir()
    (tmp_path / "PicalocoAgent" / "Analysis-00.toc").write_text("(['_secret', '__main__'], [])")
    (tmp_path / "PicalocoAgent" / "PYZ-00.toc").write_text("[('target_config', 'x', 'PYMODULE')]")
    assert build_exe.bundled_secrets(tmp_path) == []


def test_gui_freeze_carries_what_the_vendored_client_needs():
    # target_config loads vendor/scripts/agent_api_client.py by path at run time, so
    # PyInstaller never sees its imports; the stdlib modules it uses must be listed.
    args = build_exe.pyinstaller_args()
    for mod in ("urllib.request", "urllib.error", "json"):
        assert f"--hidden-import={mod}" in args
    assert "--hidden-import=psycopg2" not in args  # the app no longer connects to Postgres
    assert "--exclude-module=_secret" in args
