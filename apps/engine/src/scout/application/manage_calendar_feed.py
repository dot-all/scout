import hmac
import secrets

from scout.ports.secret_store import SecretStore

FEED_SECRET = "calendar_feed_token"
TOKEN_BYTES = 24


class ManageCalendarFeed:
    """A secret address for the deadlines calendar, so a calendar app can subscribe to it."""

    def __init__(self, store: SecretStore) -> None:
        self._store = store

    def token(self) -> str | None:
        return self._store.get(FEED_SECRET)

    def create(self) -> str:
        """Creates the address, or replaces it with a new one (the old one stops working)."""
        token = secrets.token_urlsafe(TOKEN_BYTES)
        self._store.set(FEED_SECRET, token)
        return token

    def revoke(self) -> None:
        self._store.delete(FEED_SECRET)

    def accepts(self, candidate: str) -> bool:
        token = self._store.get(FEED_SECRET)
        return token is not None and hmac.compare_digest(token.encode(), candidate.encode())
