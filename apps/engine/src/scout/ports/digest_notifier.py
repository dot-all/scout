from typing import Protocol

from scout.domain.digest import Digest


class DigestNotifier(Protocol):
    def send(self, recipient: str, digest: Digest) -> None: ...
