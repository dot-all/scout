from collections.abc import Iterable
from dataclasses import dataclass

from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import TenderDetail
from scout.ports.award_repository import AwardRepository
from scout.ports.tender_repository import TenderRepository


@dataclass(frozen=True)
class ImportResult:
    read: int
    already_known: int
    saved: int
    awards: int


class ImportTenders:
    def __init__(self, repository: TenderRepository, awards: AwardRepository) -> None:
        self._repository = repository
        self._awards = awards

    def run(
        self,
        tenders: Iterable[TenderDetail],
        awards: Iterable[Award],
        lines: Iterable[AwardLine] = (),
    ) -> ImportResult:
        known = self._repository.known_codes()
        read = already_known = saved = 0
        for tender in tenders:
            read += 1
            if tender.code in known:
                already_known += 1
                continue
            self._repository.save(tender)
            saved += 1
        stored = list(awards)
        self._awards.replace_awards(stored)
        self._awards.replace_award_lines(list(lines))
        return ImportResult(read=read, already_known=already_known, saved=saved, awards=len(stored))
