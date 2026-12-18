from scout.application.find_matching_tenders import FindMatchingTenders
from scout.domain.profile import Profile
from tests.unit.fakes import FakeRepository


def test_returns_the_stored_tenders_that_fit_the_profile() -> None:
    repository = FakeRepository(known=["a", "b"])

    found = FindMatchingTenders(repository).run(Profile(keywords=("tender a",)))

    assert [m.tender.code for m in found] == ["a"]


def test_empty_profile_returns_everything() -> None:
    found = FindMatchingTenders(FakeRepository(known=["a", "b"])).run(Profile())

    assert len(found) == 2
