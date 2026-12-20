from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from scout.domain.follow import Follow, FollowStatus


class FollowRepository(Protocol):
    def set_status(self, tender_code: str, status: FollowStatus, at: datetime) -> None: ...

    def set_archived(self, tender_code: str, archived: bool | None) -> bool:
        """False when the tender is not followed."""
        ...

    def remove(self, tender_code: str) -> None: ...

    def all(self) -> Sequence[Follow]: ...
