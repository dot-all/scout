import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from scout.ports.secret_store import SecretStoreError

SERVICE = "scout"


class KeychainStore:
    kind = "keychain"

    def get(self, name: str) -> str | None:
        try:
            return keyring.get_password(SERVICE, name)
        except KeyringError as error:
            raise SecretStoreError("the system keychain is not available") from error

    def set(self, name: str, value: str) -> None:
        try:
            keyring.set_password(SERVICE, name, value)
        except KeyringError as error:
            raise SecretStoreError("the system keychain is not available") from error

    def delete(self, name: str) -> None:
        try:
            keyring.delete_password(SERVICE, name)
        except PasswordDeleteError:
            return
        except KeyringError as error:
            raise SecretStoreError("the system keychain is not available") from error


def keychain_available() -> bool:
    from keyring.backends import fail

    backend = keyring.get_keyring()
    return not isinstance(backend, fail.Keyring) and backend.priority > 0
