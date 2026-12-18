import pytest

from scout.application.get_agency_profile import GetAgencyProfile
from scout.domain.award import Award
from tests.unit.fakes import FakeAwardRepository


def award(tender: str, supplier: str, agency: str, amount: float, currency: str = "CLP") -> Award:
    return Award(
        tender_code=tender,
        supplier_code=supplier,
        supplier_name=f"Supplier {supplier}",
        agency_code=agency,
        agency_name=f"Agency {agency}",
        amount=amount,
        currency=currency,
    )


def test_returns_none_when_agency_has_no_awards() -> None:
    use_case = GetAgencyProfile(FakeAwardRepository())

    assert use_case.run("missing") is None


def test_computes_totals_shares_and_incumbent_dominance() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            award("t1", "s1", "a1", 100.0),
            award("t2", "s1", "a1", 200.0),
            award("t3", "s1", "a1", 300.0),
            award("t4", "s2", "a1", 400.0),
            award("t5", "s3", "a2", 999.0),
        ]
    )

    profile = GetAgencyProfile(awards).run("a1")

    assert profile is not None
    assert profile.agency_code == "a1"
    assert profile.agency_name == "Agency a1"
    assert profile.awards == 4
    assert profile.total_amount == 1000.0
    assert profile.suppliers == 2
    assert profile.top_supplier_share == pytest.approx(0.75)
    assert [(s.supplier_code, s.tenders, s.amount) for s in profile.top_suppliers] == [
        ("s1", 3, 600.0),
        ("s2", 1, 400.0),
    ]
    assert profile.top_suppliers[0].share_of_tenders == pytest.approx(0.75)
    assert profile.top_suppliers[0].share_of_amount == pytest.approx(0.6)
    assert profile.top_suppliers[1].share_of_tenders == pytest.approx(0.25)
    assert profile.top_suppliers[1].share_of_amount == pytest.approx(0.4)


def test_ignores_non_clp_currencies_in_amount_sums_only() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            award("t1", "s1", "a1", 500.0, "CLP"),
            award("t2", "s2", "a1", 9_999.0, "USD"),
        ]
    )

    profile = GetAgencyProfile(awards).run("a1")

    assert profile is not None
    assert profile.awards == 2
    assert profile.total_amount == 500.0
    assert profile.suppliers == 2
    assert profile.top_suppliers[0].supplier_code == "s1"
    assert profile.top_suppliers[0].share_of_amount == pytest.approx(1.0)
    assert profile.top_suppliers[1].supplier_code == "s2"
    assert profile.top_suppliers[1].amount == 0.0
    assert profile.top_suppliers[1].share_of_amount == 0.0
    assert profile.top_suppliers[1].share_of_tenders == pytest.approx(0.5)


def test_handles_agency_with_only_non_clp_awards() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards([award("t1", "s1", "a1", 500.0, "USD")])

    profile = GetAgencyProfile(awards).run("a1")

    assert profile is not None
    assert profile.awards == 1
    assert profile.total_amount == 0.0
    assert profile.top_suppliers[0].share_of_amount == 0.0
    assert profile.top_supplier_share == pytest.approx(1.0)


def test_caps_top_suppliers_at_five() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards([award(f"t{i}", f"s{i}", "a1", float(i * 100)) for i in range(1, 8)])

    profile = GetAgencyProfile(awards).run("a1")

    assert profile is not None
    assert profile.suppliers == 7
    assert len(profile.top_suppliers) == 5
    assert profile.top_suppliers[0].supplier_code == "s7"


def test_counts_split_tender_once_in_awarded_tenders() -> None:
    awards = FakeAwardRepository()
    awards.replace_awards(
        [
            award("t1", "s1", "a1", 600.0),
            award("t1", "s2", "a1", 400.0),
        ]
    )

    profile = GetAgencyProfile(awards).run("a1")

    assert profile is not None
    assert profile.awards == 1
    assert profile.suppliers == 2
    assert profile.total_amount == 1000.0
    assert profile.top_supplier_share == pytest.approx(1.0)


def test_filters_by_rubro_class_and_segment() -> None:
    awards = FakeAwardRepository(
        tender_product_codes={
            "t1": (50202301,),
            "t2": (50202399,),
            "t3": (78111801,),
        }
    )
    awards.replace_awards(
        [
            award("t1", "s1", "a1", 100.0),
            award("t2", "s1", "a1", 200.0),
            award("t3", "s2", "a1", 900.0),
        ]
    )

    by_class = GetAgencyProfile(awards).run("a1", rubro_codes=("50202300",))
    by_segment = GetAgencyProfile(awards).run("a1", rubro_codes=("78",))
    missing = GetAgencyProfile(awards).run("a1", rubro_codes=("42",))

    assert by_class is not None
    assert by_class.awards == 2
    assert by_class.total_amount == 300.0
    assert by_class.top_supplier_share == pytest.approx(1.0)
    assert by_segment is not None
    assert by_segment.awards == 1
    assert by_segment.top_suppliers[0].supplier_code == "s2"
    assert missing is None


def test_rejects_invalid_rubro_code() -> None:
    use_case = GetAgencyProfile(FakeAwardRepository())

    with pytest.raises(ValueError, match="invalid rubro code"):
        use_case.run("a1", rubro_codes=("abc",))
