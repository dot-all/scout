from collections.abc import Iterable
from datetime import datetime
from typing import Protocol


class AlertLog(Protocol):
    def sent_codes(self, recipient: str) -> frozenset[str]: ...

    def mark_sent(self, recipient: str, codes: Iterable[str], sent_at: datetime) -> None: ...
