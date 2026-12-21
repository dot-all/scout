import pytest

from scout.domain.access import (
    BUILTIN_PERMISSIONS,
    PERMISSION_GROUPS,
    BuiltinRole,
    Permission,
    Role,
    can,
    outranks,
)
from scout.domain.password_policy import (
    PasswordProblem,
    password_problem,
    temporary_password,
)


def builtin(template: BuiltinRole, role_id: int = 1) -> Role:
    return Role(role_id, 1, template.value, BUILTIN_PERMISSIONS[template], template=template)


def test_builtin_roles_keep_their_previous_permissions() -> None:
    previous = {
        BuiltinRole.MANAGER: {
            "view", "edit_list", "propose_bid", "decide_bid", "manage_documents",
            "manage_settings",
        },
        BuiltinRole.ANALYST: {"view", "edit_list", "propose_bid", "manage_documents"},
        BuiltinRole.VIEWER: {"view"},
    }  # fmt: skip
    for template, permissions in previous.items():
        assert {p.value for p in builtin(template).granted} == permissions
    assert builtin(BuiltinRole.OWNER).granted == frozenset(Permission)


def test_the_owner_role_always_grants_everything() -> None:
    stripped = Role(1, 1, "owner", frozenset(), template=BuiltinRole.OWNER)

    assert stripped.locked
    assert all(can(stripped, permission) for permission in Permission)


def test_every_role_can_at_least_view() -> None:
    empty = Role(9, 1, "Vacío", frozenset())

    assert can(empty, Permission.VIEW)
    assert not can(empty, Permission.EDIT_LIST)


def test_the_catalogue_lists_every_permission_once() -> None:
    listed = [p for _, permissions in PERMISSION_GROUPS for p in permissions]

    assert sorted(listed) == sorted(Permission)


def test_outranks_compares_permission_sets_and_protects_owners() -> None:
    owner = builtin(BuiltinRole.OWNER)
    manager = builtin(BuiltinRole.MANAGER, 2)
    analyst = builtin(BuiltinRole.ANALYST, 3)
    everything = Role(5, 1, "Todo", frozenset(Permission))

    assert outranks(owner, manager) and outranks(manager, analyst)
    assert not outranks(analyst, manager)
    assert outranks(everything, manager)
    assert not outranks(everything, owner)
    assert outranks(owner, owner)


@pytest.mark.parametrize(
    ("password", "username", "problem"),
    [
        ("short", "", PasswordProblem.TOO_SHORT),
        ("x" * 201, "", PasswordProblem.TOO_LONG),
        ("1234567890", "", PasswordProblem.TOO_COMMON),
        ("Contraseña123", "", PasswordProblem.TOO_COMMON),
        ("aaaaaaaaaaaa", "", PasswordProblem.TOO_COMMON),
        ("ababababab", "", PasswordProblem.TOO_COMMON),
        ("constructora", "Constructora", PasswordProblem.MATCHES_USERNAME),
        ("correct horse battery", "ana", None),
    ],
)
def test_password_policy(password: str, username: str, problem: PasswordProblem | None) -> None:
    assert password_problem(password, username) == problem


def test_temporary_passwords_pass_the_policy_and_differ() -> None:
    first, second = temporary_password(), temporary_password()

    assert first != second
    assert password_problem(first) is None
    assert len(first) == 19
