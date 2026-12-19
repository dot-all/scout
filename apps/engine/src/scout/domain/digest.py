from dataclasses import dataclass
from datetime import datetime

from scout.domain.calendar import Deadline
from scout.domain.matching import Match


@dataclass(frozen=True)
class Digest:
    since: datetime
    until: datetime
    new_matches: tuple[Match, ...]
    total_new: int
    deadlines: tuple[Deadline, ...]

    @property
    def is_empty(self) -> bool:
        return not self.new_matches and not self.deadlines
