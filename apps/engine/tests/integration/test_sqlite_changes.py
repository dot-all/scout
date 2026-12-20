from dataclasses import replace
from datetime import datetime, timedelta

from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_changes import SqliteChangeLog
from tests.unit.fakes import make_detail


def test_a_second_read_with_a_new_deadline_is_logged(tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(path)
    log = SqliteChangeLog(path)
    tender = make_detail("1-L126", closes_at=datetime(2027, 1, 10))

    repository.save(tender)
    assert log.for_tender("1-L126") == []

    repository.save(tender)
    assert log.for_tender("1-L126") == []

    repository.save(replace(tender, closes_at=datetime(2027, 1, 17)))
    [change] = log.for_tender("1-L126")
    assert change.field == "closing"
    assert change.after.startswith("2027-01-17")
    assert log.since(datetime.now() - timedelta(minutes=1)) == [change]
    assert log.since(datetime.now() + timedelta(minutes=1)) == []


def test_schedule_survives_a_round_trip_and_marks_tenders_without_one(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from scout.domain.tender_detail import Schedule

    repository = SqliteTenderRepository(tmp_path / "scout.db")
    old = make_detail("1-L126", closes_at=datetime(2027, 1, 10))
    new = replace(
        make_detail("2-L126", closes_at=datetime(2027, 1, 10)),
        schedule=Schedule(
            visit_at=datetime(2026, 12, 23, 10), renewable=True, subcontracting=False
        ),
    )
    repository.save(old)
    repository.save(new)

    assert repository.codes_missing_schedule(datetime(2026, 12, 20)) == {"1-L126"}
    stored = repository.get("2-L126")
    assert stored is not None and stored.schedule == new.schedule
