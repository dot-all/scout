from scout.application.import_tenders import ImportTenders
from tests.unit.fakes import FakeRepository, make_detail


def test_saves_new_tenders_and_skips_known_ones() -> None:
    repository = FakeRepository(["1-1-LE26"])

    result = ImportTenders(repository).run([make_detail("1-1-LE26"), make_detail("2-2-LE26")])

    assert (result.read, result.already_known, result.saved) == (2, 1, 1)
    assert repository.known_codes() == {"1-1-LE26", "2-2-LE26"}
