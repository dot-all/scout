import base64
import hashlib
import hmac
import os

N = 2**14
R = 8
P = 1
SALT_BYTES = 16
KEY_BYTES = 32


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=KEY_BYTES)


class ScryptHasher:
    def hash(self, password: str) -> str:
        salt = os.urandom(SALT_BYTES)
        key = _derive(password, salt, N, R, P)
        return "$".join(
            (
                "scrypt",
                str(N),
                str(R),
                str(P),
                base64.b64encode(salt).decode(),
                base64.b64encode(key).decode(),
            )
        )

    def verify(self, password: str, stored: str) -> bool:
        try:
            scheme, n, r, p, salt, key = stored.split("$")
            if scheme != "scrypt":
                return False
            expected = base64.b64decode(key)
            actual = _derive(password, base64.b64decode(salt), int(n), int(r), int(p))
        except ValueError:
            return False
        return hmac.compare_digest(actual, expected)
