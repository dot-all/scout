import hashlib
import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from scout.application.access_audit_recorder import AuditRecorder
from scout.application.access_errors import (
    AccessError,
    InvalidCredentialsError,
    InvalidOrganizationError,
    InvalidUserError,
    LastOwnerError,
    NoOrganizationError,
    NotMemberError,
    PasswordReusedError,
    SetupAlreadyDoneError,
    TooManyAttemptsError,
    UnknownOrganizationError,
    UnknownSessionError,
    UnknownUserError,
    WeakPasswordError,
    WrongPasswordError,
)
from scout.application.attempt_limiter import AttemptLimiter
from scout.application.manage_members import ManageMembers
from scout.application.manage_roles import ManageRoles
from scout.domain.access import (
    DEFAULT_ORGANIZATION_NAME,
    ActiveUser,
    BuiltinRole,
    Membership,
    Organization,
    is_valid_organization_name,
    is_valid_username,
    normalize_organization_name,
    normalize_username,
)
from scout.domain.access_event import AccessAction, AuditPage, AuditQuery
from scout.domain.password_policy import password_problem, temporary_password
from scout.ports.access_audit import AccessAudit
from scout.ports.password_hasher import PasswordHasher
from scout.ports.role_repository import RoleRepository
from scout.ports.session_store import Session, SessionStore
from scout.ports.user_repository import StoredUser, UserRepository

__all__ = [
    "AccessError",
    "InvalidCredentialsError",
    "InvalidOrganizationError",
    "InvalidUserError",
    "LastOwnerError",
    "ManageAccess",
    "NoOrganizationError",
    "NotMemberError",
    "SetupAlreadyDoneError",
    "TooManyAttemptsError",
    "UnknownOrganizationError",
    "UnknownUserError",
]

SESSION_DAYS = 7
SESSION_IDLE = timedelta(hours=24)
TOUCH_EVERY = timedelta(minutes=1)
MAX_FAILURES = 5
MAX_ADDRESS_FAILURES = 30
FAILURE_WINDOW = timedelta(minutes=5)


@dataclass(frozen=True)
class Client:
    ip: str = ""
    user_agent: str = ""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _pick_membership(
    memberships: list[Membership], preferred_organization_id: int | None
) -> Membership:
    for membership in memberships:
        if membership.organization.id == preferred_organization_id:
            return membership
    return memberships[0]


def _active_user(
    account: StoredUser, active: Membership, memberships: list[Membership], session_id: str = ""
) -> ActiveUser:
    return ActiveUser(
        id=account.id,
        username=account.username,
        role=active.role,
        created_at=account.created_at,
        organization=active.organization,
        memberships=tuple(memberships),
        must_change_password=account.must_change_password,
        session_id=session_id,
    )


def _checked_password(password: str, username: str) -> None:
    problem = password_problem(password, username)
    if problem is not None:
        raise WeakPasswordError(problem)


