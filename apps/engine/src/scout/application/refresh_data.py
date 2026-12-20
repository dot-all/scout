import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from scout.application.ingest_active_tenders import IngestActiveTenders
from scout.application.ingest_quick_buys import IngestQuickBuys
from scout.ports.quick_buy_source import QuickBuySource
from scout.ports.refresh_log import RefreshLog
from scout.ports.tender_repository import TenderRepository
from scout.ports.tender_source import DailyLimitError, TenderSource, TenderSourceError

MAX_NEW_TENDERS = 500
TOLERATED_REJECTIONS = 40


class RefreshState(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class RefreshStep(StrEnum):
    TENDERS = "tenders"
    QUICK_BUYS = "quick_buys"


class RefreshProblem(StrEnum):
    NO_TICKET = "no_ticket"
    DAILY_LIMIT = "daily_limit"
    SOURCE = "source"


@dataclass(frozen=True)
class RefreshStatus:
    state: RefreshState = RefreshState.IDLE
    step: RefreshStep | None = None
    done: int = 0
    total: int = 0
    saved_tenders: int = 0
    pending_tenders: int = 0
    open_quick_buys: int = 0
    problem: RefreshProblem | None = None
    finished_at: datetime | None = None


class RefreshData:
    """Brings the tenders and the quick buys up to date from the public API."""

    def __init__(
        self,
        repository: TenderRepository,
        log: RefreshLog,
        ticket: Callable[[], str | None],
        tender_source: Callable[[str], TenderSource],
        quick_buy_source: Callable[[str], QuickBuySource],
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._repository = repository
        self._log = log
        self._ticket = ticket
        self._tender_source = tender_source
        self._quick_buy_source = quick_buy_source
        self._now = now
        self._lock = threading.Lock()
        self._status = RefreshStatus()

    def status(self) -> RefreshStatus:
        with self._lock:
            status = self._status
        if status.state is RefreshState.IDLE:
            return replace(status, finished_at=self._log.last())
        return status

    def start(self) -> RefreshStatus:
        with self._lock:
            if self._status.state is RefreshState.RUNNING:
                return self._status
            self._status = RefreshStatus(state=RefreshState.RUNNING, step=RefreshStep.TENDERS)
            started = self._status
        threading.Thread(target=self.run, daemon=True).start()
        return started

    def run(self) -> RefreshStatus:
        ticket = self._ticket()
        if not ticket:
            return self._finish(RefreshState.FAILED, RefreshProblem.NO_TICKET)
        self._update(state=RefreshState.RUNNING, step=RefreshStep.TENDERS, done=0, total=0)
        try:
            tenders = IngestActiveTenders(self._tender_source(ticket), self._repository).run(
                MAX_NEW_TENDERS,
                self._progress,
                fill_schedule=True,
                max_consecutive_failures=TOLERATED_REJECTIONS,
            )
            self._update(
                saved_tenders=tenders.saved,
                pending_tenders=max(tenders.active - tenders.already_known - tenders.saved, 0),
                step=RefreshStep.QUICK_BUYS,
                done=0,
                total=0,
            )
            quick = IngestQuickBuys(self._quick_buy_source(ticket), self._repository).run(
                self._progress
            )
            self._update(open_quick_buys=quick.open)
        except DailyLimitError:
            return self._finish(RefreshState.FAILED, RefreshProblem.DAILY_LIMIT)
        except TenderSourceError:
            return self._finish(RefreshState.FAILED, RefreshProblem.SOURCE)
        return self._finish(RefreshState.DONE, None)

    def _progress(self, done: int, total: int) -> None:
        self._update(done=done, total=total)

    def _update(self, **changes: object) -> None:
        with self._lock:
            self._status = replace(self._status, **changes)  # type: ignore[arg-type]

    def _finish(self, state: RefreshState, problem: RefreshProblem | None) -> RefreshStatus:
        finished = self._now()
        if state is RefreshState.DONE:
            self._log.record(finished)
        self._update(state=state, step=None, problem=problem, finished_at=finished)
        return self.status()
