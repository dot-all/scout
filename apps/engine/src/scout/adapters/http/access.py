from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime
from ipaddress import ip_address
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from scout.adapters.http.access_admin import install_access_admin
from scout.adapters.http.access_errors import http_error
from scout.adapters.http.access_models import (
    AuthState,
    Credentials,
    OrganizationIn,
    OrganizationOut,
    OrganizationSwitchIn,
    PasswordIn,
    SessionOut,
    SetupIn,
    UserOut,
    session_out,
    user_out,
)
from scout.adapters.organization_scope import OrganizationScope
from scout.application.access_errors import AccessError, InvalidCredentialsError
from scout.application.manage_access import SESSION_DAYS, Client, ManageAccess
from scout.domain.access import ActiveUser, Permission, can

COOKIE = "scout_session"
CSRF_HEADER = "x-scout-request"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
OPEN_PATHS = {"/health", "/auth/state", "/auth/setup", "/auth/login"}
PAGE_PATHS = {"/", "/index.html"}
PASSWORD_CHANGE_PATHS = {"/auth/state", "/auth/password", "/auth/logout"}
LOOPBACK_NAMES = frozenset({"localhost", "testserver"})


def required_permissions(method: str, path: str) -> tuple[Permission, ...]:
    write = method not in SAFE_METHODS
    if path.startswith("/users"):
        return (Permission.MANAGE_USERS,)
    if path == "/roles" or path.startswith("/roles/"):
        if write:
            return (Permission.MANAGE_ROLES,)
        return (Permission.MANAGE_ROLES, Permission.MANAGE_USERS)
    if path.startswith("/audit"):
        return (Permission.VIEW_AUDIT,)
    if path == "/organizations":
        return (Permission.VIEW,)
    if path.startswith("/organizations/"):
        return (Permission.MANAGE_USERS if write else Permission.VIEW,)
    if path == "/profile":
        return (Permission.MANAGE_SETTINGS if write else Permission.VIEW,)
    if path.startswith("/tenders/") and (
        path.endswith("/proposal/approve") or path.endswith("/proposal/reject")
    ):
        return (Permission.DECIDE_BID if write else Permission.VIEW,)
    if path.startswith("/tenders/") and path.endswith("/proposal"):
        return (Permission.PROPOSE_BID if write else Permission.VIEW,)
    if path.startswith(("/settings", "/open-data")) or (path == "/refresh" and write):
        return (Permission.MANAGE_SETTINGS,)
    if path.startswith("/documents"):
        return (Permission.MANAGE_DOCUMENTS if write else Permission.VIEW,)
    if path.startswith("/auth"):
        return (Permission.VIEW,)
    if write and not path.startswith("/export"):
        return (Permission.EDIT_LIST,)
    return (Permission.VIEW,)


def is_public(path: str) -> bool:
    """Everything needs a session except the page itself, sign-in and the token calendar."""
    return path in OPEN_PATHS or path in PAGE_PATHS or path.startswith("/calendar/")


def is_local_host(request: Request) -> bool:
    """A local server only answers to its own address: no other site can reach it by DNS
    rebinding, because that needs a host name that is neither localhost nor an IP address."""
    host = urlsplit("//" + request.headers.get("host", "")).hostname or ""
    if host in LOOPBACK_NAMES or host.endswith(".localhost"):
        return True
    try:
        ip_address(host)
    except ValueError:
        return False
    return True


def same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True
    return urlsplit(origin).netloc == request.headers.get("host", "")


def client_of(request: Request) -> Client:
    return Client(
        ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )


def is_secure(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def set_session_cookie(request: Request, response: Response, token: str) -> None:
    # Both Max-Age and Expires, so every web view (desktop windows included) keeps the cookie
    # on disk across restarts for as long as the server keeps the session.
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_DAYS * 86400,
        expires=SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=is_secure(request),
        path="/",
    )


