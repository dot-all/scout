from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Permission(StrEnum):
    VIEW = "view"
    EDIT_LIST = "edit_list"
    PROPOSE_BID = "propose_bid"
    DECIDE_BID = "decide_bid"
    MANAGE_DOCUMENTS = "manage_documents"
    MANAGE_SETTINGS = "manage_settings"
    MANAGE_USERS = "manage_users"
    MANAGE_ROLES = "manage_roles"
    VIEW_AUDIT = "view_audit"


class BuiltinRole(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    ANALYST = "analyst"
    VIEWER = "viewer"


ADMINISTRATION = frozenset(
    {Permission.MANAGE_USERS, Permission.MANAGE_ROLES, Permission.VIEW_AUDIT}
)

BUILTIN_PERMISSIONS: dict[BuiltinRole, frozenset[Permission]] = {
    BuiltinRole.OWNER: frozenset(Permission),
    BuiltinRole.MANAGER: frozenset(Permission) - ADMINISTRATION,
    BuiltinRole.ANALYST: frozenset(
        {
            Permission.VIEW,
            Permission.EDIT_LIST,
            Permission.PROPOSE_BID,
            Permission.MANAGE_DOCUMENTS,
        }
    ),
    BuiltinRole.VIEWER: frozenset({Permission.VIEW}),
}

PERMISSION_GROUPS: tuple[tuple[str, tuple[Permission, ...]], ...] = (
    ("tenders", (Permission.VIEW, Permission.EDIT_LIST)),
    ("bids", (Permission.PROPOSE_BID, Permission.DECIDE_BID)),
    ("documents", (Permission.MANAGE_DOCUMENTS,)),
    ("settings", (Permission.MANAGE_SETTINGS,)),
    ("administration", (Permission.MANAGE_USERS, Permission.MANAGE_ROLES, Permission.VIEW_AUDIT)),
)

USERNAME_MIN = 3
USERNAME_MAX = 40
ROLE_NAME_MIN = 2
ROLE_NAME_MAX = 40
ROLE_DESCRIPTION_MAX = 200
DEFAULT_ORGANIZATION_NAME = "Mi organización"
ORGANIZATION_NAME_MIN = 2
ORGANIZATION_NAME_MAX = 60


@dataclass(frozen=True)
class Role:
    id: int
    organization_id: int
    name: str
    permissions: frozenset[Permission]
    description: str = ""
    template: BuiltinRole | None = None

    @property
    def locked(self) -> bool:
        return self.template is BuiltinRole.OWNER

    @property
    def granted(self) -> frozenset[Permission]:
        return frozenset(Permission) if self.locked else self.permissions | {Permission.VIEW}


def can(role: Role, permission: Permission) -> bool:
    return permission in role.granted


def role_permissions(raw: frozenset[Permission] | set[Permission]) -> frozenset[Permission]:
    return frozenset(raw) | {Permission.VIEW}


def normalize_username(raw: str) -> str:
    return raw.strip().lower()


def is_valid_username(username: str) -> bool:
    return (
        USERNAME_MIN <= len(username) <= USERNAME_MAX
        and username.replace("_", "").replace(".", "").replace("-", "").isalnum()
    )


def normalize_role_name(raw: str) -> str:
    return " ".join(raw.split())


def is_valid_role_name(name: str) -> bool:
    return ROLE_NAME_MIN <= len(name) <= ROLE_NAME_MAX


def normalize_organization_name(raw: str) -> str:
    return raw.strip()


def is_valid_organization_name(name: str) -> bool:
    return ORGANIZATION_NAME_MIN <= len(name) <= ORGANIZATION_NAME_MAX


def outranks(actor: Role, target: Role) -> bool:
    if target.locked:
        return actor.locked
    return target.granted <= actor.granted


@dataclass(frozen=True)
class Organization:
    id: int
    name: str
    created_at: datetime


@dataclass(frozen=True)
class Membership:
    organization: Organization
    role: Role
    active: bool = True


@dataclass(frozen=True)
class User:
    id: int
    username: str
    role: Role
    created_at: datetime
    active: bool = True
    must_change_password: bool = False
    last_sign_in_at: datetime | None = None


@dataclass(frozen=True)
class ActiveUser:
    id: int
    username: str
    role: Role
    created_at: datetime
    organization: Organization
    memberships: tuple[Membership, ...]
    must_change_password: bool = False
    session_id: str = field(default="", compare=False)
