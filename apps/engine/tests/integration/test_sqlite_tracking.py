from datetime import datetime

from scout.adapters.persistence.sqlite_tracking import SqliteTrackingRepository
from scout.domain.tracking import ChecklistItem, Tracking

NOW = datetime(2026, 12, 18, 10, 0)


def test_notes_and_checklist_are_read_back_unchanged() -> None:
    repository = SqliteTrackingRepository()
    stored = Tracking(
        "a", "Pedir certificado", (ChecklistItem("F30", True), ChecklistItem("Garantía"))
    )

    repository.save(stored, NOW)

    assert repository.get("a") == stored
    assert repository.all() == [stored]


def test_unknown_tender_has_an_empty_tracking() -> None:
    assert SqliteTrackingRepository().get("zzz") == Tracking("zzz")


def test_saving_an_empty_tracking_removes_it() -> None:
    repository = SqliteTrackingRepository()
    repository.save(Tracking("a", "algo"), NOW)

    repository.save(Tracking("a"), NOW)

    assert repository.all() == []
