from datetime import date

from scout.adapters.persistence.sqlite_documents import SqliteDocumentRepository
from scout.domain.document import Document

DOC = Document(
    "a1",
    "F30-1",
    "tax",
    date(2026, 10, 10),
    date(2027, 1, 10),
    ("tender", "agile"),
    "f30.pdf",
)


def test_a_document_is_read_back_unchanged() -> None:
    repository = SqliteDocumentRepository()

    repository.add(DOC)

    assert repository.get("a1") == DOC


def test_optional_dates_and_channels_may_be_empty() -> None:
    repository = SqliteDocumentRepository()
    bare = Document("b", "Currículum")

    repository.add(bare)

    assert repository.get("b") == bare


def test_update_replaces_the_stored_values() -> None:
    repository = SqliteDocumentRepository()
    repository.add(DOC)

    assert repository.update(Document("a1", "F30-1 nuevo", "tax"))

    assert repository.get("a1") == Document("a1", "F30-1 nuevo", "tax")
    assert not repository.update(Document("missing", "x"))


def test_documents_are_listed_by_name_and_can_be_removed() -> None:
    repository = SqliteDocumentRepository()
    repository.add(Document("1", "zeta"))
    repository.add(Document("2", "Alfa"))

    assert [d.name for d in repository.all()] == ["Alfa", "zeta"]

    repository.remove("1")

    assert [d.id for d in repository.all()] == ["2"]
