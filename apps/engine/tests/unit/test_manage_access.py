import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
from scout.adapters.security.scrypt_hasher import ScryptHasher
from scout.application.manage_access import (
    MAX_FAILURES,
    SESSION_DAYS,
    InvalidCredentialsError,
    InvalidOrganizationError,
    InvalidUserError,
    LastOwnerError,
    ManageAccess,
    NoOrganizationError,
    NotMemberError,
    SetupAlreadyDoneError,
    TooManyAttemptsError,
    UnknownUserError,
    hash_token,
)
from scout.domain.access import DEFAULT_ORGANIZATION_NAME, ROLE_PERMISSIONS, Permission, Role, can

NOW = datetime(2026, 12, 20, 12, 0)
PASSWORD = "correct horse battery"


class QuickHasher:
    def hash(self, password: str) -> str:
        return "h:" + password

    def verify(self, password: str, stored: str) -> bool:
        return stored == "h:" + password


def build(path: Path) -> ManageAccess:
    return ManageAccess(SqliteUserRepository(path), SqliteSessionStore(path), QuickHasher())


def test_roles_grant_the_documented_permissions() -> None:
    assert ROLE_PERMISSIONS[Role.OWNER] == set(Permission)
    assert not can(Role.MANAGER, Permission.MANAGE_USERS)
    assert can(Role.MANAGER, Permission.DECIDE_BID)
    assert can(Role.ANALYST, Permission.PROPOSE_BID)
    assert not can(Role.ANALYST, Permission.DECIDE_BID)
    assert ROLE_PERMISSIONS[Role.VIEWER] == {Permission.VIEW}


def test_scrypt_hashes_are_salted_and_verify() -> None:
    hasher = ScryptHasher()
    first, second = hasher.hash(PASSWORD), hasher.hash(PASSWORD)

    assert first != second
    assert hasher.verify(PASSWORD, first)
    assert not hasher.verify("wrong password!", first)
    assert not hasher.verify(PASSWORD, "garbage")


