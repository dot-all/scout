import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class SqliteProfileRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def get(self) -> dict[str, Any]:
        with self._lock:
            row = self._connection.execute("SELECT data FROM profile WHERE id = 1").fetchone()
        if row is None:
            return {}
        parsed = json.loads(row[0])
        return parsed if isinstance(parsed, dict) else {}

    def save(self, data: dict[str, Any], at: datetime) -> None:
        encoded = json.dumps(data, ensure_ascii=False)
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO profile (id, data, updated_at) VALUES (1, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET data = excluded.data,"
                " updated_at = excluded.updated_at",
                (encoded, at.isoformat()),
            )
