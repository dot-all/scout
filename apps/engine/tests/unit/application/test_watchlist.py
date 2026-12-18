from datetime import datetime, timedelta

import pytest

from scout.application.watchlist import ManageWatchlist, SupplierNotFoundError, WatchlistFullError
from scout.domain.award import Award
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.domain.watchlist import MAX_WATCHED_SUPPLIERS
from tests.unit.fakes import FakeAwardRepository, FakeRepository, FakeWatchlistRepository

NOW = datetime(2026, 12, 18, 10, 0)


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
        buyer=Buyer("a1", "Agency", "Unit", "RM"),
        currency="CLP",
        published_at=published_at,
        closes_at=closes_at,
    )


def test_adding_a_supplier_uses_its_name_from_awards() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards(
        [Award("t1", "76.111.222-3", "Constructora Sur", "a1", "MOP", 500, "CLP")]
    )
    service = ManageWatchlist(FakeWatchlistRepository(), awards, FakeRepository())

    added = service.add("76.111.222-3", NOW)

    assert added.supplier_code == "76.111.222-3"
    assert added.supplier_name == "Constructora Sur"
    assert added.added_at == NOW
    assert list(service.all()) == [added]


def test_adding_a_supplier_without_awards_raises_not_found() -> None:
    service = ManageWatchlist(FakeWatchlistRepository(), FakeAwardRepository(), FakeRepository())

    with pytest.raises(SupplierNotFoundError):
        service.add("76.999.999-9", NOW)


def test_watchlist_enforces_maximum_size_but_allows_updating_existing() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            Award(f"t{i}", f"s{i}", f"Supplier {i}", "a1", "Agency", 100, "CLP")
            for i in range(MAX_WATCHED_SUPPLIERS + 1)
        ]
    )
    service = ManageWatchlist(FakeWatchlistRepository(), awards, FakeRepository())

    for i in range(MAX_WATCHED_SUPPLIERS):
        service.add(f"s{i}", NOW + timedelta(minutes=i))

    with pytest.raises(WatchlistFullError):
        service.add(f"s{MAX_WATCHED_SUPPLIERS}", NOW + timedelta(hours=1))

    updated = service.add("s0", NOW + timedelta(hours=2))
    assert updated.added_at == NOW + timedelta(hours=2)
    assert len(service.all()) == MAX_WATCHED_SUPPLIERS


def test_recent_awards_joins_tenders_orders_by_date_descending_and_puts_undated_last() -> None:
    tenders = FakeRepository()
    tenders.save(make_tender("t1", "Older close", closes_at=datetime(2026, 10, 1, 12, 0)))
    tenders.save(make_tender("t2", "Published only", published_at=datetime(2026, 11, 1, 12, 0)))
    tenders.save(make_tender("t3", "Newest close", closes_at=datetime(2026, 12, 1, 12, 0)))
    tenders.save(make_tender("t4", "No dates"))
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            Award("t1", "s1", "Alpha", "a1", "MinSal", 100, "CLP"),
            Award("t2", "s2", "Beta", "a2", "MOP", 200, "CLP"),
            Award("t3", "s1", "Alpha", "a1", "MinSal", 300, "CLP"),
            Award("t4", "s2", "Beta", "a2", "MOP", 400, "CLP"),
            Award("t-missing", "s1", "Alpha", "a1", "MinSal", 500, "CLP"),
            Award("t3", "s3", "Unwatched", "a1", "MinSal", 999, "CLP"),
        ]
    )
    service = ManageWatchlist(FakeWatchlistRepository(), awards, tenders)
    assert service.recent_awards() == []

    service.add("s1", NOW)
    service.add("s2", NOW + timedelta(minutes=1))

    recent = service.recent_awards(limit=10)
    assert [(a.tender_code, a.tender_name, a.date) for a in recent] == [
        ("t3", "Newest close", datetime(2026, 12, 1, 12, 0)),
        ("t2", "Published only", datetime(2026, 11, 1, 12, 0)),
        ("t1", "Older close", datetime(2026, 10, 1, 12, 0)),
        ("t-missing", "", None),
        ("t4", "No dates", None),
    ]
    assert len(service.recent_awards(limit=2)) == 2
