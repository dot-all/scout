from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from scout.adapters.http.access import required_permission
from scout.adapters.http.app import create_app
from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
from scout.application.manage_access import ManageAccess
from scout.domain.access import Permission
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)

NOW = datetime(2026, 12, 20, 12, 0)
PASSWORD = "correct horse battery"
WRITE = {"X-Scout-Request": "1"}


class QuickHasher:
    def hash(self, password: str) -> str:
        return "h:" + password

    def verify(self, password: str, stored: str) -> bool:
        return stored == "h:" + password


def build_client(path: Path) -> TestClient:
    access = ManageAccess(SqliteUserRepository(path), SqliteSessionStore(path), QuickHasher())
    app = create_app(
        FakeRepository(),
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        now=lambda: NOW,
        access=access,
    )
    return TestClient(app)


def sign_in(client: TestClient, username: str) -> None:
    response = client.post(
        "/auth/login", json={"username": username, "password": PASSWORD}, headers=WRITE
    )
    assert response.status_code == 200


def setup_team(path: Path) -> TestClient:
    client = build_client(path)
    assert (
        client.post(
            "/auth/setup", json={"username": "ana", "password": PASSWORD}, headers=WRITE
        ).status_code
        == 200
    )
    return client


def test_permission_map() -> None:
    assert required_permission("GET", "/tenders") is Permission.VIEW
    assert required_permission("PUT", "/follows/1-2-LE26") is Permission.EDIT_LIST
    assert required_permission("POST", "/documents") is Permission.MANAGE_DOCUMENTS
    assert required_permission("GET", "/documents") is Permission.VIEW
    assert required_permission("PUT", "/settings/ticket") is Permission.MANAGE_SETTINGS
    assert required_permission("GET", "/settings") is Permission.MANAGE_SETTINGS
    assert required_permission("POST", "/refresh") is Permission.MANAGE_SETTINGS
    assert required_permission("GET", "/refresh") is Permission.VIEW
    assert required_permission("GET", "/users") is Permission.MANAGE_USERS
    assert required_permission("GET", "/export/all.xlsx") is Permission.VIEW


def test_before_setup_the_api_asks_for_setup_and_the_page_is_open(tmp_path: Path) -> None:
    client = build_client(tmp_path / "t.db")

    assert client.get("/auth/state").json() == {"mode": "team", "needs_setup": True, "user": None}
    assert client.get("/tenders").json() == {"detail": "setup_required"}
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_setup_signs_the_owner_in_and_closes_setup(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")

    state = client.get("/auth/state").json()
    assert state["user"]["username"] == "ana" and state["user"]["role"] == "owner"
    assert client.get("/tenders").status_code == 200
    again = client.post(
        "/auth/setup", json={"username": "x" * 5, "password": PASSWORD}, headers=WRITE
    )
    assert again.status_code == 409


def test_requests_without_a_session_are_rejected(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    client.cookies.clear()

    assert client.get("/tenders").json() == {"detail": "sign_in_required"}
    assert client.get("/follows").status_code == 401


def test_writes_need_the_custom_header(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")

    assert client.put("/follows/1-2-LE26", json={"status": "saved"}).status_code == 403
    assert (
        client.put("/follows/1-2-LE26", json={"status": "saved"}, headers=WRITE).status_code != 403
    )


def test_writes_from_another_origin_are_rejected(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")

    response = client.put(
        "/follows/1-2-LE26",
        json={"status": "saved"},
        headers={**WRITE, "Origin": "https://evil.example"},
    )

    assert response.status_code == 403


def test_roles_limit_what_each_user_can_do(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    for username, role in (("luis", "analyst"), ("vera", "viewer"), ("marta", "manager")):
        created = owner.post(
            "/users",
            json={"username": username, "password": PASSWORD, "role": role},
            headers=WRITE,
        )
        assert created.status_code == 201

    viewer = TestClient(owner.app)
    sign_in(viewer, "vera")
    assert viewer.get("/tenders").status_code == 200
    assert (
        viewer.put("/follows/1-2-LE26", json={"status": "saved"}, headers=WRITE).status_code == 403
    )
    assert viewer.get("/users").status_code == 403

    analyst = TestClient(owner.app)
    sign_in(analyst, "luis")
    assert (
        analyst.put("/follows/1-2-LE26", json={"status": "saved"}, headers=WRITE).status_code != 403
    )
    assert analyst.put("/settings/ticket", json={"ticket": "x"}, headers=WRITE).status_code == 403

    manager = TestClient(owner.app)
    sign_in(manager, "marta")
    assert manager.get("/settings").status_code != 403
    assert manager.get("/users").status_code == 403


def test_bad_login_and_logout(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    bad = client.post(
        "/auth/login", json={"username": "ana", "password": "wrong wrong"}, headers=WRITE
    )
    assert bad.status_code == 401

    assert client.post("/auth/logout", headers=WRITE).status_code == 204
    assert client.get("/tenders").status_code == 401


def test_the_session_cookie_is_http_only_and_same_site(tmp_path: Path) -> None:
    client = build_client(tmp_path / "t.db")

    response = client.post(
        "/auth/setup", json={"username": "ana", "password": PASSWORD}, headers=WRITE
    )

    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_the_calendar_feed_with_a_token_stays_public(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    client.cookies.clear()

    assert client.get("/calendar/not-a-real-token.ics").status_code != 401


def test_user_admin_protects_the_last_owner(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    owner_id = client.get("/users").json()[0]["id"]

    assert client.delete(f"/users/{owner_id}", headers=WRITE).status_code == 409
    assert (
        client.put(f"/users/{owner_id}", json={"role": "viewer"}, headers=WRITE).status_code == 409
    )


def test_index_html_includes_team_auth_hooks(tmp_path: Path) -> None:
    html = build_client(tmp_path / "t.db").get("/").text

    for hook in ("/auth/state", "/auth/login", "/auth/setup", "/users", "X-Scout-Request"):
        assert hook in html
