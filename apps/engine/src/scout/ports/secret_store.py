from typing import Protocol


class SecretStoreError(Exception):
    pass


class SecretStore(Protocol):
    @property
    def kind(self) -> str: ...

    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None: ...

    def delete(self, name: str) -> None: ...
