import time
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

from scout.application.load_open_data import (
    LoadOpenData,
    LoadProblem,
    LoadState,
    LoadStatus,
    LoadStep,
    last_months,
)
from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import TenderDetail
from scout.ports.open_data import (
    ByteProgress,
    MonthFile,
    OpenDataCancelled,
    OpenDataError,
    OpenDataFormatError,
)
from tests.unit.fakes import FakeAwardRepository, FakeRepository, make_detail


class FakeMonth:
    def __init__(self, codes: list[str]) -> None:
        self.codes = codes
        self.closed = False

    def tenders(self) -> Iterator[TenderDetail]:
        return iter(make_detail(code) for code in self.codes)

    def awards(self) -> Iterator[Award]:
        return iter(
            Award(code, "1", "Proveedor", "9", "Organismo", 100.0, "CLP") for code in self.codes
        )

    def award_lines(self) -> Iterator[AwardLine]:
        return iter(())

    def close(self) -> None:
        self.closed = True


class FakeFeed:
    def __init__(self, months: dict[str, FakeMonth | Exception | None]) -> None:
        self.months = months
        self.asked: list[str] = []

    def fetch(
        self, month: str, on_progress: ByteProgress, cancelled: Callable[[], bool]
    ) -> MonthFile | None:
        self.asked.append(month)
        on_progress(50, 100)
        found = self.months.get(month)
        if isinstance(found, Exception):
            raise found
        return found


def loader(feed: FakeFeed, repository: FakeRepository | None = None) -> LoadOpenData:
    return LoadOpenData(
        repository or FakeRepository(),
        FakeAwardRepository(),
        feed,
        lambda path: FakeMonth(["from-file"]),
        lambda: datetime(2026, 12, 23),
    )


def finish(load: LoadOpenData) -> LoadStatus:
    for _ in range(200):
        status = load.status()
        if status.state is not LoadState.RUNNING:
            return status
        time.sleep(0.01)
    raise AssertionError("the load did not finish")


def test_the_last_months_are_listed_newest_first_across_a_year_end() -> None:
    assert last_months(datetime(2026, 2, 10), 4) == ["2026-02", "2026-01", "2025-12", "2025-11"]


def test_each_month_is_downloaded_imported_and_cleaned_up() -> None:
    december, november = FakeMonth(["A"]), FakeMonth(["B", "C"])
    feed = FakeFeed({"2026-12": december, "2026-11": november})
    load = loader(feed)

    load.start_months(2)
    status = finish(load)

    assert status.state is LoadState.DONE and status.percent == 100
    assert (status.tenders, status.awards, status.months_done) == (3, 3, 2)
    assert december.closed and november.closed


def test_a_month_that_is_not_published_is_skipped_and_reported() -> None:
    feed = FakeFeed({"2026-12": FakeMonth(["A"]), "2026-11": None})
    load = loader(feed)

    load.start_months(2)
    status = finish(load)

    assert status.state is LoadState.DONE
    assert status.skipped == ("2026-11",)
    assert status.tenders == 1


def test_a_connection_problem_fails_the_load_and_keeps_what_was_imported() -> None:
    repository = FakeRepository()
    feed = FakeFeed({"2026-12": FakeMonth(["A"]), "2026-11": OpenDataError("offline")})
    load = loader(feed, repository)

    load.start_months(2)
    status = finish(load)

    assert (status.state, status.problem) == (LoadState.FAILED, LoadProblem.OFFLINE)
    assert "A" in repository.saved


def test_a_file_that_is_not_a_tenders_export_fails_with_a_format_problem() -> None:
    load = loader(FakeFeed({"2026-12": OpenDataFormatError("columns")}))

    load.start_months(1)

    assert finish(load).problem is LoadProblem.FORMAT


def test_cancelling_stops_the_load() -> None:
    load = loader(FakeFeed({"2026-12": OpenDataCancelled()}))

    load.start_months(1)

    assert finish(load).state is LoadState.CANCELLED


def test_a_file_chosen_by_the_user_is_imported() -> None:
    repository = FakeRepository()
    load = loader(FakeFeed({}), repository)

    load.start_file(Path("whatever.zip"))
    status = finish(load)

    assert status.state is LoadState.DONE and "from-file" in repository.saved


def test_the_percentage_follows_the_download_inside_a_month() -> None:
    status = LoadStatus(
        state=LoadState.RUNNING,
        step=LoadStep.DOWNLOADING,
        months_done=1,
        months_total=2,
        bytes_done=50,
        bytes_total=100,
    )
    assert status.percent == 71
