import io
import os
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from scout.adapters.persistence.sqlite_access_audit import SqliteAccessAudit
from scout.adapters.security.scrypt_hasher import ScryptHasher
from scout.application.access_errors import (
    PasswordReusedError,
    WeakPasswordError,
    WrongPasswordError,
)
from scout.application.manage_access import (
    MAX_ADDRESS_FAILURES,
    MAX_FAILURES,
    SESSION_DAYS,
    SESSION_IDLE,
    Client,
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
from scout.domain.access import (
    BUILTIN_PERMISSIONS,
    DEFAULT_ORGANIZATION_NAME,
    ActiveUser,
    BuiltinRole,
)
from scout.domain.access_event import AccessAction, AuditQuery
from scout.team_access import bootstrap_owner, reset_owner_password
from tests.unit.team_helpers import PASSWORD, build_access

NOW = datetime(2026, 12, 20, 12, 0)
NEW_PASSWORD = "another long password"

LEGACY_SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_organization_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL
);
CREATE TABLE organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE memberships (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    organization_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    PRIMARY KEY (user_id, organization_id)
);
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL,
    organization_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL
);
"""


def owner_of(access: ManageAccess, at: datetime = NOW) -> ActiveUser:
    token, user = access.login("ana", PASSWORD, at)
    return user


def setup(path: Path) -> tuple[ManageAccess, ActiveUser]:
    access = build_access(path)
    access.setup_owner("ana", PASSWORD, NOW)
    return access, owner_of(access)


def role_id(access: ManageAccess, actor: ActiveUser, template: BuiltinRole) -> int:
    return access.roles.builtin(actor, template).id


def invite(access: ManageAccess, actor: ActiveUser, username: str, template: BuiltinRole) -> int:
    added = access.members.add(actor, username, role_id(access, actor, template), NOW)
    token, _ = access.login(username, added.temporary_password or "", NOW)
    access.change_password(token, None, PASSWORD, NOW)
    return added.user.id


def events(access: ManageAccess, actor: ActiveUser) -> list[AccessAction]:
    return [event.action for event in access.audit(actor, AuditQuery(limit=200)).events]


def test_scrypt_hashes_are_salted_and_verify() -> None:
    hasher = ScryptHasher()
    first, second = hasher.hash(PASSWORD), hasher.hash(PASSWORD)

    assert first != second
    assert hasher.verify(PASSWORD, first)
    assert not hasher.verify("wrong password!", first)
    assert not hasher.verify(PASSWORD, "garbage")


def test_the_first_owner_can_only_be_created_once(tmp_path: Path) -> None:
    access = build_access(tmp_path / "t.db")
    assert access.needs_setup()

    owner = access.setup_owner(" Ana ", PASSWORD, NOW)

    assert owner.username == "ana" and owner.role.template is BuiltinRole.OWNER
    assert owner.organization.id == 1
    assert owner.organization.name == DEFAULT_ORGANIZATION_NAME
    assert not access.needs_setup()
    with pytest.raises(SetupAlreadyDoneError):
        access.setup_owner("otra", PASSWORD, NOW)


def test_simultaneous_setups_create_a_single_owner(tmp_path: Path) -> None:
    path = tmp_path / "race.db"
    contenders = [build_access(path) for _ in range(8)]
    start = threading.Barrier(len(contenders))
    outcomes: list[str] = []

    def attempt(access: ManageAccess, index: int) -> None:
        start.wait()
        try:
            access.setup_owner(f"owner{index}", PASSWORD, NOW, f"Org {index}")
            outcomes.append("created")
        except SetupAlreadyDoneError:
            outcomes.append("refused")

    threads = [
        threading.Thread(target=attempt, args=(access, i)) for i, access in enumerate(contenders)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert outcomes.count("created") == 1
    check = sqlite3.connect(path)
    assert check.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
    assert check.execute("SELECT COUNT(*) FROM organizations").fetchone()[0] == 1
    assert check.execute("SELECT COUNT(*) FROM memberships").fetchone()[0] == 1
    check.close()


def test_setup_accepts_custom_org_name_and_rejects_invalid_input(tmp_path: Path) -> None:
    access = build_access(tmp_path / "bad.db")
    with pytest.raises(InvalidOrganizationError):
        access.setup_owner("ana", PASSWORD, NOW, organization_name="x")
    with pytest.raises(WeakPasswordError):
        access.setup_owner("ana", "1234567890", NOW)
    with pytest.raises(WeakPasswordError):
        access.setup_owner("constructora", "Constructora", NOW)
    assert access.needs_setup()

    good = build_access(tmp_path / "good.db")
    owner = good.setup_owner("ana", PASSWORD, NOW, organization_name="  Constructora Sur  ")
    assert owner.organization.name == "Constructora Sur"
    assert [s.role.name for s in good.roles.summaries(owner_of(good))] == [
        "owner",
        "manager",
        "analyst",
        "viewer",
    ]


def test_weak_or_duplicate_users_are_rejected(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    analyst = role_id(access, owner, BuiltinRole.ANALYST)

    for username, password in (("ab", PASSWORD), ("ana", PASSWORD), ("luis", "short")):
        with pytest.raises(InvalidUserError):
            access.members.add(owner, username, analyst, NOW, password=password)


def test_login_creates_a_session_that_expires_and_ends_on_logout(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")

    token, user = access.login("ANA", PASSWORD, NOW)

    assert access.user_for(token, NOW) == user
    late = NOW + timedelta(days=SESSION_DAYS, seconds=1)
    assert access.user_for(token, late) is None
    access.logout(token, NOW)
    assert access.user_for(token, NOW) is None
    assert access.user_for(None, NOW) is None


def test_sessions_expire_when_idle_and_stay_alive_while_used(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)

    at = NOW
    for _ in range(5):
        at += SESSION_IDLE - timedelta(minutes=5)
        assert access.user_for(token, at) is not None
    assert access.user_for(token, at + SESSION_IDLE + timedelta(seconds=1)) is None


def test_login_rotates_the_previous_session(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")
    first, _ = access.login("ana", PASSWORD, NOW)

    second, _ = access.login("ana", PASSWORD, NOW, replaces=first)

    assert access.user_for(first, NOW) is None
    assert access.user_for(second, NOW) is not None


def test_wrong_credentials_are_rejected_and_attempts_are_limited(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")

    for _ in range(MAX_FAILURES):
        with pytest.raises(InvalidCredentialsError):
            access.login("ana", "nope nope nope", NOW)
    with pytest.raises(TooManyAttemptsError):
        access.login("ana", PASSWORD, NOW)
    with pytest.raises(TooManyAttemptsError):
        access.login("ana", PASSWORD, NOW)
    token, owner = access.login("ana", PASSWORD, NOW + timedelta(minutes=6))
    assert token
    blocked = access.audit(owner, AuditQuery(action=AccessAction.SIGN_IN_BLOCKED))
    assert blocked.total == 1


def test_failed_attempts_from_one_address_are_limited_across_usernames(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")
    attacker = Client(ip="203.0.113.9")

    for index in range(MAX_ADDRESS_FAILURES):
        with pytest.raises(InvalidCredentialsError):
            access.login(f"guess{index}", "nope nope nope", NOW, attacker)
    with pytest.raises(TooManyAttemptsError):
        access.login("ana", PASSWORD, NOW, attacker)
    owner = access.login("ana", PASSWORD, NOW, Client(ip="198.51.100.2"))[1]
    assert access.audit(owner, AuditQuery(action=AccessAction.SIGN_IN_FAILED)).total == 0


def test_unknown_users_look_like_wrong_passwords(tmp_path: Path) -> None:
    with pytest.raises(InvalidCredentialsError):
        build_access(tmp_path / "t.db").login("nadie", PASSWORD, NOW)


def test_the_last_owner_cannot_be_demoted_or_removed_per_org(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)
    manager = role_id(access, owner, BuiltinRole.MANAGER)

    with pytest.raises(LastOwnerError):
        access.members.change_role(owner, owner.id, manager, NOW)
    with pytest.raises(LastOwnerError):
        access.members.remove(owner, owner.id, NOW)

    in_two = access.create_organization(token, "Org Dos", NOW)
    luis = invite(access, in_two, "luis", BuiltinRole.OWNER)

    access.members.remove(in_two, owner.id, NOW)
    assert [u.username for u in access.members.roster(in_two)] == ["luis"]
    with pytest.raises(LastOwnerError):
        access.members.remove(owner, owner.id, NOW)
    luis_in_two = access.login("luis", PASSWORD, NOW)[1]
    viewer_two = role_id(access, luis_in_two, BuiltinRole.VIEWER)
    with pytest.raises(LastOwnerError):
        access.members.change_role(luis_in_two, luis, viewer_two, NOW)

    access.members.add(owner, "luis", role_id(access, owner, BuiltinRole.OWNER), NOW)
    access.members.change_role(owner, owner.id, manager, NOW)


def test_removing_a_member_deletes_account_only_when_no_memberships_remain(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)
    luis = invite(access, owner, "luis", BuiltinRole.ANALYST)
    in_two = access.create_organization(token, "Org Dos", NOW)
    added = access.members.add(in_two, "luis", role_id(access, in_two, BuiltinRole.VIEWER), NOW)
    assert added.temporary_password is None

    luis_token, luis_active = access.login("luis", PASSWORD, NOW)
    assert luis_active.organization.id == 1

    access.members.remove(owner, luis, NOW)
    assert access.user_for(luis_token, NOW) is None
    new_luis_token, new_luis = access.login("luis", PASSWORD, NOW)
    assert new_luis.organization.id == in_two.organization.id
    assert new_luis.role.template is BuiltinRole.VIEWER

    access.members.remove(in_two, luis, NOW)
    assert access.user_for(new_luis_token, NOW) is None
    with pytest.raises(InvalidCredentialsError):
        access.login("luis", PASSWORD, NOW)


def test_admin_created_accounts_must_choose_their_own_password(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    added = access.members.add(owner, "luis", role_id(access, owner, BuiltinRole.ANALYST), NOW)
    temporary = added.temporary_password
    assert temporary and added.user.must_change_password

    token, luis = access.login("luis", temporary, NOW)
    assert luis.must_change_password
    with pytest.raises(PasswordReusedError):
        access.change_password(token, None, temporary, NOW)
    with pytest.raises(WeakPasswordError):
        access.change_password(token, None, "luis", NOW)

    fresh, changed = access.change_password(token, None, NEW_PASSWORD, NOW)

    assert not changed.must_change_password
    assert access.user_for(token, NOW) is None
    assert access.user_for(fresh, NOW) is not None
    with pytest.raises(InvalidCredentialsError):
        access.login("luis", temporary, NOW)


def test_changing_your_own_password_needs_the_current_one_and_rotates_sessions(
    tmp_path: Path,
) -> None:
    access, _ = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)
    other, _ = access.login("ana", PASSWORD, NOW)

    with pytest.raises(WrongPasswordError):
        access.change_password(token, "not the password", NEW_PASSWORD, NOW)
    fresh, _ = access.change_password(token, PASSWORD, NEW_PASSWORD, NOW)

    assert access.user_for(token, NOW) is None
    assert access.user_for(other, NOW) is None
    assert access.user_for(fresh, NOW) is not None
    assert access.login("ana", NEW_PASSWORD, NOW)[0]


def test_own_sessions_can_be_listed_and_revoked_or_all_ended(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")
    laptop, _ = access.login("ana", PASSWORD, NOW, Client("10.0.0.1", "Laptop"))
    phone, me = access.login("ana", PASSWORD, NOW, Client("10.0.0.2", "Phone"))

    sessions = access.sessions_of(me)
    assert {s.user_agent for s in sessions} >= {"Laptop", "Phone"}
    laptop_id = next(s.id for s in sessions if s.user_agent == "Laptop")

    access.revoke_session(me, laptop_id, NOW)
    assert access.user_for(laptop, NOW) is None
    assert access.user_for(phone, NOW) is not None

    access.sign_out_everywhere(me, NOW)
    assert access.user_for(phone, NOW) is None


def test_login_picks_last_active_organization_and_rejects_no_membership(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    access, _ = setup(path)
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
    access, _ = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)

    for bad in ("", " ", "a", "x" * 61):
        with pytest.raises(InvalidOrganizationError):
            access.create_organization(token, bad, NOW)

    created = access.create_organization(token, "  Mi Empresa  ", NOW)
    assert created.organization.name == "Mi Empresa"
    assert created.role.template is BuiltinRole.OWNER
    assert created.role.organization_id == created.organization.id
    assert [m.organization.id for m in created.memberships] == [1, created.organization.id]

    renamed = access.rename_organization(created.organization.id, "  Renombrada  ")
    assert renamed.name == "Renombrada"
    with pytest.raises(InvalidOrganizationError):
        access.rename_organization(created.organization.id, "x")


def test_bootstrap_from_the_environment_runs_once_and_forces_a_new_password(
    tmp_path: Path,
) -> None:
    access = build_access(tmp_path / "t.db")
    env = {
        "SCOUT_BOOTSTRAP_OWNER": "operadora",
        "SCOUT_BOOTSTRAP_PASSWORD": "provisioned secret 42",
        "SCOUT_BOOTSTRAP_ORGANIZATION": "Cliente Uno",
    }

    assert bootstrap_owner(access, NOW, env)
    assert env == {}
    token, owner = access.login("operadora", "provisioned secret 42", NOW)
    assert owner.must_change_password and owner.role.locked
    assert owner.organization.name == "Cliente Uno"

    again = {"SCOUT_BOOTSTRAP_OWNER": "otra", "SCOUT_BOOTSTRAP_PASSWORD": "provisioned secret 43"}
    assert not bootstrap_owner(access, NOW, again)
    with pytest.raises(InvalidCredentialsError):
        access.login("otra", "provisioned secret 43", NOW)


def test_bootstrap_with_a_weak_password_creates_nobody_and_hides_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    access = build_access(tmp_path / "t.db")
    env = {"SCOUT_BOOTSTRAP_OWNER": "operadora", "SCOUT_BOOTSTRAP_PASSWORD": "1234567890"}

    assert not bootstrap_owner(access, NOW, env)

    assert access.needs_setup()
    printed = capsys.readouterr()
    assert "1234567890" not in printed.err + printed.out
    assert "operadora" not in printed.err + printed.out


def test_bootstrap_reads_the_process_environment_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCOUT_BOOTSTRAP_OWNER", "operadora")
    monkeypatch.setenv("SCOUT_BOOTSTRAP_PASSWORD", "provisioned secret 42")
    access = build_access(tmp_path / "t.db")

    assert bootstrap_owner(access, NOW)
    assert "SCOUT_BOOTSTRAP_PASSWORD" not in os.environ


def test_owner_recovery_issues_a_one_time_password(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    access, owner = setup(path)
    invite(access, owner, "vera", BuiltinRole.VIEWER)
    token, _ = access.login("ana", PASSWORD, NOW)

    out = io.StringIO()
    assert reset_owner_password(path, "nadie", out, open_access=build_access) == 1
    assert reset_owner_password(path, "vera", out, open_access=build_access) == 1
    assert reset_owner_password(path, "ANA", out, open_access=build_access) == 0
    temporary = out.getvalue().split(": ", 1)[1].splitlines()[0]

    fresh = build_access(path)
    assert fresh.user_for(token, NOW) is None
    _, recovered = fresh.login("ana", temporary, NOW)
    assert recovered.must_change_password
    assert reset_owner_password(tmp_path / "missing.db", "ana", out) == 2
    assert not (tmp_path / "missing.db").exists()


def test_access_events_are_recorded_per_organization(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    access, owner = setup(path)
    with pytest.raises(InvalidCredentialsError):
        access.login("ana", "nope nope nope", NOW, Client(ip="10.1.1.1"))
    luis = invite(access, owner, "luis", BuiltinRole.ANALYST)
    access.members.reset_password(owner, luis, NOW)
    access.members.deactivate(owner, luis, NOW)

    recorded = events(access, owner)
    for action in (
        AccessAction.SETUP_COMPLETED,
        AccessAction.SIGN_IN,
        AccessAction.SIGN_IN_FAILED,
        AccessAction.MEMBER_ADDED,
        AccessAction.PASSWORD_CHANGED,
        AccessAction.PASSWORD_RESET,
        AccessAction.MEMBER_DEACTIVATED,
    ):
        assert action in recorded
    failed = access.audit(owner, AuditQuery(action=AccessAction.SIGN_IN_FAILED)).events
    assert failed[0].target == "ana" and failed[0].ip == "10.1.1.1"
    page = access.audit(owner, AuditQuery(limit=2, offset=0))
    assert len(page.events) == 2 and page.total == len(recorded)
    assert page.events[0].at >= page.events[1].at
    assert access.audit(owner, AuditQuery(actor="ANA")).total > 0

    token, _ = access.login("ana", PASSWORD, NOW)
    other = access.create_organization(token, "Org Dos", NOW)
    assert events(access, other) == [AccessAction.ORGANIZATION_CREATED]
    assert SqliteAccessAudit(path).search(999, AuditQuery()).total == 0


def test_databases_from_the_previous_schema_keep_users_roles_and_sessions(
    tmp_path: Path,
) -> None:
    path = tmp_path / "previous.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_SCHEMA)
    conn.execute(
        "INSERT INTO organizations (id, name, created_at) VALUES (1, 'Uno', ?)", (NOW.isoformat(),)
    )
    conn.execute(
        "INSERT INTO organizations (id, name, created_at) VALUES (2, 'Dos', ?)", (NOW.isoformat(),)
    )
    for user_id, name, role_1, role_2 in (
        (1, "ana", "owner", "owner"),
        (2, "marta", "manager", None),
        (3, "luis", "analyst", "viewer"),
        (4, "vera", "viewer", None),
    ):
        conn.execute(
            "INSERT INTO users (id, username, password_hash, role, created_at,"
            " last_organization_id) VALUES (?, ?, ?, 'viewer', ?, 1)",
            (user_id, name, "h:" + PASSWORD, NOW.isoformat()),
        )
        conn.execute("INSERT INTO memberships VALUES (?, 1, ?)", (user_id, role_1))
        if role_2:
            conn.execute("INSERT INTO memberships VALUES (?, 2, ?)", (user_id, role_2))
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, organization_id)"
        " VALUES (?, 3, ?, 2)",
        (hash_token("kept-session"), (NOW + timedelta(days=2)).isoformat()),
    )
    conn.commit()
    conn.close()

    access = build_access(path)
    again = build_access(path)

    kept = again.user_for("kept-session", NOW)
    assert kept is not None and kept.username == "luis"
    assert kept.organization.id == 2 and kept.role.template is BuiltinRole.VIEWER
    owner = owner_of(access)
    assert {u.username: u.role.template for u in access.members.roster(owner)} == {
        "ana": BuiltinRole.OWNER,
        "marta": BuiltinRole.MANAGER,
        "luis": BuiltinRole.ANALYST,
        "vera": BuiltinRole.VIEWER,
    }
    marta = access.login("marta", PASSWORD, NOW)[1]
    assert marta.role.granted == BUILTIN_PERMISSIONS[BuiltinRole.MANAGER]
    check = sqlite3.connect(path)
    seeded = check.execute(
        "SELECT organization_id, COUNT(*) FROM roles GROUP BY organization_id"
    ).fetchall()
    assert seeded == [(1, 4), (2, 4)]
    assert check.execute("SELECT COUNT(*) FROM memberships WHERE role_id IS NULL").fetchone() == (
        0,
    )
    check.close()


def test_legacy_users_without_organizations_migrate_to_org_one(tmp_path: Path) -> None:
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
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (hash_token("legacy-token-value"), 2, (NOW + timedelta(days=1)).isoformat()),
    )
    conn.commit()
    conn.close()

    access = build_access(path)
    orgs = access.organizations()
    assert [(o.id, o.name) for o in orgs] == [(1, DEFAULT_ORGANIZATION_NAME)]

    active = access.user_for("legacy-token-value", NOW)
    assert active is not None
    assert active.username == "luis"
    assert active.role.template is BuiltinRole.ANALYST
    assert active.organization.id == 1


def test_unknown_recovery_target_raises(tmp_path: Path) -> None:
    access, _ = setup(tmp_path / "t.db")
    with pytest.raises(UnknownUserError):
        access.recover_owner("nadie", NOW)
