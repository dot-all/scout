"""Sign-in is required in every mode; only SCOUT_INSECURE_NO_AUTH=1 turns it off."""

import io
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from scout import cli
from scout.adapters.http.app import create_app
from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_follows import SqliteFollowRepository
from scout.adapters.persistence.sqlite_tracking import SqliteTrackingRepository
from scout.adapters.persistence.sqlite_watchlist import SqliteWatchlistRepository
from scout.adapters.secrets.file_store import EncryptedFileStore
from scout.config import Settings
from scout.domain.follow import FollowStatus
from scout.domain.tracking import Tracking
from scout.team_access import INSECURE_NO_AUTH, insecure_no_auth
from tests.unit.adapters.test_organization_isolation import make_tender
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)
from tests.unit.team_helpers import PASSWORD, WRITE, build_access, sign_in

SEVEN_DAYS = 7 * 24 * 3600


@pytest.fixture(autouse=True)
def quick_local_build(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(INSECURE_NO_AUTH, raising=False)
    monkeypatch.setattr(cli, "open_secret_store", EncryptedFileStore)
    monkeypatch.setattr(cli, "build_access", build_access)


def local_app(db_path: Path, team: bool = False) -> FastAPI:
    repository = SqliteTenderRepository(db_path)
    return cli.build_app(repository, db_path, Settings(db_path, None, None), team=team)


def create_owner(client: TestClient) -> None:
    response = client.post(
        "/auth/setup", json={"username": "ana", "password": PASSWORD}, headers=WRITE
    )
    assert response.status_code == 200, response.text


def test_a_new_local_database_shows_no_data_until_the_owner_exists(tmp_path: Path) -> None:
    client = TestClient(local_app(tmp_path / "scout.db"))

    state = client.get("/auth/state").json()
    assert state["mode"] == "team"
    assert state["needs_setup"] is True
    assert state["shared"] is False
    for path in ("/tenders", "/follows", "/settings", "/documents", "/competitors/lost"):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json() == {"detail": "setup_required"}
    assert client.put("/follows/T-1", json={"status": "saved"}).status_code == 403


def test_data_needs_a_session_once_the_owner_exists(tmp_path: Path) -> None:
    db_path = tmp_path / "scout.db"
    create_owner(TestClient(local_app(db_path)))
    stranger = TestClient(local_app(db_path))

    for path in (
        "/tenders",
        "/follows",
        "/settings",
        "/settings/calendar",
        "/calendar.ics",
        "/export/saved.csv",
        "/competitors/lost",
        "/docs",
        "/openapi.json",
    ):
        response = stranger.get(path)
        assert response.status_code == 401, path
        assert response.json() == {"detail": "sign_in_required"}, path
    blocked = stranger.put("/settings/ticket", json={"ticket": "ABCDEFGH-1234"}, headers=WRITE)
    assert blocked.status_code == 401


def test_setup_keeps_the_data_of_a_database_used_without_accounts(tmp_path: Path) -> None:
    db_path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(db_path)
    repository.save(make_tender("T-1", "Colaciones"))
    repository.save(make_tender("T-2", "Buses"))
    at = datetime(2026, 12, 1, 10, 0)
    SqliteFollowRepository(db_path).set_status("T-1", FollowStatus.SAVED, at)
    SqliteFollowRepository(db_path).set_status("T-2", FollowStatus.DISCARDED, at)
    SqliteTrackingRepository(db_path).save(Tracking("T-1", note="Llamar al municipio"), at)
    SqliteWatchlistRepository(db_path).add("SUP-1", "Proveedor Uno", at)
    client = TestClient(local_app(db_path))

    assert client.get("/auth/state").json()["needs_setup"] is True
    create_owner(client)

    follows = {f["tender_code"]: f["status"] for f in client.get("/follows").json()}
    assert follows == {"T-1": "saved", "T-2": "discarded"}
    assert client.get("/tenders/T-1/tracking").json()["note"] == "Llamar al municipio"
    assert [s["supplier_code"] for s in client.get("/watchlist").json()] == ["SUP-1"]
    saved = client.get("/tenders", params={"view": "saved"}).json()
    assert [t["code"] for t in saved["items"]] == ["T-1"]
    assert not (tmp_path / "orgs").exists()


def test_setup_names_the_organization_for_a_single_user(tmp_path: Path) -> None:
    client = TestClient(local_app(tmp_path / "scout.db"))
    create_owner(client)

    user = client.get("/auth/state").json()["user"]
    assert user["username"] == "ana"
    assert user["role"]["template"] == "owner"
    assert user["organization"]["id"] == 1


def test_a_second_setup_is_refused(tmp_path: Path) -> None:
    db_path = tmp_path / "scout.db"
    create_owner(TestClient(local_app(db_path)))

    again = TestClient(local_app(db_path)).post(
        "/auth/setup", json={"username": "eve", "password": PASSWORD}, headers=WRITE
    )
    assert again.status_code == 409
    assert again.json() == {"detail": "setup_done"}


def test_sign_in_after_a_restart_and_wrong_passwords(tmp_path: Path) -> None:
    db_path = tmp_path / "scout.db"
    create_owner(TestClient(local_app(db_path)))
    restarted = TestClient(local_app(db_path))

    wrong = restarted.post(
        "/auth/login", json={"username": "ana", "password": "not the password"}, headers=WRITE
    )
    assert wrong.status_code == 401
    assert wrong.json() == {"detail": "invalid_credentials"}
    sign_in(restarted, "ana")
    assert restarted.get("/follows").status_code == 200
    assert restarted.post("/auth/logout", headers=WRITE).status_code == 204
    assert restarted.get("/follows").status_code == 401


def test_the_session_cookie_lasts_seven_days(tmp_path: Path) -> None:
    client = TestClient(local_app(tmp_path / "scout.db"))
    response = client.post(
        "/auth/setup", json={"username": "ana", "password": PASSWORD}, headers=WRITE
    )

    cookie = response.headers["set-cookie"]
    assert cookie.startswith("scout_session=")
    assert f"Max-Age={SEVEN_DAYS}" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "expires=" in cookie.lower()


def test_health_the_page_and_the_calendar_feed_stay_open(tmp_path: Path) -> None:
    db_path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(db_path)
    repository.save(make_tender("T-1", "Colaciones"))
    owner = TestClient(local_app(db_path))
    anonymous = TestClient(owner.app)

    assert anonymous.get("/health").json()["status"] == "ok"
    assert anonymous.get("/").status_code == 200
    assert "text/html" in anonymous.get("/").headers["content-type"]
    create_owner(owner)
    assert owner.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 200
    token = owner.put("/settings/calendar", headers=WRITE).json()["token"]

    feed = anonymous.get(f"/calendar/{token}.ics")
    assert feed.status_code == 200
    assert "T-1" in feed.text
    assert anonymous.get("/calendar/not-the-token.ics").status_code == 404
    assert anonymous.get("/health").status_code == 200
    assert anonymous.get("/index.html").status_code == 200


def test_a_local_server_only_answers_to_its_own_address(tmp_path: Path) -> None:
    client = TestClient(local_app(tmp_path / "scout.db"))

    for host in ("127.0.0.1:8000", "localhost:8000", "[::1]:8000", "192.168.1.20:8000"):
        assert client.get("/health", headers={"host": host}).status_code == 200, host
    rebound = client.post(
        "/auth/setup",
        json={"username": "eve", "password": PASSWORD},
        headers={**WRITE, "host": "attacker.example", "origin": "http://attacker.example"},
    )
    assert rebound.status_code == 421
    assert client.get("/auth/state").json()["needs_setup"] is True


def test_a_shared_server_answers_to_its_host_name(tmp_path: Path) -> None:
    client = TestClient(local_app(tmp_path / "scout.db", team=True))

    response = client.get("/auth/state", headers={"host": "scout.example.com"})
    assert response.status_code == 200
    assert response.json()["shared"] is True
    assert client.get("/tenders", headers={"host": "scout.example.com"}).status_code == 401


def test_the_team_flag_is_still_accepted() -> None:
    args = cli.build_parser().parse_args(["serve", "--team", "--host", "0.0.0.0"])

    assert args.team is True
    assert cli.build_parser().parse_args(["serve"]).team is False


def test_only_the_environment_variable_turns_sign_in_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(INSECURE_NO_AUTH, "1")
    db_path = tmp_path / "scout.db"
    SqliteTenderRepository(db_path).save(make_tender("T-1", "Colaciones"))
    client = TestClient(local_app(db_path))

    assert "Sign-in is OFF" in capsys.readouterr().err
    assert client.get("/auth/state").json() == {
        "mode": "insecure",
        "needs_setup": False,
        "user": None,
        "shared": False,
    }
    assert client.get("/tenders", params={"open_only": False}).json()["total"] == 1


@pytest.mark.parametrize("value", ["", "0", "true", "yes", "2"])
def test_other_values_keep_sign_in_on(value: str) -> None:
    err = io.StringIO()

    assert insecure_no_auth({INSECURE_NO_AUTH: value}, err) is False
    assert err.getvalue() == ""


def test_the_app_refuses_to_start_without_sign_in_unless_asked() -> None:
    with pytest.raises(ValueError, match="insecure_no_auth"):
        create_app(
            FakeRepository(),
            FakeAwardRepository(),
            FakeFollowRepository(),
            FakeTrackingRepository(),
        )


def test_the_change_log_answers_to_a_signed_in_user(tmp_path: Path) -> None:
    client = TestClient(local_app(tmp_path / "scout.db"))
    create_owner(client)

    assert client.get("/changes").status_code == 200
    assert client.get("/tenders/T-1/changes").status_code == 200
