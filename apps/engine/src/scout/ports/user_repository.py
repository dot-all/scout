from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from scout.domain.access import Role, User


@dataclass(frozen=True)
class StoredUser:
    user: User
    password_hash: str


class UsernameTakenError(Exception):
    pass


class UserRepository(Protocol):
    def count(self) -> int: ...

    def add(self, username: str, password_hash: str, role: Role, at: datetime) -> User: ...

    def find(self, username: str) -> StoredUser | None: ...

    def get(self, user_id: int) -> User | None: ...

    def list(self) -> list[User]: ...

    def count_role(self, role: Role) -> int: ...

    def set_role(self, user_id: int, role: Role) -> bool: ...

    def set_password(self, user_id: int, password_hash: str) -> bool: ...

    def remove(self, user_id: int) -> bool: ...
