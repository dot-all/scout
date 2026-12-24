from collections.abc import Callable, Iterator
from typing import Protocol

from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import TenderDetail

ByteProgress = Callable[[int, int], None]


class OpenDataError(Exception):
    """The monthly file could not be fetched (no connection, server error, not enough room)."""


class OpenDataFormatError(Exception):
    """The file is not a monthly tenders export."""


class OpenDataCancelled(Exception):
    pass


class MonthFile(Protocol):
    def tenders(self) -> Iterator[TenderDetail]: ...

    def awards(self) -> Iterator[Award]: ...

    def award_lines(self) -> Iterator[AwardLine]: ...

    def close(self) -> None:
        """Removes the temporary files."""
        ...


class OpenDataFeed(Protocol):
    def fetch(
        self, month: str, on_progress: ByteProgress, cancelled: Callable[[], bool]
    ) -> MonthFile | None:
        """The file of a month (``2026-11``), or None when it is not published."""
        ...
