from collections.abc import Callable
from datetime import date, timedelta

from scout.domain.price_benchmark import PriceBenchmark, benchmarks_by_unit
from scout.ports.award_repository import AwardRepository

WINDOW_DAYS = 365


class GetPriceBenchmark:
    """What the buyers paid per unit for a product in the last twelve months."""

    def __init__(self, awards: AwardRepository, today: Callable[[], date] = date.today) -> None:
        self._awards = awards
        self._today = today

    def run(self, product_code: int) -> list[PriceBenchmark]:
        since = self._today() - timedelta(days=WINDOW_DAYS)
        return benchmarks_by_unit(product_code, self._awards.unit_prices(product_code, since))
