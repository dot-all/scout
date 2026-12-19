import stat
from pathlib import Path

import pytest

from scout.adapters.files.local_files import LocalFileStore


def test_a_file_is_stored_privately_and_read_back(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "docs")

    store.save("abc123", b"hello")

    assert store.read("abc123") == b"hello"
    assert stat.S_IMODE((tmp_path / "docs" / "abc123").stat().st_mode) == 0o600


def test_a_missing_file_reads_as_none_and_delete_is_idempotent(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path)

    assert store.read("nope") is None
    store.delete("nope")


def test_names_that_could_escape_the_folder_are_refused(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path)

    for name in ("../secret", "a/b", "", "x" * 65):
        with pytest.raises(ValueError):
            store.save(name, b"x")
