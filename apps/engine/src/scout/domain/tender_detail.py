from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Buyer:
    agency_code: str
    agency_name: str
    unit_name: str
    region: str


@dataclass(frozen=True)
class TenderItem:
    product_code: int
    category: str
    name: str
    quantity: float


@dataclass(frozen=True)
class TenderDetail:
    code: str
    name: str
    description: str
    status: str
    buyer: Buyer
    currency: str
    estimated_amount: float | None = None
    published_at: datetime | None = None
    closes_at: datetime | None = None
    items: tuple[TenderItem, ...] = ()
