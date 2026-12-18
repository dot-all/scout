from dataclasses import replace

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


def test_rejected_records_are_skipped_and_counted() -> None:
    source = FakeSource(["a", "bad", "c"], rejected=["bad"])
    repository = FakeRepository()

    result = IngestActiveTenders(source, repository).run()

    assert (result.saved, result.failed) == (2, 1)
    assert repository.known_codes() == {"a", "c"}


def test_a_success_resets_the_consecutive_failure_count() -> None:
    codes = ["x1", "x2", "x3", "x4", "ok", "x5", "x6", "x7", "x8"]
    rejected = [code for code in codes if code.startswith("x")]

    result = IngestActiveTenders(FakeSource(codes, rejected=rejected), FakeRepository()).run()

    assert (result.saved, result.failed) == (1, 8)


def test_many_consecutive_rejections_abort_the_run() -> None:
    codes = [f"x{index}" for index in range(10)]
    source = FakeSource(codes, rejected=codes)

    with pytest.raises(TenderSourceError, match="consecutive"):
        IngestActiveTenders(source, FakeRepository()).run()

    assert len(source.detail_calls) == 5


def test_fill_communes_refetches_stored_tenders_without_one() -> None:
    source = FakeSource(["a", "b"])
    repository = FakeRepository(known=["a", "b"])
    with_commune = replace(
        repository.saved["a"], buyer=replace(repository.saved["a"].buyer, commune="Talca")
    )
    repository.save(with_commune)

    IngestActiveTenders(source, repository).run(fill_communes=True)

    assert source.detail_calls == ["b"]


def test_without_the_flag_stored_tenders_are_never_refetched() -> None:
    source = FakeSource(["a"])
    repository = FakeRepository(known=["a"])

    IngestActiveTenders(source, repository).run()

    assert source.detail_calls == []
