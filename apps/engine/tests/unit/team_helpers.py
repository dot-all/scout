from pathlib import Path

from fastapi.testclient import TestClient

from scout.adapters.persistence.sqlite_access_audit import SqliteAccessAudit
from scout.adapters.persistence.sqlite_roles import SqliteRoleRepository
from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
from scout.application.manage_access import ManageAccess

PASSWORD = "correct horse battery"
WRITE = {"X-Scout-Request": "1"}


class QuickHasher:
    def hash(self, password: str) -> str:
        return "h:" + password

    def verify(self, password: str, stored: str) -> bool:
        return stored == "h:" + password


def build_access(path: Path) -> ManageAccess:
    return ManageAccess(
        SqliteUserRepository(path),
        SqliteRoleRepository(path),
        SqliteSessionStore(path),
        QuickHasher(),
        SqliteAccessAudit(path),
    )


def sign_in(client: TestClient, username: str, password: str = PASSWORD) -> None:
    response = client.post(
        "/auth/login", json={"username": username, "password": password}, headers=WRITE
    )
    assert response.status_code == 200, response.text


def add_member(owner: TestClient, username: str, role: str | int) -> int:
    choice = {"role_id": role} if isinstance(role, int) else {"role": role}
    created = owner.post("/users", json={"username": username, **choice}, headers=WRITE)
    assert created.status_code == 201, created.text
    body = created.json()
    if body["temporary_password"]:
        first = TestClient(owner.app)
        sign_in(first, username, body["temporary_password"])
        changed = first.put("/auth/password", json={"password": PASSWORD}, headers=WRITE)
        assert changed.status_code == 200, changed.text
    return int(body["id"])
