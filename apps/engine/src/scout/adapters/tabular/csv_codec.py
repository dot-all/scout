import csv
import io
from typing import Literal

from scout.domain.tabular import (
    MAX_IMPORT_ROWS,
    CellValue,
    FollowImportRow,
    Table,
    WatchlistImportRow,
    neutralize_cell,
)
from scout.domain.text import normalize

DelimiterName = Literal["comma", "semicolon"]

FOLLOW_HEADER_ALIASES: dict[str, str] = {
    "code": "code",
    "codigo": "code",
    "status": "status",
    "status_in_scout": "status",
    "estado en scout": "status",
    "estado": "status",
    "notes": "notes",
    "note": "notes",
    "notas": "notes",
    "nota": "notes",
}

WATCHLIST_HEADER_ALIASES: dict[str, str] = {
    "supplier_code": "supplier_code",
    "rut": "supplier_code",
    "codigo": "supplier_code",
    "code": "supplier_code",
    "supplier_name": "supplier_name",
    "nombre": "supplier_name",
    "name": "supplier_name",
}


class CsvFormatError(ValueError):
    """The uploaded CSV cannot be parsed or is missing required headers."""


def _format_cell(value: CellValue) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return neutralize_cell(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def write_csv(table: Table, delimiter: DelimiterName = "comma") -> bytes:
    separator = ";" if delimiter == "semicolon" else ","
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=separator, lineterminator="\r\n")
    writer.writerow([neutralize_cell(header) for header in table.headers])
    for row in table.rows:
        writer.writerow([_format_cell(cell) for cell in row])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def detect_delimiter(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return ";" if line.count(";") > line.count(",") else ","
    return ","


def decode_csv(raw: bytes) -> tuple[list[str], list[tuple[int, list[str]]]]:
    if not raw or not raw.strip():
        raise CsvFormatError("Empty CSV file")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise CsvFormatError("CSV file must be UTF-8 encoded") from error
    delimiter = detect_delimiter(text)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        headers = next(reader)
    except StopIteration as error:
        raise CsvFormatError("Missing header row") from error
    if not any(cell.strip() for cell in headers):
        raise CsvFormatError("Missing header row")
    rows: list[tuple[int, list[str]]] = []
    for line_number, values in enumerate(reader, start=2):
        if not any(cell.strip() for cell in values):
            continue
        if len(rows) >= MAX_IMPORT_ROWS:
            raise CsvFormatError(f"CSV exceeds the {MAX_IMPORT_ROWS} row limit")
        rows.append((line_number, values))
    return headers, rows


def _map_columns(headers: list[str], aliases: dict[str, str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, raw_header in enumerate(headers):
        canonical = aliases.get(normalize(raw_header))
        if canonical is not None and canonical not in mapping:
            mapping[canonical] = index
    return mapping


def _cell(values: list[str], index: int | None) -> str | None:
    if index is None:
        return None
    if index >= len(values):
        return ""
    return values[index].strip()


Grid = tuple[list[str], list[tuple[int, list[str]]]]


def follows_from_grid(grid: Grid) -> list[FollowImportRow]:
    headers, rows = grid
    columns = _map_columns(headers, FOLLOW_HEADER_ALIASES)
    if "code" not in columns:
        raise CsvFormatError("Missing required column: code")
    code_col = columns["code"]
    status_col = columns.get("status")
    notes_col = columns.get("notes")
    return [
        FollowImportRow(
            row=line_number,
            code=_cell(values, code_col) or "",
            status=_cell(values, status_col),
            notes=_cell(values, notes_col),
        )
        for line_number, values in rows
    ]


def watchlist_from_grid(grid: Grid) -> list[WatchlistImportRow]:
    headers, rows = grid
    columns = _map_columns(headers, WATCHLIST_HEADER_ALIASES)
    if "supplier_code" not in columns:
        raise CsvFormatError("Missing required column: supplier_code")
    code_col = columns["supplier_code"]
    name_col = columns.get("supplier_name")
    return [
        WatchlistImportRow(
            row=line_number,
            supplier_code=_cell(values, code_col) or "",
            supplier_name=_cell(values, name_col),
        )
        for line_number, values in rows
    ]


def read_follows_csv(raw: bytes) -> list[FollowImportRow]:
    return follows_from_grid(decode_csv(raw))


def read_watchlist_csv(raw: bytes) -> list[WatchlistImportRow]:
    return watchlist_from_grid(decode_csv(raw))


def grid_from_rows(table: list[list[str]]) -> Grid:
    """Turn spreadsheet rows (first row = headers) into the same shape a CSV decodes to."""
    populated = [
        (number, row) for number, row in enumerate(table, start=1) if any(c.strip() for c in row)
    ]
    if not populated:
        raise CsvFormatError("Missing header row")
    (_, headers), *body = populated
    return headers, [(number, row) for number, row in body]


def detect_kind(headers: list[str]) -> Literal["follows", "watchlist"] | None:
    """Guess what a sheet holds from its column names.

    Only columns that belong to one kind decide; a bare "code" column means tenders.
    """
    names = {normalize(header) for header in headers}
    if names & {"supplier_code", "supplier_name", "rut"}:
        return "watchlist"
    if names & {"code", "codigo"}:
        return "follows"
    return None
