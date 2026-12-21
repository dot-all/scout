from datetime import datetime
from pathlib import Path

import pytest

from scout.adapters.persistence.sqlite_users import SqliteUserRepository
from scout.application.access_errors import (
    DuplicateRoleError,
    InvalidRoleError,
    LockedRoleError,
    LockoutError,
    NotAllowedError,
    RoleInUseError,
    UnknownRoleError,
)
from scout.application.manage_access import ManageAccess
from scout.domain.access import ActiveUser, BuiltinRole, Permission
from scout.domain.access_event import AccessAction, AuditQuery
from tests.unit.team_helpers import PASSWORD, build_access

NOW = datetime(2026, 12, 20, 12, 0)


def setup(path: Path) -> tuple[ManageAccess, ActiveUser]:
    access = build_access(path)
    access.setup_owner("ana", PASSWORD, NOW)
    return access, access.login("ana", PASSWORD, NOW)[1]


def member_as(access: ManageAccess, owner: ActiveUser, username: str, role_id: int) -> ActiveUser:
    added = access.members.add(owner, username, role_id, NOW)
    token, _ = access.login(username, added.temporary_password or "", NOW)
    access.change_password(token, None, PASSWORD, NOW)
    return access.login(username, PASSWORD, NOW)[1]


def test_custom_roles_are_created_edited_duplicated_and_deleted(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")

    buyer = access.roles.create(
        owner, "  Compras   senior ", "Gestiona listas", {Permission.EDIT_LIST}, NOW
    )
    assert buyer.name == "Compras senior"
    assert buyer.permissions == {Permission.VIEW, Permission.EDIT_LIST}
    assert buyer.template is None and not buyer.locked

    edited = access.roles.update(
        owner, buyer.id, "Compras", "", {Permission.EDIT_LIST, Permission.DECIDE_BID}, NOW
    )
    assert edited.permissions == {Permission.VIEW, Permission.EDIT_LIST, Permission.DECIDE_BID}
    copy = access.roles.duplicate(owner, buyer.id, "Compras 2", NOW)
    assert copy.permissions == edited.permissions and copy.id != buyer.id

    access.roles.delete(owner, copy.id, None, NOW)
    names = [s.role.name for s in access.roles.summaries(owner)]
    assert names == ["owner", "manager", "analyst", "viewer", "Compras"]
    recorded = [e.action for e in access.audit(owner, AuditQuery()).events]
    assert recorded.count(AccessAction.ROLE_CREATED) == 2
    assert AccessAction.ROLE_UPDATED in recorded and AccessAction.ROLE_DELETED in recorded


def test_role_names_are_validated_and_unique_per_organization(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    access.roles.create(owner, "Compras", "", set(), NOW)

    with pytest.raises(DuplicateRoleError):
        access.roles.create(owner, "compras", "", set(), NOW)
    with pytest.raises(DuplicateRoleError):
        access.roles.create(owner, "Manager", "", set(), NOW)
    for bad_name, description in (("x", ""), ("y" * 41, ""), ("Ok name", "d" * 201)):
        with pytest.raises(InvalidRoleError):
            access.roles.create(owner, bad_name, description, set(), NOW)


def test_the_owner_role_cannot_be_edited_or_deleted(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    owner_role = access.roles.builtin(owner, BuiltinRole.OWNER)

    with pytest.raises(LockedRoleError):
        access.roles.update(owner, owner_role.id, "Jefa", "", set(), NOW)
    with pytest.raises(LockedRoleError):
        access.roles.delete(owner, owner_role.id, None, NOW)


def test_builtin_roles_other_than_owner_can_be_edited_and_deleted(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    viewer = access.roles.builtin(owner, BuiltinRole.VIEWER)

    renamed = access.roles.update(owner, viewer.id, "Lectura", "Solo mira", set(), NOW)
    assert renamed.template is BuiltinRole.VIEWER and renamed.name == "Lectura"
    access.roles.delete(owner, viewer.id, None, NOW)
    with pytest.raises(UnknownRoleError):
        access.roles.get(owner, viewer.id)


def test_roles_in_use_need_a_reassignment_before_deletion(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    analyst = access.roles.builtin(owner, BuiltinRole.ANALYST)
    viewer = access.roles.builtin(owner, BuiltinRole.VIEWER)
    member_as(access, owner, "luis", analyst.id)

    with pytest.raises(RoleInUseError) as raised:
        access.roles.delete(owner, analyst.id, None, NOW)
    assert raised.value.members == 1
    with pytest.raises(UnknownRoleError):
        access.roles.delete(owner, analyst.id, analyst.id, NOW)

    access.roles.delete(owner, analyst.id, viewer.id, NOW)

    luis = next(u for u in access.members.roster(owner) if u.username == "luis")
    assert luis.role.id == viewer.id


def test_nobody_grants_permissions_they_do_not_hold(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    roles_admin = access.roles.create(
        owner, "Roles", "", {Permission.MANAGE_ROLES, Permission.EDIT_LIST}, NOW
    )
    editor = member_as(access, owner, "rita", roles_admin.id)

    with pytest.raises(NotAllowedError):
        access.roles.create(editor, "Todo", "", {Permission.MANAGE_USERS}, NOW)
    allowed = access.roles.create(editor, "Listas", "", {Permission.EDIT_LIST}, NOW)
    assert allowed.permissions == {Permission.VIEW, Permission.EDIT_LIST}
    manager = access.roles.builtin(owner, BuiltinRole.MANAGER)
    with pytest.raises(NotAllowedError):
        access.roles.update(editor, manager.id, "Gerente", "", set(), NOW)


def test_removing_your_own_role_administration_is_fine_while_an_owner_remains(
    tmp_path: Path,
) -> None:
    access, owner = setup(tmp_path / "t.db")
    admins = access.roles.create(owner, "Admins", "", {Permission.MANAGE_ROLES}, NOW)
    rita = member_as(access, owner, "rita", admins.id)

    updated = access.roles.update(rita, admins.id, "Admins", "", set(), NOW)

    assert Permission.MANAGE_ROLES not in updated.granted


def test_the_last_holder_of_role_administration_cannot_remove_it(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    access, owner = setup(path)
    admins = access.roles.create(
        owner, "Admins", "", {Permission.MANAGE_ROLES, Permission.MANAGE_USERS}, NOW
    )
    rita = member_as(access, owner, "rita", admins.id)
    SqliteUserRepository(path).set_active(owner.id, owner.organization.id, False, NOW)

    with pytest.raises(LockoutError):
        access.roles.update(rita, admins.id, "Admins", "", {Permission.MANAGE_USERS}, NOW)
    with pytest.raises(LockoutError):
        access.roles.delete(rita, admins.id, access.roles.builtin(rita, BuiltinRole.VIEWER).id, NOW)


def test_roles_of_one_organization_are_invisible_in_another(tmp_path: Path) -> None:
    access, owner = setup(tmp_path / "t.db")
    token, _ = access.login("ana", PASSWORD, NOW)
    private = access.roles.create(owner, "Privado", "", {Permission.EDIT_LIST}, NOW)
    other = access.create_organization(token, "Org Dos", NOW)

    assert private.id not in {s.role.id for s in access.roles.summaries(other)}
    with pytest.raises(UnknownRoleError):
        access.roles.get(other, private.id)
    with pytest.raises(UnknownRoleError):
        access.roles.update(other, private.id, "Robado", "", set(), NOW)
    with pytest.raises(UnknownRoleError):
        access.roles.delete(other, private.id, None, NOW)
    with pytest.raises(UnknownRoleError):
        access.members.add(other, "luis", private.id, NOW)
