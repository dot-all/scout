from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from scout.ports.tender_repository import TenderRepository
from scout.ports.tender_source import (
    TenderNotFoundError,
    TenderRecordError,
    TenderSource,
    TenderSourceError,
)

ProgressCallback = Callable[[int, int], None]
MAX_CONSECUTIVE_FAILURES = 5


@dataclass(frozen=True)
class IngestResult:
    active: int
    already_known: int
    saved: int
    vanished: int
    failed: int
    refreshed: int = 0


class IngestActiveTenders:
    def __init__(self, source: TenderSource, repository: TenderRepository) -> None:
        self._source = source
        self._repository = repository

    def run(
        self,
        limit: int | None = None,
        on_progress: ProgressCallback | None = None,
        fill_communes: bool = False,
        fill_schedule: bool = False,
        now: datetime | None = None,
        max_consecutive_failures: int = MAX_CONSECUTIVE_FAILURES,
    ) -> IngestResult:
        active = self._source.list_active()
        known = self._repository.known_codes()
        if fill_communes:
            known = known - self._repository.codes_missing_commune()
        pending = [tender.code for tender in active if tender.code not in known]
        new_codes = frozenset(pending)
        if fill_schedule:
            missing = self._repository.codes_missing_schedule(now or datetime.now())
            pending += [
                tender.code
                for tender in active
                if tender.code in missing and tender.code not in new_codes
            ]
        batch = pending if limit is None else pending[:limit]
        saved = refreshed = vanished = failed = consecutive_failures = 0
        for index, code in enumerate(batch, start=1):
            try:
                self._repository.save(self._source.get_detail(code))
                if code in new_codes:
                    saved += 1
                else:
                    refreshed += 1
                consecutive_failures = 0
            except TenderNotFoundError:
                vanished += 1
            except TenderRecordError:
                failed += 1
                consecutive_failures += 1
                if consecutive_failures >= max_consecutive_failures:
                    raise TenderSourceError(
                        f"{consecutive_failures} consecutive records were rejected"
                    ) from None
            if on_progress:
                on_progress(index, len(batch))
        return IngestResult(
            active=len(active),
            already_known=len(active) - len(new_codes),
            saved=saved,
            vanished=vanished,
            failed=failed,
            refreshed=refreshed,
        )
