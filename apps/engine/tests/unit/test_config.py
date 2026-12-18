from pathlib import Path

import pytest

from scout.config import (
    DEFAULT_DATABASE_PATH,
    MissingSettingError,
    SmtpSettings,
    load_settings,
    read_env_file,
)


def test_reads_key_value_lines_and_skips_comments(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nMERCADO_PUBLICO_TICKET="abc"\nEMPTY\nOTHER = 1\n')

    assert read_env_file(env_file) == {"MERCADO_PUBLICO_TICKET": "abc", "OTHER": "1"}


def test_settings_come_from_an_env_file_found_in_a_parent_directory(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("MERCADO_PUBLICO_TICKET=from-file\n")
    nested = tmp_path / "apps" / "engine"
    nested.mkdir(parents=True)

    settings = load_settings(env={}, start=nested)

    assert settings.ticket == "from-file"
    assert settings.database_path == DEFAULT_DATABASE_PATH


def test_environment_overrides_the_env_file(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("MERCADO_PUBLICO_TICKET=from-file\n")

    settings = load_settings(env={"MERCADO_PUBLICO_TICKET": "from-env"}, start=tmp_path)

    assert settings.ticket == "from-env"


def test_database_path_can_be_configured(tmp_path: Path) -> None:
    settings = load_settings(
        env={"MERCADO_PUBLICO_TICKET": "t", "SCOUT_DB_PATH": "/tmp/x.db"}, start=tmp_path
    )

    assert settings.database_path == Path("/tmp/x.db")


def test_settings_load_without_a_ticket(tmp_path: Path) -> None:
    assert load_settings(env={}, start=tmp_path).ticket is None


def test_requiring_a_missing_ticket_is_an_error(tmp_path: Path) -> None:
    settings = load_settings(env={}, start=tmp_path)

    with pytest.raises(MissingSettingError, match="MERCADO_PUBLICO_TICKET"):
        settings.require_ticket()


def test_smtp_is_disabled_without_a_host(tmp_path: Path) -> None:
    settings = load_settings(env={}, start=tmp_path)

    assert settings.smtp is None
    with pytest.raises(MissingSettingError, match="SMTP_HOST"):
        settings.require_smtp()


def test_smtp_settings_are_read_with_defaults(tmp_path: Path) -> None:
    env = {"SMTP_HOST": "smtp.example.com", "SMTP_USER": "me@example.com", "SMTP_PASSWORD": "pw"}

    settings = load_settings(env=env, start=tmp_path)

    assert settings.smtp == SmtpSettings(
        host="smtp.example.com",
        port=587,
        username="me@example.com",
        password="pw",
        sender="me@example.com",
    )


def test_smtp_sender_can_differ_from_the_login(tmp_path: Path) -> None:
    env = {
        "SMTP_HOST": "h",
        "SMTP_USER": "login",
        "SMTP_FROM": "alerts@example.com",
        "SMTP_PORT": "465",
    }

    smtp = load_settings(env=env, start=tmp_path).require_smtp()

    assert (smtp.sender, smtp.port) == ("alerts@example.com", 465)


def test_smtp_without_any_sender_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(MissingSettingError, match="SMTP_FROM"):
        load_settings(env={"SMTP_HOST": "h"}, start=tmp_path)
