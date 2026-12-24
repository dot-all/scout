from datetime import date

from scout.application.get_price_benchmark import GetPriceBenchmark
from scout.domain.award import AwardLine
from scout.domain.price_benchmark import UnitPriceSample, benchmarks_by_unit
from tests.unit.fakes import FakeAwardRepository

TODAY = date(2026, 12, 24)


def sample(tender: str, price: float, unit: str = "unidad") -> UnitPriceSample:
    return UnitPriceSample(tender, unit, price)


def line(
    tender: str,
    price: float,
    unit: str = "unidad",
    day: date = date(2026, 6, 1),
    currency: str = "CLP",
    product: int = 7,
) -> AwardLine:
    return AwardLine(tender, "s1", product, unit, 1.0, price, currency, day)


def test_minimum_median_maximum_and_counts_per_unit() -> None:
    [benchmark] = benchmarks_by_unit(
        7, [sample("t1", 100), sample("t1", 300), sample("t2", 200), sample("t3", 900)]
    )

    assert (benchmark.minimum, benchmark.median, benchmark.maximum) == (100, 250, 900)
    assert (benchmark.lines, benchmark.tenders) == (4, 3)


def test_the_typical_range_ignores_a_wild_price_at_either_end() -> None:
    prices = [1, 100, 110, 120, 130, 140, 150, 160, 18_000_000]
    [benchmark] = benchmarks_by_unit(7, [sample(f"t{i}", p) for i, p in enumerate(prices)])

    assert (benchmark.typical_low, benchmark.median, benchmark.typical_high) == (110, 130, 150)
    assert (benchmark.minimum, benchmark.maximum) == (1, 18_000_000)


def test_a_single_price_is_its_own_range() -> None:
    [benchmark] = benchmarks_by_unit(7, [sample("t1", 500)])

    assert (benchmark.typical_low, benchmark.median, benchmark.typical_high) == (500, 500, 500)


def test_units_are_never_mixed_and_the_one_with_more_tenders_comes_first() -> None:
    found = benchmarks_by_unit(
        7, [sample("t1", 10, "caja"), sample("t2", 20, "unidad"), sample("t3", 30, "unidad")]
    )

    assert [(b.unit, b.tenders) for b in found] == [("unidad", 2), ("caja", 1)]


def test_the_global_unit_and_empty_units_are_left_out() -> None:
    assert benchmarks_by_unit(7, [sample("t1", 10, "global"), sample("t2", 10, "")]) == []


def test_the_same_tender_counts_once_however_many_lines() -> None:
    [benchmark] = benchmarks_by_unit(7, [sample("t1", 10), sample("t1", 20)])

    assert (benchmark.lines, benchmark.tenders) == (2, 1)


def test_only_the_last_twelve_months_in_pesos_of_that_product_count() -> None:
    awards = FakeAwardRepository()
    awards.replace_award_lines(
        [
            line("t1", 100, day=date(2026, 12, 24)),
            line("t2", 300, day=date(2025, 12, 24)),
            line("t3", 999, day=date(2025, 12, 23)),
            line("t4", 999, currency="USD"),
            line("t5", 999, product=8),
        ]
    )

    [benchmark] = GetPriceBenchmark(awards, lambda: TODAY).run(7)

    assert (benchmark.minimum, benchmark.maximum, benchmark.tenders) == (100, 300, 2)


def test_a_product_nobody_has_been_paid_for_has_no_benchmark() -> None:
    assert GetPriceBenchmark(FakeAwardRepository(), lambda: TODAY).run(7) == []


def test_a_part_awarded_line_is_priced_per_unit_awarded() -> None:
    awards = FakeAwardRepository()
    awards.replace_award_lines([AwardLine("t1", "s1", 7, "unidad", 3.0, 400.0, "CLP", TODAY)])

    [benchmark] = GetPriceBenchmark(awards, lambda: TODAY).run(7)

    assert benchmark.median == 400.0
