from collections.abc import Sequence
from datetime import datetime

from scout.application.refresh_data import RefreshData, RefreshProblem, RefreshState
from scout.domain.tender_detail import TenderDetail
from scout.ports.quick_buy_source import PageCallback
from scout.ports.tender_source import DailyLimitError, TenderSourceError
from tests.unit.fakes import FakeRepository, FakeSource, make_detail

MOMENT = datetime(2026, 12, 20, 12, 0)


class FakeLog:
    def __init__(self) -> None:
        self.moment: datetime | None = None

    def last(self) -> datetime | None:
        return self.moment

    def record(self, finished_at: datetime) -> None:
        self.moment = finished_at


class FakeQuickBuys:
    def __init__(self, codes: Sequence[str], error: Exception | None = None) -> None:
        self._codes = codes
        self._error = error

    def list_open(self, on_page: PageCallback | None = None) -> Sequence[TenderDetail]:
        if self._error:
            raise self._error
        if on_page:
            on_page(1, 1)
        return [make_detail(code) for code in self._codes]


def build(
    repository: FakeRepository,
    log: FakeLog,
    ticket: str | None = "t",
    quick: FakeQuickBuys | None = None,
    source: FakeSource | None = None,
) -> RefreshData:
    return RefreshData(
        repository,
        log,
        lambda: ticket,
        lambda _: source or FakeSource(["1-1-LE26", "2-1-LE26"]),
        lambda _: quick or FakeQuickBuys(["3-1-COT26"]),
        lambda: MOMENT,
    )


def test_a_refresh_stores_new_tenders_and_open_quick_buys() -> None:
    repository, log = FakeRepository(["1-1-LE26"]), FakeLog()

    status = build(repository, log).run()

    assert status.state is RefreshState.DONE
    assert (status.saved_tenders, status.open_quick_buys) == (1, 1)
    assert set(repository.saved) == {"1-1-LE26", "2-1-LE26", "3-1-COT26"}
    assert log.moment == MOMENT


def test_without_a_ticket_nothing_runs() -> None:
    repository, log = FakeRepository(), FakeLog()

    status = build(repository, log, ticket=None).run()

    assert (status.state, status.problem) == (RefreshState.FAILED, RefreshProblem.NO_TICKET)
    assert repository.saved == {} and log.moment is None


def test_the_daily_limit_is_reported_apart_from_other_failures() -> None:
    quick = FakeQuickBuys([], DailyLimitError("limit"))
    limited = build(FakeRepository(), FakeLog(), quick=quick).run()
    broken = build(
        FakeRepository(), FakeLog(), quick=FakeQuickBuys([], TenderSourceError("x"))
    ).run()

    assert limited.problem is RefreshProblem.DAILY_LIMIT
    assert broken.problem is RefreshProblem.SOURCE


def test_a_failed_refresh_does_not_move_the_last_update() -> None:
    log = FakeLog()

    build(FakeRepository(), log, quick=FakeQuickBuys([], TenderSourceError("x"))).run()

    assert log.moment is None


def test_the_last_update_is_remembered_when_idle() -> None:
    log = FakeLog()
    log.moment = MOMENT

    assert build(FakeRepository(), log).status().finished_at == MOMENT


def test_a_few_rejected_records_do_not_fail_the_refresh() -> None:
    codes = [f"{n}-1-LE26" for n in range(8)]
    source = FakeSource(codes, rejected=codes[:6])

    status = build(FakeRepository(), FakeLog(), source=source).run()

    assert status.state is RefreshState.DONE
    assert status.saved_tenders == 2
