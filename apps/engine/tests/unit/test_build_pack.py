import io
import zipfile
from datetime import date

from scout.application.build_pack import BuildPack, entry_name
from scout.domain.document import Document
from tests.unit.fakes import FakeDocumentRepository, FakeFileStore

TODAY = date(2026, 12, 19)


def build() -> tuple[BuildPack, FakeDocumentRepository, FakeFileStore]:
    documents = FakeDocumentRepository()
    files = FakeFileStore()
    return BuildPack(documents, files), documents, files


def add(
    documents: FakeDocumentRepository,
    files: FakeFileStore,
    identifier: str,
    name: str,
    channels: tuple[str, ...],
    expires: date | None = None,
    stored: bool = True,
) -> None:
    documents.add(Document(identifier, name, "tax", None, expires, channels, f"{identifier}.pdf"))
    if stored:
        files.save(identifier, f"content {identifier}".encode())


def names(content: bytes) -> list[str]:
    return sorted(zipfile.ZipFile(io.BytesIO(content)).namelist())


def test_the_pack_has_the_ready_documents_of_that_kind_only() -> None:
    pack, documents, files = build()
    add(documents, files, "a", "F30-1", ("tender", "agile"))
    add(documents, files, "b", "Declaración", ("direct",))

    result = pack.run("tender", TODAY)

    assert result.included == ("F30-1",)
    assert names(result.content) == ["F30-1 - a.pdf"]


def test_expired_and_missing_files_are_skipped_but_reported() -> None:
    pack, documents, files = build()
    add(documents, files, "a", "Vencido", ("tender",), expires=date(2026, 12, 1))
    add(documents, files, "b", "Sin archivo", ("tender",), stored=False)
    add(documents, files, "c", "Listo", ("tender",), expires=date(2026, 12, 19))

    result = pack.run("tender", TODAY)

    assert result.included == ("Listo",)
    assert set(result.skipped) == {"Vencido", "Sin archivo"}


def test_entry_names_are_safe_and_unique() -> None:
    taken: set[str] = set()
    tricky = Document("a", "../etc/passwd", filename="x.pdf")

    first = entry_name(tricky, taken)
    second = entry_name(tricky, taken)

    assert "/" not in first
    assert first != second
    assert second.endswith(".pdf")
