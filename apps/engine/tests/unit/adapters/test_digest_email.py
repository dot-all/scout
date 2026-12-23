from datetime import datetime

from scout.adapters.notifiers.digest_email import (
    build_digest_message,
    digest_subject,
    render_digest_html,
    render_digest_text,
)
from scout.domain.calendar import Deadline
from scout.domain.digest import Digest
from scout.domain.matching import Match
from scout.domain.tender_detail import Buyer, TenderDetail

NOW = datetime(2026, 12, 19, 12, 0)


def digest() -> Digest:
    tender = TenderDetail(
        code="1-2-LE26",
        name="Servicio de <buses>",
        description="",
        status="Publicada",
        buyer=Buyer("1", "Municipalidad", "U", "Región Metropolitana"),
        currency="CLP",
        estimated_amount=1_500_000,
        closes_at=datetime(2027, 1, 5, 15, 0),
    )
    deadline = Deadline("9-9-LE26", "Traslado", "Hospital", datetime(2026, 12, 21, 15, 0))
    return Digest(NOW, NOW, (Match(tender, ("buses",), 3, "name"),), 12, (deadline,))


def test_subject_counts_new_tenders_and_deadlines() -> None:
    assert digest_subject(digest()) == "Tu resumen semanal de Scout: 12 nuevas · 1 plazos"


def test_text_lists_both_sections_and_the_remaining_count() -> None:
    text = render_digest_text(digest())

    assert "NUEVAS PARA TI (12)" in text
    assert "Servicio de <buses>" in text
    assert "$1.500.000" in text
    assert "y 11 oportunidades más en Scout." in text
    assert "PLAZOS DE LAS QUE SIGUES" in text
    assert "Cierra el 21/12/2026 15:00" in text
    assert "idlicitacion=9-9-LE26" in text


def test_html_escapes_tender_names() -> None:
    html = render_digest_html(digest())

    assert "Servicio de &lt;buses&gt;" in html
    assert "<buses>" not in html


def test_message_has_a_text_and_an_html_part() -> None:
    message = build_digest_message("scout@example.com", "yo@example.com", digest())

    assert message["To"] == "yo@example.com"
    assert message.get_body(("plain",)) is not None
    assert message.get_body(("html",)) is not None


def test_only_this_computer_skips_the_encrypted_upgrade() -> None:
    from scout.adapters.notifiers.email import is_local_host

    assert is_local_host("localhost") and is_local_host("127.0.0.1")
    assert not is_local_host("smtp.gmail.com")
    assert not is_local_host("localhost.example.com")