def test_the_first_owner_can_only_be_created_once(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    assert access.needs_setup()

    owner = access.setup_owner(" Ana ", PASSWORD, NOW)

    assert owner.username == "ana" and owner.role is Role.OWNER
    assert owner.organization.id == 1
    assert owner.organization.name == DEFAULT_ORGANIZATION_NAME
    assert not access.needs_setup()
    with pytest.raises(SetupAlreadyDoneError):
        access.setup_owner("otra", PASSWORD, NOW)


def test_setup_accepts_custom_org_name_and_rejects_invalid_one(tmp_path: Path) -> None:
    access = build(tmp_path / "bad.db")
    with pytest.raises(InvalidOrganizationError):
        access.setup_owner("ana", PASSWORD, NOW, organization_name="x")

    good = build(tmp_path / "good.db")
    owner = good.setup_owner("ana", PASSWORD, NOW, organization_name="  Constructora Sur  ")
    assert owner.organization.name == "Constructora Sur"


def test_weak_or_duplicate_users_are_rejected(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    owner = access.setup_owner("ana", PASSWORD, NOW)
    org_id = owner.organization.id

    for username, password in (("ab", PASSWORD), ("ana", PASSWORD), ("luis", "short")):
        with pytest.raises(InvalidUserError):
            access.add_member(org_id, username, password, Role.ANALYST, NOW)


def test_login_creates_a_session_that_expires_and_ends_on_logout(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    access.setup_owner("ana", PASSWORD, NOW)

    token, user = access.login("ANA", PASSWORD, NOW)

    assert access.user_for(token, NOW) == user
    assert access.user_for(token, NOW + timedelta(days=SESSION_DAYS, seconds=1)) is None
    access.logout(token)
    assert access.user_for(token, NOW) is None
    assert access.user_for(None, NOW) is None


def test_wrong_credentials_are_rejected_and_attempts_are_limited(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    access.setup_owner("ana", PASSWORD, NOW)

    for _ in range(MAX_FAILURES):
        with pytest.raises(InvalidCredentialsError):
            access.login("ana", "nope nope nope", NOW)
    with pytest.raises(TooManyAttemptsError):
        access.login("ana", PASSWORD, NOW)
    token, _ = access.login("ana", PASSWORD, NOW + timedelta(minutes=6))
    assert token


def test_unknown_users_look_like_wrong_passwords(tmp_path: Path) -> None:
    with pytest.raises(InvalidCredentialsError):
        build(tmp_path / "t.db").login("nadie", PASSWORD, NOW)


def test_the_last_owner_cannot_be_demoted_or_removed_per_org(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    owner = access.setup_owner("ana", PASSWORD, NOW)
    org_1 = owner.organization.id
    token, _ = access.login("ana", PASSWORD, NOW)

    with pytest.raises(LastOwnerError):
        access.change_role(org_1, owner.id, Role.MANAGER)
    with pytest.raises(LastOwnerError):
        access.remove_member(org_1, owner.id)

    org_2_user = access.create_organization(token, "Org Dos", NOW)
    org_2 = org_2_user.organization.id
    luis = access.add_member(org_2, "luis", PASSWORD, Role.OWNER, NOW)

    # Removing ana from org 2 works because luis is also owner in org 2.
    access.remove_member(org_2, owner.id)
    assert [u.username for u in access.users(org_2)] == ["luis"]
    # Org 1 still has ana as its only owner.
    with pytest.raises(LastOwnerError):
        access.remove_member(org_1, owner.id)
    with pytest.raises(LastOwnerError):
        access.change_role(org_2, luis.id, Role.VIEWER)

    second_org_1 = access.add_member(org_1, "luis", None, Role.OWNER, NOW)
    access.change_role(org_1, owner.id, Role.MANAGER)
    assert second_org_1.role is Role.OWNER


def test_removing_a_member_deletes_account_only_when_no_memberships_remain(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    access = build(path)
    owner = access.setup_owner("ana", PASSWORD, NOW)
    org_1 = owner.organization.id
    token, _ = access.login("ana", PASSWORD, NOW)
    luis = access.add_member(org_1, "luis", PASSWORD, Role.ANALYST, NOW)
    org_2_user = access.create_organization(token, "Org Dos", NOW)
    org_2 = org_2_user.organization.id
    access.add_member(org_2, "luis", "ignored-short", Role.VIEWER, NOW)

    luis_token, luis_active = access.login("luis", PASSWORD, NOW)
    assert luis_active.organization.id == org_1

    access.remove_member(org_1, luis.id)
    # luis's session in org 1 ended, but account still exists for org 2.
    assert access.user_for(luis_token, NOW) is None
    new_luis_token, new_luis = access.login("luis", PASSWORD, NOW)
    assert new_luis.organization.id == org_2
    assert new_luis.role is Role.VIEWER

    access.remove_member(org_2, luis.id)
    assert access.user_for(new_luis_token, NOW) is None
    with pytest.raises(InvalidCredentialsError):
        access.login("luis", PASSWORD, NOW)


def test_changing_password_is_scoped_to_org_and_ends_sessions(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    owner = access.setup_owner("ana", PASSWORD, NOW)
    org_1 = owner.organization.id
    token, _ = access.login("ana", PASSWORD, NOW)
    luis = access.add_member(org_1, "luis", PASSWORD, Role.ANALYST, NOW)
    luis_token, _ = access.login("luis", PASSWORD, NOW)

    org_2 = access.create_organization(token, "Org Dos", NOW).organization.id
    with pytest.raises(UnknownUserError):
        access.set_password(luis.id, "another long password", organization_id=org_2)

    access.set_password(luis.id, "another long password", organization_id=org_1)
    assert access.user_for(luis_token, NOW) is None
    token_new, _ = access.login("luis", "another long password", NOW)
    assert access.user_for(token_new, NOW) is not None


def test_login_picks_last_active_organization_and_rejects_no_membership(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    access = build(path)
    access.setup_owner("ana", PASSWORD, NOW)
    token, _ = access.login("ana", PASSWORD, NOW)

    org_2 = access.create_organization(token, "Segunda", NOW).organization.id
    second_token, second_active = access.login("ana", PASSWORD, NOW)
    assert second_active.organization.id == org_2

    switched = access.switch_organization(second_token, 1, NOW)
    assert switched.organization.id == 1
    _, third_active = access.login("ana", PASSWORD, NOW)
    assert third_active.organization.id == 1

    with pytest.raises(NotMemberError):
        access.switch_organization(second_token, 999, NOW)

    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
        ("orphan", "h:" + PASSWORD, "viewer", NOW.isoformat()),
    )
    conn.commit()
    conn.close()
    with pytest.raises(NoOrganizationError):
        access.login("orphan", PASSWORD, NOW)


def test_create_and_rename_organization_validation(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    access.setup_owner("ana", PASSWORD, NOW)
    token, _ = access.login("ana", PASSWORD, NOW)

    for bad in ("", " ", "a", "x" * 61):
        with pytest.raises(InvalidOrganizationError):
            access.create_organization(token, bad, NOW)

    created = access.create_organization(token, "  Mi Empresa  ", NOW)
    assert created.organization.name == "Mi Empresa"
    assert created.role is Role.OWNER
    assert [m.organization.id for m in created.memberships] == [1, created.organization.id]

    renamed = access.rename_organization(created.organization.id, "  Renombrada  ")
    assert renamed.name == "Renombrada"
    with pytest.raises(InvalidOrganizationError):
        access.rename_organization(created.organization.id, "x")


def test_legacy_users_and_sessions_migrate_to_org_one(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
        (1, "ana", "h:" + PASSWORD, "owner", NOW.isoformat()),
    )
    conn.execute(
        "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
        (2, "luis", "h:" + PASSWORD, "analyst", NOW.isoformat()),
    )
    legacy_token = "legacy-token-value"
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (hash_token(legacy_token), 2, (NOW + timedelta(days=1)).isoformat()),
    )
    conn.commit()
    conn.close()

    access = build(path)
    orgs = access.organizations()
    assert len(orgs) == 1
    assert orgs[0].id == 1
    assert orgs[0].name == DEFAULT_ORGANIZATION_NAME

    active = access.user_for(legacy_token, NOW)
    assert active is not None
    assert active.username == "luis"
    assert active.role is Role.ANALYST
    assert active.organization.id == 1

    members = access.users(1)
    assert [(u.username, u.role) for u in members] == [
        ("ana", Role.OWNER),
        ("luis", Role.ANALYST),
    ]

    # New accounts store 'viewer' in legacy users.role column.
    access.add_member(1, "vera", PASSWORD, Role.OWNER, NOW)
    check = sqlite3.connect(path)
    legacy_role = check.execute("SELECT role FROM users WHERE username = 'vera'").fetchone()[0]
    check.close()
    assert legacy_role == "viewer"
