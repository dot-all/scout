from datetime import datetime

from pydantic import BaseModel, Field

from scout.domain.access import ActiveUser, BuiltinRole, Membership, Permission, Role, User
from scout.domain.access_event import AccessEvent
from scout.ports.session_store import Session


class Credentials(BaseModel):
    username: str
    password: str


class SetupIn(Credentials):
    organization: str | None = None


class RoleChoice(BaseModel):
    role_id: int | None = None
    role: BuiltinRole | None = None


class NewUser(RoleChoice):
    username: str
    password: str | None = None


class PasswordIn(BaseModel):
    password: str
    current_password: str | None = None


class PasswordResetIn(BaseModel):
    password: str | None = None


class OrganizationSwitchIn(BaseModel):
    organization_id: int


class OrganizationIn(BaseModel):
    name: str


class RoleIn(BaseModel):
    name: str
    description: str = ""
    permissions: list[Permission] = Field(default_factory=list)


class RoleCopyIn(BaseModel):
    name: str


class OrganizationOut(BaseModel):
    id: int
    name: str


class RoleRef(BaseModel):
    id: int
    name: str
    template: BuiltinRole | None
    locked: bool


class RoleOut(RoleRef):
    description: str
    permissions: list[Permission]
    members: int = 0


class MembershipOut(BaseModel):
    id: int
    name: str
    role: RoleRef


class MemberOut(BaseModel):
    id: int
    username: str
    role: RoleRef
    created_at: datetime
    permissions: list[Permission] = []
    active: bool = True
    must_change_password: bool = False
    last_sign_in_at: datetime | None = None


class AddedMemberOut(MemberOut):
    temporary_password: str | None = None


class TemporaryPasswordOut(BaseModel):
    temporary_password: str | None


class UserOut(BaseModel):
    id: int
    username: str
    role: RoleRef
    created_at: datetime
    permissions: list[Permission] = []
    must_change_password: bool = False
    organization: OrganizationOut
    organizations: list[MembershipOut]


class AuthState(BaseModel):
    mode: str
    needs_setup: bool
    user: UserOut | None
    shared: bool = False


class SessionOut(BaseModel):
    id: str
    organization: str | None
    created_at: datetime | None
    last_seen_at: datetime | None
    expires_at: datetime | None
    ip: str
    user_agent: str
    current: bool = False


class PermissionGroupOut(BaseModel):
    group: str
    permissions: list[Permission]


class AccessEventOut(BaseModel):
    id: int
    at: datetime
    action: str
    actor: str
    target: str
    detail: str
    ip: str


class AuditPageOut(BaseModel):
    events: list[AccessEventOut]
    total: int
    page: int
    per_page: int


def role_ref(role: Role) -> RoleRef:
    return RoleRef(id=role.id, name=role.name, template=role.template, locked=role.locked)


def role_out(role: Role, members: int = 0) -> RoleOut:
    return RoleOut(
        id=role.id,
        name=role.name,
        template=role.template,
        locked=role.locked,
        description=role.description,
        permissions=sorted(role.granted),
        members=members,
    )


def member_out(user: User) -> MemberOut:
    return MemberOut(
        id=user.id,
        username=user.username,
        role=role_ref(user.role),
        created_at=user.created_at,
        permissions=sorted(user.role.granted),
        active=user.active,
        must_change_password=user.must_change_password,
        last_sign_in_at=user.last_sign_in_at,
    )


def membership_out(membership: Membership) -> MembershipOut:
    return MembershipOut(
        id=membership.organization.id,
        name=membership.organization.name,
        role=role_ref(membership.role),
    )


def user_out(user: ActiveUser) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        role=role_ref(user.role),
        created_at=user.created_at,
        permissions=sorted(user.role.granted),
        must_change_password=user.must_change_password,
        organization=OrganizationOut(id=user.organization.id, name=user.organization.name),
        organizations=[membership_out(m) for m in user.memberships],
    )


def session_out(session: Session, user: ActiveUser) -> SessionOut:
    names = {m.organization.id: m.organization.name for m in user.memberships}
    return SessionOut(
        id=session.id,
        organization=names.get(session.organization_id) if session.organization_id else None,
        created_at=session.created_at,
        last_seen_at=session.last_seen_at,
        expires_at=session.expires_at,
        ip=session.ip,
        user_agent=session.user_agent,
        current=session.id == user.session_id,
    )


def event_out(event: AccessEvent) -> AccessEventOut:
    return AccessEventOut(
        id=event.id,
        at=event.at,
        action=event.action.value,
        actor=event.actor,
        target=event.target,
        detail=event.detail,
        ip=event.ip,
    )
