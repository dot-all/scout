from datetime import datetime

from scout.application.competitors import TrackCompetitors
from scout.domain.award import Award
from scout.domain.follow import FollowStatus
from tests.unit.fakes import FakeAwardRepository, FakeFollowRepository, FakeWatchlistRepository

NOW = datetime(2026, 12, 18, 10, 0)


def award(tender: str, supplier: str, agency: str = "a1", amount: float = 100.0) -> Award:
    return Award(tender, supplier, f"Name {supplier}", agency, "Agency", amount, "CLP")


def build(awards: list[Award], watched: list[str]) -> tuple[TrackCompetitors, FakeFollowRepository]:
    award_repository = FakeAwardRepository()
    award_repository.replace_awards(awards)
    watchlist = FakeWatchlistRepository()
    for code in watched:
        watchlist.add(code, f"Name {code}", NOW)
    follows = FakeFollowRepository()
    return TrackCompetitors(watchlist, award_repository, follows), follows


def test_lost_tenders_flag_followed_winners_and_keep_amounts() -> None:
    service, follows = build([award("t1", "c", amount=700), award("t2", "x")], ["c"])
    follows.set_status("t1", FollowStatus.LOST, NOW)
    follows.set_status("t2", FollowStatus.LOST, NOW)

    lost = {item.tender_code: item.winners for item in service.lost_tenders()}

    assert lost["t1"][0].followed is True
    assert lost["t1"][0].amount == 700
    assert lost["t2"][0].followed is False


def test_only_lost_follows_with_awards_are_listed() -> None:
    service, follows = build([award("t1", "c"), award("t2", "c")], ["c"])
    follows.set_status("t1", FollowStatus.WON, NOW)
    follows.set_status("t2", FollowStatus.LOST, NOW)
    follows.set_status("t3", FollowStatus.LOST, NOW)

    assert [item.tender_code for item in service.lost_tenders()] == ["t2"]


def test_territory_hints_an_open_tender_at_an_agency_a_competitor_often_wins() -> None:
    service, _ = build([award("t1", "c"), award("t2", "c")], ["c"])

    hints = service.territory("open", "a1")

    assert [(h.supplier_code, h.wins) for h in hints] == [("c", 2)]


def test_territory_is_empty_without_followed_suppliers_or_when_already_awarded() -> None:
    unwatched, _ = build([award("t1", "c"), award("t2", "c")], [])
    awarded, _ = build([award("t1", "c"), award("t2", "c"), award("t3", "x")], ["c"])

    assert unwatched.territory("open", "a1") == []
    assert awarded.territory("t3", "a1") == []
