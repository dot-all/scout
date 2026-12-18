from collections.abc import Sequence
from typing import Protocol

from scout.domain.award import AgencyTotal, Award, SupplierTotal


class AwardRepository(Protocol):
    def replace_awards(self, awards: Sequence[Award]) -> None:
        """Store the awards, replacing any already stored for the same tenders."""
        ...

    def for_tender(self, tender_code: str) -> Sequence[Award]: ...

    def top_suppliers(self, agency_code: str, limit: int) -> Sequence[SupplierTotal]:
        """Suppliers that won the most from an agency, by amount awarded in pesos."""
        ...

    def top_agencies(self, supplier_code: str, limit: int) -> Sequence[AgencyTotal]:
        """Agencies that awarded the most to a supplier, by amount awarded in pesos."""
        ...

    def find_suppliers(self, query: str, limit: int) -> Sequence[SupplierTotal]:
        """Suppliers whose name contains every word of the query, biggest first."""
        ...
