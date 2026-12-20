from collections.abc import Sequence
from typing import Protocol

from scout.domain.tender import Tender
from scout.domain.tender_detail import TenderDetail


class TenderSourceError(Exception):
    pass


class DailyLimitError(TenderSourceError):
    pass


class TenderNotFoundError(TenderSourceError):
    pass


class TenderRecordError(TenderSourceError):
    pass


class TenderSource(Protocol):
    def list_active(self) -> Sequence[Tender]: ...

    def get_detail(self, code: str) -> TenderDetail: ...
