import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.activity import ActivityAction, ActivityEntry

SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    username TEXT NOT NULL,
    action TEXT NOT NULL,
    tender_code TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activity_at ON activity (at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_activity_tender ON activity (tender_code, at DESC, id DESC);
"""


def _decode(
    entry_id: int, at: str, username: str, action: str, tender_code: str, detail: str
) -> ActivityEntry:
    return ActivityEntry(
        id=entry_id,
        at=datetime.fromisoformat(at),
        username=username,
        action=ActivityAction(action),
        tender_code=tender_code,
        detail=detail,
    )


class SqliteActivityLog:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def record(
        self,
        at: datetime,
        username: str,
        action: ActivityAction,
        tender_code: str = "",
        detail: str = "",
    ) -> ActivityEntry:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "INSERT INTO activity (at, username, action, tender_code, detail)"
                " VALUES (?, ?, ?, ?, ?)",
                (at.isoformat(), username, action.value, tender_code, detail),
            )
            entry_id = int(cursor.lastrowid or 0)
        return ActivityEntry(entry_id, at, username, action, tender_code, detail)

    def recent(self, limit: int = 50) -> Sequence[ActivityEntry]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, at, username, action, tender_code, detail"
                " FROM activity ORDER BY at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [_decode(*row) for row in rows]

    def for_tender(self, tender_code: str, limit: int = 50) -> Sequence[ActivityEntry]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, at, username, action, tender_code, detail"
                " FROM activity WHERE tender_code = ? ORDER BY at DESC, id DESC LIMIT ?",
                (tender_code, limit),
            ).fetchall()
        return [_decode(*row) for row in rows]
