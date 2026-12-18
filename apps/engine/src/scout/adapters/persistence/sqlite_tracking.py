import json
import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.tracking import ChecklistItem, Tracking

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracking (
    tender_code TEXT PRIMARY KEY,
    note TEXT NOT NULL,
    checklist TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _decode(code: str, note: str, checklist: str) -> Tracking:
    items = tuple(
        ChecklistItem(entry["label"], bool(entry["done"])) for entry in json.loads(checklist)
    )
    return Tracking(code, note, items)


class SqliteTrackingRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def get(self, tender_code: str) -> Tracking:
        with self._lock:
            row = self._connection.execute(
                "SELECT note, checklist FROM tracking WHERE tender_code = ?", (tender_code,)
            ).fetchone()
        return Tracking(tender_code) if row is None else _decode(tender_code, row[0], row[1])

    def save(self, tracking: Tracking, at: datetime) -> None:
        with self._lock, self._connection:
            if tracking.is_empty:
                self._connection.execute(
                    "DELETE FROM tracking WHERE tender_code = ?", (tracking.tender_code,)
                )
                return
            checklist = json.dumps(
                [{"label": i.label, "done": i.done} for i in tracking.checklist],
                ensure_ascii=False,
            )
            self._connection.execute(
                "INSERT INTO tracking VALUES (?, ?, ?, ?) ON CONFLICT(tender_code) DO UPDATE SET"
                " note = excluded.note, checklist = excluded.checklist,"
                " updated_at = excluded.updated_at",
                (tracking.tender_code, tracking.note, checklist, at.isoformat()),
            )

    def all(self) -> Sequence[Tracking]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code, note, checklist FROM tracking"
            ).fetchall()
        return [_decode(code, note, checklist) for code, note, checklist in rows]
