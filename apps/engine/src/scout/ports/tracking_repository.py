from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from scout.domain.tracking import Tracking


class TrackingRepository(Protocol):
    def get(self, tender_code: str) -> Tracking:
        """The stored notes and checklist, or an empty one when there are none."""
        ...

    def save(self, tracking: Tracking, at: datetime) -> None:
        """Store it; an empty tracking removes whatever was stored."""
        ...

    def all(self) -> Sequence[Tracking]: ...
