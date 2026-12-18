import httpx

from scout.adapters.sources.mercado_publico.client import BASE_URL
from scout.ports.ticket_verifier import TicketCheck

INVALID_TICKET_STATUS = 203
PROBE_CODE = "1000-1-LE20"


class MercadoPublicoTicketVerifier:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=20)

    def verify(self, ticket: str) -> TicketCheck:
        try:
            response = self._client.get(BASE_URL, params={"codigo": PROBE_CODE, "ticket": ticket})
        except httpx.TransportError:
            return TicketCheck.UNREACHABLE
        if response.status_code == INVALID_TICKET_STATUS:
            return TicketCheck.INVALID
        if response.status_code in (200, 500):
            return TicketCheck.VALID
        return TicketCheck.UNREACHABLE
