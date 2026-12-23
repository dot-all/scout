import os
from collections.abc import Mapping
from dataclasses import dataclass
from email.utils import formataddr
from pathlib import Path

TICKET_VARIABLE = "MERCADO_PUBLICO_TICKET"
DATABASE_VARIABLE = "SCOUT_DB_PATH"
DEFAULT_DATABASE_PATH = Path("data/scout.db")
DEFAULT_SMTP_PORT = 587


class MissingSettingError(Exception):
    pass


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    username: str | None
    password: str | None
    sender: str
    sender_name: str | None = None

    @property
    def from_header(self) -> str:
        """The From header: `Name <address>` when a display name is set, else the address."""
        return formataddr((self.sender_name, self.sender)) if self.sender_name else self.sender


@dataclass(frozen=True)
class Settings:
    ticket: str | None
    database_path: Path
    smtp: SmtpSettings | None = None

    def require_ticket(self) -> str:
        if not self.ticket:
            raise MissingSettingError(f"{TICKET_VARIABLE} is not set (use the environment or .env)")
        return self.ticket

    def require_smtp(self) -> SmtpSettings:
        if not self.smtp:
            raise MissingSettingError("SMTP_HOST is not set (use the environment or .env)")
        return self.smtp


def find_env_file(start: Path) -> Path | None:
    for directory in (start, *start.parents):
        candidate = directory / ".env"
        if candidate.is_file():
            return candidate
    return None


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        key, separator, value = line.partition("=")
        key = key.strip()
        if separator and key and not key.startswith("#"):
            values[key] = value.strip().strip("\"'")
    return values


def load_smtp_settings(values: Mapping[str, str]) -> SmtpSettings | None:
    host = values.get("SMTP_HOST")
    if not host:
        return None
    username = values.get("SMTP_USER") or None
    sender = values.get("SMTP_FROM") or username
    if not sender:
        raise MissingSettingError("SMTP_FROM or SMTP_USER is required when SMTP_HOST is set")
    return SmtpSettings(
        host=host,
        port=int(values.get("SMTP_PORT") or DEFAULT_SMTP_PORT),
        username=username,
        password=values.get("SMTP_PASSWORD") or None,
        sender=sender,
        sender_name=values.get("SMTP_FROM_NAME") or None,
    )


def load_settings(env: Mapping[str, str] | None = None, start: Path | None = None) -> Settings:
    values = dict(os.environ if env is None else env)
    env_file = find_env_file(start or Path.cwd())
    if env_file:
        values = {**read_env_file(env_file), **values}
    return Settings(
        ticket=values.get(TICKET_VARIABLE) or None,
        database_path=Path(values.get(DATABASE_VARIABLE) or DEFAULT_DATABASE_PATH),
        smtp=load_smtp_settings(values),
    )
