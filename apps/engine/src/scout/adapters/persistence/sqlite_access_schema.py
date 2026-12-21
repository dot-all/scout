import sqlite3
from datetime import datetime
from pathlib import Path

from scout.domain.access import (
    BUILTIN_PERMISSIONS,
    DEFAULT_ORGANIZATION_NAME,
    BuiltinRole,
    Permission,
    Role,
)

TABLES = (
    """CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS organizations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS roles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        organization_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        permissions TEXT NOT NULL,
        template TEXT,
        created_at TEXT NOT NULL,
        UNIQUE (organization_id, name COLLATE NOCASE)
    )""",
    """CREATE TABLE IF NOT EXISTS memberships (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        organization_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
        role TEXT NOT NULL,
        PRIMARY KEY (user_id, organization_id)
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS access_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        organization_id INTEGER,
        at TEXT NOT NULL,
        action TEXT NOT NULL,
        actor TEXT NOT NULL DEFAULT '',
        target TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        ip TEXT NOT NULL DEFAULT ''
    )""",
)

COLUMNS = (
    ("sessions", "organization_id", "INTEGER REFERENCES organizations(id) ON DELETE SET NULL"),
    ("sessions", "id", "TEXT"),
    ("sessions", "created_at", "TEXT"),
    ("sessions", "last_seen_at", "TEXT"),
    ("sessions", "ip", "TEXT NOT NULL DEFAULT ''"),
    ("sessions", "user_agent", "TEXT NOT NULL DEFAULT ''"),
    ("users", "last_organization_id", "INTEGER REFERENCES organizations(id) ON DELETE SET NULL"),
    ("users", "must_change_password", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "last_sign_in_at", "TEXT"),
    ("memberships", "role_id", "INTEGER REFERENCES roles(id)"),
    ("memberships", "deactivated_at", "TEXT"),
)

INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_id ON sessions (id)",
    "CREATE INDEX IF NOT EXISTS idx_memberships_role ON memberships (role_id)",
    "CREATE INDEX IF NOT EXISTS idx_access_events_org"
    " ON access_events (organization_id, at DESC, id DESC)",
)

ROLE_COLUMNS = "r.id, r.organization_id, r.name, r.description, r.permissions, r.template"


def encode_permissions(permissions: frozenset[Permission]) -> str:
    return ",".join(sorted(permission.value for permission in permissions))


def decode_permissions(raw: str) -> frozenset[Permission]:
    known = {permission.value for permission in Permission}
    return frozenset(Permission(value) for value in raw.split(",") if value in known)


def decode_role(row: tuple[int, int, str, str, str, str | None]) -> Role:
    template = row[5]
    return Role(
        id=row[0],
        organization_id=row[1],
        name=row[2],
        description=row[3],
        permissions=decode_permissions(row[4]),
        template=BuiltinRole(template) if template in set(BuiltinRole) else None,
    )


def legacy_role(template: BuiltinRole | None) -> str:
    return (template or BuiltinRole.VIEWER).value


def seed_roles(connection: sqlite3.Connection, organization_id: int, at: str) -> None:
    connection.executemany(
        "INSERT INTO roles (organization_id, name, description, permissions, template, created_at)"
        " VALUES (?, ?, '', ?, ?, ?)",
        [
            (organization_id, template.value, encode_permissions(permissions), template.value, at)
            for template, permissions in BUILTIN_PERMISSIONS.items()
        ],
    )


def open_access_database(path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("BEGIN IMMEDIATE")
    try:
        _migrate(connection)
    except BaseException:
        connection.rollback()
        raise
    connection.commit()
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    for statement in TABLES:
        connection.execute(statement)
    for table, column, definition in COLUMNS:
        present = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        if column not in present:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    connection.execute(
        "UPDATE sessions SET id = lower(hex(randomblob(12))) WHERE id IS NULL OR id = ''"
    )
    for statement in INDEXES:
        connection.execute(statement)
    _move_legacy_users(connection)
    _seed_missing_roles(connection)
    connection.execute(
        "UPDATE memberships SET role_id = COALESCE("
        " (SELECT r.id FROM roles r WHERE r.organization_id = memberships.organization_id"
        "  AND r.template = memberships.role),"
        " (SELECT r.id FROM roles r WHERE r.organization_id = memberships.organization_id"
        "  AND r.template = 'viewer'))"
        " WHERE role_id IS NULL"
    )


def _move_legacy_users(connection: sqlite3.Connection) -> None:
    users = int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])
    organizations = int(connection.execute("SELECT COUNT(*) FROM organizations").fetchone()[0])
    if users == 0 or organizations > 0:
        return
    created_at = str(connection.execute("SELECT MIN(created_at) FROM users").fetchone()[0])
    connection.execute(
        "INSERT INTO organizations (id, name, created_at) VALUES (1, ?, ?)",
        (DEFAULT_ORGANIZATION_NAME, created_at),
    )
    connection.execute(
        "INSERT INTO memberships (user_id, organization_id, role) SELECT id, 1, role FROM users"
    )
    connection.execute("UPDATE sessions SET organization_id = 1 WHERE organization_id IS NULL")
    connection.execute(
        "UPDATE users SET last_organization_id = 1 WHERE last_organization_id IS NULL"
    )


def _seed_missing_roles(connection: sqlite3.Connection) -> None:
    rows = connection.execute(
        "SELECT o.id, o.created_at FROM organizations o"
        " WHERE NOT EXISTS (SELECT 1 FROM roles r WHERE r.organization_id = o.id)"
    ).fetchall()
    for organization_id, created_at in rows:
        seed_roles(connection, int(organization_id), str(created_at))


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
