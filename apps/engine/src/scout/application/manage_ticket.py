from dataclasses import dataclass

from scout.ports.secret_store import SecretStore
from scout.ports.ticket_verifier import TicketCheck, TicketVerifier

TICKET_SECRET = "mercado_publico_ticket"
HINT_LENGTH = 4


@dataclass(frozen=True)
class TicketState:
    configured: bool
    source: str | None
    hint: str | None


def hint_of(ticket: str) -> str:
    return ticket[-HINT_LENGTH:]


class ManageTicket:
    def __init__(
        self, store: SecretStore, verifier: TicketVerifier, environment_ticket: str | None
    ) -> None:
        self._store = store
        self._verifier = verifier
        self._environment_ticket = environment_ticket

    @property
    def storage(self) -> str:
        return self._store.kind

    def state(self) -> TicketState:
        if self._environment_ticket:
            return TicketState(True, "environment", hint_of(self._environment_ticket))
        stored = self._store.get(TICKET_SECRET)
        if stored:
            return TicketState(True, "stored", hint_of(stored))
        return TicketState(False, None, None)

    def current(self) -> str | None:
        return self._environment_ticket or self._store.get(TICKET_SECRET)

    def save(self, ticket: str) -> TicketCheck:
        result = self._verifier.verify(ticket)
        if result is not TicketCheck.INVALID:
            self._store.set(TICKET_SECRET, ticket)
        return result

    def remove(self) -> None:
        self._store.delete(TICKET_SECRET)
