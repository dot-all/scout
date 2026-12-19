from datetime import datetime

from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.ordering import Order, sort_matches
from scout.domain.follow import FollowStatus
from scout.domain.profile import Profile
from scout.domain.tabular import (
    MAX_RADAR_EXPORT_ROWS,
    Language,
    Table,
    radar_table,
    saved_table,
    watchlist_table,
)
from scout.ports.follow_repository import FollowRepository
from scout.ports.tender_repository import TenderRepository
from scout.ports.tracking_repository import TrackingRepository
from scout.ports.watchlist_repository import WatchlistRepository


class ExportData:
    def __init__(
        self,
        tenders: TenderRepository,
        follows: FollowRepository,
        tracking: TrackingRepository,
        watchlist: WatchlistRepository | None = None,
    ) -> None:
        self._tenders = tenders
        self._follows = follows
        self._tracking = tracking
        self._watchlist = watchlist
        self._finder = FindMatchingTenders(tenders)

    def saved(self, lang: Language = "en") -> Table:
        entries = []
        for follow in self._follows.all():
            if follow.status == FollowStatus.DISCARDED:
                continue
            tender = self._tenders.get(follow.tender_code)
            if tender is None:
                continue
            entries.append((follow, tender, self._tracking.get(follow.tender_code)))
        return saved_table(entries, lang)

    def radar(
        self,
        profile: Profile,
        open_at: datetime | None,
        sort: Order = "relevance",
        lang: Language = "en",
    ) -> Table:
        discarded = {
            f.tender_code for f in self._follows.all() if f.status == FollowStatus.DISCARDED
        }
        found = [
            match
            for match in self._finder.run(profile, open_at=open_at)
            if match.tender.code not in discarded
        ]
        ordered = sort_matches(found, sort)
        return radar_table(ordered, limit=MAX_RADAR_EXPORT_ROWS, lang=lang)

    def watchlist(self, lang: Language = "en") -> Table:
        suppliers = self._watchlist.all() if self._watchlist is not None else ()
        return watchlist_table(suppliers, lang)
