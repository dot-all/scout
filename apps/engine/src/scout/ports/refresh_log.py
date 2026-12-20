from datetime import datetime
from typing import Protocol


class RefreshLog(Protocol):
    def last(self) -> datetime | None: ...

    def record(self, finished_at: datetime) -> None: ...
