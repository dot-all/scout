import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta


class AttemptLimiter:
    def __init__(self, limit: int, window: timedelta) -> None:
        self._limit = limit
        self._window = window
        self._failures: dict[str, deque[datetime]] = defaultdict(deque)
        self._noted: set[str] = set()
        self._lock = threading.Lock()

    def blocked(self, key: str, at: datetime) -> bool:
        if not key:
            return False
        with self._lock:
            attempts = self._failures.get(key)
            if attempts is None:
                return False
            while attempts and at - attempts[0] > self._window:
                attempts.popleft()
            if not attempts:
                del self._failures[key]
                self._noted.discard(key)
                return False
            return len(attempts) >= self._limit

    def fail(self, key: str, at: datetime) -> None:
        if key:
            with self._lock:
                self._failures[key].append(at)

    def first_notice(self, key: str) -> bool:
        with self._lock:
            if key in self._noted:
                return False
            self._noted.add(key)
            return True

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
            self._noted.discard(key)
