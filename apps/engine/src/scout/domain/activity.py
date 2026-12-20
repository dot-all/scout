from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ActivityAction(StrEnum):
    FOLLOW_SET = "follow_set"
    FOLLOW_REMOVED = "follow_removed"
    FOLLOW_ARCHIVED = "follow_archived"
    FOLLOW_UNARCHIVED = "follow_unarchived"
    TRACKING_UPDATED = "tracking_updated"
    PROPOSAL_CREATED = "proposal_created"
    PROPOSAL_APPROVED = "proposal_approved"
    PROPOSAL_REJECTED = "proposal_rejected"
    PROFILE_UPDATED = "profile_updated"


@dataclass(frozen=True)
class ActivityEntry:
    id: int
    at: datetime
    username: str
    action: ActivityAction
    tender_code: str = ""
    detail: str = ""
