import os
import sys
from collections.abc import Callable, Mapping, MutableMapping
from datetime import datetime
from pathlib import Path
from typing import TextIO

from scout.adapters.persistence.sqlite_access_audit import SqliteAccessAudit
from scout.adapters.persistence.sqlite_roles import SqliteRoleRepository
from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
from scout.adapters.security.scrypt_hasher import ScryptHasher
from scout.application.access_errors import AccessError, NotMemberError, UnknownUserError
from scout.application.manage_access import ManageAccess

BOOTSTRAP_OWNER = "SCOUT_BOOTSTRAP_OWNER"
BOOTSTRAP_PASSWORD = "SCOUT_BOOTSTRAP_PASSWORD"
BOOTSTRAP_ORGANIZATION = "SCOUT_BOOTSTRAP_ORGANIZATION"
INSECURE_NO_AUTH = "SCOUT_INSECURE_NO_AUTH"
INSECURE_WARNING = f"""
{"!" * 72}
WARNING: {INSECURE_NO_AUTH}=1 is set. Sign-in is OFF.
Anyone and any program that can reach this server can read and change all
data, including the stored Mercado Publico ticket. Use it only for tests
and throwaway demos, never with real data.
{"!" * 72}
"""


def insecure_no_auth(
    environment: Mapping[str, str] | None = None, err: TextIO | None = None
) -> bool:
    """True only when the process environment explicitly turns sign-in off; says so loudly."""
    env = os.environ if environment is None else environment
    if env.get(INSECURE_NO_AUTH, "").strip() != "1":
        return False
    print(INSECURE_WARNING, file=err or sys.stderr, flush=True)
    return True


def build_access(database_path: Path) -> ManageAccess:
    return ManageAccess(
        SqliteUserRepository(database_path),
        SqliteRoleRepository(database_path),
        SqliteSessionStore(database_path),
        ScryptHasher(),
        SqliteAccessAudit(database_path),
    )


def bootstrap_owner(
    access: ManageAccess,
    at: datetime,
    environment: MutableMapping[str, str] | None = None,
    err: TextIO = sys.stderr,
) -> bool:
    env = os.environ if environment is None else environment
    username = env.pop(BOOTSTRAP_OWNER, "")
    password = env.pop(BOOTSTRAP_PASSWORD, "")
    organization = env.pop(BOOTSTRAP_ORGANIZATION, "") or None
    if not username or not password or not access.needs_setup():
        return False
    try:
        created = access.bootstrap_owner(username, password, at, organization)
    except AccessError as error:
        print(
            f"owner account from the environment was not created: {type(error).__name__}", file=err
        )
        return False
    if created:
        print("owner account created from the environment; it must choose a new password", file=err)
    return created


def reset_owner_password(
    database_path: Path,
    username: str,
    out: TextIO,
    err: TextIO | None = None,
    open_access: Callable[[Path], ManageAccess] = build_access,
) -> int:
    errors = err or sys.stderr
    if not database_path.exists():
        print(f"error: no database at {database_path}", file=errors)
        return 2
    access = open_access(database_path)
    try:
        secret = access.recover_owner(username, datetime.now())
    except UnknownUserError:
        print(f"error: no user named {username!r}", file=errors)
        return 1
    except NotMemberError:
        print(f"error: {username!r} is not an owner of any organization", file=errors)
        return 1
    print(f"temporary password for {username.strip().lower()}: {secret}", file=out)
    print("It works once: Scout asks for a new password at the next sign-in.", file=out)
    return 0
