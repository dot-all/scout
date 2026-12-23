from typing import Protocol

from scout.domain.release import Release


class ReleaseFeed(Protocol):
    def latest(self) -> Release | None:
        """The newest published release, or None when it cannot be found out."""
        ...
