from dataclasses import dataclass
from datetime import datetime

from scout.domain.regions import find_region


@dataclass(frozen=True)
class Buyer:
    agency_code: str
    agency_name: str
    unit_name: str
    region: str
    commune: str = ""

    @property
    def region_code(self) -> str | None:
        found = find_region(self.region)
        return found.code if found else None


@dataclass(frozen=True)
class TenderItem:
    product_code: int
    category: str
    name: str
    quantity: float


@dataclass(frozen=True)
class Schedule:
    """Dates the buyer publishes besides opening and closing, and two contract conditions."""

    visit_at: datetime | None = None
    visit_address: str = ""
    questions_until: datetime | None = None
    answers_at: datetime | None = None
    technical_opening_at: datetime | None = None
    economic_opening_at: datetime | None = None
    estimated_award_at: datetime | None = None
    renewable: bool | None = None
    subcontracting: bool | None = None


TENDER = "tender"
QUICK_BUY = "quick_buy"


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
    kind: str = TENDER
    schedule: Schedule | None = None

    @property
    def is_quick_buy(self) -> bool:
        return self.kind == QUICK_BUY
