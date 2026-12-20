from datetime import datetime

from scout.adapters.persistence.sqlite_activity import SqliteActivityLog
from scout.domain.activity import ActivityAction


def test_activity_records_orders_newest_first_and_filters_by_tender() -> None:
    log = SqliteActivityLog()
    t1 = datetime(2026, 12, 20, 10, 0)
    t2 = datetime(2026, 12, 20, 11, 0)

    e1 = log.record(t1, "ana", ActivityAction.FOLLOW_SET, "T-1", "saved")
    e2 = log.record(t2, "luis", ActivityAction.TRACKING_UPDATED, "T-1", "note")
    e3 = log.record(t2, "ana", ActivityAction.PROFILE_UPDATED, "", "keywords")

    recent = log.recent(2)
    assert [e.id for e in recent] == [e3.id, e2.id]
    assert [e.id for e in log.for_tender("T-1")] == [e2.id, e1.id]
    assert log.for_tender("T-2") == []
