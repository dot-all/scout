import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from scout.domain.access import Role, User
from scout.ports.user_repository import StoredUser, UsernameTakenError

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
"""


def _user(row: tuple[int, str, str, str]) -> User:
    return User(row[0], row[1], Role(row[2]), datetime.fromisoformat(row[3]))


class SqliteUserRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(SCHEMA)

    def count(self) -> int:
        with self._lock:
            return int(self._connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def add(self, username: str, password_hash: str, role: Role, at: datetime) -> User:
        try:
            with self._lock, self._connection:
                cursor = self._connection.execute(
                    "INSERT INTO users (username, password_hash, role, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (username, password_hash, role.value, at.isoformat()),
                )
        except sqlite3.IntegrityError as error:
            raise UsernameTakenError(username) from error
        assert cursor.lastrowid is not None
        return User(cursor.lastrowid, username, role, at)

    def find(self, username: str) -> StoredUser | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id, username, role, created_at, password_hash"
                " FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        return StoredUser(_user(row[:4]), row[4]) if row else None

    def get(self, user_id: int) -> User | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id, username, role, created_at FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return _user(row) if row else None

    def list(self) -> list[User]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, username, role, created_at FROM users ORDER BY id"
            ).fetchall()
        return [_user(row) for row in rows]

    def count_role(self, role: Role) -> int:
        with self._lock:
            return int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM users WHERE role = ?", (role.value,)
                ).fetchone()[0]
            )

    def set_role(self, user_id: int, role: Role) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE users SET role = ? WHERE id = ?", (role.value, user_id)
            )
        return cursor.rowcount > 0

    def set_password(self, user_id: int, password_hash: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id)
            )
        return cursor.rowcount > 0

    def remove(self, user_id: int) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return cursor.rowcount > 0


class SqliteSessionStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(SCHEMA)

    def create(self, token_hash: str, user_id: int, expires_at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (token_hash, user_id, expires_at.isoformat()),
            )

    def user_of(self, token_hash: str, at: datetime) -> int | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT user_id FROM sessions WHERE token_hash = ? AND expires_at > ?",
                (token_hash, at.isoformat()),
            ).fetchone()
        return int(row[0]) if row else None

    def delete(self, token_hash: str) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_for_user(self, user_id: int) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def purge(self, at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM sessions WHERE expires_at <= ?", (at.isoformat(),)
            )
