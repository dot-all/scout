from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class FollowStatus(StrEnum):
    SAVED = "saved"
    PENDING = "pending"
    APPLIED = "applied"
    WON = "won"
    LOST = "lost"
    DISCARDED = "discarded"


@dataclass(frozen=True)
class Follow:
    """What the user decided about one tender."""

    tender_code: str
    status: FollowStatus
    updated_at: datetime
    archived: bool | None = None
    """True hides it from the board, False keeps it there, None follows the age rule."""
