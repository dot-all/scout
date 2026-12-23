from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from scout.domain.follow import Follow, FollowStatus
from scout.domain.matching import Match
from scout.domain.tender_detail import TenderDetail
from scout.domain.text import normalize
from scout.domain.tracking import Tracking
from scout.domain.watchlist import WatchedSupplier

type CellValue = str | int | float | None
type Language = Literal["es", "en"]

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

HEADERS_ES: dict[str, str] = {
    "code": "Código",
    "name": "Nombre",
    "agency": "Organismo",
    "region": "Región",
    "commune": "Comuna",
    "status": "Estado",
    "status_in_scout": "Estado en Scout",
    "closes_at": "Cierra",
    "estimated_amount": "Monto estimado",
    "currency": "Moneda",
    "my_offer": "Mi oferta",
    "loss_reason": "Motivo de pérdida",
    "notes": "Notas",
    "matched_keywords": "Palabras que calzan",
    "supplier_code": "RUT",
    "supplier_name": "Nombre",
    "added_at": "Agregado el",
}

STATUS_LABELS_ES: dict[FollowStatus, str] = {
    FollowStatus.SAVED: "Por revisar",
    FollowStatus.PENDING: "Pendiente de postular",
    FollowStatus.APPLIED: "Postulé",
    FollowStatus.WON: "Adjudicada",
    FollowStatus.LOST: "No ganada",
    FollowStatus.DISCARDED: "Descartada",
}

SHEET_NAMES: dict[str, tuple[str, str]] = {
    "saved": ("Mi lista", "My list"),
    "radar": ("Oportunidades", "Opportunities"),
    "watchlist": ("Competidores", "Competitors"),
}


def _headers(keys: tuple[str, ...], lang: Language) -> tuple[str, ...]:
    return tuple(HEADERS_ES[key] for key in keys) if lang == "es" else keys


def _sheet(kind: str, lang: Language) -> str:
    return SHEET_NAMES[kind][0 if lang == "es" else 1]


STATUS_ALIASES: dict[str, FollowStatus] = {
    "saved": FollowStatus.SAVED,
    "por revisar": FollowStatus.SAVED,
    "guardada": FollowStatus.SAVED,
    "guardado": FollowStatus.SAVED,
    "pending": FollowStatus.PENDING,
    "pendiente de postular": FollowStatus.PENDING,
    "pendiente": FollowStatus.PENDING,
    "pendiente de cotizar": FollowStatus.PENDING,
    "applied": FollowStatus.APPLIED,
    "postule": FollowStatus.APPLIED,
    "postulada": FollowStatus.APPLIED,
    "postulado": FollowStatus.APPLIED,
    "cotice": FollowStatus.APPLIED,
    "cotizada": FollowStatus.APPLIED,
    "cotizado": FollowStatus.APPLIED,
    "quoted": FollowStatus.APPLIED,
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


def saved_table(
    entries: Sequence[tuple[Follow, TenderDetail, Tracking]], lang: Language = "en"
) -> Table:
    rows = tuple(
        (
            tender.code,
            tender.name,
            tender.buyer.agency_name,
            tender.buyer.region,
            STATUS_LABELS_ES[follow.status] if lang == "es" else follow.status.value,
            tender.closes_at.isoformat() if tender.closes_at else "",
            tender.estimated_amount,
            tender.currency,
            track.my_offer,
            track.loss_reason,
            track.note,
        )
        for follow, tender, track in entries
    )
    return Table(headers=_headers(SAVED_HEADERS, lang), rows=rows, sheet_name=_sheet("saved", lang))


def radar_table(
    matches: Sequence[Match], limit: int = MAX_RADAR_EXPORT_ROWS, lang: Language = "en"
) -> Table:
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
    return Table(headers=_headers(RADAR_HEADERS, lang), rows=rows, sheet_name=_sheet("radar", lang))


def watchlist_table(suppliers: Sequence[WatchedSupplier], lang: Language = "en") -> Table:
    rows = tuple(
        (
            supplier.supplier_code,
            supplier.supplier_name,
            supplier.added_at.isoformat(),
        )
        for supplier in suppliers
    )
    return Table(
        headers=_headers(WATCHLIST_HEADERS, lang), rows=rows, sheet_name=_sheet("watchlist", lang)
    )


FOLLOW_TEMPLATE_NOTES = (
    ("Revisar bases técnicas", "Review technical terms"),
    ("Falta la boleta de garantía", "Guarantee bond missing"),
    ("Oferta enviada", "Offer sent"),
    ("Ganamos por precio", "Won on price"),
    ("Perdimos por puntaje técnico", "Lost on technical score"),
    ("Fuera de nuestro rubro", "Outside our field"),
)
FOLLOW_TEMPLATE_STATUSES = (
    FollowStatus.SAVED,
    FollowStatus.PENDING,
    FollowStatus.APPLIED,
    FollowStatus.WON,
    FollowStatus.LOST,
    FollowStatus.DISCARDED,
)


def follows_template_table(lang: Language = "en") -> Table:
    es = lang == "es"
    rows = tuple(
        (
            f"1234-{50 + index}-LE26",
            STATUS_LABELS_ES[status] if es else status.value,
            notes[0] if es else notes[1],
        )
        for index, (status, notes) in enumerate(
            zip(FOLLOW_TEMPLATE_STATUSES, FOLLOW_TEMPLATE_NOTES, strict=True)
        )
    )
    return Table(
        headers=_headers(("code", "status", "notes"), lang),
        rows=rows,
        sheet_name=_sheet("saved", lang),
    )


def watchlist_template_table(lang: Language = "en") -> Table:
    return Table(
        headers=_headers(("supplier_code", "supplier_name"), lang),
        rows=(
            ("76123456-7", "Comercial Ejemplo SpA"),
            ("77654321-K", "Servicios del Sur Ltda"),
        ),
        sheet_name=_sheet("watchlist", lang),
    )
