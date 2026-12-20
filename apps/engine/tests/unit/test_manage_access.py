from datetime import datetime, timedelta
from pathlib import Path

import pytest

from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
from scout.adapters.security.scrypt_hasher import ScryptHasher
from scout.application.manage_access import (
    MAX_FAILURES,
    SESSION_DAYS,
    InvalidCredentialsError,
    InvalidUserError,
    LastOwnerError,
    ManageAccess,
    SetupAlreadyDoneError,
    TooManyAttemptsError,
)
from scout.domain.access import ROLE_PERMISSIONS, Permission, Role, can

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
    assert not access.needs_setup()
    with pytest.raises(SetupAlreadyDoneError):
        access.setup_owner("otra", PASSWORD, NOW)


def test_weak_or_duplicate_users_are_rejected(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    access.setup_owner("ana", PASSWORD, NOW)

    for username, password in (("ab", PASSWORD), ("ana", PASSWORD), ("luis", "short")):
        with pytest.raises(InvalidUserError):
            access.create_user(username, password, Role.ANALYST, NOW)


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


def test_the_last_owner_cannot_be_demoted_or_removed(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    owner = access.setup_owner("ana", PASSWORD, NOW)

    with pytest.raises(LastOwnerError):
        access.change_role(owner.id, Role.MANAGER)
    with pytest.raises(LastOwnerError):
        access.remove_user(owner.id)
    second = access.create_user("luis", PASSWORD, Role.OWNER, NOW)
    access.change_role(owner.id, Role.MANAGER)
    assert second.role is Role.OWNER


def test_removing_a_user_or_changing_the_password_ends_their_sessions(tmp_path: Path) -> None:
    access = build(tmp_path / "t.db")
    access.setup_owner("ana", PASSWORD, NOW)
    luis = access.create_user("luis", PASSWORD, Role.ANALYST, NOW)
    token, _ = access.login("luis", PASSWORD, NOW)

    access.set_password(luis.id, "another long password")
    assert access.user_for(token, NOW) is None
    token, _ = access.login("luis", "another long password", NOW)
    access.remove_user(luis.id)
    assert access.user_for(token, NOW) is None
