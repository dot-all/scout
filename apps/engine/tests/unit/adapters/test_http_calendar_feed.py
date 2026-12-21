from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.application.manage_calendar_feed import ManageCalendarFeed
from scout.domain.follow import FollowStatus
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeSecretStore,
    FakeTrackingRepository,
    make_detail,
)

NOW = datetime(2026, 12, 19, 12, 0)


def build_client() -> TestClient:
    repository = FakeRepository()
    repository.save(make_detail("t1", closes_at=datetime(2026, 12, 30, 15, 0)))
    follows = FakeFollowRepository()
    follows.set_status("t1", FollowStatus.SAVED, NOW)
    app = create_app(
        repository,
        FakeAwardRepository(),
        follows,
        FakeTrackingRepository(),
        now=lambda: NOW,
        calendar_feed=ManageCalendarFeed(FakeSecretStore()),
        insecure_no_auth=True,
    )
    return TestClient(app)


def test_there_is_no_address_until_one_is_created() -> None:
    client = build_client()

    assert client.get("/settings/calendar").json() == {"token": None}
    assert client.get("/calendar/anything.ics").status_code == 404


def test_the_secret_address_serves_the_deadlines_and_only_that_one() -> None:
    client = build_client()
    token = client.put("/settings/calendar").json()["token"]

    served = client.get(f"/calendar/{token}.ics")

    assert served.status_code == 200
    assert "UID:t1@scout" in served.text
    assert client.get("/calendar/other.ics").status_code == 404
    assert len(token) >= 30


def test_a_new_address_replaces_the_old_and_revoking_closes_it() -> None:
    client = build_client()
    first = client.put("/settings/calendar").json()["token"]
    second = client.put("/settings/calendar").json()["token"]

    assert first != second
    assert client.get(f"/calendar/{first}.ics").status_code == 404
    assert client.get(f"/calendar/{second}.ics").status_code == 200
    assert client.delete("/settings/calendar").status_code == 204
    assert client.get(f"/calendar/{second}.ics").status_code == 404
