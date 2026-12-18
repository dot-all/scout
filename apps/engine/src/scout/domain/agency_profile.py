from collections.abc import Sequence
from dataclasses import dataclass

from scout.domain.award import SupplierTotal

UNSPSC_SEGMENT_MULTIPLIER = 1_000_000
UNSPSC_CLASS_DIVISOR = 100


@dataclass(frozen=True)
class AgencyAwardSummary:
    agency_code: str
    agency_name: str
    awards: int
    total_amount: float
    suppliers: int
    top_suppliers: tuple[SupplierTotal, ...]


@dataclass(frozen=True)
class SupplierShare:
    supplier_code: str
    supplier_name: str
    tenders: int
    amount: float
    share_of_amount: float
    share_of_tenders: float


@dataclass(frozen=True)
class AgencyProfile:
    agency_code: str
    agency_name: str
    awards: int
    total_amount: float
    suppliers: int
    top_suppliers: tuple[SupplierShare, ...]
    top_supplier_share: float


def rubro_product_range(code: str) -> tuple[int, int]:
    """Return the inclusive UNSPSC product_code bounds for a segment or class code."""
    cleaned = code.strip()
    if not cleaned.isdigit() or len(cleaned) not in (2, 8):
        raise ValueError(f"invalid rubro code: {code!r}")
    value = int(cleaned)
    if len(cleaned) == 2:
        low = value * UNSPSC_SEGMENT_MULTIPLIER
        return (low, low + UNSPSC_SEGMENT_MULTIPLIER - 1)
    low = (value // UNSPSC_CLASS_DIVISOR) * UNSPSC_CLASS_DIVISOR
    return (low, low + UNSPSC_CLASS_DIVISOR - 1)


def rubro_product_ranges(codes: Sequence[str]) -> tuple[tuple[int, int], ...]:
    return tuple(rubro_product_range(code) for code in codes)


def build_agency_profile(summary: AgencyAwardSummary) -> AgencyProfile:
    top_suppliers = tuple(
        SupplierShare(
            supplier_code=supplier.supplier_code,
            supplier_name=supplier.supplier_name,
            tenders=supplier.tenders,
            amount=supplier.amount,
            share_of_amount=(
                supplier.amount / summary.total_amount if summary.total_amount > 0 else 0.0
            ),
            share_of_tenders=(supplier.tenders / summary.awards if summary.awards > 0 else 0.0),
        )
        for supplier in summary.top_suppliers
    )
    top_supplier_share = top_suppliers[0].share_of_tenders if top_suppliers else 0.0
    return AgencyProfile(
        agency_code=summary.agency_code,
        agency_name=summary.agency_name,
        awards=summary.awards,
        total_amount=summary.total_amount,
        suppliers=summary.suppliers,
        top_suppliers=top_suppliers,
        top_supplier_share=top_supplier_share,
    )
