import io
import re
import zipfile
from xml.etree import ElementTree

from scout.domain.tabular import MAX_IMPORT_ROWS

MAX_XLSX_PART_BYTES = 20 * 1024 * 1024
MAX_XLSX_SHEETS = 10

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "p": "http://schemas.openxmlformats.org/package/2006/relationships",
}
_REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_CELL_REF = re.compile(r"([A-Z]+)(\d+)")


class XlsxFormatError(ValueError):
    """The uploaded workbook cannot be read."""


def is_xlsx(raw: bytes) -> bool:
    return raw[:4] == b"PK\x03\x04"


def _parse(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    try:
        info = archive.getinfo(name)
    except KeyError as error:
        raise XlsxFormatError(f"Missing part {name}") from error
    if info.file_size > MAX_XLSX_PART_BYTES:
        raise XlsxFormatError("Workbook part is too large")
    data = archive.read(name)
    head = data[:2048].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in data.upper():
        raise XlsxFormatError("Unsupported workbook content")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise XlsxFormatError("Workbook is not valid XML") from error


def _column_index(letters: str) -> int:
    index = 0
    for char in letters:
        index = index * 26 + (ord(char) - 64)
    return index - 1


def _text_of(node: ElementTree.Element | None) -> str:
    if node is None:
        return ""
    return "".join(piece.text or "" for piece in node.iter(f"{{{_NS['m']}}}t"))


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = _parse(archive, "xl/sharedStrings.xml")
    return [_text_of(item) for item in root.findall("m:si", _NS)]


def _number_text(raw: str) -> str:
    try:
        value = float(raw)
    except ValueError:
        return raw
    return str(int(value)) if value.is_integer() else raw


def _sheet_rows(root: ElementTree.Element, strings: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in root.iter(f"{{{_NS['m']}}}row"):
        cells: dict[int, str] = {}
        for position, cell in enumerate(row.findall("m:c", _NS)):
            match = _CELL_REF.fullmatch(cell.get("r") or "")
            column = _column_index(match.group(1)) if match else position
            kind = cell.get("t")
            if kind == "inlineStr":
                text = _text_of(cell.find("m:is", _NS))
            else:
                value = cell.find("m:v", _NS)
                raw = value.text if value is not None and value.text else ""
                if kind == "s":
                    text = strings[int(raw)] if raw.isdigit() and int(raw) < len(strings) else ""
                elif kind in ("str", "b", "e"):
                    text = raw
                else:
                    text = _number_text(raw)
            cells[column] = text
        if not cells:
            rows.append([])
            continue
        rows.append([cells.get(index, "") for index in range(max(cells) + 1)])
        if len(rows) > MAX_IMPORT_ROWS + 1:
            raise XlsxFormatError(f"Sheet exceeds the {MAX_IMPORT_ROWS} row limit")
    return rows


def read_xlsx(raw: bytes) -> list[tuple[str, list[list[str]]]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as error:
        raise XlsxFormatError("Not a valid Excel file") from error
    with archive:
        workbook = _parse(archive, "xl/workbook.xml")
        rels = _parse(archive, "xl/_rels/workbook.xml.rels")
        targets = {
            rel.get("Id"): rel.get("Target") or "" for rel in rels.findall("p:Relationship", _NS)
        }
        strings = _shared_strings(archive)
        sheets: list[tuple[str, list[list[str]]]] = []
        for sheet in workbook.findall("m:sheets/m:sheet", _NS)[:MAX_XLSX_SHEETS]:
            target = targets.get(sheet.get(_REL_ID))
            if not target:
                continue
            path = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            sheets.append((sheet.get("name") or "", _sheet_rows(_parse(archive, path), strings)))
        return sheets
