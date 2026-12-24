from dataclasses import replace
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from scout import __version__
from scout.adapters.http.app import create_app
from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)

NOW = datetime(2026, 12, 17, 12, 0)


def make_tender(
    code: str,
    name: str,
    region: str,
    amount: float | None,
    closes_at: datetime | None = datetime(2026, 12, 30, 15, 0),
    commune: str = "",
    agency_code: str = "1",
) -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer(
            agency_code=agency_code,
            agency_name="Municipalidad",
            unit_name="U",
            region=region,
            commune=commune,
        ),
        currency="CLP",
        estimated_amount=amount,
        closes_at=closes_at,
        items=(TenderItem(product_code=50202301, category="Alimentos", name="Pan", quantity=1),),
    )


def build_client() -> TestClient:
    repository = FakeRepository()
    for tender in (
        make_tender(
            "1",
            "Servicio de colaciones",
            "Región Metropolitana de Santiago",
            4_800_000,
            commune="Santiago",
            agency_code="77",
        ),
        make_tender("2", "Vigas metalicas", "Región de los Lagos", None),
        make_tender("3", "Compra de pan", "Región del Biobío", 900_000),
        make_tender("4", "Licitacion cerrada", "Región Metropolitana", None, datetime(2026, 12, 1)),
        make_tender("5", "Sin fecha de cierre", "Región Metropolitana", None, None),
    ):
        repository.save(tender)
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            Award("1", "s1", "Panadería Don Juan", "77", "Municipalidad", 300.0, "CLP"),
            Award("2", "s1", "Panadería Don Juan", "1", "Otra", 100.0, "CLP"),
            Award("3", "s2", "Aseo Total", "77", "Municipalidad", 900.0, "CLP"),
        ]
    )
    return TestClient(
        create_app(
            repository,
            awards,
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )


def test_health_reports_ok() -> None:
    response = build_client().get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_tenders_without_filters_lists_everything() -> None:
    body = build_client().get("/tenders").json()

    assert body["total"] == 4
    assert {item["code"] for item in body["items"]} == {"1", "2", "3", "5"}


def test_closed_tenders_are_hidden_by_default() -> None:
    body = build_client().get("/tenders").json()

    assert "4" not in {item["code"] for item in body["items"]}


def test_closed_tenders_can_be_included() -> None:
    body = build_client().get("/tenders", params={"open_only": False}).json()

    assert "4" in {item["code"] for item in body["items"]}


def test_tenders_exposes_the_fields_the_interface_needs() -> None:
    item = build_client().get("/tenders", params={"keyword": "colaciones"}).json()["items"][0]

    assert item["agency"] == "Municipalidad"
    assert item["region"] == "Región Metropolitana de Santiago"
    assert item["item_count"] == 1
    assert item["matched_keywords"] == ["colaciones"]
    assert item["match_scope"] == "name"
    assert item["closes_at"] == "2026-12-30T15:00:00"


def test_filters_combine() -> None:
    params = {"keyword": ["colaciones", "pan"], "region": "metropolitana"}

    body = build_client().get("/tenders", params=params).json()

    assert {item["code"] for item in body["items"]} == {"1", "5"}


def test_minimum_amount_and_segment_filters() -> None:
    client = build_client()

    by_amount = client.get("/tenders", params={"min_amount": 1_000_000}).json()
    by_segment = client.get("/tenders", params={"segment": 42}).json()

    assert {item["code"] for item in by_amount["items"]} == {"1", "2", "5"}
    assert by_segment["total"] == 0


def test_maximum_amount_and_exclusions_filter_tenders() -> None:
    client = build_client()
    everything = client.get("/tenders").json()
    names = [item["name"] for item in everything["items"]]

    capped = client.get("/tenders", params={"max_amount": 1}).json()
    excluded = client.get("/tenders", params={"exclude": names[0].split()[0]}).json()

    assert capped["total"] < everything["total"]
    assert excluded["total"] < everything["total"]


def test_calendar_export_includes_only_open_follows_that_have_not_closed() -> None:
    client = build_client()
    for code, status in (
        ("1", "saved"),
        ("3", "applied"),
        ("4", "saved"),
        ("5", "saved"),
        ("2", "lost"),
    ):
        client.put(f"/follows/{code}", json={"status": status})

    response = client.get("/calendar.ics")

    assert response.headers["content-type"].startswith("text/calendar")
    assert "attachment" in response.headers["content-disposition"]
    assert response.text.count("BEGIN:VEVENT") == 2
    assert "UID:1@scout" in response.text
    assert "UID:3@scout" in response.text


def test_void_view_lists_recent_deserted_and_revoked_tenders() -> None:
    repository = FakeRepository()
    for code, status, closes in (
        ("1", "Desierta (o art. 3 ó 9 Ley 19.886)", datetime(2026, 12, 10)),
        ("2", "Adjudicada", datetime(2026, 12, 10)),
        ("3", "Revocada", datetime(2026, 8, 1)),
    ):
        repository.save(
            replace(make_tender(code, "Buses", "RM", None), status=status, closes_at=closes)
        )
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )

    body = client.get("/tenders", params={"view": "void"}).json()

    assert [item["code"] for item in body["items"]] == ["1"]
    assert body["items"][0]["status"].startswith("Desierta")


