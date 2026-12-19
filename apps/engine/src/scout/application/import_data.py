from collections.abc import Sequence
from datetime import datetime

from scout.domain.follow import FollowStatus
from scout.domain.tabular import (
    FollowImportRow,
    ImportReport,
    SkippedRow,
    WatchlistImportRow,
    parse_follow_status,
)
from scout.domain.tracking import Tracking
from scout.domain.watchlist import MAX_WATCHED_SUPPLIERS
from scout.ports.award_repository import AwardRepository
from scout.ports.follow_repository import FollowRepository
from scout.ports.tender_repository import TenderRepository
from scout.ports.tracking_repository import TrackingRepository
from scout.ports.watchlist_repository import WatchlistRepository


class ImportFollows:
    def __init__(
        self,
        tenders: TenderRepository,
        follows: FollowRepository,
        tracking: TrackingRepository,
    ) -> None:
        self._tenders = tenders
        self._follows = follows
        self._tracking = tracking

    def run(
        self,
        rows: Sequence[FollowImportRow],
        at: datetime,
        apply: bool = False,
    ) -> ImportReport:
        existing = {follow.tender_code for follow in self._follows.all()}
        seen: set[str] = set()
        skipped: list[SkippedRow] = []
        will_add = 0
        will_update = 0

        for item in rows:
            code = item.code.strip()
            if not code:
                skipped.append(SkippedRow(item.row, "missing code"))
                continue
            if code in seen:
                skipped.append(SkippedRow(item.row, "duplicate code"))
                continue
            seen.add(code)
            if self._tenders.get(code) is None:
                skipped.append(SkippedRow(item.row, "unknown tender"))
                continue
            if item.status is None or not item.status.strip():
                status: FollowStatus | None = FollowStatus.SAVED
            else:
                status = parse_follow_status(item.status)
            if status is None:
                skipped.append(SkippedRow(item.row, "invalid status"))
                continue

            if code in existing:
                will_update += 1
            else:
                will_add += 1

            if apply:
                self._follows.set_status(code, status, at)
                note = (item.notes or "").strip()
                if note:
                    current = self._tracking.get(code)
                    updated = Tracking(
                        tender_code=code,
                        note=note,
                        checklist=current.checklist,
                        my_offer=current.my_offer,
                        loss_reason=current.loss_reason,
                    )
                    self._tracking.save(updated, at)

        return ImportReport(
            rows=len(rows),
            will_add=will_add,
            will_update=will_update,
            skipped=tuple(skipped),
        )


class ImportWatchlist:
    def __init__(
        self,
        watchlist: WatchlistRepository,
        awards: AwardRepository,
    ) -> None:
        self._watchlist = watchlist
        self._awards = awards

    def run(
        self,
        rows: Sequence[WatchlistImportRow],
        at: datetime,
        apply: bool = False,
    ) -> ImportReport:
        existing = {item.supplier_code: item for item in self._watchlist.all()}
        seen: set[str] = set()
        skipped: list[SkippedRow] = []
        will_add = 0
        will_update = 0

        for item in rows:
            code = item.supplier_code.strip()
            if not code:
                skipped.append(SkippedRow(item.row, "missing supplier_code"))
                continue
            if code in seen:
                skipped.append(SkippedRow(item.row, "duplicate supplier_code"))
                continue
            seen.add(code)

            provided_name = (item.supplier_name or "").strip()
            if code in existing:
                will_update += 1
                resolved_name = provided_name or existing[code].supplier_name
            else:
                if len(existing) + will_add >= MAX_WATCHED_SUPPLIERS:
                    skipped.append(SkippedRow(item.row, "watchlist limit reached"))
                    continue
                will_add += 1
                resolved_name = provided_name or self._awards.supplier_name(code) or code

            if apply:
                self._watchlist.add(code, resolved_name, at)

        return ImportReport(
            rows=len(rows),
            will_add=will_add,
            will_update=will_update,
            skipped=tuple(skipped),
        )