def install_access(
    app: FastAPI,
    access: ManageAccess,
    now: Callable[[], datetime],
    scope: OrganizationScope | None = None,
    shared: bool = False,
) -> None:
    """Sign-in for every request. A shared server (``serve --team``) answers to any host name;
    otherwise only to localhost and IP addresses."""

    @app.exception_handler(AccessError)
    async def access_failed(request: Request, error: AccessError) -> JSONResponse:
        failure = http_error(error)
        return JSONResponse({"detail": failure.detail}, status_code=failure.status_code)

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        path = request.url.path
        request.state.user = None
        if not shared and not is_local_host(request):
            return JSONResponse({"detail": "unknown_host"}, status_code=421)
        if request.method not in SAFE_METHODS and (
            request.headers.get(CSRF_HEADER) != "1" or not same_origin(request)
        ):
            return JSONResponse({"detail": "csrf"}, status_code=403)
        if is_public(path):
            user = access.user_for(request.cookies.get(COOKIE), now())
            request.state.user = user
            context = (
                scope.use(user.organization.id)
                if scope is not None and user is not None
                else nullcontext()
            )
            with context:
                return await call_next(request)
        if access.needs_setup():
            return JSONResponse({"detail": "setup_required"}, status_code=401)
        user = access.user_for(request.cookies.get(COOKIE), now())
        if user is None:
            return JSONResponse({"detail": "sign_in_required"}, status_code=401)
        if user.must_change_password and path not in PASSWORD_CHANGE_PATHS:
            return JSONResponse({"detail": "password_change_required"}, status_code=403)
        if not any(can(user.role, p) for p in required_permissions(request.method, path)):
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        request.state.user = user
        context = scope.use(user.organization.id) if scope is not None else nullcontext()
        with context:
            return await call_next(request)

    def start_session(
        request: Request, response: Response, username: str, password: str
    ) -> ActiveUser:
        try:
            token, user = access.login(
                username,
                password,
                now(),
                client_of(request),
                replaces=request.cookies.get(COOKIE),
            )
        except AccessError as error:
            raise http_error(error) from error
        set_session_cookie(request, response, token)
        return user

    def signed_in(request: Request) -> ActiveUser:
        user: ActiveUser = request.state.user
        return user

    def token_of(request: Request) -> str:
        return request.cookies.get(COOKIE) or ""

    @app.get("/auth/state")
    def auth_state(request: Request) -> AuthState:
        user: ActiveUser | None = request.state.user
        return AuthState(
            mode="team",
            needs_setup=access.needs_setup(),
            user=user_out(user) if user else None,
            shared=shared,
        )

    @app.post("/auth/setup")
    def auth_setup(body: SetupIn, request: Request, response: Response) -> UserOut:
        access.setup_owner(
            body.username, body.password, now(), body.organization, client_of(request)
        )
        return user_out(start_session(request, response, body.username, body.password))

    @app.post("/auth/login")
    def auth_login(body: Credentials, request: Request, response: Response) -> UserOut:
        return user_out(start_session(request, response, body.username, body.password))

    @app.post("/auth/organization")
    def switch_organization(body: OrganizationSwitchIn, request: Request) -> UserOut:
        return user_out(access.switch_organization(token_of(request), body.organization_id, now()))

    @app.post("/organizations", status_code=201)
    def create_organization(body: OrganizationIn, request: Request) -> UserOut:
        return user_out(access.create_organization(token_of(request), body.name, now()))

    @app.put("/organizations/{organization_id}")
    def rename_organization(
        organization_id: int, body: OrganizationIn, request: Request
    ) -> OrganizationOut:
        active = signed_in(request)
        if organization_id != active.organization.id:
            raise HTTPException(403, "forbidden")
        renamed = access.rename_organization(organization_id, body.name, now(), active.username)
        return OrganizationOut(id=renamed.id, name=renamed.name)

    @app.post("/auth/logout", status_code=204)
    def auth_logout(request: Request, response: Response) -> None:
        token = request.cookies.get(COOKIE)
        if token:
            access.logout(token, now())
        response.delete_cookie(COOKIE, path="/")

    @app.put("/auth/password")
    def auth_password(body: PasswordIn, request: Request, response: Response) -> UserOut:
        try:
            token, user = access.change_password(
                token_of(request), body.current_password, body.password, now(), client_of(request)
            )
        except InvalidCredentialsError as error:
            raise HTTPException(401, "sign_in_required") from error
        set_session_cookie(request, response, token)
        return user_out(user)

    @app.get("/auth/sessions")
    def own_sessions(request: Request) -> list[SessionOut]:
        user = signed_in(request)
        return [session_out(session, user) for session in access.sessions_of(user)]

    @app.delete("/auth/sessions", status_code=204)
    def sign_out_everywhere(request: Request, response: Response) -> None:
        access.sign_out_everywhere(signed_in(request), now())
        response.delete_cookie(COOKIE, path="/")

    @app.delete("/auth/sessions/{session_id}", status_code=204)
    def revoke_own_session(session_id: str, request: Request, response: Response) -> None:
        user = signed_in(request)
        access.revoke_session(user, session_id, now())
        if session_id == user.session_id:
            response.delete_cookie(COOKIE, path="/")

    install_access_admin(app, access, now)
