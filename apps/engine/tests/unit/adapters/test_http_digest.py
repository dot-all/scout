from dataclasses import replace
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.application.build_digest import BuildDigest
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.manage_digest import ManageDigest
from scout.config import SmtpSettings
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeDigestNotifier,
    FakeFollowRepository,
    FakeRepository,
    FakeSecretStore,
    FakeSubscriptionRepository,
    FakeTrackingRepository,
    make_detail,
)

NOW = datetime(2026, 12, 19, 12, 0)
SMTP = {
    "host": "smtp.example.com",
    "port": 587,
    "username": "u",
    "password": "p",
    "sender": "s@example.com",
}
PROFILE = {"keywords": ["tender"], "exclude": []}


def build_client(environment: SmtpSettings | None = None) -> tuple[TestClient, FakeDigestNotifier]:
    repository = FakeRepository()
    repository.save(
        replace(
            make_detail("t1", closes_at=NOW + timedelta(days=10)),
            published_at=NOW - timedelta(days=1),
        )
    )
    follows = FakeFollowRepository()
    notifier = FakeDigestNotifier()
    manage = ManageDigest(
        FakeSubscriptionRepository(),
        FakeSecretStore(),
        BuildDigest(FindMatchingTenders(repository), repository, follows),
        lambda _settings: notifier,
        environment,
    )
    app = create_app(
        repository,
        FakeAwardRepository(),
        follows,
        FakeTrackingRepository(),
        now=lambda: NOW,
        digest=manage,
        insecure_no_auth=True,
    )
    return TestClient(app), notifier


def test_the_subscription_is_created_read_and_removed() -> None:
    client, _ = build_client()
    assert client.get("/settings/digest").json()["subscribed"] is False

    created = client.put("/settings/digest", json={"email": "yo@example.com", "profile": PROFILE})
    assert created.json()["subscribed"] is True
    assert created.json()["email"] == "yo@example.com"

    assert client.delete("/settings/digest").status_code == 204
    assert client.get("/settings/digest").json()["subscribed"] is False


def test_a_bad_email_is_rejected() -> None:
    client, _ = build_client()

    response = client.put("/settings/digest", json={"email": "nope", "profile": PROFILE})

    assert response.status_code == 422


def test_the_mail_server_is_saved_without_returning_the_password() -> None:
    client, _ = build_client()

    saved = client.put("/settings/smtp", json=SMTP)

    assert saved.json()["smtp"] == {
        "configured": True,
        "source": "stored",
        "host": "smtp.example.com",
        "sender": "s@example.com",
        "sender_name": None,
    }
    assert "p" != saved.text and '"password"' not in saved.text
    client.delete("/settings/smtp")
    assert client.get("/settings/digest").json()["smtp"]["configured"] is False


def test_the_sender_name_is_saved_and_a_line_break_in_it_is_refused() -> None:
    client, _ = build_client()

    saved = client.put("/settings/smtp", json={**SMTP, "sender_name": " Aseo Ventisquero "})
    refused = client.put("/settings/smtp", json={**SMTP, "sender_name": "A\nBcc: x@y.cl"})

    assert saved.json()["smtp"]["sender_name"] == "Aseo Ventisquero"
    assert refused.status_code == 422


def test_send_now_reports_the_outcome() -> None:
    client, notifier = build_client()
    assert client.post("/settings/digest/send").json() == {"outcome": "not_subscribed"}
    client.put("/settings/digest", json={"email": "yo@example.com", "profile": PROFILE})
    assert client.post("/settings/digest/send").json() == {"outcome": "no_smtp"}
    client.put("/settings/smtp", json=SMTP)

    assert client.post("/settings/digest/send").json() == {"outcome": "sent"}
    assert len(notifier.sent) == 1
