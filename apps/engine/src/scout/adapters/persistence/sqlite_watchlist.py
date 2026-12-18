import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.watchlist import WatchedSupplier

SCHEMA = """
CREATE TABLE IF NOT EXISTS watchlist (
    supplier_code TEXT PRIMARY KEY,
    supplier_name TEXT NOT NULL,
    added_at TEXT NOT NULL
);
"""


class SqliteWatchlistRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def add(self, supplier_code: str, supplier_name: str, added_at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO watchlist VALUES (?, ?, ?) ON CONFLICT(supplier_code)"
                " DO UPDATE SET supplier_name = excluded.supplier_name,"
                " added_at = excluded.added_at",
                (supplier_code, supplier_name, added_at.isoformat()),
            )

    def remove(self, supplier_code: str) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM watchlist WHERE supplier_code = ?", (supplier_code,)
            )

    def all(self) -> Sequence[WatchedSupplier]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT supplier_code, supplier_name, added_at FROM watchlist"
                " ORDER BY added_at DESC"
            ).fetchall()
        return [
            WatchedSupplier(code, name, datetime.fromisoformat(added)) for code, name, added in rows
        ]
