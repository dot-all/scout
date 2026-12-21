from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from scout.domain.access import Membership, Organization, User


@dataclass(frozen=True)
class StoredUser:
    id: int
    username: str
    created_at: datetime
    password_hash: str
    last_organization_id: int | None = None
    must_change_password: bool = False
    last_sign_in_at: datetime | None = None


class UsernameTakenError(Exception):
    pass


class UserRepository(Protocol):
    def count(self) -> int: ...

    def create_first_owner(
        self,
        username: str,
        password_hash: str,
        organization_name: str,
        at: datetime,
        must_change_password: bool = False,
    ) -> tuple[StoredUser, Organization] | None: ...

    def add_account(
        self, username: str, password_hash: str, at: datetime, must_change_password: bool = False
    ) -> StoredUser: ...

    def find(self, username: str) -> StoredUser | None: ...

    def get_account(self, user_id: int) -> StoredUser | None: ...

    def set_password(
        self, user_id: int, password_hash: str, must_change_password: bool = False
    ) -> bool: ...

    def record_sign_in(self, user_id: int, at: datetime) -> None: ...

    def set_last_organization(self, user_id: int, organization_id: int) -> None: ...

    def remove_account(self, user_id: int) -> bool: ...

    def create_organization(self, name: str, at: datetime) -> Organization: ...

    def get_organization(self, organization_id: int) -> Organization | None: ...

    def list_organizations(self) -> list[Organization]: ...

    def rename_organization(self, organization_id: int, name: str) -> Organization | None: ...

    def add_membership(self, user_id: int, organization_id: int, role_id: int) -> bool: ...

    def members(self, organization_id: int) -> list[User]: ...

    def member(self, user_id: int, organization_id: int) -> User | None: ...

    def memberships_of(self, user_id: int, include_inactive: bool = False) -> list[Membership]: ...

    def count_memberships(self, user_id: int) -> int: ...

    def count_active_owners(self, organization_id: int) -> int: ...

    def set_role(self, user_id: int, organization_id: int, role_id: int) -> bool: ...

    def set_active(
        self, user_id: int, organization_id: int, active: bool, at: datetime
    ) -> bool: ...

    def remove_membership(self, user_id: int, organization_id: int) -> bool: ...
