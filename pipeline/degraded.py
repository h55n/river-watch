"""What a run does when it cannot fetch new imagery.

The pipeline used to log the Earth Engine failure, try a Supabase sync, and return success
whatever happened. A run with no Earth Engine credentials and no working database therefore
reported green while changing nothing, which is how three months of missing data went
unnoticed. A run that changes nothing now fails.
"""
from __future__ import annotations

from typing import Any, Callable


def sync_last_snapshot(
    dashboard: dict[str, Any],
    supabase_url: str | None,
    supabase_key: str | None,
    client_factory: Callable[[str, str], Any],
    out: Callable[[str], None] = print,
    err: Callable[[str], None] = print,
) -> int:
    """Push the last good snapshot to Supabase. Returns a process exit code.

    0 only when the snapshot actually reached the database; 1 when this run did nothing.
    """
    if not (supabase_url and supabase_key):
        err(
            "ERROR: no Earth Engine credentials, and SUPABASE_URL / SUPABASE_SERVICE_KEY are "
            "not set either, so this run would change nothing."
        )
        return 1
    try:
        client = client_factory(supabase_url, supabase_key)
        for hotspot in dashboard.get("hotspots", []):
            client.table("hotspots").upsert(hotspot).execute()
        for key in ("generated_at", "phase", "scope_note"):
            client.table("metadata").upsert(
                {"key": key, "value": dashboard.get(key, "")}
            ).execute()
    except Exception as exc:  # noqa: BLE001 - any failure here means the run changed nothing
        err(f"ERROR: failed to sync with Supabase: {exc}")
        return 1
    out("Synced the last good snapshot to Supabase (degraded run: no new imagery).")
    return 0
