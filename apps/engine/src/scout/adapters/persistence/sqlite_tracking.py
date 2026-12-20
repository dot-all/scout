import json
import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.tracking import ChecklistItem, Criterion, Tracking

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracking (
    tender_code TEXT PRIMARY KEY,
    note TEXT NOT NULL,
    checklist TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    my_offer REAL,
    loss_reason TEXT NOT NULL DEFAULT ''
);
"""

NEW_COLUMNS = (
    ("my_offer", "REAL"),
    ("loss_reason", "TEXT NOT NULL DEFAULT ''"),
    ("criteria", "TEXT NOT NULL DEFAULT '[]'"),
)


def _decode(
    code: str,
    note: str,
    checklist: str,
    my_offer: float | None,
    loss_reason: str,
    criteria: str,
) -> Tracking:
    items = tuple(
        ChecklistItem(entry["label"], bool(entry["done"])) for entry in json.loads(checklist)
    )
    weighed = tuple(
        Criterion(entry["name"], int(entry["weight"])) for entry in json.loads(criteria)
    )
    return Tracking(code, note, items, my_offer, loss_reason, weighed)


class SqliteTrackingRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)
        existing = {row[1] for row in self._connection.execute("PRAGMA table_info(tracking)")}
        for column, definition in NEW_COLUMNS:
            if column not in existing:
                self._connection.execute(f"ALTER TABLE tracking ADD COLUMN {column} {definition}")

    def get(self, tender_code: str) -> Tracking:
        with self._lock:
            row = self._connection.execute(
                "SELECT note, checklist, my_offer, loss_reason, criteria FROM tracking"
                " WHERE tender_code = ?",
                (tender_code,),
            ).fetchone()
        return Tracking(tender_code) if row is None else _decode(tender_code, *row)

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
            criteria = json.dumps(
                [{"name": c.name, "weight": c.weight} for c in tracking.criteria],
                ensure_ascii=False,
            )
            self._connection.execute(
                "INSERT INTO tracking"
                " (tender_code, note, checklist, updated_at, my_offer, loss_reason, criteria)"
                " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(tender_code) DO UPDATE SET"
                " note = excluded.note, checklist = excluded.checklist,"
                " updated_at = excluded.updated_at, my_offer = excluded.my_offer,"
                " loss_reason = excluded.loss_reason, criteria = excluded.criteria",
                (
                    tracking.tender_code,
                    tracking.note,
                    checklist,
                    at.isoformat(),
                    tracking.my_offer,
                    tracking.loss_reason,
                    criteria,
                ),
            )

    def all(self) -> Sequence[Tracking]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code, note, checklist, my_offer, loss_reason, criteria FROM tracking"
            ).fetchall()
        return [_decode(*row) for row in rows]
