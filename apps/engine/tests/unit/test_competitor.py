from scout.domain.award import Award
from scout.domain.competitor import territory_hints, winners_of


def award(tender: str, supplier: str, agency: str = "a1", amount: float = 100.0) -> Award:
    return Award(tender, supplier, f"Name {supplier}", agency, "Agency", amount, "CLP")


def test_winners_put_followed_competitors_first_then_biggest_amount() -> None:
    awards = [
        award("t1", "x", amount=900),
        award("t1", "c", amount=100),
        award("t1", "y", amount=500),
    ]

    winners = winners_of(awards, {"c"})

    assert [(w.supplier_code, w.followed) for w in winners] == [
        ("c", True),
        ("x", False),
        ("y", False),
    ]


def test_winners_of_a_tender_without_awards_is_empty() -> None:
    assert winners_of([], {"c"}) == []


def test_territory_needs_at_least_two_past_tenders_at_the_agency() -> None:
    awards = [award("t1", "c"), award("t2", "c"), award("t3", "d")]

    hints = territory_hints(awards, {"c", "d"}, "a1", "open")

    assert [(h.supplier_code, h.wins) for h in hints] == [("c", 2)]


def test_territory_ignores_other_agencies_unfollowed_suppliers_and_the_tender_itself() -> None:
    awards = [
        award("t1", "c"),
        award("open", "c"),
        award("t2", "c", agency="a2"),
        award("t3", "z"),
        award("t4", "z"),
    ]

    assert territory_hints(awards, {"c"}, "a1", "open") == []


def test_territory_counts_each_tender_once() -> None:
    awards = [award("t1", "c"), award("t1", "c")]

    assert territory_hints(awards, {"c"}, "a1", "open") == []
