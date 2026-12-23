from datetime import datetime, timedelta

from scout.application.check_update import CACHE_FOR, CheckUpdate
from scout.domain.release import Release, is_newer


class FakeFeed:
    def __init__(self, release: Release | None) -> None:
        self.release = release
        self.calls = 0

    def latest(self) -> Release | None:
        self.calls += 1
        return self.release


class Clock:
    def __init__(self) -> None:
        self.moment = datetime(2026, 12, 23, 9, 0)

    def __call__(self) -> datetime:
        return self.moment


def test_a_newer_release_is_offered_with_its_address() -> None:
    feed = FakeFeed(Release("0.2.0", "https://example.test/0.2.0"))
    status = CheckUpdate(feed, "0.1.2", Clock()).status()
    assert status.available
    assert (status.latest, status.url) == ("0.2.0", "https://example.test/0.2.0")


def test_the_same_or_an_older_release_is_not_offered() -> None:
    for published in ("0.1.2", "0.1.1"):
        feed = FakeFeed(Release(published, "https://example.test"))
        assert not CheckUpdate(feed, "0.1.2", Clock()).status().available


def test_an_unreachable_feed_offers_nothing() -> None:
    status = CheckUpdate(FakeFeed(None), "0.1.2", Clock()).status()
    assert not status.available and status.latest is None


def test_the_feed_is_asked_again_only_after_the_cache_expires() -> None:
    feed = FakeFeed(Release("0.2.0", "https://example.test"))
    clock = Clock()
    check = CheckUpdate(feed, "0.1.2", clock)
    check.status()
    check.status()
    assert feed.calls == 1
    clock.moment += CACHE_FOR + timedelta(minutes=1)
    check.status()
    assert feed.calls == 2


def test_versions_compare_by_number_not_by_text() -> None:
    assert is_newer("0.10.0", "0.9.9")
    assert is_newer("v1.0.0", "0.9.9")
    assert not is_newer("1.0.0-rc1", "0.9.9")
