import secrets
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from scout.adapters.persistence.sqlite_access_schema import (
    ROLE_COLUMNS,
    decode_role,
    iso,
    legacy_role,
    open_access_database,
    parse,
    seed_roles,
)
from scout.domain.access import BuiltinRole, Membership, Organization, User
from scout.ports.session_store import Session
from scout.ports.user_repository import StoredUser, UsernameTakenError

ACCOUNT_COLUMNS = (
    "id, username, created_at, password_hash, last_organization_id,"
    " must_change_password, last_sign_in_at"
)
MEMBER_SELECT = (
    "SELECT u.id, u.username, u.created_at, u.must_change_password, u.last_sign_in_at,"
    f" m.deactivated_at, {ROLE_COLUMNS}"
    " FROM users u JOIN memberships m ON m.user_id = u.id JOIN roles r ON r.id = m.role_id"
)


def _stored_user(row: tuple[Any, ...]) -> StoredUser:
    return StoredUser(
        id=row[0],
        username=row[1],
        created_at=datetime.fromisoformat(row[2]),
        password_hash=row[3],
        last_organization_id=row[4],
        must_change_password=bool(row[5]),
        last_sign_in_at=parse(row[6]),
    )


def _organization(row: tuple[Any, ...]) -> Organization:
    return Organization(row[0], row[1], datetime.fromisoformat(row[2]))


def _member(row: tuple[Any, ...]) -> User:
    return User(
        id=row[0],
        username=row[1],
        created_at=datetime.fromisoformat(row[2]),
        must_change_password=bool(row[3]),
        last_sign_in_at=parse(row[4]),
        active=row[5] is None,
        role=decode_role(row[6:12]),
    )


class SqliteUserRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = open_access_database(path)
        self._lock = threading.Lock()

    def count(self) -> int:
        with self._lock:
            return int(self._connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def create_first_owner(
        self,
        username: str,
        password_hash: str,
        organization_name: str,
        at: datetime,
        must_change_password: bool = False,
    ) -> tuple[StoredUser, Organization] | None:
        with self._lock:
            connection = self._connection
            connection.execute("BEGIN IMMEDIATE")
            try:
                if int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]) > 0:
                    connection.rollback()
                    return None
                organization = self._insert_organization(organization_name, at)
                account = self._insert_account(username, password_hash, at, must_change_password)
                owner = connection.execute(
                    "SELECT id FROM roles WHERE organization_id = ? AND template = ?",
                    (organization.id, BuiltinRole.OWNER.value),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO memberships (user_id, organization_id, role, role_id)"
                    " VALUES (?, ?, ?, ?)",
                    (account.id, organization.id, BuiltinRole.OWNER.value, owner),
                )
                connection.execute(
                    "UPDATE users SET last_organization_id = ? WHERE id = ?",
                    (organization.id, account.id),
                )
            except BaseException:
                connection.rollback()
                raise
            connection.commit()
        return StoredUser(
            account.id, username, at, password_hash, organization.id, must_change_password
        ), organization

    def _insert_account(
        self, username: str, password_hash: str, at: datetime, must_change_password: bool
    ) -> StoredUser:
        cursor = self._connection.execute(
            "INSERT INTO users (username, password_hash, role, created_at, must_change_password)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                username,
                password_hash,
                BuiltinRole.VIEWER.value,
                at.isoformat(),
                int(must_change_password),
            ),
        )
        assert cursor.lastrowid is not None
        return StoredUser(cursor.lastrowid, username, at, password_hash, None, must_change_password)

    def _insert_organization(self, name: str, at: datetime) -> Organization:
        cursor = self._connection.execute(
            "INSERT INTO organizations (name, created_at) VALUES (?, ?)", (name, at.isoformat())
        )
        assert cursor.lastrowid is not None
        seed_roles(self._connection, cursor.lastrowid, at.isoformat())
        return Organization(cursor.lastrowid, name, at)

    def add_account(
        self, username: str, password_hash: str, at: datetime, must_change_password: bool = False
    ) -> StoredUser:
        try:
            with self._lock, self._connection:
                return self._insert_account(username, password_hash, at, must_change_password)
        except sqlite3.IntegrityError as error:
            raise UsernameTakenError(username) from error

    def find(self, username: str) -> StoredUser | None:
        with self._lock:
            row = self._connection.execute(
                f"SELECT {ACCOUNT_COLUMNS} FROM users WHERE username = ?", (username,)
            ).fetchone()
        return _stored_user(row) if row else None

    def get_account(self, user_id: int) -> StoredUser | None:
        with self._lock:
            row = self._connection.execute(
                f"SELECT {ACCOUNT_COLUMNS} FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return _stored_user(row) if row else None

    def set_password(
        self, user_id: int, password_hash: str, must_change_password: bool = False
    ) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE users SET password_hash = ?, must_change_password = ? WHERE id = ?",
                (password_hash, int(must_change_password), user_id),
            )
        return cursor.rowcount > 0

    def record_sign_in(self, user_id: int, at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE users SET last_sign_in_at = ? WHERE id = ?", (at.isoformat(), user_id)
            )

    def set_last_organization(self, user_id: int, organization_id: int) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE users SET last_organization_id = ? WHERE id = ?",
                (organization_id, user_id),
            )

    def remove_account(self, user_id: int) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return cursor.rowcount > 0

    def create_organization(self, name: str, at: datetime) -> Organization:
        with self._lock, self._connection:
            return self._insert_organization(name, at)

    def get_organization(self, organization_id: int) -> Organization | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id, name, created_at FROM organizations WHERE id = ?", (organization_id,)
            ).fetchone()
        return _organization(row) if row else None

    def list_organizations(self) -> list[Organization]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, name, created_at FROM organizations ORDER BY id"
            ).fetchall()
        return [_organization(row) for row in rows]

    def rename_organization(self, organization_id: int, name: str) -> Organization | None:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE organizations SET name = ? WHERE id = ?", (name, organization_id)
            )
            if cursor.rowcount == 0:
                return None
            row = self._connection.execute(
                "SELECT id, name, created_at FROM organizations WHERE id = ?", (organization_id,)
            ).fetchone()
        return _organization(row) if row else None

    def add_membership(self, user_id: int, organization_id: int, role_id: int) -> bool:
        try:
            with self._lock, self._connection:
                legacy = self._legacy_role(organization_id, role_id)
                if legacy is None:
                    return False
                self._connection.execute(
                    "INSERT INTO memberships (user_id, organization_id, role, role_id)"
                    " VALUES (?, ?, ?, ?)",
                    (user_id, organization_id, legacy, role_id),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def _legacy_role(self, organization_id: int, role_id: int) -> str | None:
        row = self._connection.execute(
            "SELECT template FROM roles WHERE id = ? AND organization_id = ?",
            (role_id, organization_id),
        ).fetchone()
        if row is None:
            return None
        return legacy_role(BuiltinRole(row[0]) if row[0] in set(BuiltinRole) else None)

    def members(self, organization_id: int) -> list[User]:
        with self._lock:
            rows = self._connection.execute(
                f"{MEMBER_SELECT} WHERE m.organization_id = ? ORDER BY u.id", (organization_id,)
            ).fetchall()
        return [_member(row) for row in rows]

    def member(self, user_id: int, organization_id: int) -> User | None:
        with self._lock:
            row = self._connection.execute(
                f"{MEMBER_SELECT} WHERE u.id = ? AND m.organization_id = ?",
                (user_id, organization_id),
            ).fetchone()
        return _member(row) if row else None

    def memberships_of(self, user_id: int, include_inactive: bool = False) -> list[Membership]:
        active_only = "" if include_inactive else " AND m.deactivated_at IS NULL"
        with self._lock:
            rows = self._connection.execute(
                f"SELECT o.id, o.name, o.created_at, m.deactivated_at, {ROLE_COLUMNS}"
                " FROM organizations o JOIN memberships m ON m.organization_id = o.id"
                " JOIN roles r ON r.id = m.role_id"
                f" WHERE m.user_id = ?{active_only} ORDER BY o.id",
                (user_id,),
            ).fetchall()
        return [
            Membership(_organization(row[:3]), decode_role(row[4:10]), row[3] is None)
            for row in rows
        ]

    def count_memberships(self, user_id: int) -> int:
        with self._lock:
            return int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM memberships WHERE user_id = ?", (user_id,)
                ).fetchone()[0]
            )

    def count_active_owners(self, organization_id: int) -> int:
        with self._lock:
            return int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM memberships m JOIN roles r ON r.id = m.role_id"
                    " WHERE m.organization_id = ? AND r.template = ?"
                    " AND m.deactivated_at IS NULL",
                    (organization_id, BuiltinRole.OWNER.value),
                ).fetchone()[0]
            )

    def set_role(self, user_id: int, organization_id: int, role_id: int) -> bool:
        with self._lock, self._connection:
            legacy = self._legacy_role(organization_id, role_id)
            if legacy is None:
                return False
            cursor = self._connection.execute(
                "UPDATE memberships SET role_id = ?, role = ?"
                " WHERE user_id = ? AND organization_id = ?",
                (role_id, legacy, user_id, organization_id),
            )
        return cursor.rowcount > 0

    def set_active(self, user_id: int, organization_id: int, active: bool, at: datetime) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE memberships SET deactivated_at = ?"
                " WHERE user_id = ? AND organization_id = ?",
                (None if active else at.isoformat(), user_id, organization_id),
            )
        return cursor.rowcount > 0

    def remove_membership(self, user_id: int, organization_id: int) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM memberships WHERE user_id = ? AND organization_id = ?",
                (user_id, organization_id),
            )
        return cursor.rowcount > 0


