import hashlib
import secrets
import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta

from scout.domain.access import (
    DEFAULT_ORGANIZATION_NAME,
    ActiveUser,
    Membership,
    Organization,
    Role,
    User,
    is_valid_organization_name,
    is_valid_password,
    is_valid_username,
    normalize_organization_name,
    normalize_username,
)
from scout.ports.password_hasher import PasswordHasher
from scout.ports.session_store import SessionStore
from scout.ports.user_repository import StoredUser, UsernameTakenError, UserRepository

SESSION_DAYS = 7
MAX_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=5)


class AccessError(Exception):
    pass


class SetupAlreadyDoneError(AccessError):
    pass


class InvalidCredentialsError(AccessError):
    pass


class TooManyAttemptsError(AccessError):
    pass


class InvalidUserError(AccessError):
    pass


class InvalidOrganizationError(AccessError):
    pass


class NoOrganizationError(AccessError):
    pass


class NotMemberError(AccessError):
    pass


class UnknownOrganizationError(AccessError):
    pass


class LastOwnerError(AccessError):
    pass


class UnknownUserError(AccessError):
    pass


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _pick_membership(
    memberships: list[Membership], preferred_organization_id: int | None
) -> Membership:
    if preferred_organization_id is not None:
        for membership in memberships:
            if membership.organization.id == preferred_organization_id:
                return membership
    return memberships[0]


def _active_user(
    account: StoredUser, active: Membership, memberships: list[Membership]
) -> ActiveUser:
    return ActiveUser(
        id=account.id,
        username=account.username,
        role=active.role,
        created_at=account.created_at,
        organization=active.organization,
        memberships=tuple(memberships),
    )


