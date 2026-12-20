from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Session:
    user_id: int
    organization_id: int | None


class SessionStore(Protocol):
    def create(
        self, token_hash: str, user_id: int, organization_id: int, expires_at: datetime
    ) -> None: ...

    def get(self, token_hash: str, at: datetime) -> Session | None: ...

    def set_organization(self, token_hash: str, organization_id: int) -> bool: ...

    def delete(self, token_hash: str) -> None: ...

    def delete_for_user(self, user_id: int) -> None: ...

    def delete_for_user_in_organization(self, user_id: int, organization_id: int) -> None: ...

    def purge(self, at: datetime) -> None: ...
