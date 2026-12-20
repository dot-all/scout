import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = "CREATE TABLE IF NOT EXISTS refresh_log (finished_at TEXT NOT NULL);"


class SqliteRefreshLog:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def last(self) -> datetime | None:
        with self._lock:
            row = self._connection.execute("SELECT MAX(finished_at) FROM refresh_log").fetchone()
        return datetime.fromisoformat(row[0]) if row and row[0] else None

    def record(self, finished_at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM refresh_log")
            self._connection.execute(
                "INSERT INTO refresh_log VALUES (?)", (finished_at.isoformat(),)
            )
