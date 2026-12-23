import smtplib
from collections.abc import Callable, Sequence
from email.message import EmailMessage
from html import escape
from typing import Protocol

from scout.config import SmtpSettings
from scout.domain.links import public_tender_url
from scout.domain.matching import Match
from scout.ports.notifier import NotificationError

SMTP_SSL_PORT = 465
LOCAL_MAIL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def is_local_host(host: str) -> bool:
    """A mail catcher on this computer has nothing to encrypt: the traffic never leaves it."""
    return host.lower() in LOCAL_MAIL_HOSTS


class SmtpClient(Protocol):
    def login(self, user: str, password: str) -> object: ...

    def send_message(self, msg: EmailMessage) -> object: ...

    def quit(self) -> object: ...


def format_amount(match: Match) -> str:
    tender = match.tender
    if tender.estimated_amount is None:
        return "Monto no informado"
    amount = f"{tender.estimated_amount:,.0f}".replace(",", ".")
    return f"${amount}" if tender.currency == "CLP" else f"{tender.currency} {amount}"


def format_closing(match: Match) -> str:
    closes_at = match.tender.closes_at
    return f"Cierra el {closes_at:%d/%m/%Y %H:%M}" if closes_at else "Sin fecha de cierre"


def subject_for(count: int) -> str:
    if count == 1:
        return "1 licitación nueva para tu perfil"
    return f"{count} licitaciones nuevas para tu perfil"


def render_text(matches: Sequence[Match]) -> str:
    blocks = []
    for match in matches:
        tender = match.tender
        lines = [
            tender.name,
            f"{tender.buyer.agency_name} - {tender.buyer.region}",
            f"{format_amount(match)} | {format_closing(match)}",
        ]
        if match.keywords:
            lines.append(f"Calza por: {', '.join(match.keywords)}")
        lines.append(public_tender_url(tender.code))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n\nLo recibes porque configuraste una alerta en Scout.\n"


def render_html(matches: Sequence[Match]) -> str:
    items = []
    for match in matches:
        tender = match.tender
        keywords = (
            f"<div style='color:#0a64d8;font-size:13px'>Calza por: "
            f"{escape(', '.join(match.keywords))}</div>"
            if match.keywords
            else ""
        )
        items.append(
            "<div style='padding:14px 0;border-top:1px solid #e5e5ea'>"
            f"<div style='font-weight:600'>{escape(tender.name)}</div>"
            f"<div style='color:#6e6e73;font-size:13px'>"
            f"{escape(tender.buyer.agency_name)} - {escape(tender.buyer.region)}</div>"
            f"<div style='font-size:13px'>{escape(format_amount(match))} | "
            f"{escape(format_closing(match))}</div>"
            f"{keywords}"
            f"<a href='{escape(public_tender_url(tender.code))}' style='font-size:13px'>"
            "Ver en Mercado Público</a></div>"
        )
    return (
        '<div style="font:15px/1.5 -apple-system,Segoe UI,sans-serif;max-width:640px">'
        + "".join(items)
        + "<p style='color:#6e6e73;font-size:12px'>"
        "Lo recibes porque configuraste una alerta en Scout.</p></div>"
    )


def build_message(sender: str, recipient: str, matches: Sequence[Match]) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject_for(len(matches))
    message["From"] = sender
    message["To"] = recipient
    message.set_content(render_text(matches))
    message.add_alternative(render_html(matches), subtype="html")
    return message


def connect(settings: SmtpSettings) -> SmtpClient:
    if settings.port == SMTP_SSL_PORT:
        return smtplib.SMTP_SSL(settings.host, settings.port, timeout=30)
    client = smtplib.SMTP(settings.host, settings.port, timeout=30)
    if not is_local_host(settings.host):
        client.starttls()
    return client


class EmailNotifier:
    def __init__(
        self,
        settings: SmtpSettings,
        connector: Callable[[SmtpSettings], SmtpClient] = connect,
    ) -> None:
        self._settings = settings
        self._connector = connector

    def notify(self, recipient: str, matches: Sequence[Match]) -> None:
        message = build_message(self._settings.from_header, recipient, matches)
        try:
            client = self._connector(self._settings)
            try:
                if self._settings.username and self._settings.password:
                    client.login(self._settings.username, self._settings.password)
                client.send_message(message)
            finally:
                client.quit()
        except (smtplib.SMTPException, OSError) as error:
            raise NotificationError(f"email delivery failed ({type(error).__name__})") from None
