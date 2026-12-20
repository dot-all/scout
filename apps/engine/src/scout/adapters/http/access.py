from collections.abc import Callable
from datetime import datetime
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from scout.application.manage_access import (
    SESSION_DAYS,
    InvalidCredentialsError,
    InvalidUserError,
    LastOwnerError,
    ManageAccess,
    SetupAlreadyDoneError,
    TooManyAttemptsError,
    UnknownUserError,
)
from scout.domain.access import Permission, Role, User, can

COOKIE = "scout_session"
CSRF_HEADER = "x-scout-request"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
OPEN_PATHS = {"/health", "/auth/state", "/auth/setup", "/auth/login"}
API_PREFIXES = (
    "/auth", "/users", "/settings", "/refresh", "/regions", "/segments", "/rubros", "/communes",
    "/agencies", "/suppliers", "/tenders", "/tracking", "/losses", "/calendar", "/follows",
    "/documents", "/documents-pack", "/documents-alerts", "/watchlist", "/export", "/import",
    "/health",
)  # fmt: skip


def required_permission(method: str, path: str) -> Permission:
    write = method not in SAFE_METHODS
    if path.startswith("/users"):
        return Permission.MANAGE_USERS
    if path.startswith("/settings") or (path == "/refresh" and write):
        return Permission.MANAGE_SETTINGS
    if path.startswith("/documents"):
        return Permission.MANAGE_DOCUMENTS if write else Permission.VIEW
    if path.startswith("/auth"):
        return Permission.VIEW
    if write and not path.startswith("/export"):
        return Permission.EDIT_LIST
    return Permission.VIEW


def is_api(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in API_PREFIXES)


def is_public(path: str) -> bool:
    return path in OPEN_PATHS or path.startswith("/calendar/") or not is_api(path)


class Credentials(BaseModel):
    username: str
    password: str


class NewUser(Credentials):
    role: Role = Role.ANALYST


class RoleIn(BaseModel):
    role: Role


class PasswordIn(BaseModel):
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    role: Role
    created_at: datetime
    permissions: list[Permission] = []


def user_out(user: User) -> UserOut:
    from scout.domain.access import ROLE_PERMISSIONS

    return UserOut(
        id=user.id,
        username=user.username,
        role=user.role,
        created_at=user.created_at,
        permissions=sorted(ROLE_PERMISSIONS[user.role]),
    )


class AuthState(BaseModel):
    mode: str
    needs_setup: bool
    user: UserOut | None


def same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True
    return urlsplit(origin).netloc == request.headers.get("host", "")


def install_access(app: FastAPI, access: ManageAccess, now: Callable[[], datetime]) -> None:
    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        path = request.url.path
        request.state.user = None
        if (
            is_api(path)
            and request.method not in SAFE_METHODS
            and (request.headers.get(CSRF_HEADER) != "1" or not same_origin(request))
        ):
            return JSONResponse({"detail": "csrf"}, status_code=403)
        if is_public(path):
            request.state.user = access.user_for(request.cookies.get(COOKIE), now())
            return await call_next(request)
        if access.needs_setup():
            return JSONResponse({"detail": "setup_required"}, status_code=401)
        user = access.user_for(request.cookies.get(COOKIE), now())
        if user is None:
            return JSONResponse({"detail": "sign_in_required"}, status_code=401)
        if not can(user.role, required_permission(request.method, path)):
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        request.state.user = user
        return await call_next(request)

    def start_session(request: Request, response: Response, username: str, password: str) -> User:
        try:
            token, user = access.login(username, password, now())
        except TooManyAttemptsError as error:
            raise HTTPException(429, "too_many_attempts") from error
        except InvalidCredentialsError as error:
            raise HTTPException(401, "invalid_credentials") from error
        secure = (
            request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        )
        response.set_cookie(
            COOKIE,
            token,
            max_age=SESSION_DAYS * 86400,
            httponly=True,
            samesite="lax",
            secure=secure,
            path="/",
        )
        return user

    @app.get("/auth/state")
    def auth_state(request: Request) -> AuthState:
        user = request.state.user
        return AuthState(
            mode="team", needs_setup=access.needs_setup(), user=user_out(user) if user else None
        )

    @app.post("/auth/setup")
    def auth_setup(body: Credentials, request: Request, response: Response) -> UserOut:
        try:
            access.setup_owner(body.username, body.password, now())
        except SetupAlreadyDoneError as error:
            raise HTTPException(409, "setup_done") from error
        except InvalidUserError as error:
            raise HTTPException(422, "invalid_user") from error
        return user_out(start_session(request, response, body.username, body.password))

    @app.post("/auth/login")
    def auth_login(body: Credentials, request: Request, response: Response) -> UserOut:
        return user_out(start_session(request, response, body.username, body.password))

    @app.post("/auth/logout", status_code=204)
    def auth_logout(request: Request, response: Response) -> None:
        token = request.cookies.get(COOKIE)
        if token:
            access.logout(token)
        response.delete_cookie(COOKIE, path="/")

    @app.put("/auth/password", status_code=204)
    def auth_password(body: PasswordIn, request: Request, response: Response) -> None:
        try:
            access.set_password(request.state.user.id, body.password)
        except InvalidUserError as error:
            raise HTTPException(422, "invalid_password") from error
        response.delete_cookie(COOKIE, path="/")

    @app.get("/users")
    def list_users() -> list[UserOut]:
        return [user_out(user) for user in access.users()]

    @app.post("/users", status_code=201)
    def add_user(body: NewUser) -> UserOut:
        try:
            return user_out(access.create_user(body.username, body.password, body.role, now()))
        except InvalidUserError as error:
            raise HTTPException(422, "invalid_user") from error

    @app.put("/users/{user_id}", status_code=204)
    def change_role(user_id: int, body: RoleIn) -> None:
        try:
            access.change_role(user_id, body.role)
        except UnknownUserError as error:
            raise HTTPException(404, "unknown_user") from error
        except LastOwnerError as error:
            raise HTTPException(409, "last_owner") from error

    @app.put("/users/{user_id}/password", status_code=204)
    def reset_password(user_id: int, body: PasswordIn) -> None:
        try:
            access.set_password(user_id, body.password)
        except InvalidUserError as error:
            raise HTTPException(422, "invalid_password") from error
        except UnknownUserError as error:
            raise HTTPException(404, "unknown_user") from error

    @app.delete("/users/{user_id}", status_code=204)
    def remove_user(user_id: int) -> None:
        try:
            access.remove_user(user_id)
        except UnknownUserError as error:
            raise HTTPException(404, "unknown_user") from error
        except LastOwnerError as error:
            raise HTTPException(409, "last_owner") from error
