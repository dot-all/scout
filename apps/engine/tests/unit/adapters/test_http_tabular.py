import io
import zipfile
from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.domain.follow import FollowStatus
from scout.domain.tabular import MAX_IMPORT_BYTES, MAX_IMPORT_ROWS
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.domain.tracking import Tracking
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
    FakeWatchlistRepository,
)

NOW = datetime(2026, 12, 19, 12, 0)


def build_client() -> tuple[
    TestClient, FakeFollowRepository, FakeTrackingRepository, FakeWatchlistRepository
]:
    repo = FakeRepository()
    repo.save(
        TenderDetail(
            code="t1",
            name="=Buses Escolares",
            description="",
            status="Publicada",
            buyer=Buyer("10", "Municipalidad", "U", "RM", "Santiago"),
            currency="CLP",
            estimated_amount=2000000.0,
            closes_at=datetime(2027, 2, 1, 12, 0),
        )
    )
    repo.save(
        TenderDetail(
            code="t2",
            name="Colaciones",
            description="",
            status="Publicada",
            buyer=Buyer("20", "Hospital", "U", "Valparaíso", "Viña del Mar"),
            currency="CLP",
            estimated_amount=500000.0,
            closes_at=datetime(2027, 2, 5, 12, 0),
        )
    )
    follows = FakeFollowRepository()
    follows.set_status("t1", FollowStatus.APPLIED, NOW)
    tracking = FakeTrackingRepository()
    tracking.save(Tracking("t1", note="+urgente", my_offer=1800000.0), NOW)
    watchlist = FakeWatchlistRepository()
    watchlist.add("76123456-7", "ACME SpA", NOW)
    app = create_app(
        repo,
        FakeAwardRepository(),
        follows,
        tracking,
        now=lambda: NOW,
        watchlist=watchlist,
        insecure_no_auth=True,
    )
    return TestClient(app), follows, tracking, watchlist


def test_export_saved_csv_and_xlsx() -> None:
    client, _, _, _ = build_client()

    csv_resp = client.get("/export/saved.csv?delimiter=semicolon")
    assert csv_resp.status_code == 200
    assert "attachment" in csv_resp.headers["content-disposition"]
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    lines = csv_resp.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("code;name;agency;region;status_in_scout;")
    assert "'=Buses Escolares" in lines[1]
    assert "'+urgente" in lines[1]

    xlsx_resp = client.get("/export/saved.xlsx")
    assert xlsx_resp.status_code == 200
    assert "scout-saved.xlsx" in xlsx_resp.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(xlsx_resp.content)) as archive:
        assert "xl/worksheets/sheet1.xml" in archive.namelist()


def test_export_radar_applies_filters_and_exports_xlsx() -> None:
    client, _, _, _ = build_client()

    resp = client.get("/export/radar.csv", params={"keyword": "colaciones"})
    assert resp.status_code == 200
    lines = resp.content.decode("utf-8-sig").splitlines()
    assert len(lines) == 2
    assert lines[1].startswith("t2,Colaciones,")

    xlsx_resp = client.get("/export/radar.xlsx", params={"keyword": "colaciones"})
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"


def test_export_watchlist_csv_and_xlsx() -> None:
    client, _, _, _ = build_client()

    csv_resp = client.get("/export/watchlist.csv")
    assert csv_resp.status_code == 200
    lines = csv_resp.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "supplier_code,supplier_name,added_at"
    assert lines[1].startswith("76123456-7,ACME SpA,")

    xlsx_resp = client.get("/export/watchlist.xlsx")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"


def test_import_follows_preview_and_apply() -> None:
    client, follows, tracking, _ = build_client()
    body = "codigo;estado;notas\nt1;Adjudicada;Ganamos\nt2;Por revisar;Ver bases\nzzz;saved;x\n"

    preview = client.post("/import/follows", content=body.encode("utf-8"))
    assert preview.status_code == 200
    assert preview.json() == {
        "rows": 3,
        "will_add": 1,
        "will_update": 1,
        "skipped": [{"row": 4, "reason": "unknown tender"}],
    }
    assert "t2" not in follows.follows

    applied = client.post("/import/follows?apply=true", content=body.encode("utf-8"))
    assert applied.status_code == 200
    assert applied.json() == preview.json()
    assert follows.follows["t1"].status is FollowStatus.WON
    assert follows.follows["t2"].status is FollowStatus.SAVED
    assert tracking.get("t1").note == "Ganamos"
    assert tracking.get("t2").note == "Ver bases"


def test_import_watchlist_preview_and_apply() -> None:
    client, _, _, watchlist = build_client()
    body = b"rut,nombre\n76123456-7,ACME Updated\n77888999-1,Competidor Dos\n"

    preview = client.post("/import/watchlist", content=body)
    assert preview.status_code == 200
    assert preview.json() == {"rows": 2, "will_add": 1, "will_update": 1, "skipped": []}
    assert "77888999-1" not in watchlist.suppliers

    applied = client.post("/import/watchlist?apply=true", content=body)
    assert applied.status_code == 200
    assert watchlist.suppliers["76123456-7"].supplier_name == "ACME Updated"
    assert watchlist.suppliers["77888999-1"].supplier_name == "Competidor Dos"


