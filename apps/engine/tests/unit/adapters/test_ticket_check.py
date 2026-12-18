import httpx

from scout.adapters.sources.mercado_publico.ticket_check import MercadoPublicoTicketVerifier
from scout.ports.ticket_verifier import TicketCheck


def verifier(status: int | None) -> MercadoPublicoTicketVerifier:
    def handler(request: httpx.Request) -> httpx.Response:
        if status is None:
            raise httpx.ConnectError("offline")
        return httpx.Response(status, json={})

    return MercadoPublicoTicketVerifier(httpx.Client(transport=httpx.MockTransport(handler)))


def test_accepted_ticket_is_valid() -> None:
    assert verifier(200).verify("t") is TicketCheck.VALID
    assert verifier(500).verify("t") is TicketCheck.VALID


def test_rejected_ticket_is_invalid() -> None:
    assert verifier(203).verify("t") is TicketCheck.INVALID


def test_failures_are_unreachable() -> None:
    assert verifier(None).verify("t") is TicketCheck.UNREACHABLE
    assert verifier(503).verify("t") is TicketCheck.UNREACHABLE
