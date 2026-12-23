from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from scout.domain.release import Release, is_newer
from scout.ports.release_feed import ReleaseFeed

CACHE_FOR = timedelta(hours=12)


@dataclass(frozen=True)
class UpdateStatus:
    current: str
    latest: str | None
    url: str | None
    available: bool


class CheckUpdate:
    """Tells whether a newer Scout is published. Asks the feed at most twice a day."""

    def __init__(self, feed: ReleaseFeed, current: str, now: Callable[[], datetime]) -> None:
        self._feed = feed
        self._current = current
        self._now = now
        self._asked_at: datetime | None = None
        self._release: Release | None = None

    def status(self) -> UpdateStatus:
        release = self._release_now()
        if release is None or not is_newer(release.version, self._current):
            return UpdateStatus(self._current, None, None, False)
        return UpdateStatus(self._current, release.version, release.url, True)

    def _release_now(self) -> Release | None:
        moment = self._now()
        if self._asked_at is None or moment - self._asked_at >= CACHE_FOR:
            self._release = self._feed.latest()
            self._asked_at = moment
        return self._release
