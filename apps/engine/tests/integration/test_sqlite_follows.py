from datetime import datetime

from scout.adapters.persistence.sqlite_follows import SqliteFollowRepository
from scout.domain.follow import FollowStatus

NOW = datetime(2026, 12, 18, 10, 0)


def test_status_can_be_set_changed_and_removed() -> None:
    repository = SqliteFollowRepository()

    repository.set_status("a", FollowStatus.SAVED, NOW)
    repository.set_status("b", FollowStatus.DISCARDED, datetime(2026, 12, 18, 11, 0))
    repository.set_status("a", FollowStatus.DISCARDED, datetime(2026, 12, 18, 12, 0))
    repository.remove("b")

    found = repository.all()
    assert [(f.tender_code, f.status) for f in found] == [("a", FollowStatus.DISCARDED)]
    assert found[0].updated_at == datetime(2026, 12, 18, 12, 0)


def test_removing_something_unknown_does_nothing() -> None:
    SqliteFollowRepository().remove("zzz")


def test_archiving_is_a_three_way_flag_and_a_new_status_resets_it() -> None:
    repository = SqliteFollowRepository()
    repository.set_status("a", FollowStatus.APPLIED, NOW)

    assert repository.all()[0].archived is None
    assert repository.set_archived("a", True)
    assert repository.all()[0].archived is True
    assert repository.set_archived("a", False)
    assert repository.all()[0].archived is False
    repository.set_archived("a", True)
    repository.set_status("a", FollowStatus.WON, NOW)

    assert repository.all()[0].archived is None


def test_archiving_something_not_followed_reports_it() -> None:
    assert SqliteFollowRepository().set_archived("zzz", True) is False
