from collections.abc import Sequence
from typing import Protocol

from scout.domain.tender import Tender
from scout.domain.tender_detail import TenderDetail


class TenderSource(Protocol):
    def list_active(self) -> Sequence[Tender]: ...

    def get_detail(self, code: str) -> TenderDetail: ...
