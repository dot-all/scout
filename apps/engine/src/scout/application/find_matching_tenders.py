from datetime import datetime

from scout.domain.matching import Match, find_matches
from scout.domain.profile import Profile
from scout.ports.tender_repository import TenderRepository


class FindMatchingTenders:
    def __init__(self, repository: TenderRepository) -> None:
        self._repository = repository

    def run(self, profile: Profile, open_at: datetime | None = None) -> list[Match]:
        found = find_matches(profile, self._repository.list_all())
        if open_at is not None:
            found = [m for m in found if not m.tender.closes_at or m.tender.closes_at >= open_at]
        return sorted(found, key=self._rank)

    @staticmethod
    def _rank(found: Match) -> tuple[int, bool, datetime]:
        closes_at = found.tender.closes_at
        return (-found.score, closes_at is None, closes_at or datetime.max)
