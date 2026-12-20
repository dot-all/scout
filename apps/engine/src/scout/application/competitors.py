from dataclasses import dataclass

from scout.domain.competitor import TerritoryHint, Winner, territory_hints, winners_of
from scout.domain.follow import FollowStatus
from scout.ports.award_repository import AwardRepository
from scout.ports.follow_repository import FollowRepository
from scout.ports.watchlist_repository import WatchlistRepository


@dataclass(frozen=True)
class LostTender:
    tender_code: str
    winners: list[Winner]


class TrackCompetitors:
    def __init__(
        self,
        watchlist: WatchlistRepository,
        awards: AwardRepository,
        follows: FollowRepository,
    ) -> None:
        self._watchlist = watchlist
        self._awards = awards
        self._follows = follows

    def _followed_codes(self) -> set[str]:
        return {item.supplier_code for item in self._watchlist.all()}

    def winners(self, tender_code: str) -> list[Winner]:
        return winners_of(self._awards.for_tender(tender_code), self._followed_codes())

    def lost_tenders(self) -> list[LostTender]:
        followed = self._followed_codes()
        lost: list[LostTender] = []
        for follow in self._follows.all():
            if follow.status != FollowStatus.LOST:
                continue
            winners = winners_of(self._awards.for_tender(follow.tender_code), followed)
            if winners:
                lost.append(LostTender(follow.tender_code, winners))
        return lost

    def territory(self, tender_code: str, agency_code: str) -> list[TerritoryHint]:
        followed = self._followed_codes()
        if not followed or self._awards.for_tender(tender_code):
            return []
        return territory_hints(
            self._awards.for_suppliers(sorted(followed)), followed, agency_code, tender_code
        )
