import sqlite3
import threading
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from scout.domain.agency_profile import AgencyAwardSummary, rubro_product_ranges
from scout.domain.award import AgencyTotal, Award, AwardLine, SupplierTotal
from scout.domain.price_benchmark import UnitPriceSample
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
CREATE TABLE IF NOT EXISTS award_lines (
    tender_code TEXT NOT NULL,
    supplier_code TEXT NOT NULL,
    product_code INTEGER NOT NULL,
    unit TEXT NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    currency TEXT NOT NULL,
    awarded_on TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS award_lines_by_tender ON award_lines(tender_code);
CREATE INDEX IF NOT EXISTS award_lines_by_product ON award_lines(product_code, unit, awarded_on);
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

    def replace_award_lines(self, lines: Sequence[AwardLine]) -> None:
        codes = sorted({line.tender_code for line in lines})
        with self._lock, self._connection:
            self._connection.executemany(
                "DELETE FROM award_lines WHERE tender_code = ?", [(c,) for c in codes]
            )
            self._connection.executemany(
                "INSERT INTO award_lines VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        line.tender_code,
                        line.supplier_code,
                        line.product_code,
                        line.unit,
                        line.quantity,
                        line.unit_price,
                        line.currency,
                        line.awarded_on.isoformat(),
                    )
                    for line in lines
                ],
            )

    def unit_prices(self, product_code: int, since: date) -> Sequence[UnitPriceSample]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code, unit, unit_price FROM award_lines"
                " WHERE product_code = ? AND currency = ? AND awarded_on >= ?",
                (product_code, PESOS, since.isoformat()),
            ).fetchall()
        return [UnitPriceSample(*row) for row in rows]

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

    def _has_tender_items_table(self) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tender_items'"
        ).fetchone()
        return row is not None

    def agency_summary(
        self,
        agency_code: str,
        rubro_codes: Sequence[str] = (),
        top_limit: int = 5,
    ) -> AgencyAwardSummary | None:
        ranges = rubro_product_ranges(rubro_codes) if rubro_codes else ()
        rubro_clause = ""
        rubro_params: list[int] = []
        if ranges:
            conditions = " OR ".join("ti.product_code BETWEEN ? AND ?" for _ in ranges)
            rubro_clause = (
                " AND EXISTS (SELECT 1 FROM tender_items ti"
                f" WHERE ti.tender_code = a.tender_code AND ({conditions}))"
            )
            for low, high in ranges:
                rubro_params.extend((low, high))

        with self._lock:
            if ranges and not self._has_tender_items_table():
                return None
            totals = self._connection.execute(
                "SELECT MAX(a.agency_name), COUNT(DISTINCT a.tender_code),"
                " COALESCE(SUM(CASE WHEN a.currency = ? THEN a.amount ELSE 0.0 END), 0.0),"
                " COUNT(DISTINCT a.supplier_code)"
                f" FROM awards a WHERE a.agency_code = ?{rubro_clause}",
                [PESOS, agency_code, *rubro_params],
            ).fetchone()
            if totals is None or totals[1] == 0:
                return None
            agency_name, award_count, total_amount, supplier_count = totals
            top_rows = self._connection.execute(
                "SELECT a.supplier_code, MAX(a.supplier_name),"
                " COALESCE(SUM(CASE WHEN a.currency = ? THEN a.amount ELSE 0.0 END), 0.0),"
                " COUNT(DISTINCT a.tender_code)"
                f" FROM awards a WHERE a.agency_code = ?{rubro_clause}"
                " GROUP BY a.supplier_code"
                " ORDER BY COUNT(DISTINCT a.tender_code) DESC,"
                " SUM(CASE WHEN a.currency = ? THEN a.amount ELSE 0.0 END) DESC,"
                " a.supplier_code ASC"
                " LIMIT ?",
                [PESOS, agency_code, *rubro_params, PESOS, top_limit],
            ).fetchall()

        return AgencyAwardSummary(
            agency_code=agency_code,
            agency_name=agency_name,
            awards=award_count,
            total_amount=total_amount,
            suppliers=supplier_count,
            top_suppliers=tuple(SupplierTotal(*row) for row in top_rows),
        )

    def supplier_name(self, supplier_code: str) -> str | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT MAX(supplier_name) FROM awards WHERE supplier_code = ?",
                (supplier_code,),
            ).fetchone()
        return str(row[0]) if row and row[0] is not None else None

    def for_suppliers(self, supplier_codes: Sequence[str]) -> Sequence[Award]:
        codes = list(dict.fromkeys(supplier_codes))
        if not codes:
            return []
        placeholders = ", ".join("?" for _ in codes)
        with self._lock:
            rows = self._connection.execute(
                "SELECT tender_code, supplier_code, supplier_name, agency_code, agency_name,"
                f" amount, currency FROM awards WHERE supplier_code IN ({placeholders})",
                codes,
            ).fetchall()
        return [Award(*row) for row in rows]
