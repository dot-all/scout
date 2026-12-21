from datetime import datetime
from typing import Protocol

from scout.domain.access import BuiltinRole, Permission, Role


class RoleNameTakenError(Exception):
    pass


class RoleRepository(Protocol):
    def roles(self, organization_id: int) -> list[Role]: ...

    def get(self, organization_id: int, role_id: int) -> Role | None: ...

    def builtin(self, organization_id: int, template: BuiltinRole) -> Role | None: ...

    def create(
        self,
        organization_id: int,
        name: str,
        description: str,
        permissions: frozenset[Permission],
        at: datetime,
    ) -> Role: ...

    def update(self, role: Role) -> bool: ...

    def delete(self, organization_id: int, role_id: int, reassign_to: int | None) -> bool: ...

    def count_members(self, organization_id: int, role_id: int) -> int: ...
