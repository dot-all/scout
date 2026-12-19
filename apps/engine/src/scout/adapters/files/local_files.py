import os
import re
from pathlib import Path

PRIVATE_FILE_MODE = 0o600
PRIVATE_DIRECTORY_MODE = 0o700
SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class LocalFileStore:
    """Keeps files in one private folder; names are opaque ids, never user paths."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def save(self, name: str, content: bytes) -> None:
        path = self._path(name)
        self._directory.mkdir(parents=True, exist_ok=True, mode=PRIVATE_DIRECTORY_MODE)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE_MODE)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
        path.chmod(PRIVATE_FILE_MODE)

    def read(self, name: str) -> bytes | None:
        path = self._path(name)
        return path.read_bytes() if path.is_file() else None

    def delete(self, name: str) -> None:
        self._path(name).unlink(missing_ok=True)

    def _path(self, name: str) -> Path:
        if not SAFE_NAME.match(name):
            raise ValueError("invalid file name")
        return self._directory / name
