from datetime import datetime
from typing import Any, Protocol


class ProfileRepository(Protocol):
    def get(self) -> dict[str, Any]: ...

    def save(self, data: dict[str, Any], at: datetime) -> None: ...
