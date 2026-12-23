import smtplib
from collections.abc import Callable
from email.message import EmailMessage
from html import escape

from scout.adapters.notifiers.email import SmtpClient, connect, format_amount, format_closing
from scout.config import SmtpSettings
from scout.domain.calendar import readable
from scout.domain.digest import Digest
from scout.domain.links import public_tender_url
from scout.ports.notifier import NotificationError

FOOTER = "Es tu resumen semanal de Scout."


def digest_subject(digest: Digest) -> str:
    if digest.is_empty:
        return "Scout: correo de prueba, sin novedades esta semana"
    parts = []
    if digest.total_new:
        parts.append(f"{digest.total_new} nuevas")
    if digest.deadlines:
        parts.append(f"{len(digest.deadlines)} plazos")
    return "Tu resumen semanal de Scout: " + " · ".join(parts)


def render_digest_text(digest: Digest) -> str:
    blocks = []
    if digest.new_matches:
        lines = [f"NUEVAS PARA TI ({digest.total_new})"]
        for match in digest.new_matches:
            tender = match.tender
            lines += [
                "",
                readable(tender.name),
                f"{readable(tender.buyer.agency_name)} - {tender.buyer.region}",
                f"{format_amount(match)} | {format_closing(match)}",
                public_tender_url(tender.code),
            ]
        if digest.total_new > len(digest.new_matches):
            extra = digest.total_new - len(digest.new_matches)
            lines += ["", f"y {extra} oportunidades más en Scout."]
        blocks.append("\n".join(lines))
    if digest.deadlines:
        lines = ["PLAZOS DE LAS QUE SIGUES"]
        for deadline in digest.deadlines:
            lines += [
                "",
                readable(deadline.name),
                f"{readable(deadline.agency)} | Cierra el {deadline.closes_at:%d/%m/%Y %H:%M}",
                public_tender_url(deadline.code),
            ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + f"\n\n{FOOTER}\n"


def render_digest_html(digest: Digest) -> str:
    def heading(text: str) -> str:
        return f"<h2 style='font-size:16px;margin:24px 0 4px'>{escape(text)}</h2>"

    def row(name: str, detail: str, extra: str, code: str) -> str:
        return (
            "<div style='padding:12px 0;border-top:1px solid #e5e5ea'>"
            f"<div style='font-weight:600'>{escape(name)}</div>"
            f"<div style='color:#6e6e73;font-size:13px'>{escape(detail)}</div>"
            f"<div style='font-size:13px'>{escape(extra)}</div>"
            f"<a href='{escape(public_tender_url(code))}' style='font-size:13px'>"
            "Ver en Mercado Público</a></div>"
        )

    parts = []
    if digest.new_matches:
        parts.append(heading(f"Nuevas para ti ({digest.total_new})"))
        for match in digest.new_matches:
            tender = match.tender
            parts.append(
                row(
                    readable(tender.name),
                    f"{readable(tender.buyer.agency_name)} - {tender.buyer.region}",
                    f"{format_amount(match)} | {format_closing(match)}",
                    tender.code,
                )
            )
        if digest.total_new > len(digest.new_matches):
            extra = digest.total_new - len(digest.new_matches)
            parts.append(
                f"<p style='color:#6e6e73;font-size:13px'>y {extra} oportunidades más en Scout.</p>"
            )
    if digest.deadlines:
        parts.append(heading("Plazos de las que sigues"))
        for deadline in digest.deadlines:
            parts.append(
                row(
                    readable(deadline.name),
                    readable(deadline.agency),
                    f"Cierra el {deadline.closes_at:%d/%m/%Y %H:%M}",
                    deadline.code,
                )
            )
    return (
        '<div style="font:15px/1.5 -apple-system,Segoe UI,sans-serif;max-width:640px">'
        + "".join(parts)
        + f"<p style='color:#6e6e73;font-size:12px'>{FOOTER}</p></div>"
    )


def build_digest_message(sender: str, recipient: str, digest: Digest) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = digest_subject(digest)
    message["From"] = sender
    message["To"] = recipient
    message.set_content(render_digest_text(digest))
    message.add_alternative(render_digest_html(digest), subtype="html")
    return message


class EmailDigestNotifier:
    def __init__(
        self,
        settings: SmtpSettings,
        connector: Callable[[SmtpSettings], SmtpClient] = connect,
    ) -> None:
        self._settings = settings
        self._connector = connector

    def send(self, recipient: str, digest: Digest) -> None:
        message = build_digest_message(self._settings.from_header, recipient, digest)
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
