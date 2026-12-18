import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

TICKET_VARIABLE = "MERCADO_PUBLICO_TICKET"
DATABASE_VARIABLE = "SCOUT_DB_PATH"
DEFAULT_DATABASE_PATH = Path("data/scout.db")


class MissingSettingError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    ticket: str | None
    database_path: Path

    def require_ticket(self) -> str:
        if not self.ticket:
            raise MissingSettingError(f"{TICKET_VARIABLE} is not set (use the environment or .env)")
        return self.ticket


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


def load_settings(env: Mapping[str, str] | None = None, start: Path | None = None) -> Settings:
    values = dict(os.environ if env is None else env)
    env_file = find_env_file(start or Path.cwd())
    if env_file:
        values = {**read_env_file(env_file), **values}
    return Settings(
        ticket=values.get(TICKET_VARIABLE) or None,
        database_path=Path(values.get(DATABASE_VARIABLE) or DEFAULT_DATABASE_PATH),
    )
