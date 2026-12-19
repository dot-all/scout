import sqlite3
from datetime import datetime
from pathlib import Path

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


def test_offer_and_loss_reason_are_stored() -> None:
    repository = SqliteTrackingRepository()

    repository.save(Tracking("a", my_offer=950_000.0, loss_reason="price"), NOW)

    stored = repository.get("a")
    assert stored.my_offer == 950_000.0
    assert stored.loss_reason == "price"


def test_a_database_without_the_new_columns_is_upgraded(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE tracking (tender_code TEXT PRIMARY KEY, note TEXT NOT NULL,"
        " checklist TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    old.execute("INSERT INTO tracking VALUES ('a', 'hello', '[]', '2026-01-01')")
    old.commit()
    old.close()

    repository = SqliteTrackingRepository(path)

    assert repository.get("a") == Tracking("a", "hello")
    repository.save(Tracking("a", "hello", my_offer=10.0), NOW)
    assert repository.get("a").my_offer == 10.0
