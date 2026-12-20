from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from scout.domain.tender_detail import TenderDetail


class TenderRepository(Protocol):
    def known_codes(self) -> frozenset[str]: ...

    def save(self, detail: TenderDetail) -> None: ...

    def get(self, code: str) -> TenderDetail | None: ...

    def list_all(self) -> Sequence[TenderDetail]: ...

    def list_open(self, at: datetime) -> Sequence[TenderDetail]:
        """Tenders that close at or after the given moment, or have no closing date."""
        ...

    def list_void_closed(self, since: datetime, until: datetime) -> Sequence[TenderDetail]:
        """Tenders deserted or revoked that closed in [since, until)."""
        ...

    def codes_missing_schedule(self, at: datetime) -> frozenset[str]:
        """Open tenders stored before their schedule was read."""
        ...

    def codes_missing_commune(self) -> frozenset[str]: ...

    def commune_counts(self) -> Sequence[tuple[str, str, int]]:
        """(commune, region, tenders) for every commune with stored tenders."""
        ...

    def agency_counts(self) -> Sequence[tuple[str, str, int]]:
        """(agency code, agency name, tenders) for every agency with stored tenders."""
        ...