def test_a_single_tender_can_be_exported_as_an_event() -> None:
    client = build_client()

    response = client.get("/tenders/1/calendar.ics")

    assert response.headers["content-type"].startswith("text/calendar")
    assert "scout-1.ics" in response.headers["content-disposition"]
    assert response.text.count("BEGIN:VEVENT") == 1
    assert "UID:1@scout" in response.text
    assert client.get("/tenders/5/calendar.ics").status_code == 404
    assert client.get("/tenders/nope/calendar.ics").status_code == 404


def test_pagination_returns_the_total_and_a_slice() -> None:
    body = build_client().get("/tenders", params={"limit": 2, "offset": 2}).json()

    assert body["total"] == 4
    assert len(body["items"]) == 2


def test_invalid_limit_is_rejected() -> None:
    assert build_client().get("/tenders", params={"limit": 0}).status_code == 422


def test_root_serves_the_app_page() -> None:
    response = build_client().get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Scout" in response.text


def test_api_routes_win_over_the_page() -> None:
    assert build_client().get("/health").json()["status"] == "ok"


def test_regions_lists_the_sixteen_regions_with_codes() -> None:
    body = build_client().get("/regions").json()

    assert len(body) == 16
    assert {"code": "13", "name": "Metropolitana de Santiago"} in body


def test_segments_lists_names_for_two_digit_codes() -> None:
    body = build_client().get("/segments").json()

    assert {"code": 50, "name": "Alimentos, bebidas y tabaco"} in body


def test_communes_offer_only_what_is_stored() -> None:
    client = build_client()

    assert client.get("/communes?query=santi").json() == [
        {"name": "Santiago", "region_code": "13", "tenders": 1}
    ]
    assert client.get("/communes?region_code=08").json() == []


def test_agencies_are_searched_by_name() -> None:
    body = build_client().get("/agencies?query=municipal").json()

    assert {item["code"] for item in body} == {"1", "77"}
    assert body[0]["tenders"] >= body[-1]["tenders"]


def test_tenders_filter_by_region_commune_and_agency_codes() -> None:
    client = build_client()

    by_region = client.get("/tenders?region_code=13").json()
    by_commune = client.get("/tenders?commune=SANTIAGO").json()
    by_agency = client.get("/tenders?agency_code=77").json()

    assert [item["code"] for item in by_region["items"]] == ["1", "5"]
    assert [item["code"] for item in by_commune["items"]] == ["1"]
    assert [item["code"] for item in by_agency["items"]] == ["1"]
    assert by_commune["items"][0]["commune"] == "Santiago"


def test_rubros_search_returns_classes_and_the_hint_for_typos() -> None:
    client = build_client()

    found = client.get("/rubros?query=transporte&limit=3").json()
    typo = client.get("/rubros?query=transpotre").json()

    assert found["did_you_mean"] is None
    assert found["items"][0]["kind"] == "segment"
    assert typo["did_you_mean"] == "transporte"
    assert client.get("/rubros?query=xqzvw").json()["items"] == []


