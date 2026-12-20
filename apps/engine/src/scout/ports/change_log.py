from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from scout.domain.tender_change import TenderChange


class ChangeLog(Protocol):
    def since(self, moment: datetime) -> Sequence[TenderChange]:
        """Changes seen at or after the moment, newest first."""
        ...

    def for_tender(self, code: str) -> Sequence[TenderChange]: ...
