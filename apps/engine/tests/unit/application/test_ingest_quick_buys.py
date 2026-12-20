from collections.abc import Sequence

from scout.application.ingest_quick_buys import IngestQuickBuys
from scout.domain.tender_detail import QUICK_BUY, TenderDetail
from scout.ports.quick_buy_source import PageCallback
from tests.unit.fakes import FakeRepository, make_detail


class FakeQuickBuys:
    def __init__(self, records: Sequence[TenderDetail]) -> None:
        self._records = records

    def list_open(self, on_page: PageCallback | None = None) -> Sequence[TenderDetail]:
        return self._records


def test_every_open_quick_buy_is_stored_and_refreshed() -> None:
    repository = FakeRepository()
    first = make_detail("1-1-COT26")
    repository.save(first)
    updated = TenderDetail(**{**first.__dict__, "name": "Changed", "kind": QUICK_BUY})

    result = IngestQuickBuys(FakeQuickBuys([updated, make_detail("2-1-COT26")]), repository).run()

    assert (result.open, result.saved) == (2, 2)
    stored = repository.get("1-1-COT26")
    assert stored is not None and stored.name == "Changed" and stored.is_quick_buy
