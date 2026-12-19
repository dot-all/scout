import io
import zipfile

import pytest

from scout.adapters.tabular.xlsx_reader import XlsxFormatError, is_xlsx, read_xlsx

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def workbook(sheet_xml: str, strings: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{MAIN}"'
            ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Hoja" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml", f'<worksheet xmlns="{MAIN}">{sheet_xml}</worksheet>'
        )
        if strings is not None:
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">{strings}</sst>')
    return buffer.getvalue()


def test_reads_shared_inline_and_numeric_cells_with_gaps() -> None:
    raw = workbook(
        "<sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c>'
        '<c r="C1" t="inlineStr"><is><t>notas</t></is></c></row>'
        '<row r="2"><c r="A2"><v>1234</v></c><c r="B2"><v>2.5</v></c></row>'
        "</sheetData>",
        "<si><t>codigo</t></si>",
    )

    assert is_xlsx(raw)
    assert read_xlsx(raw) == [("Hoja", [["codigo", "", "notas"], ["1234", "2.5"]])]


def test_rejects_entities_and_broken_files() -> None:
    with pytest.raises(XlsxFormatError):
        read_xlsx(b"PK\x03\x04nope")
    with pytest.raises(XlsxFormatError):
        read_xlsx(workbook('<!DOCTYPE s [<!ENTITY e "x">]><sheetData/>'))
