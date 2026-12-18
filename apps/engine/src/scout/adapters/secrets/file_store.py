import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from scout.ports.secret_store import SecretStoreError

PRIVATE_FILE_MODE = 0o600


class EncryptedFileStore:
    kind = "file"

    def __init__(self, directory: Path) -> None:
        self._key_path = directory / "secrets.key"
        self._data_path = directory / "secrets.enc"

    def get(self, name: str) -> str | None:
        return self._read().get(name)

    def set(self, name: str, value: str) -> None:
        values = self._read()
        values[name] = value
        self._write(values)

    def delete(self, name: str) -> None:
        values = self._read()
        if values.pop(name, None) is not None:
            self._write(values)

    def _cipher(self, create: bool) -> Fernet | None:
        if self._key_path.exists():
            return Fernet(self._key_path.read_bytes())
        if not create:
            return None
        self._key_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_private(self._key_path, Fernet.generate_key())
        return Fernet(self._key_path.read_bytes())

    def _read(self) -> dict[str, str]:
        if not self._data_path.exists():
            return {}
        cipher = self._cipher(create=False)
        if cipher is None:
            raise SecretStoreError("the encryption key is missing; save the secrets again")
        try:
            data = json.loads(cipher.decrypt(self._data_path.read_bytes()))
        except (InvalidToken, ValueError) as error:
            raise SecretStoreError("the secrets file cannot be decrypted") from error
        return {str(key): str(value) for key, value in data.items()}

    def _write(self, values: dict[str, str]) -> None:
        cipher = self._cipher(create=True)
        assert cipher is not None
        self._write_private(self._data_path, cipher.encrypt(json.dumps(values).encode()))

    @staticmethod
    def _write_private(path: Path, content: bytes) -> None:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE_MODE)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
        path.chmod(PRIVATE_FILE_MODE)
