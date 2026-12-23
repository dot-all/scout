import time
from pathlib import Path

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.application.load_open_data import LoadOpenData
from tests.unit.application.test_load_open_data import FakeFeed, FakeMonth
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)

HEADERS = {"x-scout-request": "1"}


def client() -> tuple[TestClient, FakeRepository]:
    repository = FakeRepository()
    loader = LoadOpenData(
        repository,
        FakeAwardRepository(),
        FakeFeed({"2026-12": FakeMonth(["A"])}),
        lambda path: FakeMonth(["from-file"]),
    )
    app = create_app(
        repository,
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        open_data=loader,
        insecure_no_auth=True,
    )
    return TestClient(app), repository


def wait_until_done(web: TestClient) -> dict[str, object]:
    for _ in range(200):
        body = web.get("/open-data").json()
        if body["state"] != "running":
            return body  # type: ignore[no-any-return]
        time.sleep(0.01)
    raise AssertionError("still running")


def test_loading_months_reports_progress_and_the_estimates() -> None:
    web, repository = client()

    started = web.post("/open-data?months=1", headers=HEADERS)
    body = wait_until_done(web)

    assert started.status_code == 202
    assert body["state"] == "done" and body["percent"] == 100 and body["tenders"] == 1
    assert body["download_mb_per_month"] > 0 and body["free_mb"] > 0
    assert "A" in repository.saved


def test_the_number_of_months_is_limited() -> None:
    web, _ = client()
    assert web.post("/open-data?months=0", headers=HEADERS).status_code == 422
    assert web.post("/open-data?months=99", headers=HEADERS).status_code == 422


def test_a_file_can_be_uploaded(tmp_path: Path) -> None:
    web, repository = client()

    response = web.post("/open-data/file", content=b"data", headers=HEADERS)
    body = wait_until_done(web)

    assert response.status_code == 202
    assert body["state"] == "done"
    assert "from-file" in repository.saved