def test_tenders_filter_by_rubro_class_code() -> None:
    client = build_client()

    hit = client.get("/tenders?rubro=50202300").json()
    miss = client.get("/tenders?rubro=78111800").json()

    assert hit["total"] == 4
    assert miss["total"] == 0


def test_top_suppliers_of_an_agency_are_ranked_by_amount() -> None:
    body = build_client().get("/agencies/77/suppliers").json()

    assert [(s["code"], s["amount"], s["tenders"]) for s in body] == [
        ("s2", 900.0, 1),
        ("s1", 300.0, 1),
    ]


def test_top_agencies_of_a_supplier() -> None:
    body = build_client().get("/suppliers/s1/agencies").json()

    assert [(g["code"], g["amount"]) for g in body] == [("77", 300.0), ("1", 100.0)]


def test_suppliers_are_searched_by_name() -> None:
    client = build_client()

    assert [s["code"] for s in client.get("/suppliers?query=aseo").json()] == ["s2"]
    assert client.get("/suppliers?query=nadie").json() == []
    assert client.get("/agencies/999/suppliers").json() == []


def test_tender_detail_returns_items_and_awards() -> None:
    body = build_client().get("/tenders/1").json()

    assert body["name"] == "Servicio de colaciones"
    assert body["items"] == [
        {"product_code": 50202301, "category": "Alimentos", "name": "Pan", "quantity": 1.0}
    ]
    assert [a["supplier_name"] for a in body["awards"]] == ["Panadería Don Juan"]


def test_tender_detail_is_404_when_unknown() -> None:
    assert build_client().get("/tenders/nope").status_code == 404


def test_saved_tenders_are_listed_in_their_own_view_and_flagged_in_the_radar() -> None:
    client = build_client()

    assert client.put("/follows/3", json={"status": "saved"}).status_code == 200

    saved = client.get("/tenders", params={"view": "saved"}).json()
    assert [item["code"] for item in saved["items"]] == ["3"]
    radar = client.get("/tenders").json()
    assert {i["code"]: i["follow"] for i in radar["items"]}["3"] == "saved"


def test_saved_view_ignores_the_profile_and_includes_closed_tenders() -> None:
    client = build_client()
    client.put("/follows/4", json={"status": "saved"})

    body = client.get("/tenders", params={"view": "saved", "keyword": "nada"}).json()

    assert [item["code"] for item in body["items"]] == ["4"]


def test_discarded_tenders_leave_the_radar_and_come_back_when_cleared() -> None:
    client = build_client()
    client.put("/follows/3", json={"status": "discarded"})

    hidden = client.get("/tenders").json()
    assert "3" not in {item["code"] for item in hidden["items"]}
    assert [
        i["code"] for i in client.get("/tenders", params={"view": "discarded"}).json()["items"]
    ] == ["3"]

    assert client.delete("/follows/3").status_code == 204
    assert "3" in {item["code"] for item in client.get("/tenders").json()["items"]}


def test_following_an_unknown_tender_is_a_404() -> None:
    assert build_client().put("/follows/nope", json={"status": "saved"}).status_code == 404


def test_tenders_can_be_sorted_by_closing_date_and_amount() -> None:
    client = build_client()

    by_amount = [
        i["code"] for i in client.get("/tenders", params={"sort": "amount"}).json()["items"]
    ]
    assert by_amount[:2] == ["1", "3"]
    by_closing = [
        i["code"] for i in client.get("/tenders", params={"sort": "closing"}).json()["items"]
    ]
    assert by_closing[-1] == "5"


def test_tender_list_previews_the_requested_items() -> None:
    body = build_client().get("/tenders", params={"keyword": "colaciones"}).json()

    assert body["items"][0]["item_names"] == ["Pan"]
    assert all(c.endswith("00") for c in body["items"][0]["rubro_classes"])


def test_saved_view_keeps_tenders_as_they_move_through_the_application_steps() -> None:
    client = build_client()
    for code, status in (("1", "pending"), ("2", "applied"), ("3", "won"), ("5", "discarded")):
        assert client.put(f"/follows/{code}", json={"status": status}).status_code == 200

    saved = client.get("/tenders", params={"view": "saved"}).json()

    assert {item["code"]: item["follow"] for item in saved["items"]} == {
        "1": "pending",
        "2": "applied",
        "3": "won",
    }


