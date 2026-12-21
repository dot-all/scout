import io
import json
from datetime import datetime
from pathlib import Path

import pytest

from scout import desktop
from scout.cli import build_parser, main
from scout.config import Settings
from scout.desktop import (
    DesktopApi,
    DesktopChoice,
    DesktopSession,
    InvalidServerError,
    SingleInstance,
    free_port,
    load_choice,
    normalize_server_url,
    preferred_port,
    run_self_test,
    save_choice,
    user_data_dir,
)
from tests.unit.team_helpers import PASSWORD, build_access


def test_each_system_gets_its_own_data_folder() -> None:
    home = {"HOME": "/home/ana", "APPDATA": "C:/Users/ana/AppData/Roaming"}

    assert user_data_dir("darwin", home) == Path("/home/ana/Library/Application Support/Scout")
    assert user_data_dir("win32", home) == Path("C:/Users/ana/AppData/Roaming/Scout")
    assert user_data_dir("linux", home) == Path("/home/ana/.local/share/scout")
    assert user_data_dir("linux", {**home, "XDG_DATA_HOME": "/data"}) == Path("/data/scout")


def test_a_second_launch_cannot_take_the_lock() -> None:
    port = free_port()
    first, second = SingleInstance(port), SingleInstance(port)

    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()


def test_the_local_server_keeps_its_port_unless_it_is_taken() -> None:
    port = free_port()

    assert preferred_port(port) == port
    holder = SingleInstance(port)
    assert holder.acquire()
    try:
        fallback = preferred_port(port)
        assert fallback != port
        assert fallback > 0
    finally:
        holder.release()


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("https://scout.example.com/", "https://scout.example.com"),
        ("  scout.example.com ", "https://scout.example.com"),
        ("HTTPS://Scout.Example.com:8443/team/", "https://scout.example.com:8443/team"),
        ("https://scout.example.com/?next=1#top", "https://scout.example.com"),
        ("http://localhost:8000", "http://localhost:8000"),
        ("http://127.0.0.1:8000/", "http://127.0.0.1:8000"),
        ("http://[::1]:8000", "http://[::1]:8000"),
    ],
)
def test_team_server_addresses_are_normalized(address: str, expected: str) -> None:
    assert normalize_server_url(address) == expected


@pytest.mark.parametrize(
    ("address", "reason"),
    [
        ("", "missing"),
        ("https://", "missing"),
        ("https://scout.example.com:notaport", "missing"),
        ("http://scout.example.com", "insecure"),
        ("http://192.168.1.10:8000", "insecure"),
        ("ftp://scout.example.com", "scheme"),
        ("javascript://alert(1)", "scheme"),
        ("https://ana:secret@scout.example.com", "credentials"),
    ],
)
def test_unsafe_or_incomplete_addresses_are_refused(address: str, reason: str) -> None:
    with pytest.raises(InvalidServerError) as caught:
        normalize_server_url(address)

    assert caught.value.reason == reason


def test_the_choice_is_saved_in_the_data_folder(tmp_path: Path) -> None:
    assert load_choice(tmp_path) is None

    save_choice(tmp_path, DesktopChoice("https://scout.example.com"))
    assert load_choice(tmp_path) == DesktopChoice("https://scout.example.com")
    assert json.loads((tmp_path / "desktop.json").read_text()) == {
        "mode": "server",
        "server": "https://scout.example.com",
    }

    save_choice(tmp_path, DesktopChoice())
    assert load_choice(tmp_path) == DesktopChoice()


@pytest.mark.parametrize(
    "content",
    ["not json", "[]", '{"mode": "server"}', '{"mode": "server", "server": "http://evil.example"}'],
)
def test_a_damaged_choice_falls_back_to_the_first_run(tmp_path: Path, content: str) -> None:
    (tmp_path / "desktop.json").write_text(content)

    assert load_choice(tmp_path) is None


class FakeServer:
    def __init__(self, starts: bool = True) -> None:
        self.url = "http://127.0.0.1:5555"
        self.starts = starts
        self.running = False

    def start(self) -> bool:
        self.running = self.starts
        return self.starts

    def stop(self) -> None:
        self.running = False


