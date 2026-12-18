from collections.abc import Sequence
from typing import Protocol

from scout.domain.tender_detail import TenderDetail


class TenderRepository(Protocol):
    def known_codes(self) -> frozenset[str]: ...

    def save(self, detail: TenderDetail) -> None: ...

    def list_all(self) -> Sequence[TenderDetail]: ...
