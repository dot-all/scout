from datetime import datetime
from typing import Protocol

from scout.domain.subscription import DigestSubscription


class SubscriptionRepository(Protocol):
    def get(self) -> DigestSubscription | None: ...

    def save(self, subscription: DigestSubscription) -> None: ...

    def mark_sent(self, at: datetime) -> None: ...

    def delete(self) -> None: ...
