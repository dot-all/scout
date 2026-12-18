from datetime import datetime

import pytest

from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.send_alerts import SendAlerts
from scout.domain.profile import Profile
from scout.ports.notifier import NotificationError
from tests.unit.fakes import FakeAlertLog, FakeNotifier, FakeRepository, make_detail

NOW = datetime(2026, 12, 17, 9, 0)
EMAIL = "owner@example.com"


def build(
    codes: list[str], notifier: FakeNotifier | None = None
) -> tuple[SendAlerts, FakeAlertLog, FakeNotifier]:
    repository = FakeRepository()
    for code in codes:
        repository.save(make_detail(code, closes_at=datetime(2026, 12, 30)))
    repository.save(make_detail("closed", closes_at=datetime(2026, 12, 1)))
    log, notifier = FakeAlertLog(), notifier or FakeNotifier()
    return (
        SendAlerts(FindMatchingTenders(repository), log, notifier, now=lambda: NOW),
        log,
        notifier,
    )


def test_sends_the_open_matches_and_remembers_them() -> None:
    use_case, log, notifier = build(["a", "b"])

    result = use_case.run(EMAIL, Profile())

    assert result.sent
    assert notifier.deliveries == [(EMAIL, ["a", "b"])]
    assert log.sent_codes(EMAIL) == {"a", "b"}
    assert result.matched == 2


def test_the_same_tenders_are_not_sent_twice() -> None:
    use_case, _, notifier = build(["a", "b"])

    use_case.run(EMAIL, Profile())
    second = use_case.run(EMAIL, Profile())

    assert not second.sent
    assert second.new == 0
    assert len(notifier.deliveries) == 1


def test_nothing_is_sent_when_there_are_no_matches() -> None:
    use_case, _, notifier = build(["a"])

    result = use_case.run(EMAIL, Profile(keywords=("vigas",)))

    assert not result.sent
    assert notifier.deliveries == []


def test_max_items_leaves_the_rest_for_the_next_alert() -> None:
    use_case, log, notifier = build(["a", "b", "c"])

    first = use_case.run(EMAIL, Profile(), max_items=2)
    second = use_case.run(EMAIL, Profile(), max_items=2)

    assert first.new == 3
    assert [codes for _, codes in notifier.deliveries] == [["a", "b"], ["c"]]
    assert second.matched == 3
    assert log.sent_codes(EMAIL) == {"a", "b", "c"}


def test_dry_run_reports_without_sending_or_remembering() -> None:
    use_case, log, notifier = build(["a"])

    result = use_case.run(EMAIL, Profile(), dry_run=True)

    assert not result.sent
    assert [found.tender.code for found in result.batch] == ["a"]
    assert notifier.deliveries == []
    assert log.sent_codes(EMAIL) == frozenset()


def test_a_failed_delivery_is_not_remembered() -> None:
    use_case, log, _ = build(["a"], notifier=FakeNotifier(fail=True))

    with pytest.raises(NotificationError):
        use_case.run(EMAIL, Profile())

    assert log.sent_codes(EMAIL) == frozenset()
