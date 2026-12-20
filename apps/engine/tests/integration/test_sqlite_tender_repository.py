import sqlite3
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem

BUYER = Buyer(
    agency_code="7383", agency_name="Hospital", unit_name="Insumos", region="RM", commune="Santiago"
)


ITEMS = (
    TenderItem(product_code=42271802, category="Equipamiento", name="Nebulizador", quantity=3),
)


def make_detail(code: str = "1-1-LE26", items: tuple[TenderItem, ...] = ()) -> TenderDetail:
    return TenderDetail(
        code=code,
        name="Insumos clinicos",
        description="Compra anual",
        status="Publicada",
        buyer=BUYER,
        currency="CLP",
        estimated_amount=1500000.0,
        published_at=datetime(2026, 12, 1, 16, 18),
        closes_at=datetime(2026, 12, 21, 16, 0),
        items=items,
    )


def test_saved_tender_is_read_back_unchanged() -> None:
    item = TenderItem(
        product_code=42271802, category="Equipamiento", name="Nebulizador", quantity=3
    )
    detail = make_detail(items=(item,))
    repository = SqliteTenderRepository()

    repository.save(detail)

    assert repository.list_all() == [detail]


def test_known_codes_lists_the_saved_tenders() -> None:
    repository = SqliteTenderRepository()
    repository.save(make_detail("1-1-LE26"))
    repository.save(make_detail("2-2-LE26"))

    assert repository.known_codes() == {"1-1-LE26", "2-2-LE26"}


def test_saving_again_replaces_the_tender_and_its_items() -> None:
    old_item = TenderItem(product_code=1, category="A", name="Viejo", quantity=1)
    new_item = TenderItem(product_code=2, category="B", name="Nuevo", quantity=2)
    repository = SqliteTenderRepository()
    repository.save(make_detail(items=(old_item,)))

    repository.save(make_detail(items=(new_item,)))

    stored = repository.list_all()
    assert len(stored) == 1
    assert stored[0].items == (new_item,)


def test_optional_fields_survive_as_none() -> None:
    bare = TenderDetail(
        code="3-3-LE26", name="x", description="", status="Publicada", buyer=BUYER, currency="CLP"
    )
    repository = SqliteTenderRepository()

    repository.save(bare)

    assert repository.list_all() == [bare]


def test_data_persists_in_a_file(tmp_path: Path) -> None:
    path = tmp_path / "scout.db"
    SqliteTenderRepository(path).save(make_detail())

    assert SqliteTenderRepository(path).known_codes() == {"1-1-LE26"}


def test_repository_can_be_read_from_another_thread() -> None:
    repository = SqliteTenderRepository()
    repository.save(make_detail())
    codes: list[frozenset[str]] = []

    worker = threading.Thread(target=lambda: codes.append(repository.known_codes()))
    worker.start()
    worker.join()

    assert codes == [frozenset({"1-1-LE26"})]


def test_commune_is_persisted() -> None:
    repository = SqliteTenderRepository()
    repository.save(make_detail())

    assert repository.list_all()[0].buyer.commune == "Santiago"


def test_database_created_before_communes_is_migrated(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        """
        CREATE TABLE tenders (
            code TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
            status TEXT NOT NULL, currency TEXT NOT NULL, estimated_amount REAL,
            published_at TEXT, closes_at TEXT, agency_code TEXT NOT NULL,
            agency_name TEXT NOT NULL, unit_name TEXT NOT NULL, region TEXT NOT NULL
        );
        INSERT INTO tenders VALUES
            ('1-1-LE26', 'n', 'd', 'Publicada', 'CLP', NULL, NULL, NULL, '1', 'A', 'U', 'RM');
        """
    )
    old.commit()
    old.close()

    repository = SqliteTenderRepository(path)

    assert repository.list_all()[0].buyer.commune == ""
    repository.save(make_detail("2-2-LE26"))
    assert {tender.buyer.commune for tender in repository.list_all()} == {"", "Santiago"}


def test_commune_and_agency_counts_group_the_stored_tenders() -> None:
    repository = SqliteTenderRepository()
    repository.save(make_detail("1-1-LE26"))
    repository.save(make_detail("2-2-LE26"))

    assert repository.commune_counts() == [("Santiago", "RM", 2)]
    assert repository.agency_counts() == [("7383", "Hospital", 2)]


def test_list_open_returns_only_tenders_that_have_not_closed() -> None:
    repository = SqliteTenderRepository()
    for code, closes_at in (
        ("closed", datetime(2026, 12, 1, 10, 0)),
        ("open", datetime(2026, 12, 20, 10, 0)),
        ("undated", None),
    ):
        repository.save(replace(make_detail(code), closes_at=closes_at, items=ITEMS))

    open_now = repository.list_open(datetime(2026, 12, 18, 9, 0))

    assert [tender.code for tender in open_now] == ["undated", "open"]
    assert all(tender.items == ITEMS for tender in open_now)


def test_get_returns_one_tender_with_its_items_or_none() -> None:
    repository = SqliteTenderRepository()
    repository.save(replace(make_detail("a"), items=ITEMS))
    repository.save(make_detail("b"))

    found = repository.get("a")

    assert found is not None and found.items == ITEMS
    assert repository.get("zzz") is None


def test_void_tenders_are_listed_by_closing_window() -> None:
    repository = SqliteTenderRepository()
    for code, status, closes in (
        ("a", "Desierta (o art. 3 ó 9 Ley 19.886)", datetime(2026, 12, 10)),
        ("b", "Revocada", datetime(2026, 12, 15)),
        ("c", "Adjudicada", datetime(2026, 12, 12)),
        ("d", "Revocada", datetime(2026, 9, 1)),
    ):
        repository.save(replace(make_detail(code), status=status, closes_at=closes))

    found = repository.list_void_closed(datetime(2026, 11, 1), datetime(2026, 12, 18))

    assert {tender.code for tender in found} == {"a", "b"}


def test_the_kind_of_a_record_is_stored_and_defaults_to_tender() -> None:
    repository = SqliteTenderRepository()
    repository.save(make_detail("1-1-LE26"))
    repository.save(replace(make_detail("2-1-COT26"), kind="quick_buy"))

    assert repository.get("1-1-LE26").kind == "tender"  # type: ignore[union-attr]
    assert repository.get("2-1-COT26").is_quick_buy  # type: ignore[union-attr]


def test_a_database_without_the_kind_column_is_upgraded(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE tenders (code TEXT PRIMARY KEY, name TEXT NOT NULL,"
        " description TEXT NOT NULL, status TEXT NOT NULL, currency TEXT NOT NULL,"
        " estimated_amount REAL, published_at TEXT,"
        " closes_at TEXT, agency_code TEXT NOT NULL, agency_name TEXT NOT NULL,"
        " unit_name TEXT NOT NULL, region TEXT NOT NULL, commune TEXT NOT NULL DEFAULT '')"
    )
    connection.execute(
        "INSERT INTO tenders VALUES ('1-1-LE26','n','d','Publicada','CLP',NULL,NULL,NULL,"
        "'1','a','u','r','')"
    )
    connection.commit()
    connection.close()

    repository = SqliteTenderRepository(path)

    assert repository.get("1-1-LE26").kind == "tender"  # type: ignore[union-attr]
