from collections.abc import Callable
from dataclasses import dataclass

from scout.ports.tender_repository import TenderRepository
from scout.ports.tender_source import TenderNotFoundError, TenderSource

ProgressCallback = Callable[[int, int], None]


@dataclass(frozen=True)
class IngestResult:
    active: int
    already_known: int
    saved: int
    vanished: int


class IngestActiveTenders:
    def __init__(self, source: TenderSource, repository: TenderRepository) -> None:
        self._source = source
        self._repository = repository

    def run(
        self, limit: int | None = None, on_progress: ProgressCallback | None = None
    ) -> IngestResult:
        active = self._source.list_active()
        known = self._repository.known_codes()
        pending = [tender.code for tender in active if tender.code not in known]
        batch = pending if limit is None else pending[:limit]
        saved = vanished = 0
        for index, code in enumerate(batch, start=1):
            try:
                self._repository.save(self._source.get_detail(code))
                saved += 1
            except TenderNotFoundError:
                vanished += 1
            if on_progress:
                on_progress(index, len(batch))
        return IngestResult(
            active=len(active),
            already_known=len(active) - len(pending),
            saved=saved,
            vanished=vanished,
        )
