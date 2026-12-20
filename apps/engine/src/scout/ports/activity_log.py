from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from scout.domain.activity import ActivityAction, ActivityEntry


class ActivityLog(Protocol):
    def record(
        self,
        at: datetime,
        username: str,
        action: ActivityAction,
        tender_code: str = "",
        detail: str = "",
    ) -> ActivityEntry: ...

    def recent(self, limit: int = 50) -> Sequence[ActivityEntry]: ...

    def for_tender(self, tender_code: str, limit: int = 50) -> Sequence[ActivityEntry]: ...
