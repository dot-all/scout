from collections.abc import Sequence
from typing import Protocol

from scout.domain.agency_profile import AgencyAwardSummary
from scout.domain.award import AgencyTotal, Award, AwardLine, SupplierTotal


class AwardRepository(Protocol):
    def replace_awards(self, awards: Sequence[Award]) -> None:
        """Store the awards, replacing any already stored for the same tenders."""
        ...

    def replace_award_lines(self, lines: Sequence[AwardLine]) -> None:
        """Store the awarded lines, replacing any already stored for the same tenders."""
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

    def agency_summary(
        self,
        agency_code: str,
        rubro_codes: Sequence[str] = (),
        top_limit: int = 5,
    ) -> AgencyAwardSummary | None:
        """Aggregated award metrics and top suppliers for one agency, or None if no awards."""
        ...

    def supplier_name(self, supplier_code: str) -> str | None:
        """Stored name for a supplier if it has at least one award."""
        ...

    def for_suppliers(self, supplier_codes: Sequence[str]) -> Sequence[Award]:
        """All awards won by any of the given suppliers."""
        ...
