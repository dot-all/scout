import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from scout.application.build_digest import BuildDigest
from scout.config import SmtpSettings
from scout.domain.profile import Profile
from scout.domain.subscription import DigestSubscription
from scout.ports.digest_notifier import DigestNotifier
from scout.ports.secret_store import SecretStore
from scout.ports.subscription_repository import SubscriptionRepository

SMTP_SECRET = "smtp"


class SendOutcome(Enum):
    SENT = "sent"
    EMPTY = "empty"
    NOT_DUE = "not_due"
    NOT_SUBSCRIBED = "not_subscribed"
    NO_SMTP = "no_smtp"


@dataclass(frozen=True)
class SmtpState:
    configured: bool
    source: str | None
    host: str | None
    sender: str | None
    sender_name: str | None


def smtp_to_json(settings: SmtpSettings) -> str:
    return json.dumps(
        {
            "host": settings.host,
            "port": settings.port,
            "username": settings.username,
            "password": settings.password,
            "sender": settings.sender,
            "sender_name": settings.sender_name,
        }
    )


def smtp_from_json(raw: str) -> SmtpSettings | None:
    try:
        data = json.loads(raw)
        return SmtpSettings(
            str(data["host"]),
            int(data["port"]),
            data.get("username") or None,
            data.get("password") or None,
            str(data["sender"]),
            data.get("sender_name") or None,
        )
    except (ValueError, KeyError, TypeError):
        return None


class ManageDigest:
    """Weekly digest subscription: who gets it, with which profile, through which mail server."""

    def __init__(
        self,
        subscriptions: SubscriptionRepository,
        store: SecretStore,
        builder: BuildDigest,
        notifier_for: Callable[[SmtpSettings], DigestNotifier],
        environment_smtp: SmtpSettings | None,
    ) -> None:
        self._subscriptions = subscriptions
        self._store = store
        self._builder = builder
        self._notifier_for = notifier_for
        self._environment_smtp = environment_smtp

    def subscription(self) -> DigestSubscription | None:
        return self._subscriptions.get()

    def subscribe(self, email: str, profile: Profile) -> None:
        self._subscriptions.save(DigestSubscription(email, profile))

    def unsubscribe(self) -> None:
        self._subscriptions.delete()

    def _smtp(self) -> tuple[SmtpSettings | None, str | None]:
        if self._environment_smtp:
            return self._environment_smtp, "environment"
        raw = self._store.get(SMTP_SECRET)
        stored = smtp_from_json(raw) if raw else None
        return stored, "stored" if stored else None

    def smtp_state(self) -> SmtpState:
        settings, source = self._smtp()
        return SmtpState(
            bool(settings),
            source,
            *((settings.host, settings.sender, settings.sender_name) if settings else (None,) * 3),
        )

    def save_smtp(self, settings: SmtpSettings) -> None:
        self._store.set(SMTP_SECRET, smtp_to_json(settings))

    def remove_smtp(self) -> None:
        self._store.delete(SMTP_SECRET)

    def send(self, at: datetime, force: bool = False) -> SendOutcome:
        subscription = self._subscriptions.get()
        if subscription is None:
            return SendOutcome.NOT_SUBSCRIBED
        if not force and not subscription.is_due(at):
            return SendOutcome.NOT_DUE
        settings, _ = self._smtp()
        if settings is None:
            return SendOutcome.NO_SMTP
        digest = self._builder.run(subscription.profile, at)
        if digest.is_empty and not force:
            return SendOutcome.EMPTY
        self._notifier_for(settings).send(subscription.email, digest)
        self._subscriptions.mark_sent(at)
        return SendOutcome.SENT
