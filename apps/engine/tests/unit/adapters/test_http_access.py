from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from scout.adapters.http.access import required_permission
from scout.adapters.http.app import create_app
from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
from scout.application.manage_access import ManageAccess
from scout.domain.access import DEFAULT_ORGANIZATION_NAME, Permission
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


def setup_team(path: Path, organization: str | None = None) -> TestClient:
    client = build_client(path)
    payload: dict[str, str] = {"username": "ana", "password": PASSWORD}
    if organization is not None:
        payload["organization"] = organization
    assert client.post("/auth/setup", json=payload, headers=WRITE).status_code == 200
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
    assert required_permission("POST", "/auth/organization") is Permission.VIEW
    assert required_permission("POST", "/organizations") is Permission.VIEW
    assert required_permission("PUT", "/organizations/1") is Permission.MANAGE_USERS
    assert required_permission("GET", "/profile") is Permission.VIEW
    assert required_permission("PUT", "/profile") is Permission.MANAGE_SETTINGS
    assert required_permission("GET", "/activity") is Permission.VIEW
    assert required_permission("GET", "/tenders/1-2-LE26/activity") is Permission.VIEW
    assert required_permission("GET", "/proposals") is Permission.VIEW
    assert required_permission("GET", "/tenders/1-2-LE26/proposal") is Permission.VIEW
    assert required_permission("PUT", "/tenders/1-2-LE26/proposal") is Permission.PROPOSE_BID
    assert (
        required_permission("POST", "/tenders/1-2-LE26/proposal/approve") is Permission.DECIDE_BID
    )
    assert required_permission("POST", "/tenders/1-2-LE26/proposal/reject") is Permission.DECIDE_BID


def test_before_setup_the_api_asks_for_setup_and_the_page_is_open(tmp_path: Path) -> None:
    client = build_client(tmp_path / "t.db")

    assert client.get("/auth/state").json() == {"mode": "team", "needs_setup": True, "user": None}
    assert client.get("/tenders").json() == {"detail": "setup_required"}
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_setup_signs_the_owner_in_and_closes_setup(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")

    state = client.get("/auth/state").json()
    user = state["user"]
    assert user["username"] == "ana" and user["role"] == "owner"
    assert user["organization"] == {"id": 1, "name": DEFAULT_ORGANIZATION_NAME}
    assert user["organizations"] == [{"id": 1, "name": DEFAULT_ORGANIZATION_NAME, "role": "owner"}]
    assert Permission.MANAGE_USERS.value in user["permissions"]
    assert client.get("/tenders").status_code == 200
    again = client.post(
        "/auth/setup", json={"username": "x" * 5, "password": PASSWORD}, headers=WRITE
    )
    assert again.status_code == 409


def test_setup_with_custom_org_name(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db", organization="Norte Spa")

    user = client.get("/auth/state").json()["user"]
    assert user["organization"] == {"id": 1, "name": "Norte Spa"}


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


def test_create_rename_and_switch_organizations(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    assert (
        owner.post(
            "/users",
            json={"username": "vera", "password": PASSWORD, "role": "viewer"},
            headers=WRITE,
        ).status_code
        == 201
    )

    # Viewer cannot rename org 1, but can create org 2 and becomes owner there.
    vera = TestClient(owner.app)
    sign_in(vera, "vera")
    assert vera.put("/organizations/1", json={"name": "Nope"}, headers=WRITE).status_code == 403
    assert vera.post("/organizations", json={"name": "x"}, headers=WRITE).status_code == 422

    created = vera.post("/organizations", json={"name": "  Sur Ltda  "}, headers=WRITE)
    assert created.status_code == 201
    body = created.json()
    org_2_id = body["organization"]["id"]
    assert body["organization"]["name"] == "Sur Ltda"
    assert body["role"] == "owner"
    assert {m["id"]: m["role"] for m in body["organizations"]} == {1: "viewer", org_2_id: "owner"}

    # Cannot rename non-active org even if member there.
    assert vera.put("/organizations/1", json={"name": "Other"}, headers=WRITE).status_code == 403
    renamed = vera.put(f"/organizations/{org_2_id}", json={"name": "Sur Nuevo"}, headers=WRITE)
    assert renamed.status_code == 200
    assert renamed.json() == {"id": org_2_id, "name": "Sur Nuevo"}

    # Switch back to org 1; permissions become viewer again.
    switched = vera.post("/auth/organization", json={"organization_id": 1}, headers=WRITE)
    assert switched.status_code == 200
    assert switched.json()["role"] == "viewer"
    assert (
        vera.put(f"/organizations/{org_2_id}", json={"name": "Blocked"}, headers=WRITE).status_code
        == 403
    )

    # Non-member cannot switch into org 2.
    assert (
        owner.post(
            "/auth/organization", json={"organization_id": org_2_id}, headers=WRITE
        ).status_code
        == 403
    )


def test_users_endpoint_is_scoped_to_active_org_and_accepts_existing_accounts(
    tmp_path: Path,
) -> None:
    owner = setup_team(tmp_path / "t.db")
    luis = owner.post(
        "/users",
        json={"username": "luis", "password": PASSWORD, "role": "analyst"},
        headers=WRITE,
    )
    assert luis.status_code == 201
    luis_id = luis.json()["id"]

    org_2 = owner.post("/organizations", json={"name": "Org Dos"}, headers=WRITE).json()
    org_2_id = org_2["organization"]["id"]
    assert [u["username"] for u in owner.get("/users").json()] == ["ana"]
    assert (
        owner.put(
            f"/users/{luis_id}/password", json={"password": "new long password"}, headers=WRITE
        ).status_code
        == 404
    )

    # Add existing account without password.
    added = owner.post("/users", json={"username": "luis", "role": "viewer"}, headers=WRITE)
    assert added.status_code == 201
    assert added.json()["role"] == "viewer"
    assert [u["username"] for u in owner.get("/users").json()] == ["ana", "luis"]

    # Switch back to org 1; luis is still analyst there.
    owner.post("/auth/organization", json={"organization_id": 1}, headers=WRITE)
    roles_org_1 = {u["username"]: u["role"] for u in owner.get("/users").json()}
    assert roles_org_1 == {"ana": "owner", "luis": "analyst"}

    # Remove luis from org 2 first -> luis still exists in org 1.
    owner.post("/auth/organization", json={"organization_id": org_2_id}, headers=WRITE)
    assert owner.delete(f"/users/{luis_id}", headers=WRITE).status_code == 204
    owner.post("/auth/organization", json={"organization_id": 1}, headers=WRITE)
    assert {u["username"] for u in owner.get("/users").json()} == {"ana", "luis"}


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
