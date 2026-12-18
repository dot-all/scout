from pathlib import Path

from scout.adapters.persistence.sqlite_awards import SqliteAwardRepository
from scout.domain.award import Award


def award(tender: str, supplier: str, agency: str, amount: float, currency: str = "CLP") -> Award:
    return Award(
        tender, supplier, f"Proveedor {supplier}", agency, f"Organismo {agency}", amount, currency
    )


def make_repository() -> SqliteAwardRepository:
    repository = SqliteAwardRepository()
    repository.replace_awards(
        [
            award("t1", "s1", "a1", 100),
            award("t2", "s1", "a1", 300),
            award("t3", "s2", "a1", 150),
            award("t4", "s1", "a2", 50),
            award("t5", "s3", "a1", 9_999, "USD"),
        ]
    )
    return repository


def test_top_suppliers_of_an_agency_are_ranked_by_pesos_awarded() -> None:
    top = make_repository().top_suppliers("a1", limit=10)

    assert [(t.supplier_code, t.amount, t.tenders) for t in top] == [("s1", 400, 2), ("s2", 150, 1)]


def test_other_currencies_are_left_out_of_the_totals() -> None:
    codes = {t.supplier_code for t in make_repository().top_suppliers("a1", limit=10)}

    assert "s3" not in codes


def test_top_agencies_of_a_supplier() -> None:
    top = make_repository().top_agencies("s1", limit=10)

    assert [(t.agency_code, t.amount) for t in top] == [("a1", 400), ("a2", 50)]


def test_limit_caps_the_ranking() -> None:
    assert len(make_repository().top_suppliers("a1", limit=1)) == 1


def test_find_suppliers_ignores_case_accents_and_word_order() -> None:
    repository = SqliteAwardRepository()
    repository.replace_awards([Award("t1", "s1", "Panadería Don Juan", "a1", "Org", 10, "CLP")])

    assert [s.supplier_code for s in repository.find_suppliers("JUAN panaderia", 5)] == ["s1"]
    assert repository.find_suppliers("   ", 5) == []


def test_replacing_a_tender_does_not_duplicate_its_awards() -> None:
    repository = make_repository()
    repository.replace_awards([award("t1", "s1", "a1", 999)])

    assert repository.top_suppliers("a1", 10)[0].amount == 1299


def test_awards_persist_in_a_file(tmp_path: Path) -> None:
    path = tmp_path / "scout.db"
    SqliteAwardRepository(path).replace_awards([award("t1", "s1", "a1", 10)])

    assert SqliteAwardRepository(path).top_suppliers("a1", 5)[0].amount == 10


def test_awards_of_a_tender_are_listed_largest_first() -> None:
    repository = make_repository()
    repository.replace_awards([award("t1", "s1", "a1", 100), award("t1", "s9", "a1", 500)])

    found = repository.for_tender("t1")

    assert [(a.supplier_code, a.amount) for a in found] == [("s9", 500), ("s1", 100)]
    assert repository.for_tender("missing") == []
