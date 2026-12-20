import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from scout.domain.access import DEFAULT_ORGANIZATION_NAME, Membership, Organization, Role, User
from scout.ports.session_store import Session
from scout.ports.user_repository import StoredUser, UsernameTakenError

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memberships (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    organization_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    PRIMARY KEY (user_id, organization_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL,
    organization_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL
);
"""


def _init_schema(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA)
    session_columns = {row[1] for row in connection.execute("PRAGMA table_info(sessions)")}
    if "organization_id" not in session_columns:
        connection.execute(
            "ALTER TABLE sessions ADD COLUMN organization_id INTEGER"
            " REFERENCES organizations(id) ON DELETE SET NULL"
        )
    user_columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
    if "last_organization_id" not in user_columns:
        connection.execute(
            "ALTER TABLE users ADD COLUMN last_organization_id INTEGER"
            " REFERENCES organizations(id) ON DELETE SET NULL"
        )


def _stored_user(row: tuple[int, str, str, str, int | None]) -> StoredUser:
    return StoredUser(row[0], row[1], datetime.fromisoformat(row[2]), row[3], row[4])


def _organization(row: tuple[int, str, str]) -> Organization:
    return Organization(row[0], row[1], datetime.fromisoformat(row[2]))


def _user(row: tuple[int, str, str, str]) -> User:
    return User(row[0], row[1], Role(row[2]), datetime.fromisoformat(row[3]))


class SqliteUserRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        _init_schema(self._connection)
        self._migrate_legacy_users()

    def _migrate_legacy_users(self) -> None:
        with self._lock, self._connection:
            user_count = int(self._connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            org_count = int(
                self._connection.execute("SELECT COUNT(*) FROM organizations").fetchone()[0]
            )
            if user_count == 0 or org_count > 0:
                return
            created_at = str(
                self._connection.execute("SELECT MIN(created_at) FROM users").fetchone()[0]
            )
            self._connection.execute(
                "INSERT INTO organizations (id, name, created_at) VALUES (1, ?, ?)",
                (DEFAULT_ORGANIZATION_NAME, created_at),
            )
            self._connection.execute(
                "INSERT INTO memberships (user_id, organization_id, role)"
                " SELECT id, 1, role FROM users"
            )
            self._connection.execute(
                "UPDATE sessions SET organization_id = 1 WHERE organization_id IS NULL"
            )
            self._connection.execute(
                "UPDATE users SET last_organization_id = 1 WHERE last_organization_id IS NULL"
            )

    def count(self) -> int:
        with self._lock:
            return int(self._connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def add_account(self, username: str, password_hash: str, at: datetime) -> StoredUser:
        try:
            with self._lock, self._connection:
                cursor = self._connection.execute(
                    "INSERT INTO users (username, password_hash, role, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (username, password_hash, Role.VIEWER.value, at.isoformat()),
                )
        except sqlite3.IntegrityError as error:
            raise UsernameTakenError(username) from error
        assert cursor.lastrowid is not None
        return StoredUser(cursor.lastrowid, username, at, password_hash, None)

    def find(self, username: str) -> StoredUser | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id, username, created_at, password_hash, last_organization_id"
                " FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        return _stored_user(row) if row else None

    def get_account(self, user_id: int) -> StoredUser | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id, username, created_at, password_hash, last_organization_id"
                " FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return _stored_user(row) if row else None

    def set_password(self, user_id: int, password_hash: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id)
            )
        return cursor.rowcount > 0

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
            cursor = self._connection.execute(
                "INSERT INTO organizations (name, created_at) VALUES (?, ?)",
                (name, at.isoformat()),
            )
        assert cursor.lastrowid is not None
        return Organization(cursor.lastrowid, name, at)

    def get_organization(self, organization_id: int) -> Organization | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id, name, created_at FROM organizations WHERE id = ?",
                (organization_id,),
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
                "UPDATE organizations SET name = ? WHERE id = ?",
                (name, organization_id),
            )
            if cursor.rowcount == 0:
                return None
            row = self._connection.execute(
                "SELECT id, name, created_at FROM organizations WHERE id = ?",
                (organization_id,),
            ).fetchone()
        return _organization(row) if row else None

    def add_membership(self, user_id: int, organization_id: int, role: Role) -> bool:
        try:
            with self._lock, self._connection:
                self._connection.execute(
                    "INSERT INTO memberships (user_id, organization_id, role) VALUES (?, ?, ?)",
                    (user_id, organization_id, role.value),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def members(self, organization_id: int) -> list[User]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT u.id, u.username, m.role, u.created_at"
                " FROM users u JOIN memberships m ON m.user_id = u.id"
                " WHERE m.organization_id = ? ORDER BY u.id",
                (organization_id,),
            ).fetchall()
        return [_user(row) for row in rows]

    def member(self, user_id: int, organization_id: int) -> User | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT u.id, u.username, m.role, u.created_at"
                " FROM users u JOIN memberships m ON m.user_id = u.id"
                " WHERE u.id = ? AND m.organization_id = ?",
                (user_id, organization_id),
            ).fetchone()
        return _user(row) if row else None

    def memberships_of(self, user_id: int) -> list[Membership]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT o.id, o.name, o.created_at, m.role"
                " FROM organizations o JOIN memberships m ON m.organization_id = o.id"
                " WHERE m.user_id = ? ORDER BY o.id",
                (user_id,),
            ).fetchall()
        return [Membership(_organization(row[:3]), Role(row[3])) for row in rows]

    def count_memberships(self, user_id: int) -> int:
        with self._lock:
            return int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM memberships WHERE user_id = ?", (user_id,)
                ).fetchone()[0]
            )

    def count_role(self, organization_id: int, role: Role) -> int:
        with self._lock:
            return int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM memberships WHERE organization_id = ? AND role = ?",
                    (organization_id, role.value),
                ).fetchone()[0]
            )

    def set_role(self, user_id: int, organization_id: int, role: Role) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE memberships SET role = ? WHERE user_id = ? AND organization_id = ?",
                (role.value, user_id, organization_id),
            )
        return cursor.rowcount > 0

    def remove_membership(self, user_id: int, organization_id: int) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM memberships WHERE user_id = ? AND organization_id = ?",
                (user_id, organization_id),
            )
        return cursor.rowcount > 0


class SqliteSessionStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        _init_schema(self._connection)

    def create(
        self, token_hash: str, user_id: int, organization_id: int, expires_at: datetime
    ) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO sessions (token_hash, user_id, organization_id, expires_at)"
                " VALUES (?, ?, ?, ?)",
                (token_hash, user_id, organization_id, expires_at.isoformat()),
            )

    def get(self, token_hash: str, at: datetime) -> Session | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT user_id, organization_id FROM sessions"
                " WHERE token_hash = ? AND expires_at > ?",
                (token_hash, at.isoformat()),
            ).fetchone()
        return Session(int(row[0]), int(row[1]) if row[1] is not None else None) if row else None

    def set_organization(self, token_hash: str, organization_id: int) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE sessions SET organization_id = ? WHERE token_hash = ?",
                (organization_id, token_hash),
            )
        return cursor.rowcount > 0

    def delete(self, token_hash: str) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_for_user(self, user_id: int) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def delete_for_user_in_organization(self, user_id: int, organization_id: int) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM sessions WHERE user_id = ? AND organization_id = ?",
                (user_id, organization_id),
            )

    def purge(self, at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM sessions WHERE expires_at <= ?", (at.isoformat(),)
            )
