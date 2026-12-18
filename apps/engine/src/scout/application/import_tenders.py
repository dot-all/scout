from collections.abc import Iterable
from dataclasses import dataclass

from scout.domain.tender_detail import TenderDetail
from scout.ports.tender_repository import TenderRepository


@dataclass(frozen=True)
class ImportResult:
    read: int
    already_known: int
    saved: int


class ImportTenders:
    def __init__(self, repository: TenderRepository) -> None:
        self._repository = repository

    def run(self, tenders: Iterable[TenderDetail]) -> ImportResult:
        known = self._repository.known_codes()
        read = already_known = saved = 0
        for tender in tenders:
            read += 1
            if tender.code in known:
                already_known += 1
                continue
            self._repository.save(tender)
            saved += 1
        return ImportResult(read=read, already_known=already_known, saved=saved)
