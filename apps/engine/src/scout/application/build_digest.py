from datetime import datetime, timedelta

from scout.application.find_matching_tenders import FindMatchingTenders
from scout.domain.calendar import Deadline
from scout.domain.digest import Digest
from scout.domain.follow import FollowStatus
from scout.domain.profile import Profile
from scout.ports.follow_repository import FollowRepository
from scout.ports.tender_repository import TenderRepository

DIGEST_DAYS = 7
DIGEST_MAX_ITEMS = 8
OPEN_STEPS = {FollowStatus.SAVED, FollowStatus.PENDING, FollowStatus.APPLIED}


class BuildDigest:
    """The week in one look: the best tenders published since last week and what closes next."""

    def __init__(
        self,
        finder: FindMatchingTenders,
        repository: TenderRepository,
        follows: FollowRepository,
    ) -> None:
        self._finder = finder
        self._repository = repository
        self._follows = follows

    def run(
        self,
        profile: Profile,
        at: datetime,
        days: int = DIGEST_DAYS,
        max_items: int = DIGEST_MAX_ITEMS,
    ) -> Digest:
        since = at - timedelta(days=days)
        until = at + timedelta(days=days)
        followed = {f.tender_code: f.status for f in self._follows.all()}
        new = [
            found
            for found in self._finder.run(profile, open_at=at)
            if found.tender.published_at is not None
            and found.tender.published_at >= since
            and followed.get(found.tender.code) != FollowStatus.DISCARDED
        ]
        deadlines = []
        for code, status in followed.items():
            tender = self._repository.get(code) if status in OPEN_STEPS else None
            if tender and tender.closes_at and at <= tender.closes_at <= until:
                deadlines.append(
                    Deadline(tender.code, tender.name, tender.buyer.agency_name, tender.closes_at)
                )
        deadlines.sort(key=lambda deadline: deadline.closes_at)
        return Digest(since, until, tuple(new[:max_items]), len(new), tuple(deadlines))
