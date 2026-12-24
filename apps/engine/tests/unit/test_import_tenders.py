from datetime import date

from scout.application.import_tenders import ImportTenders
from scout.domain.award import Award, AwardLine
from tests.unit.fakes import FakeAwardRepository, FakeRepository, make_detail


def make_award(tender_code: str, amount: float = 100.0) -> Award:
    return Award(tender_code, "9", "Proveedor", "1", "Agency", amount, "CLP")


def test_saves_new_tenders_and_skips_known_ones() -> None:
    repository = FakeRepository(["1-1-LE26"])
    awards = FakeAwardRepository()

    result = ImportTenders(repository, awards).run(
        [make_detail("1-1-LE26"), make_detail("2-2-LE26")], []
    )

    assert (result.read, result.already_known, result.saved) == (2, 1, 1)
    assert repository.known_codes() == {"1-1-LE26", "2-2-LE26"}


def test_awards_are_stored_even_for_tenders_already_known() -> None:
    repository = FakeRepository(["1-1-LE26"])
    awards = FakeAwardRepository()

    result = ImportTenders(repository, awards).run(
        [make_detail("1-1-LE26")], [make_award("1-1-LE26")]
    )

    assert result.awards == 1
    assert [award.tender_code for award in awards.awards] == ["1-1-LE26"]


def test_importing_again_replaces_instead_of_duplicating_awards() -> None:
    awards = FakeAwardRepository()
    use_case = ImportTenders(FakeRepository(), awards)

    use_case.run([], [make_award("1-1-LE26", 100.0)])
    use_case.run([], [make_award("1-1-LE26", 250.0)])

    assert [award.amount for award in awards.awards] == [250.0]


def test_awarded_lines_are_replaced_per_tender() -> None:
    awards = FakeAwardRepository()
    use_case = ImportTenders(FakeRepository(), awards)
    first = AwardLine("1-1-LE26", "9", 1, "unidad", 3.0, 400.0, "CLP", date(2026, 1, 5))
    second = AwardLine("1-1-LE26", "9", 1, "unidad", 3.0, 500.0, "CLP", date(2026, 1, 5))

    use_case.run([], [], [first])
    use_case.run([], [], [second])

    assert awards.lines == [second]
