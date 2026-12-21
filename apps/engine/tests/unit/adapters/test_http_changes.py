from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.domain.follow import FollowStatus
from scout.domain.tender_change import TenderChange
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)

NOW = datetime(2026, 12, 20, 12, 0)


class FakeChangeLog:
    def __init__(self, changes: list[TenderChange]) -> None:
        self._changes = changes

    def since(self, moment: datetime) -> list[TenderChange]:
        return [c for c in self._changes if c.seen_at >= moment]

    def for_tender(self, code: str) -> list[TenderChange]:
        return [c for c in self._changes if c.tender_code == code]


def test_changes_list_only_followed_tenders_inside_the_window() -> None:
    repository = FakeRepository(["1-L126", "2-L126"])
    follows = FakeFollowRepository()
    follows.set_status("1-L126", FollowStatus.SAVED, NOW)
    log = FakeChangeLog(
        [
            TenderChange("1-L126", "closing", "a", "b", datetime(2026, 12, 19)),
            TenderChange("2-L126", "status", "x", "y", datetime(2026, 12, 19)),
            TenderChange("1-L126", "status", "x", "y", datetime(2026, 10, 1)),
        ]
    )
    client = TestClient(
        create_app(
            repository,
            FakeAwardRepository(),
            follows,
            FakeTrackingRepository(),
            now=lambda: NOW,
            changes=log,
            insecure_no_auth=True,
        )
    )

    body = client.get("/changes").json()

    assert [(c["tender_code"], c["field"], c["name"]) for c in body] == [
        ("1-L126", "closing", "Tender 1-L126")
    ]
    assert len(client.get("/tenders/2-L126/changes").json()) == 1
