from datetime import datetime

from scout.application.build_digest import BuildDigest
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.domain.follow import FollowStatus
from scout.domain.profile import Profile
from scout.domain.tender_detail import Buyer, TenderDetail
from tests.unit.fakes import FakeFollowRepository, FakeRepository

NOW = datetime(2026, 12, 19, 12, 0)


def tender(
    code: str, name: str, published: datetime | None, closes: datetime | None
) -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer("1", "Municipalidad", "U", "RM"),
        currency="CLP",
        published_at=published,
        closes_at=closes,
    )


def build() -> tuple[BuildDigest, FakeRepository, FakeFollowRepository]:
    repository = FakeRepository()
    follows = FakeFollowRepository()
    return BuildDigest(FindMatchingTenders(repository), repository, follows), repository, follows


def test_new_matches_are_the_open_ones_published_in_the_last_week() -> None:
    digest, repository, _ = build()
    for item in (
        tender("a", "Buses nuevos", datetime(2026, 12, 17), datetime(2027, 1, 5)),
        tender("b", "Buses viejos", datetime(2026, 11, 1), datetime(2027, 1, 5)),
        tender("c", "Buses cerrados", datetime(2026, 12, 17), datetime(2026, 12, 18)),
    ):
        repository.save(item)

    result = digest.run(Profile(keywords=("buses",)), NOW)

    assert [m.tender.code for m in result.new_matches] == ["a"]
    assert result.total_new == 1


def test_discarded_tenders_are_left_out_and_the_list_is_capped() -> None:
    digest, repository, follows = build()
    for index in range(5):
        repository.save(tender(f"t{index}", "Buses", datetime(2026, 12, 18), datetime(2027, 1, 5)))
    follows.set_status("t0", FollowStatus.DISCARDED, NOW)

    result = digest.run(Profile(), NOW, max_items=2)

    assert result.total_new == 4
    assert len(result.new_matches) == 2


def test_deadlines_are_followed_open_tenders_closing_within_the_week() -> None:
    digest, repository, follows = build()
    for code, status, closes in (
        ("soon", FollowStatus.SAVED, datetime(2026, 12, 21)),
        ("later", FollowStatus.SAVED, datetime(2027, 1, 20)),
        ("won", FollowStatus.WON, datetime(2026, 12, 22)),
        ("past", FollowStatus.PENDING, datetime(2026, 12, 1)),
    ):
        repository.save(tender(code, code, None, closes))
        follows.set_status(code, status, NOW)

    result = digest.run(Profile(keywords=("zzz",)), NOW)

    assert [d.code for d in result.deadlines] == ["soon"]
    assert result.new_matches == ()
    assert not result.is_empty


def test_an_empty_week_is_empty() -> None:
    digest, _, _ = build()

    assert digest.run(Profile(), NOW).is_empty
