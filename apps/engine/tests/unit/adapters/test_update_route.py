from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.application.check_update import CheckUpdate
from scout.domain.release import Release
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)


class Feed:
    def latest(self) -> Release | None:
        return Release("9.9.9", "https://example.test/releases/9.9.9")


def client(updates: CheckUpdate | None) -> TestClient:
    app = create_app(
        FakeRepository([]),
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        updates=updates,
        insecure_no_auth=True,
    )
    return TestClient(app)


def test_the_update_route_reports_a_newer_release() -> None:
    body = client(CheckUpdate(Feed(), "0.1.2", datetime.now)).get("/update").json()
    assert body == {
        "current": "0.1.2",
        "latest": "9.9.9",
        "url": "https://example.test/releases/9.9.9",
        "available": True,
    }


def test_without_an_update_check_the_route_does_not_exist() -> None:
    assert client(None).get("/update").status_code == 404
