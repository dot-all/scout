from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Session:
    user_id: int
    organization_id: int | None
    id: str = ""
    expires_at: datetime | None = None
    created_at: datetime | None = None
    last_seen_at: datetime | None = None
    ip: str = ""
    user_agent: str = ""


class SessionStore(Protocol):
    def create(
        self,
        token_hash: str,
        user_id: int,
        organization_id: int,
        expires_at: datetime,
        created_at: datetime | None = None,
        ip: str = "",
        user_agent: str = "",
    ) -> str: ...

    def get(self, token_hash: str, at: datetime) -> Session | None: ...

    def touch(self, token_hash: str, at: datetime) -> None: ...

    def set_organization(self, token_hash: str, organization_id: int) -> bool: ...

    def for_user(self, user_id: int, organization_id: int | None = None) -> list[Session]: ...

    def delete(self, token_hash: str) -> None: ...

    def delete_by_id(
        self, user_id: int, session_id: str, organization_id: int | None = None
    ) -> bool: ...

    def delete_for_user(self, user_id: int) -> None: ...

    def delete_for_user_in_organization(self, user_id: int, organization_id: int) -> None: ...

    def purge(self, at: datetime, idle_since: datetime | None = None) -> None: ...
