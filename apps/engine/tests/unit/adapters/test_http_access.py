import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scout.adapters.http.access import COOKIE, required_permissions
from scout.adapters.http.app import create_app
from scout.application.manage_access import hash_token
from scout.domain.access import (
    DEFAULT_ORGANIZATION_NAME,
    PERMISSION_GROUPS,
    BuiltinRole,
    Permission,
)
from scout.domain.access_event import AccessAction
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)
from tests.unit.team_helpers import PASSWORD, WRITE, add_member, build_access, sign_in
from tests.unit.test_manage_access import LEGACY_SCHEMA

NOW = datetime(2026, 12, 20, 12, 0)


def build_client(path: Path) -> TestClient:
    app = create_app(
        FakeRepository(),
        FakeAwardRepository(),
        FakeFollowRepository(),
        FakeTrackingRepository(),
        now=lambda: NOW,
        access=build_access(path),
    )
    return TestClient(app)


def setup_team(path: Path, organization: str | None = None) -> TestClient:
    client = build_client(path)
    payload: dict[str, str] = {"username": "ana", "password": PASSWORD}
    if organization is not None:
        payload["organization"] = organization
    assert client.post("/auth/setup", json=payload, headers=WRITE).status_code == 200
    return client


def member_client(owner: TestClient, username: str, role: str | int) -> TestClient:
    add_member(owner, username, role)
    client = TestClient(owner.app)
    sign_in(client, username)
    return client


def role_ids(client: TestClient) -> dict[str, int]:
    return {role["name"]: role["id"] for role in client.get("/roles").json()}


def test_permission_map() -> None:
    def single(method: str, path: str) -> Permission:
        (permission,) = required_permissions(method, path)
        return permission

    assert single("GET", "/tenders") is Permission.VIEW
    assert single("PUT", "/follows/1-2-LE26") is Permission.EDIT_LIST
    assert single("POST", "/documents") is Permission.MANAGE_DOCUMENTS
    assert single("GET", "/documents") is Permission.VIEW
    assert single("PUT", "/settings/ticket") is Permission.MANAGE_SETTINGS
    assert single("GET", "/settings") is Permission.MANAGE_SETTINGS
    assert single("POST", "/refresh") is Permission.MANAGE_SETTINGS
    assert single("GET", "/refresh") is Permission.VIEW
    assert single("GET", "/users") is Permission.MANAGE_USERS
    assert single("POST", "/users/3/deactivate") is Permission.MANAGE_USERS
    assert single("DELETE", "/users/3/sessions") is Permission.MANAGE_USERS
    assert single("POST", "/roles") is Permission.MANAGE_ROLES
    assert single("DELETE", "/roles/4") is Permission.MANAGE_ROLES
    assert required_permissions("GET", "/roles") == (
        Permission.MANAGE_ROLES,
        Permission.MANAGE_USERS,
    )
    assert single("GET", "/audit") is Permission.VIEW_AUDIT
    assert single("GET", "/export/all.xlsx") is Permission.VIEW
    assert single("POST", "/auth/organization") is Permission.VIEW
    assert single("GET", "/auth/sessions") is Permission.VIEW
    assert single("POST", "/organizations") is Permission.VIEW
    assert single("PUT", "/organizations/1") is Permission.MANAGE_USERS
    assert single("GET", "/profile") is Permission.VIEW
    assert single("PUT", "/profile") is Permission.MANAGE_SETTINGS
    assert single("GET", "/activity") is Permission.VIEW
    assert single("GET", "/proposals") is Permission.VIEW
    assert single("PUT", "/tenders/1-2-LE26/proposal") is Permission.PROPOSE_BID
    assert single("POST", "/tenders/1-2-LE26/proposal/approve") is Permission.DECIDE_BID
    assert single("POST", "/tenders/1-2-LE26/proposal/reject") is Permission.DECIDE_BID


