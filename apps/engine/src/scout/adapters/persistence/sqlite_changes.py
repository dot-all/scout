import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.tender_change import TenderChange

SCHEMA = """
CREATE TABLE IF NOT EXISTS tender_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_code TEXT NOT NULL,
    field TEXT NOT NULL,
    before TEXT NOT NULL,
    after TEXT NOT NULL,
    seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tender_changes_by_code ON tender_changes(tender_code);
"""

COLUMNS = "tender_code, field, before, after, seen_at"


def _change(row: tuple[str, str, str, str, str]) -> TenderChange:
    return TenderChange(row[0], row[1], row[2], row[3], datetime.fromisoformat(row[4]))


class SqliteChangeLog:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def since(self, moment: datetime) -> Sequence[TenderChange]:
        with self._lock:
            rows = self._connection.execute(
                f"SELECT {COLUMNS} FROM tender_changes WHERE seen_at >= ? ORDER BY id DESC",
                (moment.isoformat(),),
            ).fetchall()
        return [_change(row) for row in rows]

    def for_tender(self, code: str) -> Sequence[TenderChange]:
        with self._lock:
            rows = self._connection.execute(
                f"SELECT {COLUMNS} FROM tender_changes WHERE tender_code = ? ORDER BY id DESC",
                (code,),
            ).fetchall()
        return [_change(row) for row in rows]