class FakeWindow:
    def __init__(self) -> None:
        self.loaded: list[str] = []
        self.titles: list[str] = []

    def load_url(self, url: str) -> None:
        self.loaded.append(url)

    def load_html(self, html: str) -> None:
        self.loaded.append("chooser")

    def set_title(self, title: str) -> None:
        self.titles.append(title)


def session_with(
    tmp_path: Path, server: FakeServer, answers: bool = True
) -> tuple[DesktopSession, FakeWindow]:
    session = DesktopSession(tmp_path, lambda: server, probe=lambda url: answers)  # type: ignore[arg-type, return-value]
    window = FakeWindow()
    session.window = window
    return session, window


def test_the_first_run_shows_the_chooser_and_starts_nothing(tmp_path: Path) -> None:
    server = FakeServer()
    session, _ = session_with(tmp_path, server)

    assert session.start_url() is None
    assert not server.running


def test_choosing_local_starts_the_server_and_remembers_it(tmp_path: Path) -> None:
    server = FakeServer()
    session, window = session_with(tmp_path, server)

    DesktopApi(session).use_local()

    assert server.running
    assert window.loaded == ["http://127.0.0.1:5555"]
    assert load_choice(tmp_path) == DesktopChoice()
    assert session.start_url() == "http://127.0.0.1:5555"


def test_connecting_opens_the_team_server_and_stops_the_local_one(tmp_path: Path) -> None:
    server = FakeServer()
    session, window = session_with(tmp_path, server)
    session.local_url()

    assert DesktopApi(session).connect("scout.example.com") == {}

    assert window.loaded == ["https://scout.example.com"]
    assert window.titles == ["Scout · scout.example.com"]
    assert not server.running
    assert DesktopApi(session).current()["server"] == "https://scout.example.com"


def test_a_bad_or_silent_address_is_reported_and_not_saved(tmp_path: Path) -> None:
    session, window = session_with(tmp_path, FakeServer(), answers=False)

    assert DesktopApi(session).connect("http://scout.example.com") == {"error": "insecure"}
    assert DesktopApi(session).connect("https://scout.example.com") == {"error": "unreachable"}
    assert window.loaded == []
    assert load_choice(tmp_path) is None


def test_a_local_server_that_cannot_start_is_reported(tmp_path: Path) -> None:
    session, _ = session_with(tmp_path, FakeServer(starts=False))

    assert DesktopApi(session).use_local() == {"error": "start"}
    assert load_choice(tmp_path) is None


def test_change_server_shows_the_chooser_again(tmp_path: Path) -> None:
    session, window = session_with(tmp_path, FakeServer())

    DesktopApi(session).choose()

    assert window.loaded == ["chooser"]


def test_the_server_flag_validates_before_anything_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(desktop, "user_data_dir", lambda: tmp_path)

    assert (
        desktop.run_desktop(Settings(None, tmp_path / "scout.db"), server="http://x.example") == 2
    )
    assert "https" in capsys.readouterr().err
    assert load_choice(tmp_path) is None


def test_self_test_answers_health_without_a_window(tmp_path: Path) -> None:
    out = io.StringIO()

    assert run_self_test(Settings(None, tmp_path / "unused.db"), out) == 0
    assert out.getvalue().startswith("self-test ok: Scout ")
    assert not (tmp_path / "unused.db").exists()


def test_the_desktop_command_takes_one_mode_at_a_time() -> None:
    parser = build_parser()

    assert parser.parse_args(["desktop", "--self-test"]).self_test
    assert parser.parse_args(["desktop", "--server", "https://a.example"]).server
    with pytest.raises(SystemExit):
        parser.parse_args(["desktop", "--local", "--server", "https://a.example"])


def test_the_desktop_app_can_reset_its_owner_password(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "Scout" / "scout.db"
    database.parent.mkdir()
    monkeypatch.setattr(desktop, "database_path_for", lambda settings: database)
    build_access(database).setup_owner("ana", PASSWORD, datetime(2026, 12, 21, 9, 0))

    assert main(["desktop", "--reset-owner-password", "ana"]) == 0
    assert "temporary password for ana: " in capsys.readouterr().out
    assert main(["desktop", "--reset-owner-password", "nadie"]) == 1
    assert "no user named 'nadie'" in capsys.readouterr().err