def test_before_setup_the_api_asks_for_setup_and_the_page_is_open(tmp_path: Path) -> None:
    client = build_client(tmp_path / "t.db")

    assert client.get("/auth/state").json() == {
        "mode": "team",
        "needs_setup": True,
        "user": None,
        "shared": False,
    }
    assert client.get("/tenders").json() == {"detail": "setup_required"}
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_every_route_but_the_page_sign_in_and_feed_needs_a_session(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    anonymous = TestClient(client.app)

    for path in ("/competitors/lost", "/docs", "/openapi.json", "/anything-new"):
        assert anonymous.get(path).json() == {"detail": "sign_in_required"}, path
    assert anonymous.get("/").status_code == 200
    assert anonymous.get("/index.html").status_code == 200
    assert anonymous.get("/calendar/unknown.ics").status_code == 404
    assert anonymous.post("/", headers={"origin": "http://evil.example"}).status_code == 403


def test_setup_signs_the_owner_in_and_closes_setup(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")

    user = client.get("/auth/state").json()["user"]
    assert user["username"] == "ana"
    assert user["role"] == {"id": 1, "name": "owner", "template": "owner", "locked": True}
    assert user["must_change_password"] is False
    assert user["organization"] == {"id": 1, "name": DEFAULT_ORGANIZATION_NAME}
    assert [(m["id"], m["role"]["template"]) for m in user["organizations"]] == [(1, "owner")]
    assert set(user["permissions"]) == {p.value for p in Permission}
    assert client.get("/tenders").status_code == 200
    again = client.post(
        "/auth/setup", json={"username": "x" * 5, "password": PASSWORD}, headers=WRITE
    )
    assert again.status_code == 409


def test_setup_rejects_weak_passwords_with_a_specific_reason(tmp_path: Path) -> None:
    client = build_client(tmp_path / "t.db")

    for password, detail in (
        ("short", "password_too_short"),
        ("qwertyuiop", "password_too_common"),
        ("anabelleee", "password_matches_username"),
    ):
        response = client.post(
            "/auth/setup", json={"username": "anabelleee", "password": password}, headers=WRITE
        )
        assert (response.status_code, response.json()["detail"]) == (422, detail)


def test_setup_with_custom_org_name(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db", organization="Norte Spa")

    user = client.get("/auth/state").json()["user"]
    assert user["organization"] == {"id": 1, "name": "Norte Spa"}


def test_requests_without_a_session_are_rejected(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    client.cookies.clear()

    assert client.get("/tenders").json() == {"detail": "sign_in_required"}
    assert client.get("/follows").status_code == 401
    assert client.get("/roles").status_code == 401


def test_writes_need_the_custom_header_and_the_same_origin(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")

    assert client.put("/follows/1-2-LE26", json={"status": "saved"}).status_code == 403
    assert client.post("/roles", json={"name": "Hack"}).status_code == 403
    assert (
        client.put("/follows/1-2-LE26", json={"status": "saved"}, headers=WRITE).status_code != 403
    )
    other_origin = {**WRITE, "Origin": "https://evil.example"}
    assert (
        client.put("/follows/1-2-LE26", json={"status": "saved"}, headers=other_origin).status_code
        == 403
    )


def test_login_errors_are_generic(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    luis_id = add_member(owner, "luis", "analyst")
    owner.post(f"/users/{luis_id}/deactivate", headers=WRITE)
    stranger = TestClient(owner.app)

    for username, password in (
        ("ana", "wrong wrong wrong"),
        ("nadie", PASSWORD),
        ("luis", PASSWORD),
    ):
        response = stranger.post(
            "/auth/login", json={"username": username, "password": password}, headers=WRITE
        )
        assert (response.status_code, response.json()) == (
            401,
            {"detail": "invalid_credentials"},
        )


def test_roles_limit_what_each_user_can_do(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    viewer = member_client(owner, "vera", "viewer")
    analyst = member_client(owner, "luis", "analyst")
    manager = member_client(owner, "marta", "manager")

    assert viewer.get("/tenders").status_code == 200
    assert (
        viewer.put("/follows/1-2-LE26", json={"status": "saved"}, headers=WRITE).status_code == 403
    )
    assert viewer.get("/users").status_code == 403
    assert (
        analyst.put("/follows/1-2-LE26", json={"status": "saved"}, headers=WRITE).status_code != 403
    )
    assert analyst.put("/settings/ticket", json={"ticket": "x"}, headers=WRITE).status_code == 403
    assert manager.get("/settings").status_code != 403
    assert manager.get("/users").status_code == 403


ADMIN_ENDPOINTS = (
    ("GET", "/users", Permission.MANAGE_USERS),
    ("POST", "/users", Permission.MANAGE_USERS),
    ("PUT", "/users/1", Permission.MANAGE_USERS),
    ("PUT", "/users/1/password", Permission.MANAGE_USERS),
    ("POST", "/users/1/deactivate", Permission.MANAGE_USERS),
    ("POST", "/users/1/reactivate", Permission.MANAGE_USERS),
    ("DELETE", "/users/1", Permission.MANAGE_USERS),
    ("GET", "/users/1/sessions", Permission.MANAGE_USERS),
    ("DELETE", "/users/1/sessions", Permission.MANAGE_USERS),
    ("DELETE", "/users/1/sessions/abc", Permission.MANAGE_USERS),
    ("POST", "/roles", Permission.MANAGE_ROLES),
    ("PUT", "/roles/2", Permission.MANAGE_ROLES),
    ("POST", "/roles/2/duplicate", Permission.MANAGE_ROLES),
    ("DELETE", "/roles/2", Permission.MANAGE_ROLES),
    ("GET", "/audit", Permission.VIEW_AUDIT),
    ("PUT", "/organizations/1", Permission.MANAGE_USERS),
)


@pytest.mark.parametrize(
    "granted",
    [
        set(),
        {Permission.MANAGE_ROLES},
        {Permission.MANAGE_USERS},
        {Permission.VIEW_AUDIT},
        {Permission.MANAGE_SETTINGS, Permission.DECIDE_BID, Permission.EDIT_LIST},
    ],
)
def test_every_admin_endpoint_checks_its_permission_on_the_server(
    tmp_path: Path, granted: set[Permission]
) -> None:
    owner = setup_team(tmp_path / "t.db")
    created = owner.post(
        "/roles",
        json={"name": "Prueba", "permissions": [p.value for p in granted]},
        headers=WRITE,
    )
    assert created.status_code == 201
    client = member_client(owner, "rita", created.json()["id"])

    for method, path, needed in ADMIN_ENDPOINTS:
        response = client.request(method, path, json={}, headers=WRITE)
        if needed in granted:
            assert response.status_code != 403 or response.json()["detail"] != "forbidden", path
        else:
            assert (response.status_code, response.json()) == (
                403,
                {"detail": "forbidden"},
            ), f"{method} {path}"
    can_list_roles = bool(granted & {Permission.MANAGE_ROLES, Permission.MANAGE_USERS})
    assert (client.get("/roles").status_code == 200) is can_list_roles


def test_new_accounts_get_a_one_time_password_and_must_change_it(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    created = owner.post("/users", json={"username": "luis", "role": "analyst"}, headers=WRITE)
    assert created.status_code == 201
    body = created.json()
    temporary = body["temporary_password"]
    assert temporary and body["must_change_password"] is True
    assert body["role"]["template"] == "analyst"

    luis = TestClient(owner.app)
    sign_in(luis, "luis", temporary)
    state = luis.get("/auth/state").json()
    assert state["user"]["must_change_password"] is True
    for method, path in (
        ("GET", "/tenders"),
        ("GET", "/auth/sessions"),
        ("PUT", "/follows/1-2-LE26"),
        ("POST", "/organizations"),
    ):
        response = luis.request(
            method, path, json={"status": "saved", "name": "Otra"}, headers=WRITE
        )
        assert (response.status_code, response.json()) == (
            403,
            {"detail": "password_change_required"},
        ), path

    reused = luis.put("/auth/password", json={"password": temporary}, headers=WRITE)
    assert reused.json() == {"detail": "password_reused"}
    old_cookie = luis.cookies.get(COOKIE)
    changed = luis.put("/auth/password", json={"password": "my own long secret"}, headers=WRITE)
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False
    assert luis.cookies.get(COOKIE) != old_cookie
    assert luis.get("/tenders").status_code == 200


def test_changing_your_own_password_asks_for_the_current_one(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")

    missing = owner.put("/auth/password", json={"password": "a brand new secret"}, headers=WRITE)
    assert (missing.status_code, missing.json()) == (422, {"detail": "wrong_password"})
    weak = owner.put(
        "/auth/password",
        json={"password": "1234567890", "current_password": PASSWORD},
        headers=WRITE,
    )
    assert weak.json() == {"detail": "password_too_common"}
    done = owner.put(
        "/auth/password",
        json={"password": "a brand new secret", "current_password": PASSWORD},
        headers=WRITE,
    )
    assert done.status_code == 200
    assert owner.get("/tenders").status_code == 200


def test_deactivated_members_are_signed_out_at_once_and_can_return(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    luis = member_client(owner, "luis", "analyst")
    luis_id = next(u["id"] for u in owner.get("/users").json() if u["username"] == "luis")

    assert owner.post(f"/users/{luis_id}/deactivate", headers=WRITE).status_code == 204

    assert luis.get("/tenders").json() == {"detail": "sign_in_required"}
    listed = {u["username"]: u["active"] for u in owner.get("/users").json()}
    assert listed == {"ana": True, "luis": False}
    assert owner.post(f"/users/{luis_id}/reactivate", headers=WRITE).status_code == 204
    sign_in(luis, "luis")
    assert luis.get("/tenders").status_code == 200


def test_users_show_last_sign_in_and_admins_manage_their_sessions(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    luis = member_client(owner, "luis", "analyst")
    luis_id = next(u["id"] for u in owner.get("/users").json() if u["username"] == "luis")
    assert owner.get("/users").json()[1]["last_sign_in_at"] == NOW.isoformat()

    sessions = owner.get(f"/users/{luis_id}/sessions").json()
    assert sessions and all(s["current"] is False for s in sessions)
    for session in sessions:
        response = owner.delete(f"/users/{luis_id}/sessions/{session['id']}", headers=WRITE)
        assert response.status_code == 204
    assert luis.get("/tenders").status_code == 401
    assert owner.delete(f"/users/{luis_id}/sessions/nope", headers=WRITE).status_code == 404

    sign_in(luis, "luis")
    assert owner.delete(f"/users/{luis_id}/sessions", headers=WRITE).status_code == 204
    assert luis.get("/tenders").status_code == 401


def test_own_sessions_are_listed_and_can_be_revoked(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    other_device = TestClient(owner.app)
    sign_in(other_device, "ana")

    sessions = owner.get("/auth/sessions").json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    other = next(s for s in sessions if not s["current"])
    assert owner.delete(f"/auth/sessions/{other['id']}", headers=WRITE).status_code == 204
    assert other_device.get("/tenders").status_code == 401
    assert owner.get("/tenders").status_code == 200

    sign_in(other_device, "ana")
    assert owner.delete("/auth/sessions", headers=WRITE).status_code == 204
    assert owner.get("/tenders").status_code == 401
    assert other_device.get("/tenders").status_code == 401


def test_admin_password_reset_returns_a_temporary_password(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    luis = member_client(owner, "luis", "analyst")
    luis_id = next(u["id"] for u in owner.get("/users").json() if u["username"] == "luis")

    reset = owner.put(f"/users/{luis_id}/password", headers=WRITE)

    temporary = reset.json()["temporary_password"]
    assert reset.status_code == 200 and temporary
    assert luis.get("/tenders").status_code == 401
    sign_in(luis, "luis", temporary)
    assert luis.get("/tenders").json() == {"detail": "password_change_required"}


def test_custom_roles_over_http(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    catalogue = owner.get("/roles/catalogue").json()
    assert [group["group"] for group in catalogue][0] == "tenders"

    created = owner.post(
        "/roles",
        json={"name": "Compras", "description": "Listas", "permissions": ["edit_list"]},
        headers=WRITE,
    )
    assert created.status_code == 201
    compras = created.json()
    assert compras["permissions"] == ["edit_list", "view"]
    assert compras["template"] is None and compras["locked"] is False
    assert owner.post("/roles", json={"name": "compras"}, headers=WRITE).status_code == 409
    assert owner.post("/roles", json={"name": "c"}, headers=WRITE).status_code == 422

    member_client(owner, "luis", compras["id"])
    listed = {role["name"]: role["members"] for role in owner.get("/roles").json()}
    assert listed["Compras"] == 1 and listed["owner"] == 1

    updated = owner.put(
        f"/roles/{compras['id']}",
        json={"name": "Compras", "permissions": ["edit_list", "propose_bid"]},
        headers=WRITE,
    )
    assert updated.json()["permissions"] == ["edit_list", "propose_bid", "view"]
    copy = owner.post(f"/roles/{compras['id']}/duplicate", json={"name": "Copia"}, headers=WRITE)
    assert copy.status_code == 201

    in_use = owner.delete(f"/roles/{compras['id']}", headers=WRITE)
    assert (in_use.status_code, in_use.json()) == (409, {"detail": "role_in_use"})
    moved = owner.delete(f"/roles/{compras['id']}?reassign_to={copy.json()['id']}", headers=WRITE)
    assert moved.status_code == 204
    owner_role = role_ids(owner)["owner"]
    assert owner.put(f"/roles/{owner_role}", json={"name": "Jefa"}, headers=WRITE).json() == {
        "detail": "locked_role"
    }
    assert owner.delete(f"/roles/{owner_role}", headers=WRITE).status_code == 409


def test_roles_from_another_organization_cannot_be_used(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    private = owner.post("/roles", json={"name": "Privado"}, headers=WRITE).json()["id"]
    owner.post("/organizations", json={"name": "Org Dos"}, headers=WRITE)

    assert private not in role_ids(owner).values()
    assert owner.put(f"/roles/{private}", json={"name": "X1"}, headers=WRITE).status_code == 404
    assert owner.delete(f"/roles/{private}", headers=WRITE).status_code == 404
    added = owner.post("/users", json={"username": "luis", "role_id": private}, headers=WRITE)
    assert (added.status_code, added.json()) == (404, {"detail": "unknown_role"})


def test_the_audit_pane_lists_access_events_with_filters(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    stranger = TestClient(owner.app)
    stranger.post(
        "/auth/login", json={"username": "ana", "password": "wrong guess!"}, headers=WRITE
    )
    add_member(owner, "luis", "viewer")
    owner.post("/roles", json={"name": "Compras"}, headers=WRITE)

    page = owner.get("/audit").json()
    actions = [event["action"] for event in page["events"]]
    assert page["total"] == len(actions) and page["page"] == 1
    assert actions[0] == "role_created"
    assert {"setup_completed", "sign_in", "sign_in_failed", "member_added"} <= set(actions)
    failed = owner.get("/audit?action=sign_in_failed").json()
    assert failed["total"] == 1 and failed["events"][0]["target"] == "ana"
    assert owner.get("/audit?actor=luis").json()["total"] >= 1
    assert owner.get("/audit?action=nonsense").status_code == 422
    assert owner.get("/audit?page=2").json()["events"] == []


def test_user_admin_protects_the_last_owner(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    owner_id = client.get("/users").json()[0]["id"]

    assert client.delete(f"/users/{owner_id}", headers=WRITE).status_code == 409
    assert (
        client.put(f"/users/{owner_id}", json={"role": "viewer"}, headers=WRITE).status_code == 409
    )
    assert client.post(f"/users/{owner_id}/deactivate", headers=WRITE).json() == {
        "detail": "self_action"
    }


def test_create_rename_and_switch_organizations(tmp_path: Path) -> None:
    owner = setup_team(tmp_path / "t.db")
    vera = member_client(owner, "vera", "viewer")

    assert vera.put("/organizations/1", json={"name": "Nope"}, headers=WRITE).status_code == 403
    assert vera.post("/organizations", json={"name": "x"}, headers=WRITE).status_code == 422

    created = vera.post("/organizations", json={"name": "  Sur Ltda  "}, headers=WRITE)
    assert created.status_code == 201
    body = created.json()
    org_2_id = body["organization"]["id"]
    assert body["organization"]["name"] == "Sur Ltda"
    assert body["role"]["template"] == "owner"
    assert {m["id"]: m["role"]["template"] for m in body["organizations"]} == {
        1: "viewer",
        org_2_id: "owner",
    }
    assert vera.put("/organizations/1", json={"name": "Other"}, headers=WRITE).status_code == 403
    renamed = vera.put(f"/organizations/{org_2_id}", json={"name": "Sur Nuevo"}, headers=WRITE)
    assert renamed.json() == {"id": org_2_id, "name": "Sur Nuevo"}

    switched = vera.post("/auth/organization", json={"organization_id": 1}, headers=WRITE)
    assert switched.json()["role"]["template"] == "viewer"
    assert (
        vera.put(f"/organizations/{org_2_id}", json={"name": "Blocked"}, headers=WRITE).status_code
        == 403
    )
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
    luis_id = add_member(owner, "luis", "analyst")

    owner.post("/organizations", json={"name": "Org Dos"}, headers=WRITE)
    assert [u["username"] for u in owner.get("/users").json()] == ["ana"]
    assert owner.put(f"/users/{luis_id}/password", headers=WRITE).status_code == 404

    added = owner.post("/users", json={"username": "luis", "role": "viewer"}, headers=WRITE)
    assert added.status_code == 201
    assert added.json()["role"]["template"] == "viewer"
    assert added.json()["temporary_password"] is None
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


def test_signing_in_again_replaces_the_previous_session(tmp_path: Path) -> None:
    client = setup_team(tmp_path / "t.db")
    before = client.cookies.get(COOKIE)

    sign_in(client, "ana")

    assert client.cookies.get(COOKIE) != before
    stale = TestClient(client.app, cookies={COOKIE: before or ""})
    assert stale.get("/tenders").status_code == 401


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


def test_a_database_from_the_previous_schema_keeps_working_over_http(tmp_path: Path) -> None:
    path = tmp_path / "previous.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_SCHEMA)
    conn.execute(
        "INSERT INTO organizations (id, name, created_at) VALUES (1, 'Uno', ?)",
        (NOW.isoformat(),),
    )
    conn.execute(
        "INSERT INTO users (id, username, password_hash, role, created_at, last_organization_id)"
        " VALUES (1, 'ana', ?, 'viewer', ?, 1)",
        ("h:" + PASSWORD, NOW.isoformat()),
    )
    conn.execute("INSERT INTO memberships VALUES (1, 1, 'owner')")
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, organization_id)"
        " VALUES (?, 1, ?, 1)",
        (hash_token("old-cookie"), (NOW + timedelta(days=3)).isoformat()),
    )
    conn.commit()
    conn.close()

    client = build_client(path)
    client.cookies.set(COOKIE, "old-cookie")

    assert client.get("/auth/state").json()["user"]["role"]["template"] == "owner"
    assert [r["name"] for r in client.get("/roles").json()] == [
        "owner",
        "manager",
        "analyst",
        "viewer",
    ]
    assert client.get("/users").json()[0]["active"] is True
    assert len(client.get("/auth/sessions").json()) == 1


def test_index_html_includes_team_auth_hooks(tmp_path: Path) -> None:
    html = build_client(tmp_path / "t.db").get("/").text

    for hook in (
        "/auth/state",
        "/auth/login",
        "/auth/setup",
        "/auth/sessions",
        "/users",
        "/roles",
        "/audit",
        "X-Scout-Request",
    ):
        assert hook in html


def test_every_permission_and_audit_event_has_labels_in_both_languages(tmp_path: Path) -> None:
    html = build_client(tmp_path / "t.db").get("/").text
    sections = re.search(r"  es: \{(.*?)\n  \},\n  en: \{(.*?)\n  \},\n\};", html, re.S)
    assert sections is not None
    needed = {f"perm.{p.value}" for p in Permission} | {f"perm.{p.value}.desc" for p in Permission}
    needed |= {f"perm.group.{group}" for group, _ in PERMISSION_GROUPS}
    needed |= {f"audit.action.{action.value}" for action in AccessAction}
    needed |= {f"role.desc.{role.value}" for role in BuiltinRole}
    for section in sections.groups():
        keys = set(re.findall(r'^    "([^"]+)":', section, re.M))
        assert needed - keys == set()
    listed = re.search(r"const AUDIT_ACTIONS = \[(.*?)\];", html, re.S)
    assert listed is not None
    assert set(re.findall(r'"([a-z_]+)"', listed.group(1))) == {a.value for a in AccessAction}
