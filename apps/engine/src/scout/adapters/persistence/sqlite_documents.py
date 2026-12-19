import sqlite3
import threading
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from scout.domain.document import Document

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    issued_on TEXT,
    expires_on TEXT,
    channels TEXT NOT NULL,
    filename TEXT NOT NULL
);
"""
COLUMNS = "id, name, category, issued_on, expires_on, channels, filename"


def _to_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _decode(row: tuple[str, str, str, str | None, str | None, str, str]) -> Document:
    identifier, name, category, issued, expires, channels, filename = row
    return Document(
        identifier,
        name,
        category,
        _to_date(issued),
        _to_date(expires),
        tuple(channel for channel in channels.split(",") if channel),
        filename,
    )


def _encode(document: Document) -> tuple[str, str, str, str | None, str | None, str, str]:
    return (
        document.id,
        document.name,
        document.category,
        document.issued_on.isoformat() if document.issued_on else None,
        document.expires_on.isoformat() if document.expires_on else None,
        ",".join(document.channels),
        document.filename,
    )


class SqliteDocumentRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def add(self, document: Document) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                f"INSERT INTO documents ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
                _encode(document),
            )

    def update(self, document: Document) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "UPDATE documents SET name = ?, category = ?, issued_on = ?, expires_on = ?,"
                " channels = ?, filename = ? WHERE id = ?",
                (*_encode(document)[1:], document.id),
            )
        return cursor.rowcount > 0

    def get(self, document_id: str) -> Document | None:
        with self._lock:
            row = self._connection.execute(
                f"SELECT {COLUMNS} FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
        return None if row is None else _decode(row)

    def remove(self, document_id: str) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))

    def all(self) -> Sequence[Document]:
        with self._lock:
            rows = self._connection.execute(
                f"SELECT {COLUMNS} FROM documents ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [_decode(row) for row in rows]
