from collections.abc import Sequence
from dataclasses import dataclass

from scout.domain.follow import Follow, FollowStatus
from scout.domain.matching import Match
from scout.domain.tender_detail import TenderDetail
from scout.domain.text import normalize
from scout.domain.tracking import Tracking
from scout.domain.watchlist import WatchedSupplier

type CellValue = str | int | float | None

FORMULA_PREFIXES = ("=", "+", "-", "@")
MAX_RADAR_EXPORT_ROWS = 5000
MAX_IMPORT_BYTES = 1024 * 1024
MAX_IMPORT_ROWS = 2000

SAVED_HEADERS = (
    "code",
    "name",
    "agency",
    "region",
    "status_in_scout",
    "closes_at",
    "estimated_amount",
    "currency",
    "my_offer",
    "loss_reason",
    "notes",
)

RADAR_HEADERS = (
    "code",
    "name",
    "agency",
    "region",
    "commune",
    "closes_at",
    "estimated_amount",
    "currency",
    "matched_keywords",
)

WATCHLIST_HEADERS = ("supplier_code", "supplier_name", "added_at")

STATUS_ALIASES: dict[str, FollowStatus] = {
    "saved": FollowStatus.SAVED,
    "por revisar": FollowStatus.SAVED,
    "guardada": FollowStatus.SAVED,
    "guardado": FollowStatus.SAVED,
    "pending": FollowStatus.PENDING,
    "pendiente de postular": FollowStatus.PENDING,
    "pendiente": FollowStatus.PENDING,
    "applied": FollowStatus.APPLIED,
    "postule": FollowStatus.APPLIED,
    "postulada": FollowStatus.APPLIED,
    "postulado": FollowStatus.APPLIED,
    "won": FollowStatus.WON,
    "adjudicada": FollowStatus.WON,
    "adjudicado": FollowStatus.WON,
    "ganada": FollowStatus.WON,
    "ganado": FollowStatus.WON,
    "lost": FollowStatus.LOST,
    "no ganada": FollowStatus.LOST,
    "no ganado": FollowStatus.LOST,
    "perdida": FollowStatus.LOST,
    "perdido": FollowStatus.LOST,
    "discarded": FollowStatus.DISCARDED,
    "descartada": FollowStatus.DISCARDED,
    "descartado": FollowStatus.DISCARDED,
}


@dataclass(frozen=True)
class Table:
    headers: tuple[str, ...]
    rows: tuple[tuple[CellValue, ...], ...]
    sheet_name: str = "Scout"


@dataclass(frozen=True)
class SkippedRow:
    row: int
    reason: str


@dataclass(frozen=True)
class ImportReport:
    rows: int
    will_add: int
    will_update: int
    skipped: tuple[SkippedRow, ...]


@dataclass(frozen=True)
class FollowImportRow:
    row: int
    code: str
    status: str | None
    notes: str | None


@dataclass(frozen=True)
class WatchlistImportRow:
    row: int
    supplier_code: str
    supplier_name: str | None


def neutralize_cell(value: str) -> str:
    if value and value[0] in FORMULA_PREFIXES:
        return "'" + value
    return value


def parse_follow_status(raw: str) -> FollowStatus | None:
    return STATUS_ALIASES.get(normalize(raw))


def saved_table(entries: Sequence[tuple[Follow, TenderDetail, Tracking]]) -> Table:
    rows = tuple(
        (
            tender.code,
            tender.name,
            tender.buyer.agency_name,
            tender.buyer.region,
            follow.status.value,
            tender.closes_at.isoformat() if tender.closes_at else "",
            tender.estimated_amount,
            tender.currency,
            track.my_offer,
            track.loss_reason,
            track.note,
        )
        for follow, tender, track in entries
    )
    return Table(headers=SAVED_HEADERS, rows=rows, sheet_name="Mi lista")


def radar_table(matches: Sequence[Match], limit: int = MAX_RADAR_EXPORT_ROWS) -> Table:
    rows = tuple(
        (
            found.tender.code,
            found.tender.name,
            found.tender.buyer.agency_name,
            found.tender.buyer.region,
            found.tender.buyer.commune,
            found.tender.closes_at.isoformat() if found.tender.closes_at else "",
            found.tender.estimated_amount,
            found.tender.currency,
            ", ".join(found.keywords),
        )
        for found in matches[:limit]
    )
    return Table(headers=RADAR_HEADERS, rows=rows, sheet_name="Radar")


def watchlist_table(suppliers: Sequence[WatchedSupplier]) -> Table:
    rows = tuple(
        (
            supplier.supplier_code,
            supplier.supplier_name,
            supplier.added_at.isoformat(),
        )
        for supplier in suppliers
    )
    return Table(headers=WATCHLIST_HEADERS, rows=rows, sheet_name="Competidores")


def follows_template_table() -> Table:
    return Table(
        headers=("code", "status", "notes"),
        rows=(
            ("1234-56-LE26", "saved", "Revisar bases técnicas"),
            ("1234-78-LP26", "applied", "Oferta enviada"),
        ),
        sheet_name="Mi lista",
    )


def watchlist_template_table() -> Table:
    return Table(
        headers=("supplier_code", "supplier_name"),
        rows=(
            ("76123456-7", "Comercial Ejemplo SpA"),
            ("77654321-K", "Servicios del Sur Ltda"),
        ),
        sheet_name="Competidores",
    )
