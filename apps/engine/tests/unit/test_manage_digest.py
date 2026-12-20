from dataclasses import replace
from datetime import datetime, timedelta

from scout.application.build_digest import BuildDigest
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.manage_digest import ManageDigest, SendOutcome
from scout.config import SmtpSettings
from scout.domain.profile import Profile
from tests.unit.fakes import (
    FakeDigestNotifier,
    FakeFollowRepository,
    FakeRepository,
    FakeSecretStore,
    FakeSubscriptionRepository,
    make_detail,
)

NOW = datetime(2026, 12, 19, 12, 0)
SMTP = SmtpSettings("smtp.example.com", 587, "user", "secret", "scout@example.com")


def build(
    environment: SmtpSettings | None = None, with_tender: bool = True
) -> tuple[ManageDigest, FakeSubscriptionRepository, FakeSecretStore, FakeDigestNotifier]:
    repository = FakeRepository()
    if with_tender:
        repository.save(
            replace(
                make_detail("t1", closes_at=NOW + timedelta(days=10)),
                published_at=NOW - timedelta(days=1),
            )
        )
    subscriptions = FakeSubscriptionRepository()
    store = FakeSecretStore()
    notifier = FakeDigestNotifier()
    manage = ManageDigest(
        subscriptions,
        store,
        BuildDigest(FindMatchingTenders(repository), repository, FakeFollowRepository()),
        lambda _settings: notifier,
        environment,
    )
    return manage, subscriptions, store, notifier


def test_without_a_subscription_nothing_is_sent() -> None:
    manage, *_ = build(SMTP)

    assert manage.send(NOW) is SendOutcome.NOT_SUBSCRIBED


def test_without_mail_settings_nothing_is_sent() -> None:
    manage, *_ = build()
    manage.subscribe("yo@example.com", Profile())

    assert manage.send(NOW) is SendOutcome.NO_SMTP


def test_a_stored_server_is_used_and_the_environment_one_wins() -> None:
    manage, _, _, notifier = build()
    manage.save_smtp(SMTP)
    manage.subscribe("yo@example.com", Profile())

    state = manage.smtp_state()

    assert (state.configured, state.source, state.host) == (True, "stored", "smtp.example.com")
    assert manage.send(NOW) is SendOutcome.SENT
    assert notifier.sent[0][0] == "yo@example.com"
    other, *_ = build(SMTP)
    assert other.smtp_state().source == "environment"
    manage.remove_smtp()
    assert not manage.smtp_state().configured


def test_it_sends_once_a_week_unless_forced() -> None:
    manage, subscriptions, _, notifier = build(SMTP)
    manage.subscribe("yo@example.com", Profile())

    assert manage.send(NOW) is SendOutcome.SENT
    assert manage.send(NOW + timedelta(days=3)) is SendOutcome.NOT_DUE
    assert manage.send(NOW + timedelta(days=3), force=True) is SendOutcome.SENT
    assert manage.send(NOW + timedelta(days=11)) is SendOutcome.EMPTY
    assert len(notifier.sent) == 2
    assert subscriptions.get() is not None


def test_an_empty_week_sends_nothing_and_does_not_count_as_sent() -> None:
    manage, subscriptions, _, notifier = build(SMTP, with_tender=False)
    manage.subscribe("yo@example.com", Profile())

    assert manage.send(NOW) is SendOutcome.EMPTY
    assert notifier.sent == []
    assert subscriptions.get() is not None and subscriptions.get().last_sent_at is None  # type: ignore[union-attr]


def test_a_forced_send_goes_out_even_without_news() -> None:
    manage, _, _, notifier = build(SMTP, with_tender=False)
    manage.subscribe("yo@example.com", Profile())

    assert manage.send(NOW, force=True) is SendOutcome.SENT
    assert len(notifier.sent) == 1


def test_unsubscribing_removes_it() -> None:
    manage, *_ = build(SMTP)
    manage.subscribe("yo@example.com", Profile())

    manage.unsubscribe()

    assert manage.subscription() is None
