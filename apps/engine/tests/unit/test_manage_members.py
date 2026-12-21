from datetime import datetime
from pathlib import Path

import pytest

from scout import cli
from scout.application.access_errors import (
    InvalidCredentialsError,
    LastOwnerError,
    NotAllowedError,
    SelfActionError,
    SharedAccountError,
    UnknownSessionError,
    UnknownUserError,
    WeakPasswordError,
)
from scout.application.manage_access import ManageAccess
from scout.domain.access import ActiveUser, BuiltinRole, Permission
from tests.unit.team_helpers import PASSWORD, build_access

NOW = datetime(2026, 12, 20, 12, 0)


def setup(path: Path) -> tuple[ManageAccess, ActiveUser]:
    access = build_access(path)
    access.setup_owner("ana", PASSWORD, NOW)
    return access, access.login("ana", PASSWORD, NOW)[1]


def role(access: ManageAccess, actor: ActiveUser, template: BuiltinRole) -> int:
    return access.roles.builtin(actor, template).id


def join(access: ManageAccess, actor: ActiveUser, username: str, role_id: int) -> int:
    added = access.members.add(actor, username, role_id, NOW)
    token, _ = access.login(username, added.temporary_password or "", NOW)
    access.change_password(token, None, PASSWORD, NOW)
    return added.user.id


