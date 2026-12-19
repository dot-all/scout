import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date

from scout.domain.document import Document, expiry_state
from scout.ports.document_repository import DocumentRepository
from scout.ports.file_store import FileStore

UNSAFE = re.compile(r"[^\w.\- ()]+", re.UNICODE)


@dataclass(frozen=True)
class Pack:
    content: bytes
    included: tuple[str, ...]
    skipped: tuple[str, ...]


def entry_name(document: Document, taken: set[str]) -> str:
    base = (
        UNSAFE.sub("_", f"{document.name} - {document.filename}").strip(" .")[:120] or "documento"
    )
    name, counter = base, 1
    while name in taken:
        counter += 1
        stem, dot, extension = base.rpartition(".")
        name = f"{stem} ({counter}).{extension}" if dot else f"{base} ({counter})"
    taken.add(name)
    return name


class BuildPack:
    """Zips the documents usually asked for in one kind of purchase that are ready to send."""

    def __init__(self, documents: DocumentRepository, files: FileStore) -> None:
        self._documents = documents
        self._files = files

    def run(self, channel: str, today: date) -> Pack:
        buffer = io.BytesIO()
        included: list[str] = []
        skipped: list[str] = []
        taken: set[str] = set()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for document in self._documents.all():
                if channel not in document.channels:
                    continue
                content = self._files.read(document.id) if document.has_file else None
                if content is None or expiry_state(document, today)[0] == "expired":
                    skipped.append(document.name)
                    continue
                archive.writestr(entry_name(document, taken), content)
                included.append(document.name)
        return Pack(buffer.getvalue(), tuple(included), tuple(skipped))
