from dataclasses import dataclass
from datetime import datetime

MAX_WATCHED_SUPPLIERS = 20


@dataclass(frozen=True)
class WatchedSupplier:
    """One supplier followed to monitor its recent awards."""

    supplier_code: str
    supplier_name: str
    added_at: datetime


@dataclass(frozen=True)
class WatchedAward:
    """One award won by a watched supplier, enriched with tender details."""

    supplier_code: str
    supplier_name: str
    tender_code: str
    tender_name: str
    agency_name: str
    amount: float
    currency: str
    date: datetime | None
