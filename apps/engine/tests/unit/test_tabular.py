import io
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

import pytest

from scout.adapters.tabular.csv_codec import (
    CsvFormatError,
    read_follows_csv,
    read_watchlist_csv,
    write_csv,
)
from scout.adapters.tabular.xlsx_writer import write_xlsx
from scout.domain.follow import Follow, FollowStatus
from scout.domain.matching import Match
from scout.domain.tabular import (
    MAX_IMPORT_ROWS,
    Table,
    follows_template_table,
    neutralize_cell,
    parse_follow_status,
    radar_table,
    saved_table,
    watchlist_table,
    watchlist_template_table,
)
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.domain.tracking import Tracking
from scout.domain.watchlist import WatchedSupplier

NOW = datetime(2026, 12, 19, 12, 0)


def _detail(code: str, name: str = "Buses") -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer("10", "Hospital", "U", "RM", "Santiago"),
        currency="CLP",
        estimated_amount=1500000.0,
        closes_at=datetime(2027, 1, 10, 15, 0),
    )


def test_neutralize_cell_prefixes_formula_characters() -> None:
    assert neutralize_cell("=SUM(A1)") == "'=SUM(A1)"
    assert neutralize_cell("+1234") == "'+1234"
    assert neutralize_cell("-50") == "'-50"
    assert neutralize_cell("@cmd") == "'@cmd"
    assert neutralize_cell("Normal text") == "Normal text"
    assert neutralize_cell("") == ""


def test_parse_follow_status_accepts_english_and_spanish_labels() -> None:
    assert parse_follow_status("saved") is FollowStatus.SAVED
    assert parse_follow_status("Por revisar") is FollowStatus.SAVED
    assert parse_follow_status("Pendiente de postular") is FollowStatus.PENDING
    assert parse_follow_status("Postulé") is FollowStatus.APPLIED
    assert parse_follow_status("Adjudicada") is FollowStatus.WON
    assert parse_follow_status("No ganada") is FollowStatus.LOST
    assert parse_follow_status("Descartada") is FollowStatus.DISCARDED
    assert parse_follow_status("unknown") is None


def test_saved_radar_watchlist_and_template_tables() -> None:
    detail = _detail("t1")
    follow = Follow("t1", FollowStatus.LOST, NOW)
    track = Tracking("t1", note="Faltó anexo", my_offer=1200000.0, loss_reason="document")
    saved = saved_table([(follow, detail, track)])
    assert saved.headers[0] == "code"
    assert saved.rows[0] == (
        "t1",
        "Buses",
        "Hospital",
        "RM",
        "lost",
        "2027-01-10T15:00:00",
        1500000.0,
        "CLP",
        1200000.0,
        "document",
        "Faltó anexo",
    )

    matches = [Match(_detail(f"t{i}"), ("buses",), 1, "name") for i in range(5)]
    radar = radar_table(matches, limit=3)
    assert len(radar.rows) == 3
    assert radar.rows[0][-1] == "buses"

    wl = watchlist_table([WatchedSupplier("76123456-7", "ACME", NOW)])
    assert wl.rows == (("76123456-7", "ACME", NOW.isoformat()),)

    assert len(follows_template_table().rows) == 6
    assert len(watchlist_template_table().rows) == 2


def test_write_csv_adds_bom_delimiter_and_neutralizes_formulas() -> None:
    table = Table(
        headers=("code", "name", "amount"),
        rows=(("t1", "=HYPERLINK(1)", 1500.0), ("t2", "Normal", 12.5)),
    )
    comma_bytes = write_csv(table, delimiter="comma")
    assert comma_bytes.startswith(b"\xef\xbb\xbf")
    text = comma_bytes.decode("utf-8-sig")
    lines = text.splitlines()
    assert lines[0] == "code,name,amount"
    assert lines[1] == "t1,'=HYPERLINK(1),1500"
    assert lines[2] == "t2,Normal,12.5"

    semi_bytes = write_csv(table, delimiter="semicolon")
    assert semi_bytes.decode("utf-8-sig").splitlines()[0] == "code;name;amount"


def test_write_xlsx_produces_valid_ooxml_with_inline_strings_and_numbers() -> None:
    table = Table(
        headers=("code", "name", "amount"),
        rows=(("t1", "=cmd & <ok>\x01", 2500.0), ("t2", None, 12.5)),
        sheet_name="Mi lista",
    )
    raw = write_xlsx(table)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = set(archive.namelist())
        assert {
            "[Content_Types].xml",
            "_rels/.rels",
            "xl/workbook.xml",
            "xl/_rels/workbook.xml.rels",
            "xl/worksheets/sheet1.xml",
        }.issubset(names)
        sheet_root = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        rows = sheet_root.findall(".//s:sheetData/s:row", ns)
        assert len(rows) == 3
        cell_texts = [
            (c.attrib["r"], c.attrib.get("t"), "".join(c.itertext()))
            for c in rows[1].findall("s:c", ns)
        ]
        assert cell_texts == [
            ("A2", "inlineStr", "t1"),
            ("B2", "inlineStr", "'=cmd & <ok>"),
            ("C2", None, "2500"),
        ]


def test_read_follows_csv_supports_spanish_headers_and_semicolon() -> None:
    raw = "Código;Estado;Notas\r\nt1;Postulé;Listo\r\n".encode("utf-8-sig")
    rows = read_follows_csv(raw)
    assert len(rows) == 1
    assert rows[0].row == 2
    assert rows[0].code == "t1"
    assert rows[0].status == "Postulé"
    assert rows[0].notes == "Listo"


def test_read_watchlist_csv_supports_rut_and_nombre() -> None:
    raw = b"RUT,Nombre\n76123456-7,Comercial Sur\n"
    rows = read_watchlist_csv(raw)
    assert len(rows) == 1
    assert rows[0].supplier_code == "76123456-7"
    assert rows[0].supplier_name == "Comercial Sur"


def test_csv_readers_reject_bad_inputs() -> None:
    with pytest.raises(CsvFormatError):
        read_follows_csv(b"")
    with pytest.raises(CsvFormatError):
        read_follows_csv(b"\xff\xfe")
    with pytest.raises(CsvFormatError):
        read_follows_csv(b"name,status\nt1,saved\n")
    with pytest.raises(CsvFormatError):
        read_watchlist_csv(b"nombre\nAcme\n")

    too_many = "code,status\n" + "".join(f"t{i},saved\n" for i in range(MAX_IMPORT_ROWS + 1))
    with pytest.raises(CsvFormatError):
        read_follows_csv(too_many.encode("utf-8"))


@pytest.mark.parametrize("lang", ["es", "en"])
def test_follows_template_covers_every_status(lang: str) -> None:
    from scout.domain.tabular import parse_follow_status

    table = follows_template_table(lang)  # type: ignore[arg-type]
    parsed = {parse_follow_status(row[1]) for row in table.rows}

    assert parsed == set(FollowStatus)


@pytest.mark.parametrize("word", ["Coticé", "cotizada", "Quoted"])
def test_quote_words_read_as_applied(word: str) -> None:
    assert parse_follow_status(word) is FollowStatus.APPLIED
