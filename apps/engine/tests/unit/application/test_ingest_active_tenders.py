import pytest

from scout.application.ingest_active_tenders import IngestActiveTenders
from scout.ports.tender_source import TenderSourceError
from tests.unit.fakes import FakeRepository, FakeSource


def test_only_unknown_tenders_are_fetched_and_saved() -> None:
    source = FakeSource(["a", "b", "c"])
    repository = FakeRepository(known=["a"])

    result = IngestActiveTenders(source, repository).run()

    assert source.detail_calls == ["b", "c"]
    assert repository.known_codes() == {"a", "b", "c"}
    assert (result.active, result.already_known, result.saved) == (3, 1, 2)


def test_limit_caps_the_detail_requests() -> None:
    source = FakeSource(["a", "b", "c", "d"])
    repository = FakeRepository()

    result = IngestActiveTenders(source, repository).run(limit=2)

    assert source.detail_calls == ["a", "b"]
    assert result.saved == 2


def test_running_twice_does_not_refetch() -> None:
    source = FakeSource(["a", "b"])
    use_case = IngestActiveTenders(source, FakeRepository())

    use_case.run()
    second = use_case.run()

    assert source.detail_calls == ["a", "b"]
    assert second.saved == 0


def test_tenders_that_vanish_are_counted_and_skipped() -> None:
    source = FakeSource(["a", "b"], missing=["a"])
    repository = FakeRepository()

    result = IngestActiveTenders(source, repository).run()

    assert (result.saved, result.vanished) == (1, 1)
    assert repository.known_codes() == {"b"}


def test_source_failure_aborts_but_keeps_what_was_saved() -> None:
    source = FakeSource(["a", "b", "c"], fail_on="b")
    repository = FakeRepository()

    with pytest.raises(TenderSourceError):
        IngestActiveTenders(source, repository).run()

    assert repository.known_codes() == {"a"}


def test_progress_is_reported_after_each_tender() -> None:
    reports: list[tuple[int, int]] = []

    IngestActiveTenders(FakeSource(["a", "b"]), FakeRepository()).run(
        on_progress=lambda done, total: reports.append((done, total))
    )

    assert reports == [(1, 2), (2, 2)]
