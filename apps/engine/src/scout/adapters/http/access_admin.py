from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request

from scout.adapters.http.access_models import (
    AddedMemberOut,
    AuditPageOut,
    MemberOut,
    NewUser,
    PasswordResetIn,
    PermissionGroupOut,
    RoleChoice,
    RoleCopyIn,
    RoleIn,
    RoleOut,
    SessionOut,
    TemporaryPasswordOut,
    event_out,
    member_out,
    role_out,
    session_out,
)
from scout.application.manage_access import ManageAccess
from scout.domain.access import PERMISSION_GROUPS, ActiveUser, BuiltinRole
from scout.domain.access_event import AccessAction, AuditQuery

AUDIT_PAGE = 50


def install_access_admin(app: FastAPI, access: ManageAccess, now: Callable[[], datetime]) -> None:
    members = access.members
    roles = access.roles

    def actor(request: Request) -> ActiveUser:
        user: ActiveUser = request.state.user
        return user

    def chosen_role(user: ActiveUser, choice: RoleChoice, fallback: BuiltinRole | None) -> int:
        if choice.role_id is not None:
            return choice.role_id
        template = choice.role or fallback
        if template is None:
            raise HTTPException(422, "role_required")
        return roles.builtin(user, template).id

    @app.get("/users")
    def list_users(request: Request) -> list[MemberOut]:
        return [member_out(user) for user in members.roster(actor(request))]

    @app.post("/users", status_code=201)
    def add_user(body: NewUser, request: Request) -> AddedMemberOut:
        user = actor(request)
        added = members.add(
            user,
            body.username,
            chosen_role(user, body, BuiltinRole.ANALYST),
            now(),
            password=body.password,
        )
        return AddedMemberOut(
            **member_out(added.user).model_dump(), temporary_password=added.temporary_password
        )

    @app.put("/users/{user_id}")
    def change_role(user_id: int, body: RoleChoice, request: Request) -> MemberOut:
        user = actor(request)
        return member_out(members.change_role(user, user_id, chosen_role(user, body, None), now()))

    @app.put("/users/{user_id}/password")
    def reset_password(
        user_id: int, request: Request, body: PasswordResetIn | None = None
    ) -> TemporaryPasswordOut:
        chosen = body.password if body is not None else None
        secret = members.reset_password(actor(request), user_id, now(), password=chosen)
        return TemporaryPasswordOut(temporary_password=None if chosen else secret)

    @app.post("/users/{user_id}/deactivate", status_code=204)
    def deactivate_user(user_id: int, request: Request) -> None:
        members.deactivate(actor(request), user_id, now())

    @app.post("/users/{user_id}/reactivate", status_code=204)
    def reactivate_user(user_id: int, request: Request) -> None:
        members.reactivate(actor(request), user_id, now())

    @app.delete("/users/{user_id}", status_code=204)
    def remove_user(user_id: int, request: Request) -> None:
        members.remove(actor(request), user_id, now())

    @app.get("/users/{user_id}/sessions")
    def user_sessions(user_id: int, request: Request) -> list[SessionOut]:
        user = actor(request)
        return [session_out(session, user) for session in members.sessions(user, user_id)]

    @app.delete("/users/{user_id}/sessions", status_code=204)
    def revoke_user_sessions(user_id: int, request: Request) -> None:
        members.revoke_session(actor(request), user_id, None, now())

    @app.delete("/users/{user_id}/sessions/{session_id}", status_code=204)
    def revoke_user_session(user_id: int, session_id: str, request: Request) -> None:
        members.revoke_session(actor(request), user_id, session_id, now())

    @app.get("/roles")
    def list_roles(request: Request) -> list[RoleOut]:
        return [role_out(item.role, item.members) for item in roles.summaries(actor(request))]

    @app.get("/roles/catalogue")
    def permission_catalogue() -> list[PermissionGroupOut]:
        return [
            PermissionGroupOut(group=group, permissions=list(permissions))
            for group, permissions in PERMISSION_GROUPS
        ]

    @app.post("/roles", status_code=201)
    def create_role(body: RoleIn, request: Request) -> RoleOut:
        role = roles.create(
            actor(request), body.name, body.description, set(body.permissions), now()
        )
        return role_out(role)

    @app.put("/roles/{role_id}")
    def update_role(role_id: int, body: RoleIn, request: Request) -> RoleOut:
        role = roles.update(
            actor(request), role_id, body.name, body.description, set(body.permissions), now()
        )
        return role_out(role)

    @app.post("/roles/{role_id}/duplicate", status_code=201)
    def duplicate_role(role_id: int, body: RoleCopyIn, request: Request) -> RoleOut:
        return role_out(roles.duplicate(actor(request), role_id, body.name, now()))

    @app.delete("/roles/{role_id}", status_code=204)
    def delete_role(
        role_id: int, request: Request, reassign_to: Annotated[int | None, Query()] = None
    ) -> None:
        roles.delete(actor(request), role_id, reassign_to, now())

    @app.get("/audit")
    def audit_log(
        request: Request,
        action: AccessAction | None = None,
        actor_name: Annotated[str, Query(alias="actor", max_length=40)] = "",
        target: Annotated[str, Query(max_length=40)] = "",
        page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    ) -> AuditPageOut:
        result = access.audit(
            actor(request),
            AuditQuery(
                action=action,
                actor=actor_name.strip(),
                target=target.strip(),
                limit=AUDIT_PAGE,
                offset=(page - 1) * AUDIT_PAGE,
            ),
        )
        return AuditPageOut(
            events=[event_out(event) for event in result.events],
            total=result.total,
            page=page,
            per_page=AUDIT_PAGE,
        )
