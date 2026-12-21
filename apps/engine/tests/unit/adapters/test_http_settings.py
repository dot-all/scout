from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.application.manage_ticket import ManageTicket
from scout.ports.ticket_verifier import TicketCheck
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeSecretStore,
    FakeTicketVerifier,
    FakeTrackingRepository,
)

TICKET = "0123456789abcdef"


def build(
    result: TicketCheck = TicketCheck.VALID, environment: str | None = None
) -> tuple[TestClient, FakeSecretStore]:
    store = FakeSecretStore()
    app = create_app(
        FakeRepository(),
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        ticket=ManageTicket(store, FakeTicketVerifier(result), environment),
        insecure_no_auth=True,
    )
    return TestClient(app), store


def test_settings_start_empty() -> None:
    client, _ = build()
    body = client.get("/settings").json()
    assert body == {
        "storage": "fake",
        "ticket": {"configured": False, "source": None, "hint": None},
    }


def test_saving_a_ticket_never_returns_it() -> None:
    client, store = build()
    response = client.put("/settings/ticket", json={"ticket": TICKET})
    assert response.status_code == 200
    assert response.json()["verified"] is True
    assert TICKET not in response.text
    assert TICKET not in client.get("/settings").text
    assert client.get("/settings").json()["ticket"]["hint"] == "cdef"
    assert TICKET in store.values.values()


def test_rejected_ticket_is_not_saved() -> None:
    client, store = build(TicketCheck.INVALID)
    assert client.put("/settings/ticket", json={"ticket": TICKET}).status_code == 422
    assert store.values == {}


def test_unverifiable_ticket_is_saved_with_a_warning() -> None:
    client, store = build(TicketCheck.UNREACHABLE)
    body = client.put("/settings/ticket", json={"ticket": TICKET}).json()
    assert body["verified"] is False
    assert store.values


def test_malformed_tickets_are_rejected() -> None:
    client, _ = build()
    for bad in ("short", "has space in it 1234", "x" * 201):
        assert client.put("/settings/ticket", json={"ticket": bad}).status_code == 422


def test_ticket_can_be_removed() -> None:
    client, store = build()
    client.put("/settings/ticket", json={"ticket": TICKET})
    assert client.delete("/settings/ticket").status_code == 204
    assert store.values == {}


def test_environment_ticket_is_reported_as_such() -> None:
    client, _ = build(environment="env-ticket-9999")
    ticket = client.get("/settings").json()["ticket"]
    assert (ticket["source"], ticket["hint"]) == ("environment", "9999")


def test_settings_refuse_requests_that_are_not_local() -> None:
    client, _ = build()
    assert client.get("/settings", headers={"host": "evil.example.com"}).status_code == 403
    remote = TestClient(client.app, client=("203.0.113.9", 5000))
    assert remote.get("/settings").status_code == 403
    assert remote.put("/settings/ticket", json={"ticket": TICKET}).status_code == 403


def test_settings_are_absent_without_a_ticket_service() -> None:
    app = create_app(
        FakeRepository(),
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        insecure_no_auth=True,
    )
    assert TestClient(app).get("/settings").status_code == 404
