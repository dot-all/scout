import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.follow import Follow, FollowStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS follows (
    tender_code TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class SqliteFollowRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)
        columns = {row[1] for row in self._connection.execute("PRAGMA table_info(follows)")}
        if "archived" not in columns:
            self._connection.execute("ALTER TABLE follows ADD COLUMN archived INTEGER")

    def set_status(self, tender_code: str, status: FollowStatus, at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO follows (tender_code, status, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT(tender_code) DO UPDATE SET status = excluded.status,"
                " updated_at = excluded.updated_at, archived = NULL",
                (tender_code, status.value, at.isoformat()),
            )

    def set_archived(self, tender_code: str, archived: bool | None) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE follows SET archived = ? WHERE tender_code = ?",
                (None if archived is None else int(archived), tender_code),
            )
        return cursor.rowcount > 0

    def remove(self, tender_code: str) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM follows WHERE tender_code = ?", (tender_code,))

    def all(self) -> Sequence[Follow]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code, status, updated_at, archived FROM follows"
                " ORDER BY updated_at DESC"
            ).fetchall()
        return [
            Follow(
                code,
                FollowStatus(status),
                datetime.fromisoformat(updated),
                None if archived is None else bool(archived),
            )
            for code, status, updated, archived in rows
        ]
