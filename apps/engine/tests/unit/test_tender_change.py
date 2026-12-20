from dataclasses import replace
from datetime import datetime

from scout.domain.tender_change import AMOUNT, CLOSING, STATUS, detect_changes
from tests.unit.fakes import make_detail

AT = datetime(2026, 12, 20, 9, 0)


def test_nothing_changed_means_no_changes() -> None:
    tender = make_detail("1-L126", closes_at=datetime(2027, 1, 10))

    assert detect_changes(tender, tender, AT) == []


def test_an_extended_deadline_and_a_new_status_are_reported() -> None:
    before = make_detail("1-L126", closes_at=datetime(2027, 1, 10))
    after = replace(before, closes_at=datetime(2027, 1, 17), status="Suspendida")

    changes = detect_changes(before, after, AT)

    assert [(c.field, c.before, c.after) for c in changes] == [
        (CLOSING, "2027-01-10T00:00:00", "2027-01-17T00:00:00"),
        (STATUS, "Publicada", "Suspendida"),
    ]


def test_an_amount_that_appears_is_reported() -> None:
    before = make_detail("1-L126")
    after = replace(before, estimated_amount=1500000.0)

    assert [(c.field, c.before, c.after) for c in detect_changes(before, after, AT)] == [
        (AMOUNT, "", "1.5e+06")
    ]