def test_import_templates_return_header_and_examples() -> None:
    client, _, _, _ = build_client()

    follows_tpl = client.get("/import/template/follows.csv")
    assert follows_tpl.status_code == 200
    assert len(follows_tpl.content.decode("utf-8-sig").splitlines()) == 7

    wl_tpl = client.get("/import/template/watchlist.csv")
    assert wl_tpl.status_code == 200
    assert len(wl_tpl.content.decode("utf-8-sig").splitlines()) == 3

    assert client.get("/import/template/other.csv").status_code == 422


def test_import_rejects_oversized_and_too_many_rows() -> None:
    client, _, _, _ = build_client()

    oversized = b"code,status\n" + (b"x" * (MAX_IMPORT_BYTES + 1))
    assert client.post("/import/follows", content=oversized).status_code == 413

    too_many = ("code,status\n" + "t1,saved\n" * (MAX_IMPORT_ROWS + 1)).encode("utf-8")
    assert client.post("/import/follows", content=too_many).status_code == 422

    assert client.post("/import/follows", content=b"").status_code == 422
    assert client.post("/import/watchlist", content=b"wrong_header\n1\n").status_code == 422


def test_import_and_export_require_local_host() -> None:
    client, _, _, _ = build_client()
    remote = {"host": "scout.example.com"}

    assert client.get("/export/saved.csv", headers=remote).status_code == 403
    assert client.get("/export/radar.csv", headers=remote).status_code == 403
    assert client.get("/export/watchlist.csv", headers=remote).status_code == 403
    assert client.post("/import/follows", content=b"code\nt1\n", headers=remote).status_code == 403
    assert (
        client.post("/import/watchlist", content=b"rut\n76123456-7\n", headers=remote).status_code
        == 403
    )


def test_export_all_has_a_sheet_per_kind_and_imports_back() -> None:
    client, _, _, _ = build_client()

    for lang, names in (("en", ("My list", "Competitors")), ("es", ("Mi lista", "Competidores"))):
        exported = client.get(f"/export/all.xlsx?lang={lang}")
        assert exported.status_code == 200
        with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
            workbook = archive.read("xl/workbook.xml").decode()
        assert all(f'name="{name}"' in workbook for name in names)

        preview = client.post("/import/auto", content=exported.content)
        assert preview.status_code == 200
        sections = {section["kind"]: section for section in preview.json()["sections"]}
        assert sections["follows"]["sheet"] == names[0]
        assert sections["follows"]["report"]["will_update"] == 1
        assert sections["watchlist"]["report"]["will_update"] == 1
        assert preview.json()["ignored"] == []


def test_exports_use_spanish_headers_and_status_labels_on_request() -> None:
    client, follows, _, _ = build_client()

    english = client.get("/export/saved.csv").content.decode("utf-8-sig")
    assert english.startswith("code,name,agency,region,status_in_scout")
    assert ",applied," in english

    spanish = client.get("/export/saved.csv?lang=es").content.decode("utf-8-sig")
    assert spanish.startswith("Código,Nombre,Organismo,Región,Estado en Scout,Cierra")
    assert ",Postulé," in spanish
    assert (
        client.get("/export/watchlist.csv?lang=es")
        .content.decode("utf-8-sig")
        .startswith("RUT,Nombre,Agregado el")
    )
    assert "Estado" in client.get("/import/template/follows.csv?lang=es").content.decode(
        "utf-8-sig"
    )

    # a Spanish export imports back, status labels included
    preview = client.post("/import/auto", content=client.get("/export/saved.csv?lang=es").content)
    assert preview.json()["sections"][0]["report"]["will_update"] == 1
    assert preview.json()["sections"][0]["report"]["skipped"] == []
    client.post("/import/auto?apply=true", content=client.get("/export/saved.csv?lang=es").content)
    assert follows.follows["t1"].status is FollowStatus.APPLIED


def test_import_auto_detects_a_csv_and_applies_it() -> None:
    client, follows, _, _ = build_client()
    body = b"codigo;estado\nt2;Por revisar\n"

    preview = client.post("/import/auto", content=body)
    assert preview.json()["sections"][0]["kind"] == "follows"
    assert preview.json()["sections"][0]["report"]["will_add"] == 1
    assert "t2" not in follows.follows

    client.post("/import/auto?apply=true", content=body)
    assert follows.follows["t2"].status is FollowStatus.SAVED


def test_import_auto_rejects_unknown_columns_and_hostile_workbooks() -> None:
    client, _, _, _ = build_client()

    unknown = client.post("/import/auto", content=b"foo,bar\n1,2\n")
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == "unrecognized_columns"

    hostile = io.BytesIO()
    with zipfile.ZipFile(hostile, "w") as archive:
        archive.writestr(
            "xl/workbook.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><workbook/>'
        )
    assert client.post("/import/auto", content=hostile.getvalue()).status_code == 422
    assert client.post("/import/auto", content=b"PK\x03\x04nonsense").status_code == 422


def test_import_auto_and_export_all_require_local_host() -> None:
    client, _, _, _ = build_client()
    remote = {"host": "scout.example.com"}

    assert client.get("/export/all.xlsx", headers=remote).status_code == 403
    assert client.post("/import/auto", content=b"code\nt1\n", headers=remote).status_code == 403
