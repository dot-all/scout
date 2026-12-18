from dataclasses import replace
from datetime import datetime

from scout.application.find_matching_tenders import FindMatchingTenders
from scout.domain.profile import Profile
from tests.unit.fakes import FakeRepository, make_detail


def test_returns_the_stored_tenders_that_fit_the_profile() -> None:
    repository = FakeRepository(known=["a", "b"])

    found = FindMatchingTenders(repository).run(Profile(keywords=("tender a",)))

    assert [m.tender.code for m in found] == ["a"]


def test_empty_profile_returns_everything() -> None:
    found = FindMatchingTenders(FakeRepository(known=["a", "b"])).run(Profile())

    assert len(found) == 2


def test_closed_tenders_are_dropped_when_an_open_date_is_given() -> None:
    repository = FakeRepository()
    for code, closes_at in (
        ("open", datetime(2026, 12, 30)),
        ("closed", datetime(2026, 12, 1)),
        ("undated", None),
    ):
        repository.save(make_detail(code, closes_at))

    found = FindMatchingTenders(repository).run(Profile(), open_at=datetime(2026, 12, 17))

    assert {m.tender.code for m in found} == {"open", "undated"}


def test_better_matches_come_first_and_ties_keep_the_repository_order() -> None:
    repository = FakeRepository()
    for code, name, description in (
        ("weak", "Equipamiento", "incluye vigas"),
        ("first", "Compra de vigas", ""),
        ("second", "Compra de vigas", ""),
    ):
        repository.save(replace(make_detail(code), name=name, description=description))

    found = FindMatchingTenders(repository).run(Profile(keywords=("vigas",)))

    assert [m.tender.code for m in found] == ["first", "second", "weak"]


def test_tenders_without_a_closing_date_come_after_dated_ones() -> None:
    repository = FakeRepository()
    for code, closes_at in (
        ("undated", None),
        ("later", datetime(2026, 12, 30)),
        ("sooner", datetime(2026, 12, 20)),
    ):
        repository.save(replace(make_detail(code), closes_at=closes_at))

    found = FindMatchingTenders(repository).run(Profile())

    assert [m.tender.code for m in found] == ["sooner", "later", "undated"]


def test_relevance_still_beats_the_closing_date() -> None:
    repository = FakeRepository()
    repository.save(
        replace(make_detail("weak"), description="incluye vigas", closes_at=datetime(2026, 12, 20))
    )
    repository.save(replace(make_detail("strong"), name="Compra de vigas", closes_at=None))

    found = FindMatchingTenders(repository).run(Profile(keywords=("vigas",)))

    assert [m.tender.code for m in found] == ["strong", "weak"]
