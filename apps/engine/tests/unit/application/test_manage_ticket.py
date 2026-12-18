from scout.application.manage_ticket import TICKET_SECRET, ManageTicket
from scout.ports.ticket_verifier import TicketCheck
from tests.unit.fakes import FakeSecretStore, FakeTicketVerifier


def make(
    result: TicketCheck = TicketCheck.VALID, environment: str | None = None
) -> tuple[ManageTicket, FakeSecretStore]:
    store = FakeSecretStore()
    return ManageTicket(store, FakeTicketVerifier(result), environment), store


def test_state_is_empty_at_first() -> None:
    manage, _ = make()
    assert not manage.state().configured


def test_valid_ticket_is_stored_and_only_its_hint_is_exposed() -> None:
    manage, store = make()
    assert manage.save("0123456789abcdef") is TicketCheck.VALID
    state = manage.state()
    assert (state.configured, state.source, state.hint) == (True, "stored", "cdef")
    assert store.values[TICKET_SECRET] == "0123456789abcdef"


def test_invalid_ticket_is_not_stored() -> None:
    manage, store = make(TicketCheck.INVALID)
    assert manage.save("0123456789abcdef") is TicketCheck.INVALID
    assert store.values == {}


def test_unreachable_check_still_stores_the_ticket() -> None:
    manage, store = make(TicketCheck.UNREACHABLE)
    assert manage.save("0123456789abcdef") is TicketCheck.UNREACHABLE
    assert TICKET_SECRET in store.values


def test_environment_ticket_takes_precedence() -> None:
    manage, _ = make(environment="env-ticket-9999")
    manage.save("0123456789abcdef")
    assert manage.state().source == "environment"


def test_remove_forgets_the_stored_ticket() -> None:
    manage, _ = make()
    manage.save("0123456789abcdef")
    manage.remove()
    assert not manage.state().configured
