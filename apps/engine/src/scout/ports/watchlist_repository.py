from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from scout.domain.watchlist import WatchedSupplier


class WatchlistRepository(Protocol):
    def add(self, supplier_code: str, supplier_name: str, added_at: datetime) -> None: ...

    def remove(self, supplier_code: str) -> None: ...

    def all(self) -> Sequence[WatchedSupplier]: ...