def test_an_unknown_status_is_rejected() -> None:
    assert build_client().put("/follows/1", json={"status": "dancing"}).status_code == 422


def test_notes_and_checklist_are_stored_per_tender_and_summarised() -> None:
    client = build_client()
    body = {
        "note": "Falta el F30",
        "checklist": [{"label": "F30", "done": True}, {"label": "Oferta", "done": False}],
    }

    assert client.put("/tenders/1/tracking", json=body).status_code == 200

    assert client.get("/tenders/1/tracking").json() == {
        **body,
        "my_offer": None,
        "loss_reason": "",
        "criteria": [],
    }
    assert client.get("/tenders/2/tracking").json() == {
        "note": "",
        "checklist": [],
        "my_offer": None,
        "loss_reason": "",
        "criteria": [],
    }
    assert client.get("/tracking").json() == [
        {"tender_code": "1", "done": 1, "total": 2, "has_note": True, "criteria": []}
    ]


def test_clearing_notes_and_checklist_removes_the_summary() -> None:
    client = build_client()
    client.put("/tenders/1/tracking", json={"note": "x", "checklist": []})

    client.put("/tenders/1/tracking", json={"note": "  ", "checklist": []})

    assert client.get("/tracking").json() == []


def test_tracking_rejects_unknown_tenders_and_blank_items() -> None:
    client = build_client()

    assert (
        client.put("/tenders/nope/tracking", json={"note": "x", "checklist": []}).status_code == 404
    )
    blank = {"note": "", "checklist": [{"label": "", "done": False}]}
    assert client.put("/tenders/1/tracking", json=blank).status_code == 422


def test_agency_profile_returns_totals_top_suppliers_and_dominance() -> None:
    response = build_client().get("/agencies/77/profile")

    assert response.status_code == 200
    assert response.json() == {
        "agency_code": "77",
        "agency_name": "Municipalidad",
        "awards": 2,
        "total_amount": 1200.0,
        "suppliers": 2,
        "top_suppliers": [
            {
                "supplier_code": "s2",
                "supplier_name": "Aseo Total",
                "tenders": 1,
                "amount": 900.0,
                "share_of_amount": 0.75,
                "share_of_tenders": 0.5,
            },
            {
                "supplier_code": "s1",
                "supplier_name": "Panadería Don Juan",
                "tenders": 1,
                "amount": 300.0,
                "share_of_amount": 0.25,
                "share_of_tenders": 0.5,
            },
        ],
        "top_supplier_share": 0.5,
    }


def test_agency_profile_is_404_when_agency_has_no_awards() -> None:
    assert build_client().get("/agencies/999/profile").status_code == 404


def test_agency_profile_filters_by_rubro_and_rejects_invalid_codes() -> None:
    awards = FakeAwardRepository(tender_product_codes={"1": (50202301,), "3": (78111801,)})
    awards.replace_awards(
        [
            Award("1", "s1", "Panadería Don Juan", "77", "Municipalidad", 300.0, "CLP"),
            Award("3", "s2", "Aseo Total", "77", "Municipalidad", 900.0, "CLP"),
        ]
    )
    client = TestClient(
        create_app(
            FakeRepository(),
            awards,
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )

    filtered = client.get("/agencies/77/profile", params={"rubro": "50202300"})
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["awards"] == 1
    assert body["total_amount"] == 300.0
    assert body["top_supplier_share"] == 1.0
    assert [s["supplier_code"] for s in body["top_suppliers"]] == ["s1"]

    assert client.get("/agencies/77/profile", params={"rubro": "42"}).status_code == 404
    assert client.get("/agencies/77/profile", params={"rubro": "bad"}).status_code == 422


def test_quick_buys_are_marked_in_the_list_and_the_detail() -> None:
    repository = FakeRepository()
    repository.save(
        replace(
            make_tender("9-1-COT26", "Compra rápida", "Región Metropolitana", 1), kind="quick_buy"
        )
    )
    repository.save(make_tender("9-1-LE26", "Licitación", "Región Metropolitana", 1))
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )

    kinds = {i["code"]: i["kind"] for i in client.get("/tenders").json()["items"]}

    assert kinds == {"9-1-COT26": "quick_buy", "9-1-LE26": "tender"}
    assert client.get("/tenders/9-1-COT26").json()["kind"] == "quick_buy"

    only_quick = client.get("/tenders", params={"kind": "quick_buy"}).json()
    only_tenders = client.get("/tenders", params={"kind": "tender"}).json()

    assert [i["code"] for i in only_quick["items"]] == ["9-1-COT26"]
    assert [i["code"] for i in only_tenders["items"]] == ["9-1-LE26"]
    assert only_quick["total"] == 1
    assert client.get("/tenders", params={"kind": "other"}).status_code == 422


