from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median, quantiles

# Priced "per unit", this says nothing: the whole job is one unit.
UNPRICEABLE_UNITS = frozenset({"global"})


@dataclass(frozen=True)
class UnitPriceSample:
    """What one awarded line cost per unit, in pesos."""

    tender_code: str
    unit: str
    unit_price: float


@dataclass(frozen=True)
class PriceBenchmark:
    product_code: int
    unit: str
    minimum: float
    typical_low: float
    median: float
    typical_high: float
    maximum: float
    lines: int
    tenders: int


def typical_range(prices: Sequence[float]) -> tuple[float, float]:
    """The middle half of the prices (25th to 75th percentile), where most purchases fall.

    A product code groups different things, so the minimum and maximum alone can be
    pesos apart from a typical purchase."""
    if len(prices) < 2:
        return prices[0], prices[0]
    low, _, high = quantiles(prices, n=4, method="inclusive")
    return low, high


def benchmarks_by_unit(
    product_code: int, samples: Sequence[UnitPriceSample]
) -> list[PriceBenchmark]:
    """One benchmark per unit of measure, the unit with most tenders first.

    Units are never mixed: a price per box and a price per unit are different things.
    """
    by_unit: dict[str, list[UnitPriceSample]] = {}
    for sample in samples:
        if sample.unit and sample.unit not in UNPRICEABLE_UNITS:
            by_unit.setdefault(sample.unit, []).append(sample)
    found = [
        PriceBenchmark(
            product_code=product_code,
            unit=unit,
            minimum=min(prices),
            typical_low=typical_range(prices)[0],
            median=median(prices),
            typical_high=typical_range(prices)[1],
            maximum=max(prices),
            lines=len(group),
            tenders=len({sample.tender_code for sample in group}),
        )
        for unit, group in by_unit.items()
        for prices in [[sample.unit_price for sample in group]]
    ]
    return sorted(found, key=lambda benchmark: (-benchmark.tenders, benchmark.unit))
