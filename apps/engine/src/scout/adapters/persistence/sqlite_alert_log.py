import sqlite3
import threading
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts_sent (
    recipient TEXT NOT NULL,
    tender_code TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (recipient, tender_code)
);
"""


class SqliteAlertLog:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def sent_codes(self, recipient: str) -> frozenset[str]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code FROM alerts_sent WHERE recipient = ?", (recipient,)
            ).fetchall()
        return frozenset(code for (code,) in rows)

    def mark_sent(self, recipient: str, codes: Iterable[str], sent_at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.executemany(
                "INSERT OR IGNORE INTO alerts_sent VALUES (?, ?, ?)",
                [(recipient, code, sent_at.isoformat()) for code in codes],
            )
