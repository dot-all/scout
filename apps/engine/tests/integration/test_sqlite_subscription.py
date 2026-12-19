from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite_subscription import SqliteSubscriptionRepository
from scout.domain.profile import Profile
from scout.domain.subscription import DigestSubscription

PROFILE = Profile(
    keywords=("buses",),
    exclude_keywords=("usados",),
    region_codes=("13",),
    segments=(78,),
    min_amount=100.0,
)


def test_the_subscription_round_trips_and_keeps_the_last_sent_date(tmp_path: Path) -> None:
    repository = SqliteSubscriptionRepository(tmp_path / "s.db")
    assert repository.get() is None

    repository.save(DigestSubscription("yo@example.com", PROFILE))
    repository.mark_sent(datetime(2026, 12, 19, 12, 0))
    again = SqliteSubscriptionRepository(tmp_path / "s.db").get()

    assert again == DigestSubscription("yo@example.com", PROFILE, datetime(2026, 12, 19, 12, 0))


def test_saving_again_replaces_it_and_delete_removes_it() -> None:
    repository = SqliteSubscriptionRepository()
    repository.save(DigestSubscription("a@example.com", PROFILE))
    repository.save(DigestSubscription("b@example.com", Profile()))

    assert repository.get() == DigestSubscription("b@example.com", Profile())
    repository.delete()
    assert repository.get() is None
