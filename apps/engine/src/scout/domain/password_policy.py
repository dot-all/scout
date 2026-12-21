import secrets
from enum import StrEnum

PASSWORD_MIN = 10
PASSWORD_MAX = 200
TEMPORARY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
TEMPORARY_GROUPS = 4
TEMPORARY_GROUP_LENGTH = 4

COMMON_PASSWORDS = frozenset(
    {
        "0000000000",
        "0123456789",
        "0987654321",
        "1111111111",
        "1234567890",
        "12345678910",
        "123456789a",
        "1q2w3e4r5t",
        "1qaz2wsx3edc",
        "aaaaaaaaaa",
        "abcdefghij",
        "abc1234567",
        "admin12345",
        "administrador",
        "administrator",
        "bienvenido",
        "bienvenido1",
        "changeme123",
        "chile12345",
        "contrasena",
        "contrasena1",
        "contrasena123",
        "contraseña",
        "contraseña1",
        "contraseña123",
        "iloveyou12",
        "letmein123",
        "licitaciones",
        "mercadopublico",
        "passw0rd123",
        "password12",
        "password123",
        "password1234",
        "qwerty1234",
        "qwerty12345",
        "qwertyuiop",
        "santiago123",
        "scout12345",
        "scoutscout",
        "superman123",
        "teamscout1",
        "welcome123",
        "zxcvbnm123",
    }
)


class PasswordProblem(StrEnum):
    TOO_SHORT = "password_too_short"
    TOO_LONG = "password_too_long"
    TOO_COMMON = "password_too_common"
    MATCHES_USERNAME = "password_matches_username"


def password_problem(password: str, username: str = "") -> PasswordProblem | None:
    if len(password) < PASSWORD_MIN:
        return PasswordProblem.TOO_SHORT
    if len(password) > PASSWORD_MAX:
        return PasswordProblem.TOO_LONG
    folded = password.strip().casefold()
    if folded in COMMON_PASSWORDS or len(set(folded)) <= 2:
        return PasswordProblem.TOO_COMMON
    name = username.strip().casefold()
    if name and (folded == name or folded.replace(" ", "") == name):
        return PasswordProblem.MATCHES_USERNAME
    return None


def is_valid_password(password: str, username: str = "") -> bool:
    return password_problem(password, username) is None


def temporary_password() -> str:
    return "-".join(
        "".join(secrets.choice(TEMPORARY_ALPHABET) for _ in range(TEMPORARY_GROUP_LENGTH))
        for _ in range(TEMPORARY_GROUPS)
    )
