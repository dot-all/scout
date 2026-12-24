import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from scout.application.import_tenders import ImportTenders
from scout.ports.award_repository import AwardRepository
from scout.ports.open_data import (
    MonthFile,
    OpenDataCancelled,
    OpenDataError,
    OpenDataFeed,
    OpenDataFormatError,
)
from scout.ports.tender_repository import TenderRepository

DOWNLOAD_SHARE = 0.85


class LoadState(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class LoadStep(StrEnum):
    DOWNLOADING = "downloading"
    IMPORTING = "importing"


class LoadProblem(StrEnum):
    OFFLINE = "offline"
    FORMAT = "format"
    BUSY = "busy"


@dataclass(frozen=True)
class LoadStatus:
    state: LoadState = LoadState.IDLE
    step: LoadStep | None = None
    month: str | None = None
    months_done: int = 0
    months_total: int = 0
    bytes_done: int = 0
    bytes_total: int = 0
    tenders: int = 0
    awards: int = 0
    skipped: tuple[str, ...] = ()
    problem: LoadProblem | None = None

    @property
    def percent(self) -> int:
        if self.state is LoadState.DONE:
            return 100
        if not self.months_total:
            return 0
        inside = 0.0
        if self.step is LoadStep.DOWNLOADING and self.bytes_total:
            inside = DOWNLOAD_SHARE * min(self.bytes_done / self.bytes_total, 1.0)
        elif self.step is LoadStep.IMPORTING:
            inside = DOWNLOAD_SHARE
        return min(int((self.months_done + inside) / self.months_total * 100), 99)


def last_months(today: datetime, count: int) -> list[str]:
    """The current month and the ones before it, newest first, as ``2026-11``."""
    year, month = today.year, today.month
    months = []
    for _ in range(count):
        months.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return months


class LoadOpenData:
    """Brings the monthly open-data files of ChileCompra into the local database."""

    def __init__(
        self,
        repository: TenderRepository,
        awards: AwardRepository,
        feed: OpenDataFeed,
        open_file: Callable[[Path], MonthFile],
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._importer = ImportTenders(repository, awards)
        self._feed = feed
        self._open_file = open_file
        self._now = now
        self._lock = threading.Lock()
        self._status = LoadStatus()
        self._cancel = threading.Event()

    def status(self) -> LoadStatus:
        with self._lock:
            return self._status

    def cancel(self) -> None:
        self._cancel.set()

    def start_months(self, count: int) -> LoadStatus:
        months = last_months(self._now(), count)
        return self._start(lambda: self._run_months(months), len(months))

    def start_file(self, path: Path) -> LoadStatus:
        return self._start(lambda: self._run_file(path), 1)

    def _start(self, job: Callable[[], None], total: int) -> LoadStatus:
        with self._lock:
            if self._status.state is LoadState.RUNNING:
                return replace(self._status, problem=LoadProblem.BUSY)
            self._cancel.clear()
            self._status = LoadStatus(state=LoadState.RUNNING, months_total=total)
            started = self._status
        threading.Thread(target=job, daemon=True).start()
        return started

    def _run_months(self, months: list[str]) -> None:
        try:
            for index, month in enumerate(months):
                self._update(month=month, step=LoadStep.DOWNLOADING, bytes_done=0, bytes_total=0)
                month_file = self._feed.fetch(month, self._bytes, self._cancel.is_set)
                if month_file is None:
                    self._skip(month, index + 1)
                    continue
                self._import(month_file, index + 1)
        except OpenDataCancelled:
            self._finish(LoadState.CANCELLED, None)
        except OpenDataError:
            self._finish(LoadState.FAILED, LoadProblem.OFFLINE)
        except OpenDataFormatError:
            self._finish(LoadState.FAILED, LoadProblem.FORMAT)
        else:
            self._finish(LoadState.DONE, None)

    def _run_file(self, path: Path) -> None:
        try:
            self._update(step=LoadStep.IMPORTING)
            self._import(self._open_file(path), 1)
        except OpenDataFormatError:
            self._finish(LoadState.FAILED, LoadProblem.FORMAT)
        else:
            self._finish(LoadState.DONE, None)

    def _import(self, month_file: MonthFile, months_done: int) -> None:
        self._update(step=LoadStep.IMPORTING)
        try:
            result = self._importer.run(
                month_file.tenders(), month_file.awards(), month_file.award_lines()
            )
        finally:
            month_file.close()
        status = self.status()
        self._update(
            months_done=months_done,
            tenders=status.tenders + result.saved,
            awards=status.awards + result.awards,
        )

    def _skip(self, month: str, months_done: int) -> None:
        self._update(months_done=months_done, skipped=(*self.status().skipped, month))

    def _bytes(self, done: int, total: int) -> None:
        self._update(bytes_done=done, bytes_total=total)

    def _update(self, **changes: object) -> None:
        with self._lock:
            self._status = replace(self._status, **changes)  # type: ignore[arg-type]

    def _finish(self, state: LoadState, problem: LoadProblem | None) -> None:
        self._update(state=state, step=None, problem=problem)
