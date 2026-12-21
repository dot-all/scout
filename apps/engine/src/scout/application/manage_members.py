from dataclasses import dataclass
from datetime import datetime

from scout.application.access_audit_recorder import AuditRecorder
from scout.application.access_errors import (
    InvalidUserError,
    LastOwnerError,
    NotAllowedError,
    SelfActionError,
    SharedAccountError,
    UnknownRoleError,
    UnknownSessionError,
    UnknownUserError,
    WeakPasswordError,
)
from scout.domain.access import (
    ActiveUser,
    Permission,
    Role,
    User,
    can,
    is_valid_username,
    normalize_username,
    outranks,
)
from scout.domain.access_event import AccessAction
from scout.domain.password_policy import password_problem, temporary_password
from scout.ports.password_hasher import PasswordHasher
from scout.ports.role_repository import RoleRepository
from scout.ports.session_store import Session, SessionStore
from scout.ports.user_repository import UsernameTakenError, UserRepository


@dataclass(frozen=True)
class AddedMember:
    user: User
    temporary_password: str | None


def checked_password(password: str | None, username: str) -> str:
    if password is None:
        return temporary_password()
    problem = password_problem(password, username)
    if problem is not None:
        raise WeakPasswordError(problem)
    return password


class ManageMembers:
    def __init__(
        self,
        users: UserRepository,
        roles: RoleRepository,
        sessions: SessionStore,
        hasher: PasswordHasher,
        record: AuditRecorder,
    ) -> None:
        self._users = users
        self._roles = roles
        self._sessions = sessions
        self._hasher = hasher
        self._record = record

    def roster(self, actor: ActiveUser) -> list[User]:
        return self._users.members(actor.organization.id)

    def add(
        self,
        actor: ActiveUser,
        username: str,
        role_id: int,
        at: datetime,
        password: str | None = None,
    ) -> AddedMember:
        organization_id = actor.organization.id
        name = normalize_username(username)
        if not is_valid_username(name):
            raise InvalidUserError
        role = self._assignable(actor, role_id)
        existing = self._users.find(name)
        secret: str | None = None
        if existing is not None:
            if not self._users.add_membership(existing.id, organization_id, role.id):
                raise InvalidUserError
            user_id = existing.id
        else:
            secret = checked_password(password, name)
            try:
                account = self._users.add_account(
                    name, self._hasher.hash(secret), at, must_change_password=True
                )
            except UsernameTakenError as error:
                raise InvalidUserError from error
            self._users.add_membership(account.id, organization_id, role.id)
            user_id = account.id
        member = self._users.member(user_id, organization_id)
        assert member is not None
        self._record(
            at, organization_id, AccessAction.MEMBER_ADDED, actor.username, name, role.name
        )
        return AddedMember(member, secret if password is None else None)

    def change_role(self, actor: ActiveUser, user_id: int, role_id: int, at: datetime) -> User:
        member = self._manageable(actor, user_id)
        role = self._assignable(actor, role_id)
        if member.role.id == role.id:
            return member
        if member.role.locked and not role.locked and member.active:
            self._ensure_other_owner(actor.organization.id)
        self._users.set_role(user_id, actor.organization.id, role.id)
        self._record(
            at,
            actor.organization.id,
            AccessAction.MEMBER_ROLE_CHANGED,
            actor.username,
            member.username,
            f"{member.role.name} → {role.name}",
        )
        updated = self._users.member(user_id, actor.organization.id)
        assert updated is not None
        return updated

    def deactivate(self, actor: ActiveUser, user_id: int, at: datetime) -> None:
        if user_id == actor.id:
            raise SelfActionError
        member = self._manageable(actor, user_id)
        if not member.active:
            return
        if member.role.locked:
            self._ensure_other_owner(actor.organization.id)
        self._users.set_active(user_id, actor.organization.id, False, at)
        self._sessions.delete_for_user_in_organization(user_id, actor.organization.id)
        self._record(
            at,
            actor.organization.id,
            AccessAction.MEMBER_DEACTIVATED,
            actor.username,
            member.username,
        )

    def reactivate(self, actor: ActiveUser, user_id: int, at: datetime) -> None:
        member = self._manageable(actor, user_id)
        if member.active:
            return
        self._users.set_active(user_id, actor.organization.id, True, at)
        self._record(
            at,
            actor.organization.id,
            AccessAction.MEMBER_REACTIVATED,
            actor.username,
            member.username,
        )

    def remove(self, actor: ActiveUser, user_id: int, at: datetime) -> None:
        organization_id = actor.organization.id
        member = self._manageable(actor, user_id)
        if member.role.locked and member.active:
            self._ensure_other_owner(organization_id)
        self._sessions.delete_for_user_in_organization(user_id, organization_id)
        self._users.remove_membership(user_id, organization_id)
        if self._users.count_memberships(user_id) == 0:
            self._sessions.delete_for_user(user_id)
            self._users.remove_account(user_id)
        self._record(
            at, organization_id, AccessAction.MEMBER_REMOVED, actor.username, member.username
        )

    def reset_password(
        self, actor: ActiveUser, user_id: int, at: datetime, password: str | None = None
    ) -> str:
        member = self._manageable(actor, user_id)
        self._ensure_not_shared(actor, user_id)
        secret = checked_password(password, member.username)
        if not self._users.set_password(
            user_id, self._hasher.hash(secret), must_change_password=True
        ):
            raise UnknownUserError
        self._sessions.delete_for_user(user_id)
        self._record(
            at, actor.organization.id, AccessAction.PASSWORD_RESET, actor.username, member.username
        )
        return secret

    def sessions(self, actor: ActiveUser, user_id: int) -> list[Session]:
        self._manageable(actor, user_id)
        return self._sessions.for_user(user_id, actor.organization.id)

    def revoke_session(
        self, actor: ActiveUser, user_id: int, session_id: str | None, at: datetime
    ) -> None:
        member = self._manageable(actor, user_id)
        organization_id = actor.organization.id
        if session_id is None:
            self._sessions.delete_for_user_in_organization(user_id, organization_id)
        elif not self._sessions.delete_by_id(user_id, session_id, organization_id):
            raise UnknownSessionError
        self._record(
            at,
            organization_id,
            AccessAction.SESSION_REVOKED,
            actor.username,
            member.username,
            "all" if session_id is None else session_id[:8],
        )

    def _manageable(self, actor: ActiveUser, user_id: int) -> User:
        member = self._users.member(user_id, actor.organization.id)
        if member is None:
            raise UnknownUserError
        if member.id != actor.id and not outranks(actor.role, member.role):
            raise NotAllowedError
        return member

    def _assignable(self, actor: ActiveUser, role_id: int) -> Role:
        role = self._roles.get(actor.organization.id, role_id)
        if role is None:
            raise UnknownRoleError
        if not outranks(actor.role, role):
            raise NotAllowedError
        return role

    def _ensure_other_owner(self, organization_id: int) -> None:
        if self._users.count_active_owners(organization_id) <= 1:
            raise LastOwnerError

    def _ensure_not_shared(self, actor: ActiveUser, user_id: int) -> None:
        actor_roles = {m.organization.id: m.role for m in actor.memberships}
        for membership in self._users.memberships_of(user_id, include_inactive=True):
            if membership.organization.id == actor.organization.id:
                continue
            mine = actor_roles.get(membership.organization.id)
            if (
                mine is None
                or not can(mine, Permission.MANAGE_USERS)
                or not outranks(mine, membership.role)
            ):
                raise SharedAccountError
