from dataclasses import dataclass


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