class ManageAccess:
    def __init__(
        self, users: UserRepository, sessions: SessionStore, hasher: PasswordHasher
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._hasher = hasher
        self._failures: dict[str, deque[datetime]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._decoy = hasher.hash(secrets.token_urlsafe(16))

    def needs_setup(self) -> bool:
        return self._users.count() == 0

    def setup_owner(
        self,
        username: str,
        password: str,
        at: datetime,
        organization_name: str | None = None,
    ) -> ActiveUser:
        if not self.needs_setup():
            raise SetupAlreadyDoneError
        name = normalize_username(username)
        if not is_valid_username(name) or not is_valid_password(password):
            raise InvalidUserError
        org_name = self._validate_organization_name(
            DEFAULT_ORGANIZATION_NAME
            if organization_name is None or organization_name.strip() == ""
            else organization_name
        )
        organization = self._users.create_organization(org_name, at)
        try:
            account = self._users.add_account(name, self._hasher.hash(password), at)
        except UsernameTakenError as error:
            raise InvalidUserError from error
        self._users.add_membership(account.id, organization.id, Role.OWNER)
        self._users.set_last_organization(account.id, organization.id)
        membership = Membership(organization, Role.OWNER)
        return _active_user(account, membership, [membership])

    def login(self, username: str, password: str, at: datetime) -> tuple[str, ActiveUser]:
        name = normalize_username(username)
        self._check_attempts(name, at)
        stored = self._users.find(name)
        valid = self._hasher.verify(password, stored.password_hash if stored else self._decoy)
        if stored is None or not valid:
            self._record_failure(name, at)
            raise InvalidCredentialsError
        with self._lock:
            self._failures.pop(name, None)
        memberships = self._users.memberships_of(stored.id)
        if not memberships:
            raise NoOrganizationError
        active = _pick_membership(memberships, stored.last_organization_id)
        self._sessions.purge(at)
        token = secrets.token_urlsafe(32)
        self._sessions.create(
            hash_token(token),
            stored.id,
            active.organization.id,
            at + timedelta(days=SESSION_DAYS),
        )
        self._users.set_last_organization(stored.id, active.organization.id)
        return token, _active_user(stored, active, memberships)

    def _check_attempts(self, name: str, at: datetime) -> None:
        with self._lock:
            attempts = self._failures[name]
            while attempts and at - attempts[0] > FAILURE_WINDOW:
                attempts.popleft()
            if len(attempts) >= MAX_FAILURES:
                raise TooManyAttemptsError

    def _record_failure(self, name: str, at: datetime) -> None:
        with self._lock:
            self._failures[name].append(at)

    def user_for(self, token: str | None, at: datetime) -> ActiveUser | None:
        if not token:
            return None
        token_hash = hash_token(token)
        session = self._sessions.get(token_hash, at)
        if session is None:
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
        return _active_user(account, active, memberships)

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
        return ActiveUser(
            id=current.id,
            username=current.username,
            role=target.role,
            created_at=current.created_at,
            organization=target.organization,
            memberships=current.memberships,
        )

    def create_organization(self, token: str, name: str, at: datetime) -> ActiveUser:
        org_name = self._validate_organization_name(name)
        current = self.user_for(token, at)
        if current is None:
            raise InvalidCredentialsError
        organization = self._users.create_organization(org_name, at)
        self._users.add_membership(current.id, organization.id, Role.OWNER)
        self._sessions.set_organization(hash_token(token), organization.id)
        self._users.set_last_organization(current.id, organization.id)
        memberships = self._users.memberships_of(current.id)
        target = next(m for m in memberships if m.organization.id == organization.id)
        return ActiveUser(
            id=current.id,
            username=current.username,
            role=target.role,
            created_at=current.created_at,
            organization=target.organization,
            memberships=tuple(memberships),
        )

    def rename_organization(self, organization_id: int, name: str) -> Organization:
        org_name = self._validate_organization_name(name)
        renamed = self._users.rename_organization(organization_id, org_name)
        if renamed is None:
            raise UnknownOrganizationError
        return renamed

    def organizations(self) -> list[Organization]:
        return self._users.list_organizations()

    def logout(self, token: str) -> None:
        self._sessions.delete(hash_token(token))

    def users(self, organization_id: int) -> list[User]:
        return self._users.members(organization_id)

    def add_member(
        self,
        organization_id: int,
        username: str,
        password: str | None,
        role: Role,
        at: datetime,
    ) -> User:
        name = normalize_username(username)
        if not is_valid_username(name):
            raise InvalidUserError
        existing = self._users.find(name)
        if existing is not None:
            if not self._users.add_membership(existing.id, organization_id, role):
                raise InvalidUserError
            return User(existing.id, existing.username, role, existing.created_at)
        if password is None or not is_valid_password(password):
            raise InvalidUserError
        try:
            account = self._users.add_account(name, self._hasher.hash(password), at)
        except UsernameTakenError as error:
            raise InvalidUserError from error
        self._users.add_membership(account.id, organization_id, role)
        return User(account.id, account.username, role, account.created_at)

    def change_role(self, organization_id: int, user_id: int, role: Role) -> None:
        member = self._users.member(user_id, organization_id)
        if member is None:
            raise UnknownUserError
        if (
            member.role is Role.OWNER
            and role is not Role.OWNER
            and self._users.count_role(organization_id, Role.OWNER) <= 1
        ):
            raise LastOwnerError
        self._users.set_role(user_id, organization_id, role)

    def remove_member(self, organization_id: int, user_id: int) -> None:
        member = self._users.member(user_id, organization_id)
        if member is None:
            raise UnknownUserError
        if member.role is Role.OWNER and self._users.count_role(organization_id, Role.OWNER) <= 1:
            raise LastOwnerError
        self._sessions.delete_for_user_in_organization(user_id, organization_id)
        self._users.remove_membership(user_id, organization_id)
        if self._users.count_memberships(user_id) == 0:
            self._sessions.delete_for_user(user_id)
            self._users.remove_account(user_id)

    def set_password(self, user_id: int, password: str, organization_id: int | None = None) -> None:
        if not is_valid_password(password):
            raise InvalidUserError
        if organization_id is not None and self._users.member(user_id, organization_id) is None:
            raise UnknownUserError
        if not self._users.set_password(user_id, self._hasher.hash(password)):
            raise UnknownUserError
        self._sessions.delete_for_user(user_id)

    @staticmethod
    def _validate_organization_name(raw: str) -> str:
        name = normalize_organization_name(raw)
        if not is_valid_organization_name(name):
            raise InvalidOrganizationError
        return name
