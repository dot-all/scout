from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_awards import SqliteAwardRepository
from scout.adapters.persistence.sqlite_watchlist import SqliteWatchlistRepository
from scout.application.watchlist import ManageWatchlist
from scout.domain.award import Award
from scout.domain.tender_detail import Buyer, TenderDetail

NOW = datetime(2026, 12, 18, 10, 0)


def test_watched_supplier_can_be_added_updated_and_removed() -> None:
    repository = SqliteWatchlistRepository()

    repository.add("s1", "Alpha", NOW)
    repository.add("s2", "Beta", datetime(2026, 12, 18, 11, 0))
    repository.add("s1", "Alpha SpA", datetime(2026, 12, 18, 12, 0))
    repository.remove("s2")

    found = repository.all()
    assert [(s.supplier_code, s.supplier_name) for s in found] == [("s1", "Alpha SpA")]
    assert found[0].added_at == datetime(2026, 12, 18, 12, 0)


def test_removing_an_unknown_supplier_does_nothing() -> None:
    SqliteWatchlistRepository().remove("missing")


def test_watchlist_persists_in_the_shared_database_file(tmp_path: Path) -> None:
    path = tmp_path / "scout.db"
    tenders = SqliteTenderRepository(path)
    awards = SqliteAwardRepository(path)
    watchlist = SqliteWatchlistRepository(path)

    tenders.save(
        TenderDetail(
            code="t1",
            name="Servicio de limpieza",
            description="",
            status="Adjudicada",
            buyer=Buyer("a1", "Hospital", "U", "RM"),
            currency="CLP",
            closes_at=datetime(2026, 12, 10, 15, 0),
        )
    )
    awards.replace_awards([Award("t1", "s1", "Aseo Total", "a1", "Hospital", 750.0, "CLP")])
    ManageWatchlist(watchlist, awards, tenders).add("s1", NOW)

    reloaded = ManageWatchlist(
        SqliteWatchlistRepository(path),
        SqliteAwardRepository(path),
        SqliteTenderRepository(path),
    )
    assert [s.supplier_code for s in reloaded.all()] == ["s1"]
    recent = reloaded.recent_awards()
    assert len(recent) == 1
    assert recent[0].tender_name == "Servicio de limpieza"
    assert recent[0].date == datetime(2026, 12, 10, 15, 0)