SESSION_COLUMNS = (
    "user_id, organization_id, id, expires_at, created_at, last_seen_at, ip, user_agent"
)


def _session(row: tuple[Any, ...]) -> Session:
    return Session(
        user_id=int(row[0]),
        organization_id=int(row[1]) if row[1] is not None else None,
        id=row[2],
        expires_at=parse(row[3]),
        created_at=parse(row[4]),
        last_seen_at=parse(row[5]),
        ip=row[6],
        user_agent=row[7],
    )


class SqliteSessionStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = open_access_database(path)
        self._lock = threading.Lock()

    def create(
        self,
        token_hash: str,
        user_id: int,
        organization_id: int,
        expires_at: datetime,
        created_at: datetime | None = None,
        ip: str = "",
        user_agent: str = "",
    ) -> str:
        session_id = secrets.token_hex(12)
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO sessions (token_hash, user_id, organization_id, expires_at, id,"
                " created_at, last_seen_at, ip, user_agent) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    token_hash,
                    user_id,
                    organization_id,
                    expires_at.isoformat(),
                    session_id,
                    iso(created_at),
                    iso(created_at),
                    ip,
                    user_agent,
                ),
            )
        return session_id

    def get(self, token_hash: str, at: datetime) -> Session | None:
        with self._lock:
            row = self._connection.execute(
                f"SELECT {SESSION_COLUMNS} FROM sessions WHERE token_hash = ? AND expires_at > ?",
                (token_hash, at.isoformat()),
            ).fetchone()
        return _session(row) if row else None

    def touch(self, token_hash: str, at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
                (at.isoformat(), token_hash),
            )

    def set_organization(self, token_hash: str, organization_id: int) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE sessions SET organization_id = ? WHERE token_hash = ?",
                (organization_id, token_hash),
            )
        return cursor.rowcount > 0

    def for_user(self, user_id: int, organization_id: int | None = None) -> list[Session]:
        query = f"SELECT {SESSION_COLUMNS} FROM sessions WHERE user_id = ?"
        params: tuple[int, ...] = (user_id,)
        if organization_id is not None:
            query += " AND organization_id = ?"
            params = (user_id, organization_id)
        with self._lock:
            rows = self._connection.execute(
                query + " ORDER BY COALESCE(last_seen_at, created_at, '') DESC", params
            ).fetchall()
        return [_session(row) for row in rows]

    def delete(self, token_hash: str) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_by_id(
        self, user_id: int, session_id: str, organization_id: int | None = None
    ) -> bool:
        query = "DELETE FROM sessions WHERE user_id = ? AND id = ?"
        params: tuple[int | str, ...] = (user_id, session_id)
        if organization_id is not None:
            query += " AND organization_id = ?"
            params = (user_id, session_id, organization_id)
        with self._lock, self._connection:
            cursor = self._connection.execute(query, params)
        return cursor.rowcount > 0

    def delete_for_user(self, user_id: int) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def delete_for_user_in_organization(self, user_id: int, organization_id: int) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM sessions WHERE user_id = ? AND organization_id = ?",
                (user_id, organization_id),
            )

    def purge(self, at: datetime, idle_since: datetime | None = None) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM sessions WHERE expires_at <= ?", (at.isoformat(),)
            )
            if idle_since is not None:
                self._connection.execute(
                    "DELETE FROM sessions WHERE last_seen_at IS NOT NULL AND last_seen_at <= ?",
                    (idle_since.isoformat(),),
                )
