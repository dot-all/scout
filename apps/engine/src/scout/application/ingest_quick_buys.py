from dataclasses import dataclass

from scout.ports.quick_buy_source import PageCallback, QuickBuySource
from scout.ports.tender_repository import TenderRepository


@dataclass(frozen=True)
class QuickBuyIngestResult:
    open: int
    saved: int


class IngestQuickBuys:
    def __init__(self, source: QuickBuySource, repository: TenderRepository) -> None:
        self._source = source
        self._repository = repository

    def run(self, on_page: PageCallback | None = None) -> QuickBuyIngestResult:
        records = self._source.list_open(on_page)
        for record in records:
            self._repository.save(record)
        return QuickBuyIngestResult(open=len(records), saved=len(records))
