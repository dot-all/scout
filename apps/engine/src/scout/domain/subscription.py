from dataclasses import dataclass
from datetime import datetime, timedelta

from scout.domain.profile import Profile

DIGEST_INTERVAL = timedelta(days=7)


@dataclass(frozen=True)
class DigestSubscription:
    email: str
    profile: Profile
    last_sent_at: datetime | None = None

    def is_due(self, at: datetime) -> bool:
        return self.last_sent_at is None or at - self.last_sent_at >= DIGEST_INTERVAL
