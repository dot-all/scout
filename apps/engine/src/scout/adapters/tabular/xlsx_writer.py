import io
import math
import re
import zipfile
from collections.abc import Sequence
from xml.sax.saxutils import escape

from scout.domain.tabular import CellValue, Table, neutralize_cell

_INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _content_types(count: int) -> str:
    sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{index}.xml"'
        ' ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for index in range(1, count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels"'
        ' ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml"'
        ' ContentType="application/vnd.openxmlformats-officedocument'
        '.spreadsheetml.sheet.main+xml"/>'
        f"{sheets}</Types>"
    )


_ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1"'
    ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"'
    ' Target="xl/workbook.xml"/>'
    "</Relationships>"
)


def _workbook_rels(count: int) -> str:
    items = "".join(
        f'<Relationship Id="rId{index}"'
        ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"'
        f' Target="worksheets/sheet{index}.xml"/>'
        for index in range(1, count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{items}</Relationships>"
    )


def _column_letter(index: int) -> str:
    letters: list[str] = []
    current = index
    while current > 0:
        current, remainder = divmod(current - 1, 26)
        letters.append(chr(65 + remainder))
    return "".join(reversed(letters))


def _xml_text(value: str) -> str:
    cleaned = _INVALID_XML_CHARS.sub("", value)
    return escape(cleaned)


def _safe_sheet_name(name: str) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", " ", name).strip()
    return (cleaned or "Scout")[:31]


def _render_cell(ref: str, value: CellValue) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        text = _xml_text(str(value))
        return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'
    if isinstance(value, (int, float)) and math.isfinite(value):
        rendered = (
            str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
        )
        return f'<c r="{ref}"><v>{rendered}</v></c>'
    text = _xml_text(neutralize_cell(str(value)))
    if not text:
        return ""
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def _render_row(row_index: int, values: tuple[CellValue, ...]) -> str:
    cells = "".join(
        _render_cell(f"{_column_letter(col_index)}{row_index}", value)
        for col_index, value in enumerate(values, start=1)
    )
    return f'<row r="{row_index}">{cells}</row>'


def _render_sheet(table: Table) -> str:
    all_rows: list[tuple[CellValue, ...]] = [table.headers, *table.rows]
    body = "".join(_render_row(idx, row) for idx, row in enumerate(all_rows, start=1))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{body}</sheetData>"
        "</worksheet>"
    )


def _render_workbook(names: Sequence[str]) -> str:
    sheets = "".join(
        f'<sheet name="{escape(_safe_sheet_name(name), {chr(34): "&quot;"})}"'
        f' sheetId="{index}" r:id="rId{index}"/>'
        for index, name in enumerate(names, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheets}</sheets>"
        "</workbook>"
    )


def write_xlsx_workbook(tables: Sequence[Table]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types(len(tables)))
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("xl/workbook.xml", _render_workbook([t.sheet_name for t in tables]))
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_rels(len(tables)))
        for index, table in enumerate(tables, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _render_sheet(table))
    return buffer.getvalue()


def write_xlsx(table: Table) -> bytes:
    return write_xlsx_workbook([table])
