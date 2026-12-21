from scout.domain.password_policy import PasswordProblem


class AccessError(Exception):
    pass


class SetupAlreadyDoneError(AccessError):
    pass


class InvalidCredentialsError(AccessError):
    pass


class TooManyAttemptsError(AccessError):
    pass


class InvalidUserError(AccessError):
    pass


class WeakPasswordError(InvalidUserError):
    def __init__(self, problem: PasswordProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


class PasswordReusedError(InvalidUserError):
    pass


class WrongPasswordError(AccessError):
    pass


class InvalidOrganizationError(AccessError):
    pass


class NoOrganizationError(InvalidCredentialsError):
    pass


class NotMemberError(AccessError):
    pass


class UnknownOrganizationError(AccessError):
    pass


class LastOwnerError(AccessError):
    pass


class UnknownUserError(AccessError):
    pass


class UnknownRoleError(AccessError):
    pass


class UnknownSessionError(AccessError):
    pass


class InvalidRoleError(AccessError):
    pass


class DuplicateRoleError(AccessError):
    pass


class LockedRoleError(AccessError):
    pass


class RoleInUseError(AccessError):
    def __init__(self, members: int) -> None:
        super().__init__(str(members))
        self.members = members


class LockoutError(AccessError):
    pass


class NotAllowedError(AccessError):
    pass


class SelfActionError(AccessError):
    pass


class SharedAccountError(AccessError):
    pass