class ManageAccess:
    def __init__(
        self,
        users: UserRepository,
        roles: RoleRepository,
        sessions: SessionStore,
        hasher: PasswordHasher,
        audit: AccessAudit | None = None,
    ) -> None:
        self._users = users
        self._roles = roles
        self._sessions = sessions
        self._hasher = hasher
        self._record = AuditRecorder(audit)
        self._by_name = AttemptLimiter(MAX_FAILURES, FAILURE_WINDOW)
        self._by_address = AttemptLimiter(MAX_ADDRESS_FAILURES, FAILURE_WINDOW)
        self._decoy = hasher.hash(secrets.token_urlsafe(16))
        self.members = ManageMembers(users, roles, sessions, hasher, self._record)
        self.roles = ManageRoles(users, roles, self._record)

    def needs_setup(self) -> bool:
        return self._users.count() == 0

    def setup_owner(
        self,
        username: str,
        password: str,
        at: datetime,
        organization_name: str | None = None,
        client: Client = Client(),
    ) -> ActiveUser:
        created = self._create_first_owner(username, password, at, organization_name, False)
        if created is None:
            raise SetupAlreadyDoneError
        account, organization = created
        self._record(
            at,
            organization.id,
            AccessAction.SETUP_COMPLETED,
            account.username,
            account.username,
            ip=client.ip,
        )
        memberships = self._users.memberships_of(account.id)
        return _active_user(account, memberships[0], memberships)

    def bootstrap_owner(
        self, username: str, password: str, at: datetime, organization_name: str | None = None
    ) -> bool:
        try:
            created = self._create_first_owner(username, password, at, organization_name, True)
        except SetupAlreadyDoneError:
            return False
        if created is None:
            return False
        account, organization = created
        self._record(at, organization.id, AccessAction.OWNER_PROVISIONED, "", account.username)
        return True

    def _create_first_owner(
        self,
        username: str,
        password: str,
        at: datetime,
        organization_name: str | None,
        must_change_password: bool,
    ) -> tuple[StoredUser, Organization] | None:
        if not self.needs_setup():
            raise SetupAlreadyDoneError
        name = normalize_username(username)
        if not is_valid_username(name):
            raise InvalidUserError
        _checked_password(password, name)
        org_name = self._validate_organization_name(
            DEFAULT_ORGANIZATION_NAME
            if organization_name is None or organization_name.strip() == ""
            else organization_name
        )
        return self._users.create_first_owner(
            name, self._hasher.hash(password), org_name, at, must_change_password
        )

    def recover_owner(self, username: str, at: datetime) -> str:
        account = self._users.find(normalize_username(username))
        if account is None:
            raise UnknownUserError
        owned = [
            m
            for m in self._users.memberships_of(account.id, include_inactive=True)
            if m.role.locked
        ]
        if not owned:
            raise NotMemberError
        secret = temporary_password()
        self._users.set_password(account.id, self._hasher.hash(secret), must_change_password=True)
        self._sessions.delete_for_user(account.id)
        for membership in owned:
            self._users.set_active(account.id, membership.organization.id, True, at)
            self._record(
                at, membership.organization.id, AccessAction.OWNER_RECOVERED, "", account.username
            )
        return secret

    def login(
        self,
        username: str,
        password: str,
        at: datetime,
        client: Client = Client(),
        replaces: str | None = None,
    ) -> tuple[str, ActiveUser]:
        name = normalize_username(username)
        stored = self._users.find(name)
        if self._by_name.blocked(name, at) or self._by_address.blocked(client.ip, at):
            if self._by_name.first_notice(name):
                self._record_for(stored, at, AccessAction.SIGN_IN_BLOCKED, name, client.ip)
            raise TooManyAttemptsError
        valid = self._hasher.verify(password, stored.password_hash if stored else self._decoy)
        memberships = self._users.memberships_of(stored.id) if stored and valid else []
        if stored is None or not valid or not memberships:
            self._by_name.fail(name, at)
            self._by_address.fail(client.ip, at)
            self._record_for(stored, at, AccessAction.SIGN_IN_FAILED, name, client.ip)
            if stored is not None and valid:
                raise NoOrganizationError
            raise InvalidCredentialsError
        self._by_name.clear(name)
        if replaces:
            self._sessions.delete(hash_token(replaces))
        active = _pick_membership(memberships, stored.last_organization_id)
        token, session_id = self._open_session(stored.id, active.organization.id, at, client)
        self._users.record_sign_in(stored.id, at)
        self._users.set_last_organization(stored.id, active.organization.id)
        self._record(at, active.organization.id, AccessAction.SIGN_IN, name, name, ip=client.ip)
        return token, _active_user(stored, active, memberships, session_id)

    def _record_for(
        self, stored: StoredUser | None, at: datetime, action: AccessAction, name: str, ip: str
    ) -> None:
        if stored is None:
            return
        for membership in self._users.memberships_of(stored.id, include_inactive=True):
            self._record(at, membership.organization.id, action, "", name, ip=ip)

    def _open_session(
        self, user_id: int, organization_id: int, at: datetime, client: Client
    ) -> tuple[str, str]:
        self._sessions.purge(at, at - SESSION_IDLE)
        token = secrets.token_urlsafe(32)
        session_id = self._sessions.create(
            hash_token(token),
            user_id,
            organization_id,
            at + timedelta(days=SESSION_DAYS),
            created_at=at,
            ip=client.ip,
            user_agent=client.user_agent[:200],
        )
        return token, session_id

    def user_for(self, token: str | None, at: datetime) -> ActiveUser | None:
        if not token:
            return None
        token_hash = hash_token(token)
        session = self._sessions.get(token_hash, at)
        if session is None:
            return None
        seen = session.last_seen_at or session.created_at
        if seen is not None and at - seen > SESSION_IDLE:
            self._sessions.delete(token_hash)
            return None
        account = self._users.get_account(session.user_id)
        if account is None:
            return None
        memberships = self._users.memberships_of(account.id)
        if not memberships:
            return None
        if session.organization_id is None:
            active = memberships[0]
            self._sessions.set_organization(token_hash, active.organization.id)
        else:
            found = next(
                (m for m in memberships if m.organization.id == session.organization_id), None
            )
            if found is None:
                return None
            active = found
        if seen is None or at - seen > TOUCH_EVERY:
            self._sessions.touch(token_hash, at)
        return _active_user(account, active, memberships, session.id)

    def switch_organization(self, token: str, organization_id: int, at: datetime) -> ActiveUser:
        current = self.user_for(token, at)
        if current is None:
            raise InvalidCredentialsError
        target = next(
            (m for m in current.memberships if m.organization.id == organization_id), None
        )
        if target is None:
            raise NotMemberError
        self._sessions.set_organization(hash_token(token), organization_id)
        self._users.set_last_organization(current.id, organization_id)
        return replace(current, role=target.role, organization=target.organization)

    def create_organization(self, token: str, name: str, at: datetime) -> ActiveUser:
        org_name = self._validate_organization_name(name)
        current = self.user_for(token, at)
        if current is None:
            raise InvalidCredentialsError
        organization = self._users.create_organization(org_name, at)
        owner = self._roles.builtin(organization.id, BuiltinRole.OWNER)
        assert owner is not None
        self._users.add_membership(current.id, organization.id, owner.id)
        self._sessions.set_organization(hash_token(token), organization.id)
        self._users.set_last_organization(current.id, organization.id)
        memberships = self._users.memberships_of(current.id)
        target = next(m for m in memberships if m.organization.id == organization.id)
        self._record(
            at, organization.id, AccessAction.ORGANIZATION_CREATED, current.username, org_name
        )
        return replace(
            current,
            role=target.role,
            organization=target.organization,
            memberships=tuple(memberships),
        )

    def rename_organization(
        self, organization_id: int, name: str, at: datetime | None = None, actor: str = ""
    ) -> Organization:
        org_name = self._validate_organization_name(name)
        renamed = self._users.rename_organization(organization_id, org_name)
        if renamed is None:
            raise UnknownOrganizationError
        if at is not None:
            self._record(at, organization_id, AccessAction.ORGANIZATION_RENAMED, actor, org_name)
        return renamed

    def organizations(self) -> list[Organization]:
        return self._users.list_organizations()

    def logout(self, token: str, at: datetime | None = None) -> None:
        current = self.user_for(token, at) if at is not None else None
        self._sessions.delete(hash_token(token))
        if current is not None and at is not None:
            self._record(
                at,
                current.organization.id,
                AccessAction.SIGN_OUT,
                current.username,
                current.username,
            )

    def change_password(
        self,
        token: str,
        current_password: str | None,
        new_password: str,
        at: datetime,
        client: Client = Client(),
    ) -> tuple[str, ActiveUser]:
        user = self.user_for(token, at)
        if user is None:
            raise InvalidCredentialsError
        account = self._users.get_account(user.id)
        if account is None:
            raise InvalidCredentialsError
        if not account.must_change_password and not self._hasher.verify(
            current_password or "", account.password_hash
        ):
            raise WrongPasswordError
        _checked_password(new_password, account.username)
        if self._hasher.verify(new_password, account.password_hash):
            raise PasswordReusedError
        self._users.set_password(account.id, self._hasher.hash(new_password))
        self._sessions.delete_for_user(account.id)
        new_token, session_id = self._open_session(account.id, user.organization.id, at, client)
        self._record(
            at,
            user.organization.id,
            AccessAction.PASSWORD_CHANGED,
            account.username,
            account.username,
            ip=client.ip,
        )
        return new_token, replace(user, must_change_password=False, session_id=session_id)

    def sessions_of(self, user: ActiveUser) -> list[Session]:
        return self._sessions.for_user(user.id)

    def revoke_session(self, user: ActiveUser, session_id: str, at: datetime) -> None:
        if not self._sessions.delete_by_id(user.id, session_id):
            raise UnknownSessionError
        self._record(
            at,
            user.organization.id,
            AccessAction.SESSION_REVOKED,
            user.username,
            user.username,
            session_id[:8],
        )

    def sign_out_everywhere(self, user: ActiveUser, at: datetime) -> None:
        self._sessions.delete_for_user(user.id)
        self._record(
            at,
            user.organization.id,
            AccessAction.SIGN_OUT_EVERYWHERE,
            user.username,
            user.username,
        )

    def audit(self, user: ActiveUser, query: AuditQuery) -> AuditPage:
        return self._record.store.search(user.organization.id, query)

    @staticmethod
    def _validate_organization_name(raw: str) -> str:
        name = normalize_organization_name(raw)
        if not is_valid_organization_name(name):
            raise InvalidOrganizationError
        return name
