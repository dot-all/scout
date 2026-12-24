from datetime import date
from pathlib import Path

from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_awards import SqliteAwardRepository
from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem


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


def test_agency_summary_returns_none_when_no_awards_exist() -> None:
    assert make_repository().agency_summary("missing") is None


def test_agency_summary_aggregates_tenders_clp_amount_and_top_suppliers() -> None:
    repository = make_repository()

    summary = repository.agency_summary("a1")

    assert summary is not None
    assert summary.agency_code == "a1"
    assert summary.agency_name == "Organismo a1"
    assert summary.awards == 4
    assert summary.total_amount == 550.0
    assert summary.suppliers == 3
    assert [(s.supplier_code, s.tenders, s.amount) for s in summary.top_suppliers] == [
        ("s1", 2, 400.0),
        ("s2", 1, 150.0),
        ("s3", 1, 0.0),
    ]


def test_agency_summary_counts_split_tender_once_and_caps_top_suppliers() -> None:
    repository = SqliteAwardRepository()
    repository.replace_awards(
        [
            award("t1", "s1", "a1", 100),
            award("t1", "s2", "a1", 200),
            award("t2", "s3", "a1", 300),
            award("t3", "s4", "a1", 400),
            award("t4", "s5", "a1", 500),
            award("t5", "s6", "a1", 600),
        ]
    )

    summary = repository.agency_summary("a1", top_limit=5)

    assert summary is not None
    assert summary.awards == 5
    assert summary.suppliers == 6
    assert summary.total_amount == 2100.0
    assert len(summary.top_suppliers) == 5
    assert [s.supplier_code for s in summary.top_suppliers] == ["s6", "s5", "s4", "s3", "s2"]


def make_tender(code: str, product_codes: tuple[int, ...]) -> TenderDetail:
    buyer = Buyer(agency_code="a1", agency_name="Organismo a1", unit_name="U", region="RM")
    items = tuple(
        TenderItem(product_code=pc, category="Cat", name=f"Item {pc}", quantity=1.0)
        for pc in product_codes
    )
    return TenderDetail(
        code=code,
        name=f"Tender {code}",
        description="",
        status="Adjudicada",
        buyer=buyer,
        currency="CLP",
        items=items,
    )


def test_agency_summary_filters_by_rubro_without_duplicating_multi_item_tenders(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "scout.db"
    tenders = SqliteTenderRepository(db_path)
    tenders.save(make_tender("t1", (50202301, 50202302)))
    tenders.save(make_tender("t2", (50202399,)))
    tenders.save(make_tender("t3", (78111805,)))

    awards = SqliteAwardRepository(db_path)
    awards.replace_awards(
        [
            award("t1", "s1", "a1", 100),
            award("t2", "s1", "a1", 200),
            award("t3", "s2", "a1", 900),
        ]
    )

    by_class = awards.agency_summary("a1", rubro_codes=("50202300",))
    by_segment = awards.agency_summary("a1", rubro_codes=("78",))
    combined = awards.agency_summary("a1", rubro_codes=("50202300", "78"))
    none_found = awards.agency_summary("a1", rubro_codes=("42",))

    assert by_class is not None
    assert by_class.awards == 2
    assert by_class.total_amount == 300.0
    assert [(s.supplier_code, s.tenders, s.amount) for s in by_class.top_suppliers] == [
        ("s1", 2, 300.0)
    ]
    assert by_segment is not None
    assert by_segment.awards == 1
    assert by_segment.total_amount == 900.0
    assert combined is not None
    assert combined.awards == 3
    assert combined.total_amount == 1200.0
    assert none_found is None


def test_agency_summary_with_rubro_returns_none_when_items_table_missing() -> None:
    repository = make_repository()

    assert repository.agency_summary("a1", rubro_codes=("50202300",)) is None


def test_supplier_name_and_for_suppliers_lookup() -> None:
    repository = make_repository()

    assert repository.supplier_name("s1") == "Proveedor s1"
    assert repository.supplier_name("s3") == "Proveedor s3"
    assert repository.supplier_name("missing") is None

    found = repository.for_suppliers(["s2", "s3", "s2"])
    assert sorted((a.tender_code, a.supplier_code) for a in found) == [("t3", "s2"), ("t5", "s3")]
    assert repository.for_suppliers([]) == []


def stored_lines(repository: SqliteAwardRepository) -> list[tuple[str, float, str]]:
    rows = repository._connection.execute(  # noqa: SLF001
        "SELECT tender_code, unit_price, awarded_on FROM award_lines"
        " ORDER BY tender_code, unit_price"
    ).fetchall()
    return [tuple(row) for row in rows]  # type: ignore[misc]


def test_award_lines_are_stored_and_replaced_per_tender() -> None:
    repository = SqliteAwardRepository()
    day = date(2026, 1, 5)
    repository.replace_award_lines(
        [
            AwardLine("t1", "s1", 7, "unidad", 3.0, 400.0, "CLP", day),
            AwardLine("t2", "s1", 7, "unidad", 1.0, 800.0, "CLP", day),
        ]
    )
    repository.replace_award_lines([AwardLine("t1", "s1", 7, "unidad", 3.0, 450.0, "CLP", day)])

    assert stored_lines(repository) == [("t1", 450.0, "2026-01-05"), ("t2", 800.0, "2026-01-05")]


def test_unit_prices_are_the_pesos_lines_of_one_product_since_a_date() -> None:
    repository = SqliteAwardRepository()
    repository.replace_award_lines(
        [
            AwardLine("t1", "s1", 7, "unidad", 3.0, 400.0, "CLP", date(2026, 1, 5)),
            AwardLine("t2", "s1", 7, "unidad", 1.0, 9.0, "CLP", date(2025, 1, 5)),
            AwardLine("t3", "s1", 7, "unidad", 1.0, 9.0, "USD", date(2026, 1, 5)),
            AwardLine("t4", "s1", 8, "unidad", 1.0, 9.0, "CLP", date(2026, 1, 5)),
        ]
    )

    samples = repository.unit_prices(7, date(2026, 1, 1))

    assert [(s.tender_code, s.unit, s.unit_price) for s in samples] == [("t1", "unidad", 400.0)]
