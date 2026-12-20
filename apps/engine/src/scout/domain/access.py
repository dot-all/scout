from dataclasses import dataclass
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


class Role(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    ANALYST = "analyst"
    VIEWER = "viewer"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.MANAGER: frozenset(Permission) - {Permission.MANAGE_USERS},
    Role.ANALYST: frozenset(
        {
            Permission.VIEW,
            Permission.EDIT_LIST,
            Permission.PROPOSE_BID,
            Permission.MANAGE_DOCUMENTS,
        }
    ),
    Role.VIEWER: frozenset({Permission.VIEW}),
}

USERNAME_MIN = 3
USERNAME_MAX = 40
PASSWORD_MIN = 10
DEFAULT_ORGANIZATION_NAME = "Mi organización"
ORGANIZATION_NAME_MIN = 2
ORGANIZATION_NAME_MAX = 60


def can(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS[role]


def normalize_username(raw: str) -> str:
    return raw.strip().lower()


def is_valid_username(username: str) -> bool:
    return (
        USERNAME_MIN <= len(username) <= USERNAME_MAX
        and username.replace("_", "").replace(".", "").replace("-", "").isalnum()
    )


def is_valid_password(password: str) -> bool:
    return len(password) >= PASSWORD_MIN


def normalize_organization_name(raw: str) -> str:
    return raw.strip()


def is_valid_organization_name(name: str) -> bool:
    return ORGANIZATION_NAME_MIN <= len(name) <= ORGANIZATION_NAME_MAX


@dataclass(frozen=True)
class Organization:
    id: int
    name: str
    created_at: datetime


@dataclass(frozen=True)
class Membership:
    organization: Organization
    role: Role


@dataclass(frozen=True)
class User:
    id: int
    username: str
    role: Role
    created_at: datetime


@dataclass(frozen=True)
class ActiveUser:
    id: int
    username: str
    role: Role
    created_at: datetime
    organization: Organization
    memberships: tuple[Membership, ...]
