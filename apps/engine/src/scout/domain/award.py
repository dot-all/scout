from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Award:
    """What one supplier won in one tender, as published by the buyer."""

    tender_code: str
    supplier_code: str
    supplier_name: str
    agency_code: str
    agency_name: str
    amount: float
    currency: str


@dataclass(frozen=True)
class AwardLine:
    """One awarded line of a tender: what was paid per unit of a product."""

    tender_code: str
    supplier_code: str
    product_code: int
    unit: str
    quantity: float
    unit_price: float
    currency: str
    awarded_on: date


@dataclass(frozen=True)
class SupplierTotal:
    supplier_code: str
    supplier_name: str
    amount: float
    tenders: int


@dataclass(frozen=True)
class AgencyTotal:
    agency_code: str
    agency_name: str
    amount: float
    tenders: int
