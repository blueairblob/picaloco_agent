"""Hand-rolled fakes for bridge.Api's dependencies. Real local_config is used
(isolated per test by conftest's LOCALAPPDATA fixture); everything that
touches the network, the registry or a subprocess is faked here."""
from __future__ import annotations
from types import SimpleNamespace

import local_config
from bridge import Api, Deps


class Recorder:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    def __call__(self, name: str, payload: dict) -> None:
        self.events.append((name, payload))

    def names(self) -> list[str]:
        return [n for n, _ in self.events]

    def of(self, name: str) -> list[dict]:
        return [p for n, p in self.events if n == name]


def make_deps(**overrides) -> Deps:
    connections = SimpleNamespace(
        test_filemaker=lambda dsn, user, pwd: (True, "FM ok"),
        test_target=lambda: (True, "Connected"),
    )
    odbc = SimpleNamespace(
        get_dsn_config=lambda dsn: {"Database": "DB", "Server": "localhost"},
        create_or_update_dsn=lambda dsn, database: (True, "DSN ready"),
    )
    target = SimpleNamespace(
        has_credential_source=lambda: False,
        has_storage_access=lambda: False,
        ensure_password=lambda force=False: (True, ""),
    )
    runner = SimpleNamespace(
        run_sync=lambda dry_run, on_line=None, debug=False: 0,
        run_upload_images=lambda on_line=None, debug=False: 0,
        image_cache_stats=lambda: (0, 0),
        clear_image_cache=lambda: None,
    )
    deps = Deps(local_config=local_config, connections=connections, odbc_setup=odbc,
                target_config=target, sync_runner=runner, open_folder=lambda p: None)
    for k, v in overrides.items():
        setattr(deps, k, v)
    return deps


def make_api(spawn=None, **overrides) -> tuple[Api, Recorder, Deps]:
    rec = Recorder()
    deps = make_deps(**overrides)
    api = Api(rec, deps=deps, spawn=spawn or (lambda fn: fn()))
    return api, rec, deps
