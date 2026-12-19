from collections.abc import Sequence
from typing import Protocol

from scout.domain.document import Document


class DocumentRepository(Protocol):
    def add(self, document: Document) -> None: ...

    def update(self, document: Document) -> bool:
        """Replace the stored one; False when it does not exist."""
        ...

    def get(self, document_id: str) -> Document | None: ...

    def remove(self, document_id: str) -> None: ...

    def all(self) -> Sequence[Document]: ...