def test_refresh_endpoints_report_and_start_an_update() -> None:
    from scout.application.refresh_data import RefreshData
    from tests.unit.application.test_refresh_data import FakeLog, FakeQuickBuys
    from tests.unit.fakes import FakeSource

    repository = FakeRepository()
    updater = RefreshData(
        repository, FakeLog(), lambda: None, lambda _: FakeSource([]), lambda _: FakeQuickBuys([])
    )
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            refresh=updater,
            insecure_no_auth=True,
        )
    )

    assert client.get("/refresh").json()["state"] == "idle"
    started = client.post("/refresh")

    assert started.status_code == 202
    assert started.json()["state"] == "running"


def test_a_followed_tender_can_be_archived_and_brought_back() -> None:
    follows = FakeFollowRepository()
    repository = FakeRepository()
    repository.save(make_tender("7", "Algo", "Región Metropolitana", 1))
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            follows,
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )
    client.put("/follows/7", json={"status": "applied"})

    assert client.put("/follows/7/archive", json={"archived": True}).status_code == 204
    assert client.get("/follows").json()[0]["archived"] is True
    client.put("/follows/7/archive", json={"archived": None})
    assert client.get("/follows").json()[0]["archived"] is None
    assert client.put("/follows/zzz/archive", json={"archived": True}).status_code == 404


def test_criteria_are_saved_with_the_tracking_and_summarised() -> None:
    repository = FakeRepository()
    repository.save(make_tender("8", "Algo", "Región Metropolitana", 1))
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )
    body = {"criteria": [{"name": "Precio", "weight": 40}, {"name": "Técnico", "weight": 70}]}

    assert client.put("/tenders/8/tracking", json=body).json()["criteria"][0]["name"] == "Precio"
    assert client.get("/tracking").json()[0]["criteria"][1] == {"name": "Técnico", "weight": 70}
    assert (
        client.put(
            "/tenders/8/tracking", json={"criteria": [{"name": "x", "weight": 101}]}
        ).status_code
        == 422
    )


@pytest.mark.parametrize("path", ["/tenders", "/export/radar.csv"])
def test_radar_and_export_keep_quick_buys_under_rubro_and_commune_filters(path: str) -> None:
    repository = FakeRepository()
    repository.save(
        replace(
            make_tender("9-1-COT26", "Compra rápida", "Región Metropolitana", 1),
            kind="quick_buy",
            items=(),
        )
    )
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )

    response = client.get(path, params={"segment": 78, "commune": "Maipú"})

    assert "9-1-COT26" in response.text


def test_price_benchmark_returns_one_entry_per_unit_with_the_tenders_behind_it() -> None:
    repository = FakeRepository()
    awards = FakeAwardRepository()
    day = date(2026, 6, 1)
    awards.replace_award_lines(
        [
            AwardLine("t1", "s1", 7, "unidad", 1.0, 100.0, "CLP", day),
            AwardLine("t2", "s1", 7, "unidad", 1.0, 300.0, "CLP", day),
            AwardLine("t3", "s1", 7, "global", 1.0, 5.0, "CLP", day),
        ]
    )
    client = TestClient(
        create_app(
            repository,
            awards,
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            insecure_no_auth=True,
        )
    )

    body = client.get("/price-benchmark/7").json()

    assert body == [
        {
            "product_code": 7,
            "unit": "unidad",
            "minimum": 100.0,
            "typical_low": 150.0,
            "median": 200.0,
            "typical_high": 250.0,
            "maximum": 300.0,
            "lines": 2,
            "tenders": 2,
        }
    ]
    assert client.get("/price-benchmark/8").json() == []