def test_deactivated_members_cannot_sign_in_and_lose_their_sessions(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    luis = join(access, owner, "luis", role(access, owner, BuiltinRole.ANALYST))
    token, _ = access.login("luis", PASSWORD, NOW)

    access.members.deactivate(owner, luis, NOW)

    assert access.user_for(token, NOW) is None
    with pytest.raises(InvalidCredentialsError):
        access.login("luis", PASSWORD, NOW)
    listed = {u.username: u.active for u in access.members.roster(owner)}
    assert listed == {"ana": True, "luis": False}

    access.members.reactivate(owner, luis, NOW)
    assert access.login("luis", PASSWORD, NOW)[0]


def test_deactivation_is_per_organization(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)
    luis = join(access, owner, "luis", role(access, owner, BuiltinRole.ANALYST))
    other = access.create_organization(token, "Org Dos", NOW)
    access.members.add(other, "luis", role(access, other, BuiltinRole.VIEWER), NOW)

    access.members.deactivate(owner, luis, NOW)

    _, signed = access.login("luis", PASSWORD, NOW)
    assert signed.organization.id == other.organization.id
    assert [m.organization.id for m in signed.memberships] == [other.organization.id]


def test_the_last_owner_and_yourself_cannot_be_deactivated(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    with pytest.raises(SelfActionError):
        access.members.deactivate(owner, owner.id, NOW)

    beto = join(access, owner, "beto", role(access, owner, BuiltinRole.OWNER))
    beto_user = access.login("beto", PASSWORD, NOW)[1]
    access.members.deactivate(beto_user, owner.id, NOW)
    with pytest.raises(LastOwnerError):
        access.members.change_role(
            beto_user, beto, role(access, beto_user, BuiltinRole.MANAGER), NOW
        )
    with pytest.raises(LastOwnerError):
        access.members.remove(beto_user, beto, NOW)


def test_admins_cannot_act_on_people_above_them_or_hand_out_more_power(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    staff = access.roles.create(
        owner, "Personas", "", {Permission.MANAGE_USERS, Permission.EDIT_LIST}, NOW
    )
    join(access, owner, "rita", staff.id)
    rita = access.login("rita", PASSWORD, NOW)[1]
    manager = join(access, owner, "marta", role(access, owner, BuiltinRole.MANAGER))
    viewer_role = role(access, owner, BuiltinRole.VIEWER)

    for action in (
        lambda: access.members.add(rita, "nuevo", role(access, owner, BuiltinRole.OWNER), NOW),
        lambda: access.members.add(rita, "nuevo", role(access, owner, BuiltinRole.MANAGER), NOW),
        lambda: access.members.reset_password(rita, owner.id, NOW),
        lambda: access.members.deactivate(rita, manager, NOW),
        lambda: access.members.change_role(rita, manager, viewer_role, NOW),
        lambda: access.members.remove(rita, owner.id, NOW),
        lambda: access.members.sessions(rita, owner.id),
        lambda: access.members.change_role(
            rita, rita.id, role(access, owner, BuiltinRole.OWNER), NOW
        ),
    ):
        with pytest.raises(NotAllowedError):
            action()
    vera = access.members.add(rita, "vera", viewer_role, NOW)
    assert vera.temporary_password


def test_password_resets_return_a_temporary_password_and_end_sessions(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    luis = join(access, owner, "luis", role(access, owner, BuiltinRole.ANALYST))
    token, _ = access.login("luis", PASSWORD, NOW)

    temporary = access.members.reset_password(owner, luis, NOW)

    assert access.user_for(token, NOW) is None
    with pytest.raises(InvalidCredentialsError):
        access.login("luis", PASSWORD, NOW)
    _, forced = access.login("luis", temporary, NOW)
    assert forced.must_change_password
    with pytest.raises(WeakPasswordError):
        access.members.reset_password(owner, luis, NOW, password="luis")
    with pytest.raises(UnknownUserError):
        access.members.reset_password(owner, 999, NOW)


def test_accounts_shared_with_another_organization_are_not_reset_by_outsiders(
    tmp_path: Path,
) -> None:
    access, owner = setup(tmp_path / "t.db")
    luis = join(access, owner, "luis", role(access, owner, BuiltinRole.OWNER))
    luis_user = access.login("luis", PASSWORD, NOW)[1]
    luis_token = access.login("luis", PASSWORD, NOW)[0]
    elsewhere = access.create_organization(luis_token, "Luis Ltda", NOW)
    assert elsewhere.organization.id != owner.organization.id

    with pytest.raises(SharedAccountError):
        access.members.reset_password(owner, luis, NOW)
    access.members.add(elsewhere, "ana", role(access, elsewhere, BuiltinRole.OWNER), NOW)
    ana_now = access.login("ana", PASSWORD, NOW)[1]
    ana_in_one = access.switch_organization(access.login("ana", PASSWORD, NOW)[0], 1, NOW)
    assert ana_now.id == ana_in_one.id
    assert access.members.reset_password(ana_in_one, luis_user.id, NOW)


def test_admins_list_and_revoke_member_sessions_only_in_their_organization(
    tmp_path: Path,
) -> None:
    access, owner = setup(tmp_path / "t.db")
    luis = join(access, owner, "luis", role(access, owner, BuiltinRole.ANALYST))
    access.members.revoke_session(owner, luis, None, NOW)
    first, _ = access.login("luis", PASSWORD, NOW)
    second, _ = access.login("luis", PASSWORD, NOW)
    token, _ = access.login("ana", PASSWORD, NOW)
    other = access.create_organization(token, "Org Dos", NOW)

    sessions = access.members.sessions(owner, luis)
    assert len(sessions) == 2
    with pytest.raises(UnknownUserError):
        access.members.sessions(other, luis)
    access.members.revoke_session(owner, luis, sessions[0].id, NOW)
    assert len(access.members.sessions(owner, luis)) == 1
    with pytest.raises(UnknownSessionError):
        access.members.revoke_session(owner, luis, "missing", NOW)
    access.members.revoke_session(owner, luis, None, NOW)
    assert access.user_for(first, NOW) is None and access.user_for(second, NOW) is None


def test_the_cli_resets_an_owner_password_on_the_local_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "scout.db"
    access = cli.build_access(path)
    access.setup_owner("ana", PASSWORD, NOW)

    assert cli.main(["reset-owner-password", "--username", "ana", "--db", str(path)]) == 0

    temporary = capsys.readouterr().out.split(": ", 1)[1].splitlines()[0]
    _, owner = cli.build_access(path).login("ana", temporary, NOW)
    assert owner.must_change_password
    assert cli.main(["reset-owner-password", "--username", "nadie", "--db", str(path)]) == 1
