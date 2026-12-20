from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ProposalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Proposal:
    tender_code: str
    proposed_by: str
    proposed_at: datetime
    note: str
    state: ProposalState
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_note: str = ""
