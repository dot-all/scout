from pathlib import Path

from scout.adapters.secrets.file_store import EncryptedFileStore
from scout.adapters.secrets.keychain_store import KeychainStore, keychain_available
from scout.ports.secret_store import SecretStore


def open_secret_store(directory: Path) -> SecretStore:
    if keychain_available():
        return KeychainStore()
    return EncryptedFileStore(directory)
