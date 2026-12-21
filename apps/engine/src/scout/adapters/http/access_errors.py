from fastapi import HTTPException

from scout.application.access_errors import (
    AccessError,
    DuplicateRoleError,
    InvalidCredentialsError,
    InvalidOrganizationError,
    InvalidRoleError,
    InvalidUserError,
    LastOwnerError,
    LockedRoleError,
    LockoutError,
    NoOrganizationError,
    NotAllowedError,
    NotMemberError,
    PasswordReusedError,
    RoleInUseError,
    SelfActionError,
    SetupAlreadyDoneError,
    SharedAccountError,
    TooManyAttemptsError,
    UnknownOrganizationError,
    UnknownRoleError,
    UnknownSessionError,
    UnknownUserError,
    WeakPasswordError,
    WrongPasswordError,
)

STATUS: dict[type[AccessError], tuple[int, str]] = {
    SetupAlreadyDoneError: (409, "setup_done"),
    InvalidCredentialsError: (401, "invalid_credentials"),
    NoOrganizationError: (401, "invalid_credentials"),
    TooManyAttemptsError: (429, "too_many_attempts"),
    PasswordReusedError: (422, "password_reused"),
    InvalidUserError: (422, "invalid_user"),
    WrongPasswordError: (422, "wrong_password"),
    InvalidOrganizationError: (422, "invalid_organization"),
    NotMemberError: (403, "forbidden"),
    UnknownOrganizationError: (404, "unknown_organization"),
    LastOwnerError: (409, "last_owner"),
    UnknownUserError: (404, "unknown_user"),
    UnknownRoleError: (404, "unknown_role"),
    UnknownSessionError: (404, "unknown_session"),
    InvalidRoleError: (422, "invalid_role"),
    DuplicateRoleError: (409, "duplicate_role"),
    LockedRoleError: (409, "locked_role"),
    RoleInUseError: (409, "role_in_use"),
    LockoutError: (409, "lockout"),
    NotAllowedError: (403, "not_allowed"),
    SelfActionError: (409, "self_action"),
    SharedAccountError: (409, "shared_account"),
}


def http_error(error: AccessError) -> HTTPException:
    if isinstance(error, WeakPasswordError):
        return HTTPException(422, error.problem.value)
    for kind in type(error).__mro__:
        if kind in STATUS:
            status, detail = STATUS[kind]
            return HTTPException(status, detail)
    return HTTPException(400, "access_error")
