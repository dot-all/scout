from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite_refresh_log import SqliteRefreshLog


def test_nothing_is_recorded_at_first() -> None:
    assert SqliteRefreshLog().last() is None


def test_only_the_latest_moment_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "log.db"
    SqliteRefreshLog(path).record(datetime(2026, 12, 1, 9, 0))
    SqliteRefreshLog(path).record(datetime(2026, 12, 2, 10, 30))

    assert SqliteRefreshLog(path).last() == datetime(2026, 12, 2, 10, 30)
