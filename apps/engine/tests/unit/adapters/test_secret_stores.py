import stat
from pathlib import Path

import keyring
import pytest
from keyring.backend import KeyringBackend

from scout.adapters.secrets.file_store import EncryptedFileStore
from scout.adapters.secrets.keychain_store import KeychainStore
from scout.ports.secret_store import SecretStoreError


def test_file_store_round_trip_and_delete(tmp_path: Path) -> None:
    store = EncryptedFileStore(tmp_path)
    assert store.get("ticket") is None
    store.set("ticket", "abc-123")
    assert EncryptedFileStore(tmp_path).get("ticket") == "abc-123"
    store.delete("ticket")
    assert store.get("ticket") is None


def test_file_store_never_writes_plain_text(tmp_path: Path) -> None:
    EncryptedFileStore(tmp_path).set("ticket", "super-secret-value")
    assert b"super-secret-value" not in (tmp_path / "secrets.enc").read_bytes()


def test_file_store_files_are_private(tmp_path: Path) -> None:
    EncryptedFileStore(tmp_path).set("ticket", "x")
    for name in ("secrets.key", "secrets.enc"):
        assert stat.S_IMODE((tmp_path / name).stat().st_mode) == 0o600


def test_file_store_reports_a_lost_key(tmp_path: Path) -> None:
    EncryptedFileStore(tmp_path).set("ticket", "x")
    (tmp_path / "secrets.key").unlink()
    with pytest.raises(SecretStoreError):
        EncryptedFileStore(tmp_path).get("ticket")


def test_file_store_reports_a_corrupt_file(tmp_path: Path) -> None:
    store = EncryptedFileStore(tmp_path)
    store.set("ticket", "x")
    (tmp_path / "secrets.enc").write_bytes(b"garbage")
    with pytest.raises(SecretStoreError):
        store.get("ticket")


class MemoryKeyring(KeyringBackend):
    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.data.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.data[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self.data.pop((service, username), None)


def test_keychain_store_round_trip() -> None:
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    try:
        store = KeychainStore()
        store.set("ticket", "abc")
        assert store.get("ticket") == "abc"
        store.delete("ticket")
        store.delete("ticket")
        assert store.get("ticket") is None
    finally:
        keyring.set_keyring(previous)
