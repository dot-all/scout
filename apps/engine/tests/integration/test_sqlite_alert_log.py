from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite_alert_log import SqliteAlertLog

NOW = datetime(2026, 12, 17, 9, 0)


def test_nothing_is_sent_at_first() -> None:
    assert SqliteAlertLog().sent_codes("a@example.com") == frozenset()


def test_marked_codes_are_remembered_per_recipient() -> None:
    log = SqliteAlertLog()
    log.mark_sent("a@example.com", ["1", "2"], NOW)

    assert log.sent_codes("a@example.com") == {"1", "2"}
    assert log.sent_codes("b@example.com") == frozenset()


def test_marking_twice_is_harmless() -> None:
    log = SqliteAlertLog()
    log.mark_sent("a@example.com", ["1"], NOW)
    log.mark_sent("a@example.com", ["1", "2"], NOW)

    assert log.sent_codes("a@example.com") == {"1", "2"}


def test_log_persists_in_a_file(tmp_path: Path) -> None:
    path = tmp_path / "scout.db"
    SqliteAlertLog(path).mark_sent("a@example.com", ["1"], NOW)

    assert SqliteAlertLog(path).sent_codes("a@example.com") == {"1"}
