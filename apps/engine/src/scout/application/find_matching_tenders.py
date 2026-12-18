from scout.domain.matching import Match, find_matches
from scout.domain.profile import Profile
from scout.ports.tender_repository import TenderRepository


class FindMatchingTenders:
    def __init__(self, repository: TenderRepository) -> None:
        self._repository = repository

    def run(self, profile: Profile) -> list[Match]:
        return find_matches(profile, self._repository.list_all())
