import hashlib
import secrets
import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta

from scout.domain.access import (
    Role,
    User,
    is_valid_password,
    is_valid_username,
    normalize_username,
)
from scout.ports.password_hasher import PasswordHasher
from scout.ports.session_store import SessionStore
from scout.ports.user_repository import UsernameTakenError, UserRepository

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


class LastOwnerError(AccessError):
    pass


class UnknownUserError(AccessError):
    pass


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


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

    def setup_owner(self, username: str, password: str, at: datetime) -> User:
        if not self.needs_setup():
            raise SetupAlreadyDoneError
        return self._create(username, password, Role.OWNER, at)

    def create_user(self, username: str, password: str, role: Role, at: datetime) -> User:
        return self._create(username, password, role, at)

    def _create(self, username: str, password: str, role: Role, at: datetime) -> User:
        name = normalize_username(username)
        if not is_valid_username(name) or not is_valid_password(password):
            raise InvalidUserError
        try:
            return self._users.add(name, self._hasher.hash(password), role, at)
        except UsernameTakenError as error:
            raise InvalidUserError from error

    def login(self, username: str, password: str, at: datetime) -> tuple[str, User]:
        name = normalize_username(username)
        self._check_attempts(name, at)
        stored = self._users.find(name)
        valid = self._hasher.verify(password, stored.password_hash if stored else self._decoy)
        if stored is None or not valid:
            self._record_failure(name, at)
            raise InvalidCredentialsError
        with self._lock:
            self._failures.pop(name, None)
        self._sessions.purge(at)
        token = secrets.token_urlsafe(32)
        self._sessions.create(hash_token(token), stored.user.id, at + timedelta(days=SESSION_DAYS))
        return token, stored.user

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

    def user_for(self, token: str | None, at: datetime) -> User | None:
        if not token:
            return None
        user_id = self._sessions.user_of(hash_token(token), at)
        return self._users.get(user_id) if user_id is not None else None

    def logout(self, token: str) -> None:
        self._sessions.delete(hash_token(token))

    def users(self) -> list[User]:
        return self._users.list()

    def change_role(self, user_id: int, role: Role) -> None:
        user = self._users.get(user_id)
        if user is None:
            raise UnknownUserError
        if (
            user.role is Role.OWNER
            and role is not Role.OWNER
            and self._users.count_role(Role.OWNER) <= 1
        ):
            raise LastOwnerError
        self._users.set_role(user_id, role)

    def remove_user(self, user_id: int) -> None:
        user = self._users.get(user_id)
        if user is None:
            raise UnknownUserError
        if user.role is Role.OWNER and self._users.count_role(Role.OWNER) <= 1:
            raise LastOwnerError
        self._sessions.delete_for_user(user_id)
        self._users.remove(user_id)

    def set_password(self, user_id: int, password: str) -> None:
        if not is_valid_password(password):
            raise InvalidUserError
        if not self._users.set_password(user_id, self._hasher.hash(password)):
            raise UnknownUserError
        self._sessions.delete_for_user(user_id)
