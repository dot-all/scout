import json
import sqlite3
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from scout.domain.profile import Profile
from scout.domain.subscription import DigestSubscription

SCHEMA = """
CREATE TABLE IF NOT EXISTS digest_subscription (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    email TEXT NOT NULL,
    profile TEXT NOT NULL,
    last_sent_at TEXT
);
"""


class SqliteSubscriptionRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def get(self) -> DigestSubscription | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT email, profile, last_sent_at FROM digest_subscription"
            ).fetchone()
        if row is None:
            return None
        email, profile, last_sent = row
        data = json.loads(profile)
        return DigestSubscription(
            email,
            Profile(
                keywords=tuple(data["keywords"]),
                regions=tuple(data["regions"]),
                segments=tuple(data["segments"]),
                min_amount=data["min_amount"],
                max_amount=data["max_amount"],
                exclude_keywords=tuple(data["exclude_keywords"]),
                region_codes=tuple(data["region_codes"]),
                communes=tuple(data["communes"]),
                agency_codes=tuple(data["agency_codes"]),
                rubro_codes=tuple(data["rubro_codes"]),
            ),
            datetime.fromisoformat(last_sent) if last_sent else None,
        )

    def save(self, subscription: DigestSubscription) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO digest_subscription (id, email, profile, last_sent_at) "
                "VALUES (1, ?, ?, NULL) ON CONFLICT(id) DO UPDATE SET "
                "email = excluded.email, profile = excluded.profile",
                (subscription.email, json.dumps(asdict(subscription.profile))),
            )

    def mark_sent(self, at: datetime) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE digest_subscription SET last_sent_at = ?", (at.isoformat(),)
            )

    def delete(self) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM digest_subscription")
