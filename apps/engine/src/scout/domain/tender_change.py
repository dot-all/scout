from dataclasses import dataclass
from datetime import datetime

from scout.domain.tender_detail import TenderDetail

CLOSING = "closing"
STATUS = "status"
AMOUNT = "amount"


@dataclass(frozen=True)
class TenderChange:
    tender_code: str
    field: str
    before: str
    after: str
    seen_at: datetime


def _closing(tender: TenderDetail) -> str:
    return tender.closes_at.isoformat() if tender.closes_at else ""


def _amount(tender: TenderDetail) -> str:
    return "" if tender.estimated_amount is None else f"{tender.estimated_amount:g}"


def detect_changes(before: TenderDetail, after: TenderDetail, at: datetime) -> list[TenderChange]:
    """What a buyer edited between two reads of the same tender."""
    pairs = (
        (CLOSING, _closing(before), _closing(after)),
        (STATUS, before.status, after.status),
        (AMOUNT, _amount(before), _amount(after)),
    )
    return [
        TenderChange(after.code, field, old, new, at) for field, old, new in pairs if old != new
    ]
