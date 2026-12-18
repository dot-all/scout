from collections.abc import Sequence
from typing import Protocol

from scout.domain.matching import Match


class NotificationError(Exception):
    pass


class Notifier(Protocol):
    def notify(self, recipient: str, matches: Sequence[Match]) -> None: ...
