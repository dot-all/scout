from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.domain.award import Award
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.domain.watchlist import MAX_WATCHED_SUPPLIERS
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
    FakeWatchlistRepository,
)

NOW = datetime(2026, 12, 18, 12, 0)


def make_tender(
    code: str,
    name: str,
    closes_at: datetime | None = None,
    published_at: datetime | None = None,
) -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Adjudicada",
        buyer=Buyer("77", "Municipalidad", "U", "RM"),
        currency="CLP",
        published_at=published_at,
        closes_at=closes_at,
    )


def build_client(extra_suppliers: int = 0) -> TestClient:
    repository = FakeRepository()
    repository.save(make_tender("t1", "Colaciones", closes_at=datetime(2026, 12, 10, 15, 0)))
    repository.save(make_tender("t2", "Pan diario", published_at=datetime(2026, 12, 5, 10, 0)))
    repository.save(make_tender("t3", "Sin fecha"))

    awards = FakeAwardRepository()
    seed = [
        Award("t1", "s1", "Panadería Don Juan", "77", "Municipalidad", 300.0, "CLP"),
        Award("t2", "s1", "Panadería Don Juan", "77", "Municipalidad", 100.0, "CLP"),
        Award("t3", "s2", "Aseo Total", "77", "Municipalidad", 900.0, "CLP"),
    ]
    for i in range(extra_suppliers):
        seed.append(Award(f"tx{i}", f"extra-{i}", f"Extra {i}", "77", "Municipalidad", 10.0, "CLP"))
    awards.replace_awards(seed)

    app = create_app(
        repository,
        awards,
        FakeFollowRepository(),
        FakeTrackingRepository(),
        now=lambda: NOW,
        watchlist=FakeWatchlistRepository(),
        insecure_no_auth=True,
    )
    return TestClient(app)


def test_watchlist_starts_empty_and_adds_known_suppliers() -> None:
    client = build_client()

    assert client.get("/watchlist").json() == []
    response = client.put("/watchlist/s1")
    assert response.status_code == 200
    assert response.json() == {
        "supplier_code": "s1",
        "supplier_name": "Panadería Don Juan",
        "added_at": NOW.isoformat(),
    }
    assert len(client.get("/watchlist").json()) == 1


def test_watching_a_supplier_without_awards_returns_404() -> None:
    assert build_client().put("/watchlist/unknown").status_code == 404


def test_watchlist_rejects_more_than_twenty_suppliers() -> None:
    client = build_client(extra_suppliers=MAX_WATCHED_SUPPLIERS + 1)

    for i in range(MAX_WATCHED_SUPPLIERS):
        assert client.put(f"/watchlist/extra-{i}").status_code == 200

    assert client.put(f"/watchlist/extra-{MAX_WATCHED_SUPPLIERS}").status_code == 422
    assert client.put("/watchlist/extra-0").status_code == 200


def test_unwatching_a_supplier_returns_204() -> None:
    client = build_client()
    client.put("/watchlist/s1")

    assert client.delete("/watchlist/s1").status_code == 204
    assert client.get("/watchlist").json() == []
    assert client.delete("/watchlist/never-watched").status_code == 204


def test_watchlist_awards_returns_recent_awards_ordered_with_undated_last() -> None:
    client = build_client()
    client.put("/watchlist/s1")
    client.put("/watchlist/s2")

    response = client.get("/watchlist/awards", params={"limit": 10})
    assert response.status_code == 200
    assert response.json() == [
        {
            "supplier_code": "s1",
            "supplier_name": "Panadería Don Juan",
            "tender_code": "t1",
            "tender_name": "Colaciones",
            "agency_name": "Municipalidad",
            "amount": 300.0,
            "currency": "CLP",
            "date": "2026-12-10T15:00:00",
        },
        {
            "supplier_code": "s1",
            "supplier_name": "Panadería Don Juan",
            "tender_code": "t2",
            "tender_name": "Pan diario",
            "agency_name": "Municipalidad",
            "amount": 100.0,
            "currency": "CLP",
            "date": "2026-12-05T10:00:00",
        },
        {
            "supplier_code": "s2",
            "supplier_name": "Aseo Total",
            "tender_code": "t3",
            "tender_name": "Sin fecha",
            "agency_name": "Municipalidad",
            "amount": 900.0,
            "currency": "CLP",
            "date": None,
        },
    ]
    assert len(client.get("/watchlist/awards", params={"limit": 1}).json()) == 1
    assert client.get("/watchlist/awards", params={"limit": 0}).status_code == 422


def test_watchlist_routes_are_absent_without_a_watchlist_repository() -> None:
    app = create_app(
        FakeRepository(),
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        insecure_no_auth=True,
    )
    assert TestClient(app).get("/watchlist").status_code == 404


def test_competitors_of_a_tender_flag_followed_winner_and_territory_for_open_tenders() -> None:
    client = build_client()
    client.put("/watchlist/s1")

    awarded = client.get("/tenders/t1/competitors")
    assert awarded.status_code == 200
    assert awarded.json() == {
        "winners": [
            {
                "supplier_code": "s1",
                "supplier_name": "Panadería Don Juan",
                "amount": 300.0,
                "currency": "CLP",
                "followed": True,
            }
        ],
        "territory": [],
    }
    assert client.get("/tenders/missing/competitors").status_code == 404


def test_territory_hint_appears_on_open_tender_of_the_same_agency() -> None:
    repository = FakeRepository()
    repository.save(make_tender("open", "Nueva"))
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            Award("t1", "s1", "Panadería", "77", "Municipalidad", 10.0, "CLP"),
            Award("t2", "s1", "Panadería", "77", "Municipalidad", 20.0, "CLP"),
        ]
    )
    client = TestClient(
        create_app(
            repository,
            awards,
            FakeFollowRepository(),
            FakeTrackingRepository(),
            now=lambda: NOW,
            watchlist=FakeWatchlistRepository(),
            insecure_no_auth=True,
        )
    )
    client.put("/watchlist/s1")

    body = client.get("/tenders/open/competitors").json()

    assert body["winners"] == []
    assert body["territory"] == [{"supplier_code": "s1", "supplier_name": "Panadería", "wins": 2}]


def test_lost_follows_list_who_won() -> None:
    client = build_client()
    client.put("/watchlist/s1")
    client.put("/follows/t1", json={"status": "lost"})
    client.put("/follows/t3", json={"status": "saved"})

    lost = client.get("/competitors/lost").json()

    assert [item["tender_code"] for item in lost] == ["t1"]
    assert lost[0]["winners"][0]["followed"] is True
