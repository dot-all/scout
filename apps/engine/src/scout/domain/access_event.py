from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class AccessAction(StrEnum):
    SETUP_COMPLETED = "setup_completed"
    OWNER_PROVISIONED = "owner_provisioned"
    OWNER_RECOVERED = "owner_recovered"
    SIGN_IN = "sign_in"
    SIGN_IN_FAILED = "sign_in_failed"
    SIGN_IN_BLOCKED = "sign_in_blocked"
    SIGN_OUT = "sign_out"
    SIGN_OUT_EVERYWHERE = "sign_out_everywhere"
    PASSWORD_CHANGED = "password_changed"
    PASSWORD_RESET = "password_reset"
    SESSION_REVOKED = "session_revoked"
    ROLE_CREATED = "role_created"
    ROLE_UPDATED = "role_updated"
    ROLE_DELETED = "role_deleted"
    MEMBER_ADDED = "member_added"
    MEMBER_REMOVED = "member_removed"
    MEMBER_ROLE_CHANGED = "member_role_changed"
    MEMBER_DEACTIVATED = "member_deactivated"
    MEMBER_REACTIVATED = "member_reactivated"
    ORGANIZATION_CREATED = "organization_created"
    ORGANIZATION_RENAMED = "organization_renamed"


@dataclass(frozen=True)
class AccessEvent:
    at: datetime
    organization_id: int | None
    action: AccessAction
    actor: str = ""
    target: str = ""
    detail: str = ""
    ip: str = ""
    id: int = 0


@dataclass(frozen=True)
class AuditQuery:
    action: AccessAction | None = None
    actor: str = ""
    target: str = ""
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class AuditPage:
    events: tuple[AccessEvent, ...]
    total: int
