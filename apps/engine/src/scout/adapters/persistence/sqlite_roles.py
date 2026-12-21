import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite_access_schema import (
    ROLE_COLUMNS,
    decode_role,
    encode_permissions,
    legacy_role,
    open_access_database,
)
from scout.domain.access import BuiltinRole, Permission, Role
from scout.ports.role_repository import RoleNameTakenError

ROLE_SELECT = f"SELECT {ROLE_COLUMNS} FROM roles r"


class SqliteRoleRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = open_access_database(path)
        self._lock = threading.Lock()

    def roles(self, organization_id: int) -> list[Role]:
        with self._lock:
            rows = self._connection.execute(
                f"{ROLE_SELECT} WHERE r.organization_id = ?"
                " ORDER BY CASE r.template WHEN 'owner' THEN 0 WHEN 'manager' THEN 1"
                " WHEN 'analyst' THEN 2 WHEN 'viewer' THEN 3 ELSE 4 END, r.name COLLATE NOCASE",
                (organization_id,),
            ).fetchall()
        return [decode_role(row) for row in rows]

    def get(self, organization_id: int, role_id: int) -> Role | None:
        with self._lock:
            row = self._connection.execute(
                f"{ROLE_SELECT} WHERE r.organization_id = ? AND r.id = ?",
                (organization_id, role_id),
            ).fetchone()
        return decode_role(row) if row else None

    def builtin(self, organization_id: int, template: BuiltinRole) -> Role | None:
        with self._lock:
            row = self._connection.execute(
                f"{ROLE_SELECT} WHERE r.organization_id = ? AND r.template = ?",
                (organization_id, template.value),
            ).fetchone()
        return decode_role(row) if row else None

    def create(
        self,
        organization_id: int,
        name: str,
        description: str,
        permissions: frozenset[Permission],
        at: datetime,
    ) -> Role:
        try:
            with self._lock, self._connection:
                cursor = self._connection.execute(
                    "INSERT INTO roles (organization_id, name, description, permissions,"
                    " created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        organization_id,
                        name,
                        description,
                        encode_permissions(permissions),
                        at.isoformat(),
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise RoleNameTakenError(name) from error
        assert cursor.lastrowid is not None
        return Role(cursor.lastrowid, organization_id, name, permissions, description)

    def update(self, role: Role) -> bool:
        try:
            with self._lock, self._connection:
                cursor = self._connection.execute(
                    "UPDATE roles SET name = ?, description = ?, permissions = ?"
                    " WHERE id = ? AND organization_id = ? AND template IS NOT ?",
                    (
                        role.name,
                        role.description,
                        encode_permissions(role.permissions),
                        role.id,
                        role.organization_id,
                        BuiltinRole.OWNER.value,
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise RoleNameTakenError(role.name) from error
        return cursor.rowcount > 0

    def delete(self, organization_id: int, role_id: int, reassign_to: int | None) -> bool:
        with self._lock, self._connection:
            if reassign_to is not None:
                target = self._connection.execute(
                    "SELECT template FROM roles WHERE id = ? AND organization_id = ? AND id != ?",
                    (reassign_to, organization_id, role_id),
                ).fetchone()
                if target is None:
                    return False
                template = BuiltinRole(target[0]) if target[0] in set(BuiltinRole) else None
                self._connection.execute(
                    "UPDATE memberships SET role_id = ?, role = ?"
                    " WHERE organization_id = ? AND role_id = ?",
                    (reassign_to, legacy_role(template), organization_id, role_id),
                )
            cursor = self._connection.execute(
                "DELETE FROM roles WHERE id = ? AND organization_id = ? AND template IS NOT ?"
                " AND NOT EXISTS (SELECT 1 FROM memberships m WHERE m.role_id = roles.id)",
                (role_id, organization_id, BuiltinRole.OWNER.value),
            )
            if cursor.rowcount == 0:
                self._connection.rollback()
                return False
        return True

    def count_members(self, organization_id: int, role_id: int) -> int:
        with self._lock:
            return int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM memberships WHERE organization_id = ? AND role_id = ?",
                    (organization_id, role_id),
                ).fetchone()[0]
            )
