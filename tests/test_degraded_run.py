"""A run that cannot fetch imagery and cannot refresh the database must fail, not report green."""
from pipeline.degraded import sync_last_snapshot

DASHBOARD = {
    "generated_at": "2026-10-04T16:40:10Z",
    "phase": "2",
    "scope_note": "Phase 2",
    "hotspots": [{"id": "h1"}, {"id": "h2"}],
}


class FakeTable:
    def __init__(self, store):
        self.store = store

    def upsert(self, row):
        self.store.append(row)
        return self

    def execute(self):
        return self


class FakeClient:
    def __init__(self, store):
        self.store = store

    def table(self, name):
        return FakeTable(self.store)


def test_missing_supabase_settings_fail_the_run():
    errors: list[str] = []
    code = sync_last_snapshot(DASHBOARD, None, None, lambda url, key: FakeClient([]), err=errors.append)
    assert code == 1
    assert any("would change nothing" in line for line in errors)


def test_a_failed_database_sync_fails_the_run():
    errors: list[str] = []

    def broken_client(url, key):
        raise RuntimeError("[Errno -2] Name or service not known")

    code = sync_last_snapshot(DASHBOARD, "https://example.supabase.co", "key", broken_client, err=errors.append)
    assert code == 1
    assert any("failed to sync with Supabase" in line for line in errors)


def test_a_snapshot_that_reaches_the_database_passes():
    rows: list[dict] = []
    out: list[str] = []
    code = sync_last_snapshot(DASHBOARD, "https://example.supabase.co", "key", lambda url, key: FakeClient(rows), out=out.append)
    assert code == 0
    assert rows[0] == {"id": "h1"}
    assert rows[1] == {"id": "h2"}
    assert {"key": "generated_at", "value": "2026-10-04T16:40:10Z"} in rows
    assert any("degraded run" in line for line in out)
