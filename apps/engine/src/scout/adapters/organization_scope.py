import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, TypeVar, cast

T = TypeVar("T")


class NoActiveOrganizationError(RuntimeError):
    pass


class _OrganizationProxy[T]:
    def __init__(self, scope: "OrganizationScope", factory: Callable[[int], T]) -> None:
        self._scope = scope
        self._factory = factory
        self._instances: dict[int, T] = {}

    def _current(self) -> T:
        organization_id = self._scope.current()
        with self._scope.creation_lock:
            instance = self._instances.get(organization_id)
            if instance is None:
                instance = self._factory(organization_id)
                self._instances[organization_id] = instance
            return instance

    def __getattr__(self, name: str) -> Any:
        return getattr(self._current(), name)


class OrganizationScope:
    def __init__(self) -> None:
        self.creation_lock = threading.Lock()
        self._current_id: ContextVar[int | None] = ContextVar("scout_organization_id", default=None)

    def current(self) -> int:
        organization_id = self._current_id.get()
        if organization_id is None:
            raise NoActiveOrganizationError("no active organization in context")
        return organization_id

    @contextmanager
    def use(self, organization_id: int) -> Iterator[None]:
        token = self._current_id.set(organization_id)
        try:
            yield
        finally:
            self._current_id.reset(token)

    def bind(self, factory: Callable[[int], T]) -> T:
        return cast(T, _OrganizationProxy(self, factory))
