import smtplib
from datetime import datetime
from email.message import EmailMessage

import pytest

from scout.adapters.notifiers.email import EmailNotifier, build_message, subject_for
from scout.config import SmtpSettings
from scout.domain.matching import Match
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.ports.notifier import NotificationError

SETTINGS = SmtpSettings(
    host="smtp.example.com", port=587, username="me", password="pw", sender="alerts@example.com"
)


def make_match(name: str = "Servicio de colaciones", amount: float | None = 4_800_000) -> Match:
    tender = TenderDetail(
        code="1000-1-LE26",
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer(
            agency_code="1", agency_name="Municipalidad", unit_name="U", region="Los Lagos"
        ),
        currency="CLP",
        estimated_amount=amount,
        closes_at=datetime(2026, 12, 30, 15, 0),
    )
    return Match(tender=tender, keywords=("colaciones",))


class FakeSmtp:
    def __init__(self, fail: Exception | None = None) -> None:
        self.calls: list[str] = []
        self.sent: list[EmailMessage] = []
        self._fail = fail

    def login(self, user: str, password: str) -> None:
        self.calls.append("login")

    def send_message(self, msg: EmailMessage) -> None:
        if self._fail:
            raise self._fail
        self.sent.append(msg)

    def quit(self) -> None:
        self.calls.append("quit")


def test_subject_handles_singular_and_plural() -> None:
    assert subject_for(1) == "1 licitación nueva para tu perfil"
    assert subject_for(3) == "3 licitaciones nuevas para tu perfil"


def test_message_has_text_and_html_with_the_key_facts() -> None:
    message = build_message("alerts@example.com", "owner@example.com", [make_match()])

    text = message.get_body(preferencelist=("plain",))
    html = message.get_body(preferencelist=("html",))
    assert message["To"] == "owner@example.com"
    assert text is not None and html is not None
    content = text.get_content()
    assert "Servicio de colaciones" in content
    assert "$4.800.000" in content
    assert "Cierra el 30/12/2026 15:00" in content
    assert "Calza por: colaciones" in content
    assert "idlicitacion=1000-1-LE26" in content


def test_unknown_amount_is_stated_plainly() -> None:
    message = build_message("a@example.com", "b@example.com", [make_match(amount=None)])

    body = message.get_body(preferencelist=("plain",))
    assert body is not None
    assert "Monto no informado" in body.get_content()


def test_html_escapes_tender_text() -> None:
    message = build_message(
        "a@example.com", "b@example.com", [make_match("<script>alert(1)</script>")]
    )

    html = message.get_body(preferencelist=("html",))
    assert html is not None
    assert "<script>" not in html.get_content()
    assert "&lt;script&gt;" in html.get_content()


def test_notifier_logs_in_and_sends() -> None:
    smtp = FakeSmtp()

    EmailNotifier(SETTINGS, connector=lambda settings: smtp).notify(
        "owner@example.com", [make_match()]
    )

    assert smtp.calls == ["login", "quit"]
    assert len(smtp.sent) == 1


def test_delivery_failures_become_notification_errors_without_secrets() -> None:
    smtp = FakeSmtp(fail=smtplib.SMTPAuthenticationError(535, b"bad credentials for pw"))

    with pytest.raises(NotificationError) as raised:
        EmailNotifier(SETTINGS, connector=lambda settings: smtp).notify(
            "o@example.com", [make_match()]
        )

    assert "SMTPAuthenticationError" in str(raised.value)
    assert "pw" not in str(raised.value)


def test_the_from_header_carries_the_sender_name_when_there_is_one() -> None:
    named = SmtpSettings(
        "smtp.example.com", 587, None, None, "scout@example.com", "Aseo Ventisquero"
    )
    plain = SmtpSettings("smtp.example.com", 587, None, None, "scout@example.com")
    assert named.from_header == "Aseo Ventisquero <scout@example.com>"
    assert plain.from_header == "scout@example.com"


def test_a_sender_name_with_accents_is_encoded_in_the_header() -> None:
    settings = SmtpSettings(
        "smtp.example.com", 587, None, None, "scout@example.com", "Compañía Ñuñoa"
    )
    message = build_message(settings.from_header, "owner@example.com", [make_match()])
    assert message["From"].addresses[0].display_name == "Compañía Ñuñoa"
