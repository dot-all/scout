import json
import sqlite3
import threading
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite_changes import SCHEMA as CHANGES_SCHEMA
from scout.domain.tender_change import detect_changes
from scout.domain.tender_detail import Buyer, Schedule, TenderDetail, TenderItem

SCHEMA = """
CREATE TABLE IF NOT EXISTS tenders (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL,
    currency TEXT NOT NULL,
    estimated_amount REAL,
    published_at TEXT,
    closes_at TEXT,
    agency_code TEXT NOT NULL,
    agency_name TEXT NOT NULL,
    unit_name TEXT NOT NULL,
    region TEXT NOT NULL,
    commune TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'tender'
);
CREATE TABLE IF NOT EXISTS tender_items (
    tender_code TEXT NOT NULL REFERENCES tenders(code) ON DELETE CASCADE,
    product_code INTEGER NOT NULL,
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    quantity REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS tender_items_by_code ON tender_items(tender_code);
CREATE INDEX IF NOT EXISTS tenders_by_close ON tenders(closes_at);
"""


def to_text(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def from_text(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


SCHEDULE_DATES = (
    "visit_at",
    "questions_until",
    "answers_at",
    "technical_opening_at",
    "economic_opening_at",
    "estimated_award_at",
)


def schedule_to_text(schedule: Schedule | None) -> str | None:
    if schedule is None:
        return None
    data: dict[str, object] = {name: to_text(getattr(schedule, name)) for name in SCHEDULE_DATES}
    data |= {
        "visit_address": schedule.visit_address,
        "renewable": schedule.renewable,
        "subcontracting": schedule.subcontracting,
    }
    return json.dumps(data)


def schedule_from_text(value: str | None) -> Schedule | None:
    if not value:
        return None
    data = json.loads(value)
    return Schedule(
        **{name: from_text(data.get(name)) for name in SCHEDULE_DATES},
        visit_address=data.get("visit_address", ""),
        renewable=data.get("renewable"),
        subcontracting=data.get("subcontracting"),
    )


class SqliteTenderRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(SCHEMA)
        self._connection.executescript(CHANGES_SCHEMA)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        columns = {row[1] for row in self._connection.execute("PRAGMA table_info(tenders)")}
        if "commune" not in columns:
            self._connection.execute(
                "ALTER TABLE tenders ADD COLUMN commune TEXT NOT NULL DEFAULT ''"
            )
        if "schedule" not in columns:
            self._connection.execute("ALTER TABLE tenders ADD COLUMN schedule TEXT")
        if "kind" not in columns:
            self._connection.execute(
                "ALTER TABLE tenders ADD COLUMN kind TEXT NOT NULL DEFAULT 'tender'"
            )

    def known_codes(self) -> frozenset[str]:
        with self._lock:
            rows = self._connection.execute("SELECT code FROM tenders").fetchall()
        return frozenset(code for (code,) in rows)

    def save(self, detail: TenderDetail) -> None:
        with self._lock, self._connection:
            self._record_changes(detail)
            self._connection.execute("DELETE FROM tenders WHERE code = ?", (detail.code,))
            self._connection.execute(
                "INSERT INTO tenders (code, name, description, status, currency, estimated_amount,"
                " published_at, closes_at, agency_code, agency_name, unit_name, region, commune,"
                " kind, schedule) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    detail.code,
                    detail.name,
                    detail.description,
                    detail.status,
                    detail.currency,
                    detail.estimated_amount,
                    to_text(detail.published_at),
                    to_text(detail.closes_at),
                    detail.buyer.agency_code,
                    detail.buyer.agency_name,
                    detail.buyer.unit_name,
                    detail.buyer.region,
                    detail.buyer.commune,
                    detail.kind,
                    schedule_to_text(detail.schedule),
                ),
            )
            self._connection.executemany(
                "INSERT INTO tender_items VALUES (?, ?, ?, ?, ?)",
                [
                    (detail.code, item.product_code, item.category, item.name, item.quantity)
                    for item in detail.items
                ],
            )

    def _record_changes(self, detail: TenderDetail) -> None:
        row = self._connection.execute(
            "SELECT status, estimated_amount, closes_at FROM tenders WHERE code = ?",
            (detail.code,),
        ).fetchone()
        if row is None:
            return
        previous = replace(
            detail, status=row[0], estimated_amount=row[1], closes_at=from_text(row[2])
        )
        for change in detect_changes(previous, detail, datetime.now()):
            self._connection.execute(
                "INSERT INTO tender_changes (tender_code, field, before, after, seen_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    change.tender_code,
                    change.field,
                    change.before,
                    change.after,
                    change.seen_at.isoformat(),
                ),
            )

    def codes_missing_schedule(self, at: datetime) -> frozenset[str]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT code FROM tenders WHERE kind = 'tender' AND schedule IS NULL"
                " AND (closes_at IS NULL OR closes_at >= ?)",
                (at.isoformat(),),
            ).fetchall()
        return frozenset(code for (code,) in rows)

    def codes_missing_commune(self) -> frozenset[str]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT code FROM tenders WHERE commune = ''"
            ).fetchall()
        return frozenset(code for (code,) in rows)

    def commune_counts(self) -> Sequence[tuple[str, str, int]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT commune, region, COUNT(*) FROM tenders WHERE commune <> ''"
                " GROUP BY commune, region"
            ).fetchall()
        return [(commune, region, count) for commune, region, count in rows]

    def agency_counts(self) -> Sequence[tuple[str, str, int]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT agency_code, MAX(agency_name), COUNT(*) FROM tenders GROUP BY agency_code"
            ).fetchall()
        return [(code, name, count) for code, name, count in rows]

    def get(self, code: str) -> TenderDetail | None:
        found = self._load("WHERE code = ?", (code,))
        return found[0] if found else None

    def list_all(self) -> Sequence[TenderDetail]:
        return self._load("", ())

    def list_open(self, at: datetime) -> Sequence[TenderDetail]:
        return self._load("WHERE closes_at IS NULL OR closes_at >= ?", (at.isoformat(),))

    def list_void_closed(self, since: datetime, until: datetime) -> Sequence[TenderDetail]:
        return self._load(
            "WHERE closes_at >= ? AND closes_at < ?"
            " AND (lower(status) LIKE 'desierta%' OR lower(status) LIKE 'revocada%')",
            (since.isoformat(), until.isoformat()),
        )

    def _load(self, where: str, params: tuple[str, ...]) -> Sequence[TenderDetail]:
        with self._lock:
            item_rows = self._connection.execute(
                "SELECT tender_code, product_code, category, name, quantity FROM tender_items"
                f" WHERE tender_code IN (SELECT code FROM tenders {where})",
                params,
            ).fetchall()
            rows = self._connection.execute(
                "SELECT code, name, description, status, currency, estimated_amount, published_at,"
                " closes_at, agency_code, agency_name, unit_name, region, commune, kind, schedule"
                f" FROM tenders {where} ORDER BY closes_at, code",
                params,
            ).fetchall()
        items: dict[str, list[TenderItem]] = defaultdict(list)
        for code, product_code, category, name, quantity in item_rows:
            items[code].append(TenderItem(product_code, category, name, quantity))
        return [
            TenderDetail(
                code=code,
                name=name,
                description=description,
                status=status,
                currency=currency,
                estimated_amount=amount,
                published_at=from_text(published_at),
                closes_at=from_text(closes_at),
                buyer=Buyer(agency_code, agency_name, unit_name, region, commune),
                items=tuple(items[code]),
                kind=kind,
                schedule=schedule_from_text(schedule),
            )
            for (
                code,
                name,
                description,
                status,
                currency,
                amount,
                published_at,
                closes_at,
                agency_code,
                agency_name,
                unit_name,
                region,
                commune,
                kind,
                schedule,
            ) in rows
        ]
