from dataclasses import dataclass, replace
from datetime import datetime

from scout.application.access_audit_recorder import AuditRecorder
from scout.application.access_errors import (
    DuplicateRoleError,
    InvalidRoleError,
    LockedRoleError,
    LockoutError,
    NotAllowedError,
    RoleInUseError,
    UnknownRoleError,
)
from scout.domain.access import (
    ROLE_DESCRIPTION_MAX,
    ActiveUser,
    BuiltinRole,
    Permission,
    Role,
    can,
    is_valid_role_name,
    normalize_role_name,
    outranks,
    role_permissions,
)
from scout.domain.access_event import AccessAction
from scout.ports.role_repository import RoleNameTakenError, RoleRepository
from scout.ports.user_repository import UserRepository

GUARDED = (Permission.MANAGE_ROLES, Permission.MANAGE_USERS)


@dataclass(frozen=True)
class RoleSummary:
    role: Role
    members: int


def permission_change(before: frozenset[Permission], after: frozenset[Permission]) -> str:
    added = [f"+{p.value}" for p in sorted(after - before)]
    removed = [f"-{p.value}" for p in sorted(before - after)]
    return " ".join(added + removed)


class ManageRoles:
    def __init__(self, users: UserRepository, roles: RoleRepository, record: AuditRecorder) -> None:
        self._users = users
        self._roles = roles
        self._record = record

    def summaries(self, actor: ActiveUser) -> list[RoleSummary]:
        organization_id = actor.organization.id
        counts: dict[int, int] = {}
        for member in self._users.members(organization_id):
            counts[member.role.id] = counts.get(member.role.id, 0) + 1
        return [
            RoleSummary(role, counts.get(role.id, 0)) for role in self._roles.roles(organization_id)
        ]

    def get(self, actor: ActiveUser, role_id: int) -> Role:
        role = self._roles.get(actor.organization.id, role_id)
        if role is None:
            raise UnknownRoleError
        return role

    def builtin(self, actor: ActiveUser, template: BuiltinRole) -> Role:
        role = self._roles.builtin(actor.organization.id, template)
        if role is None:
            raise UnknownRoleError
        return role

    def create(
        self,
        actor: ActiveUser,
        name: str,
        description: str,
        permissions: set[Permission],
        at: datetime,
    ) -> Role:
        clean_name, clean_description = self._validate(name, description)
        granted = self._grantable(actor, role_permissions(permissions))
        try:
            role = self._roles.create(
                actor.organization.id, clean_name, clean_description, granted, at
            )
        except RoleNameTakenError as error:
            raise DuplicateRoleError from error
        self._record(
            at,
            actor.organization.id,
            AccessAction.ROLE_CREATED,
            actor.username,
            role.name,
            permission_change(frozenset(), role.permissions),
        )
        return role

    def duplicate(self, actor: ActiveUser, role_id: int, name: str, at: datetime) -> Role:
        source = self.get(actor, role_id)
        return self.create(actor, name, source.description, set(source.granted), at)

    def update(
        self,
        actor: ActiveUser,
        role_id: int,
        name: str,
        description: str,
        permissions: set[Permission],
        at: datetime,
    ) -> Role:
        current = self._editable(actor, role_id)
        clean_name, clean_description = self._validate(name, description)
        granted = self._grantable(actor, role_permissions(permissions))
        self._ensure_holders_remain(actor.organization.id, {current.id: granted})
        updated = replace(
            current, name=clean_name, description=clean_description, permissions=granted
        )
        try:
            if not self._roles.update(updated):
                raise UnknownRoleError
        except RoleNameTakenError as error:
            raise DuplicateRoleError from error
        detail = permission_change(current.permissions, granted)
        if current.name != clean_name:
            detail = f"{current.name} → {clean_name} {detail}".strip()
        self._record(
            at, actor.organization.id, AccessAction.ROLE_UPDATED, actor.username, clean_name, detail
        )
        return updated

    def delete(
        self, actor: ActiveUser, role_id: int, reassign_to: int | None, at: datetime
    ) -> None:
        role = self._editable(actor, role_id)
        organization_id = actor.organization.id
        members = self._roles.count_members(organization_id, role_id)
        target: Role | None = None
        if members > 0:
            if reassign_to is None:
                raise RoleInUseError(members)
            target = self._roles.get(organization_id, reassign_to)
            if target is None or target.id == role_id:
                raise UnknownRoleError
            if not outranks(actor.role, target):
                raise NotAllowedError
            self._ensure_holders_remain(organization_id, {role_id: target.granted})
        if not self._roles.delete(organization_id, role_id, target.id if target else None):
            raise RoleInUseError(self._roles.count_members(organization_id, role_id))
        self._record(
            at,
            organization_id,
            AccessAction.ROLE_DELETED,
            actor.username,
            role.name,
            f"→ {target.name}" if target else "",
        )

    def _editable(self, actor: ActiveUser, role_id: int) -> Role:
        role = self.get(actor, role_id)
        if role.locked:
            raise LockedRoleError
        if not outranks(actor.role, role):
            raise NotAllowedError
        return role

    @staticmethod
    def _validate(name: str, description: str) -> tuple[str, str]:
        clean_name = normalize_role_name(name)
        clean_description = description.strip()
        if not is_valid_role_name(clean_name) or len(clean_description) > ROLE_DESCRIPTION_MAX:
            raise InvalidRoleError
        return clean_name, clean_description

    @staticmethod
    def _grantable(actor: ActiveUser, permissions: frozenset[Permission]) -> frozenset[Permission]:
        if not permissions <= actor.role.granted:
            raise NotAllowedError
        return permissions

    def _ensure_holders_remain(
        self, organization_id: int, changes: dict[int, frozenset[Permission]]
    ) -> None:
        members = [m for m in self._users.members(organization_id) if m.active]
        for permission in GUARDED:
            before = any(can(m.role, permission) for m in members)
            after = any(
                m.role.locked or permission in changes.get(m.role.id, m.role.granted)
                for m in members
            )
            if before and not after:
                raise LockoutError
