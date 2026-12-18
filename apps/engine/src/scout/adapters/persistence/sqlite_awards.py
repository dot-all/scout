import sqlite3
import threading
from collections.abc import Sequence
from pathlib import Path

from scout.domain.award import AgencyTotal, Award, SupplierTotal
from scout.domain.text import normalize

PESOS = "CLP"

SCHEMA = """
CREATE TABLE IF NOT EXISTS awards (
    tender_code TEXT NOT NULL,
    supplier_code TEXT NOT NULL,
    supplier_name TEXT NOT NULL,
    agency_code TEXT NOT NULL,
    agency_name TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    PRIMARY KEY (tender_code, supplier_code)
);
CREATE INDEX IF NOT EXISTS awards_by_agency ON awards(agency_code);
CREATE INDEX IF NOT EXISTS awards_by_supplier ON awards(supplier_code);
"""


class SqliteAwardRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def replace_awards(self, awards: Sequence[Award]) -> None:
        codes = sorted({award.tender_code for award in awards})
        with self._lock, self._connection:
            self._connection.executemany(
                "DELETE FROM awards WHERE tender_code = ?", [(c,) for c in codes]
            )
            self._connection.executemany(
                "INSERT INTO awards VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        a.tender_code,
                        a.supplier_code,
                        a.supplier_name,
                        a.agency_code,
                        a.agency_name,
                        a.amount,
                        a.currency,
                    )
                    for a in awards
                ],
            )

    def for_tender(self, tender_code: str) -> Sequence[Award]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code, supplier_code, supplier_name, agency_code, agency_name,"
                " amount, currency FROM awards WHERE tender_code = ? ORDER BY amount DESC",
                (tender_code,),
            ).fetchall()
        return [Award(*row) for row in rows]

    def top_suppliers(self, agency_code: str, limit: int) -> Sequence[SupplierTotal]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT supplier_code, MAX(supplier_name), SUM(amount), COUNT(*) FROM awards"
                " WHERE agency_code = ? AND currency = ? GROUP BY supplier_code"
                " ORDER BY SUM(amount) DESC LIMIT ?",
                (agency_code, PESOS, limit),
            ).fetchall()
        return [SupplierTotal(*row) for row in rows]

    def top_agencies(self, supplier_code: str, limit: int) -> Sequence[AgencyTotal]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT agency_code, MAX(agency_name), SUM(amount), COUNT(*) FROM awards"
                " WHERE supplier_code = ? AND currency = ? GROUP BY agency_code"
                " ORDER BY SUM(amount) DESC LIMIT ?",
                (supplier_code, PESOS, limit),
            ).fetchall()
        return [AgencyTotal(*row) for row in rows]

    def find_suppliers(self, query: str, limit: int) -> Sequence[SupplierTotal]:
        words = normalize(query).split()
        if not words:
            return []
        with self._lock:
            rows = self._connection.execute(
                "SELECT supplier_code, MAX(supplier_name), SUM(amount), COUNT(*) FROM awards"
                " WHERE currency = ? GROUP BY supplier_code",
                (PESOS,),
            ).fetchall()
        found = [SupplierTotal(*row) for row in rows if all(w in normalize(row[1]) for w in words)]
        return sorted(found, key=lambda total: -total.amount)[:limit]
