from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem
from tests.unit.fakes import FakeRepository


def make_tender(code: str, name: str, region: str, amount: float | None) -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer(agency_code="1", agency_name="Municipalidad", unit_name="U", region=region),
        currency="CLP",
        estimated_amount=amount,
        closes_at=datetime(2026, 12, 30, 15, 0),
        items=(TenderItem(product_code=50202301, category="Alimentos", name="Pan", quantity=1),),
    )


def build_client() -> TestClient:
    repository = FakeRepository()
    for tender in (
        make_tender("1", "Servicio de colaciones", "Región Metropolitana de Santiago", 4_800_000),
        make_tender("2", "Vigas metalicas", "Región de los Lagos", None),
        make_tender("3", "Compra de pan", "Región del Biobío", 900_000),
    ):
        repository.save(tender)
    return TestClient(create_app(repository))


def test_health_reports_ok() -> None:
    response = build_client().get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_tenders_without_filters_lists_everything() -> None:
    body = build_client().get("/tenders").json()

    assert body["total"] == 3
    assert {item["code"] for item in body["items"]} == {"1", "2", "3"}


def test_tenders_exposes_the_fields_the_interface_needs() -> None:
    item = build_client().get("/tenders", params={"keyword": "colaciones"}).json()["items"][0]

    assert item["agency"] == "Municipalidad"
    assert item["region"] == "Región Metropolitana de Santiago"
    assert item["item_count"] == 1
    assert item["matched_keywords"] == ["colaciones"]
    assert item["closes_at"] == "2026-12-30T15:00:00"


def test_filters_combine() -> None:
    params = {"keyword": ["colaciones", "pan"], "region": "metropolitana"}

    body = build_client().get("/tenders", params=params).json()

    assert [item["code"] for item in body["items"]] == ["1"]


def test_minimum_amount_and_segment_filters() -> None:
    client = build_client()

    by_amount = client.get("/tenders", params={"min_amount": 1_000_000}).json()
    by_segment = client.get("/tenders", params={"segment": 42}).json()

    assert {item["code"] for item in by_amount["items"]} == {"1", "2"}
    assert by_segment["total"] == 0


def test_pagination_returns_the_total_and_a_slice() -> None:
    body = build_client().get("/tenders", params={"limit": 2, "offset": 2}).json()

    assert body["total"] == 3
    assert len(body["items"]) == 1


def test_invalid_limit_is_rejected() -> None:
    assert build_client().get("/tenders", params={"limit": 0}).status_code == 422
