from collections.abc import Callable, Sequence
from typing import Protocol

from scout.domain.tender_detail import TenderDetail

PageCallback = Callable[[int, int], None]


class QuickBuySource(Protocol):
    def list_open(self, on_page: PageCallback | None = None) -> Sequence[TenderDetail]:
        """Every quick buy open for quotes, as tender records without their item lines."""
        ...
