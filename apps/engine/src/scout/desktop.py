import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlsplit, urlunsplit

import httpx
import uvicorn

from scout import __version__
from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.cli import build_app
from scout.config import DATABASE_VARIABLE, Settings
from scout.team_access import reset_owner_password

APP_NAME = "Scout"
LOCK_PORT = 47293
LOCK_PORT_VARIABLE = "SCOUT_LOCK_PORT"
# The local server prefers one fixed port so the window keeps the same origin between launches:
# the page keeps its preferences (stored per origin), and the sign-in cookie never depends on
# how a web view scopes cookies by port. Another free port is used when this one is taken.
SERVER_PORT = 47294
SERVER_PORT_VARIABLE = "SCOUT_DESKTOP_PORT"
WINDOW_SIZE = (1280, 840)
WINDOW_MIN_SIZE = (900, 600)
START_TIMEOUT_SECONDS = 20.0
PROBE_TIMEOUT_SECONDS = 8.0
CHOICE_FILE = "desktop.json"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
LOCAL_PREFIX = "http://127.0.0.1:"
CHOOSER_PAGE = Path(__file__).with_name("desktop_chooser.html")

INVALID_SERVER_MESSAGES = {
    "missing": "enter the server address, for example https://scout.example.com",
    "scheme": "the address must start with https://",
    "insecure": "use https:// (plain http is only allowed for localhost)",
    "credentials": "the address cannot include a user name or password",
    "unreachable": "no Scout server answered at that address",
}


def user_data_dir(platform: str = sys.platform, env: Mapping[str, str] | None = None) -> Path:
    """Where each system expects an app to keep its data."""
    values = os.environ if env is None else env
    home = Path(values.get("HOME") or Path.home())
    if platform == "win32":
        return Path(values.get("APPDATA") or home / "AppData" / "Roaming") / APP_NAME
    if platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    return Path(values.get("XDG_DATA_HOME") or home / ".local" / "share") / APP_NAME.lower()


def database_path_for(settings: Settings, env: Mapping[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    return settings.database_path if values.get(DATABASE_VARIABLE) else user_data_dir() / "scout.db"


class InvalidServerError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(INVALID_SERVER_MESSAGES[reason])
        self.reason = reason


def normalize_server_url(raw: str) -> str:
    """A team server address the window may open: https, or http only on this computer."""
    text = raw.strip()
    if not text:
        raise InvalidServerError("missing")
    if "://" not in text:
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
        parts.port  # noqa: B018 - raises on a malformed port
    except ValueError as error:
        raise InvalidServerError("missing") from error
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    if scheme not in ("http", "https"):
        raise InvalidServerError("scheme")
    if not host:
        raise InvalidServerError("missing")
    if parts.username is not None or parts.password is not None:
        raise InvalidServerError("credentials")
    if scheme == "http" and host not in LOCAL_HOSTS:
        raise InvalidServerError("insecure")
    return urlunsplit((scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


@dataclass(frozen=True)
class DesktopChoice:
    """Local mode when server is None; otherwise the window opens that team server."""

    server: str | None = None


def load_choice(directory: Path) -> DesktopChoice | None:
    """The saved choice, or None on the first run (or when the file is unreadable)."""
    try:
        data = json.loads((directory / CHOICE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("mode") == "local":
        return DesktopChoice()
    server = data.get("server")
    if data.get("mode") == "server" and isinstance(server, str):
        try:
            return DesktopChoice(normalize_server_url(server))
        except InvalidServerError:
            return None
    return None


def save_choice(directory: Path, choice: DesktopChoice) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    data = (
        {"mode": "local"} if choice.server is None else {"mode": "server", "server": choice.server}
    )
    target = directory / CHOICE_FILE
    staging = target.with_suffix(".tmp")
    staging.write_text(json.dumps(data), encoding="utf-8")
    staging.replace(target)


def is_scout_server(url: str) -> bool:
    try:
        response = httpx.get(f"{url}/health", timeout=PROBE_TIMEOUT_SECONDS)
        return response.status_code == 200 and response.json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


class SingleInstance:
    """Holds a local port while the app runs; a second launch finds it taken."""

    def __init__(self, port: int = LOCK_PORT) -> None:
        self._port = port
        self._socket: socket.socket | None = None

    def acquire(self) -> bool:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", self._port))
        except OSError:
            probe.close()
            return False
        self._socket = probe
        return True

    def release(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def preferred_port(preferred: int | None = None) -> int:
    """The fixed desktop port when nothing else holds it, otherwise any free port."""
    port = preferred or int(os.environ.get(SERVER_PORT_VARIABLE) or SERVER_PORT)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return free_port()
    return port


class LocalServer:
    def __init__(self, app: object, port: int) -> None:
        # log_config=None: a windowed build has no console, and uvicorn's default logging needs one
        config = uvicorn.Config(
            app,  # type: ignore[arg-type]
            host="127.0.0.1",
            port=port,
            log_level="warning",
            log_config=None,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self.url = f"{LOCAL_PREFIX}{port}"

    def start(self) -> bool:
        self._thread.start()
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if self._server.started:
                return True
            if not self._thread.is_alive():
                return False
            time.sleep(0.05)
        return False

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)


def window_title(url: str | None) -> str:
    if url is None or url.startswith(LOCAL_PREFIX):
        return APP_NAME
    return f"{APP_NAME} · {urlsplit(url).netloc}"


class ServerStartError(RuntimeError):
    pass


class DesktopSession:
    """Decides what the window shows: the chooser, the local server or a team server."""

    def __init__(
        self,
        data_dir: Path,
        make_server: Callable[[], LocalServer],
        probe: Callable[[str], bool] = is_scout_server,
    ) -> None:
        self.data_dir = data_dir
        self.window: Any = None
        self._make_server = make_server
        self._probe = probe
        self._server: LocalServer | None = None
        self._guard = threading.Lock()

    def choice(self) -> DesktopChoice | None:
        return load_choice(self.data_dir)

    def start_url(self) -> str | None:
        """Where the window opens; None means the first run chooser."""
        choice = self.choice()
        if choice is None:
            return None
        return choice.server or self.local_url()

    def local_url(self) -> str:
        with self._guard:
            if self._server is None:
                server = self._make_server()
                if not server.start():
                    server.stop()
                    raise ServerStartError("Scout could not start its local server")
                self._server = server
            return self._server.url

    def use_local(self) -> str:
        url = self.local_url()
        save_choice(self.data_dir, DesktopChoice())
        self._show(url, window_title(url))
        return url

    def connect(self, address: str) -> str:
        url = normalize_server_url(address)
        if not self._probe(url):
            raise InvalidServerError("unreachable")
        save_choice(self.data_dir, DesktopChoice(url))
        self._show(url, window_title(url))
        self.stop_local()
        return url

    def show_chooser(self) -> None:
        if self.window is not None:
            self.window.set_title(APP_NAME)
            self.window.load_html(CHOOSER_PAGE.read_text(encoding="utf-8"))

    def stop_local(self) -> None:
        with self._guard:
            if self._server is not None:
                self._server.stop()
                self._server = None

    def _show(self, url: str, title: str) -> None:
        if self.window is not None:
            self.window.set_title(title)
            self.window.load_url(url)


class DesktopApi:
    """Exposed to the page as window.pywebview.api; only underscored attributes stay private."""

    def __init__(self, session: DesktopSession) -> None:
        self._session = session

    def current(self) -> dict[str, str]:
        choice = self._session.choice()
        mode = "unset" if choice is None else ("server" if choice.server else "local")
        return {"mode": mode, "server": (choice and choice.server) or "", "version": __version__}

    def use_local(self) -> dict[str, str]:
        try:
            self._session.use_local()
        except ServerStartError:
            return {"error": "start"}
        return {}

    def connect(self, address: str) -> dict[str, str]:
        try:
            self._session.connect(str(address))
        except InvalidServerError as error:
            return {"error": error.reason}
        return {}

    def choose(self) -> None:
        self._session.show_chooser()


def open_window(session: DesktopSession, url: str | None) -> bool:
    """Shows Scout in a native window; False when the system has no web view available."""
    try:
        import webview
        from webview.menu import Menu, MenuAction
    except ImportError:
        return False
    api = DesktopApi(session)
    session.window = webview.create_window(
        window_title(url),
        url=url,
        html=None if url else CHOOSER_PAGE.read_text(encoding="utf-8"),
        js_api=api,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=WINDOW_MIN_SIZE,
    )
    webview.start(
        menu=[Menu("Servidor", [MenuAction("Cambiar servidor…", api.choose)])],
        private_mode=False,
        storage_path=str(session.data_dir / "webview"),
    )
    return True


def make_local_server(settings: Settings) -> Callable[[], LocalServer]:
    """Builds the app once, so switching back to local mode does not duplicate its workers."""
    apps: list[object] = []

    def make() -> LocalServer:
        if not apps:
            database_path = database_path_for(settings)
            database_path.parent.mkdir(parents=True, exist_ok=True)
            apps.append(build_app(SqliteTenderRepository(database_path), database_path, settings))
        return LocalServer(apps[0], preferred_port())

    return make


def run_desktop(settings: Settings, server: str | None = None, local: bool = False) -> int:
    data_dir = user_data_dir()
    if server is not None:
        try:
            save_choice(data_dir, DesktopChoice(normalize_server_url(server)))
        except InvalidServerError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
    elif local:
        save_choice(data_dir, DesktopChoice())
    lock = SingleInstance(int(os.environ.get(LOCK_PORT_VARIABLE) or LOCK_PORT))
    if not lock.acquire():
        print("Scout is already open.", file=sys.stderr)
        return 1
    session = DesktopSession(data_dir, make_local_server(settings))
    try:
        url = session.start_url()
        if not open_window(session, url):
            url = url or session.local_url()
            print(f"Scout is open at {url}. Press Ctrl+C to quit.")
            webbrowser.open(url)
            if url.startswith(LOCAL_PREFIX):
                wait_for_interrupt()
    except ServerStartError as error:
        print(f"error: {error}.", file=sys.stderr)
        return 1
    finally:
        session.stop_local()
        lock.release()
    return 0


def wait_for_interrupt() -> None:
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


def run_self_test(settings: Settings, out: TextIO | None = None) -> int:
    """Starts the bundled server on a free port with a throwaway database and checks that it
    answers /health and asks for sign-in before showing any data."""
    stream = out or sys.stdout
    failure = ""
    with tempfile.TemporaryDirectory(prefix="scout-self-test-", ignore_cleanup_errors=True) as tmp:
        database_path = Path(tmp) / "scout.db"
        server = LocalServer(
            build_app(
                SqliteTenderRepository(database_path), database_path, settings, insecure=False
            ),
            free_port(),
        )
        try:
            if not server.start():
                failure = "the local server did not start"
            else:
                failure = check_local_server(server.url)
        except (httpx.HTTPError, ValueError) as error:
            failure = f"the local server did not answer: {type(error).__name__}"
        finally:
            server.stop()
    if not failure and getattr(sys, "frozen", False) and not webview_available():
        failure = "the window toolkit is missing from the bundle"
    if failure:
        print(f"self-test failed: {failure}", file=stream)
        return 1
    print(f"self-test ok: Scout {__version__}", file=stream)
    return 0


def check_local_server(url: str) -> str:
    """An empty string when a fresh server is healthy and locked, else what is wrong."""
    body = httpx.get(f"{url}/health", timeout=PROBE_TIMEOUT_SECONDS).json()
    if body.get("status") != "ok":
        return f"unexpected /health answer: {body}"
    state = httpx.get(f"{url}/auth/state", timeout=PROBE_TIMEOUT_SECONDS).json()
    if state.get("needs_setup") is not True:
        return f"a new database should ask to create the owner account: {state}"
    tenders = httpx.get(f"{url}/tenders", timeout=PROBE_TIMEOUT_SECONDS)
    if tenders.status_code != 401:
        return f"data answered without signing in: HTTP {tenders.status_code}"
    return ""


def reset_desktop_owner(settings: Settings, username: str) -> int:
    """``reset-owner-password`` for the database the desktop app uses. A windowed build on
    Windows has no console, so the result is also shown in a message box there."""
    report = io.StringIO()
    status = reset_owner_password(database_path_for(settings), username, report, report)
    message = report.getvalue().strip()
    if sys.stdout is not None:
        print(message, file=sys.stdout if status == 0 else sys.stderr)
    elif sys.platform == "win32":  # pragma: no cover - needs a Windows desktop
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, APP_NAME, 0x40 if status == 0 else 0x10)
    return status


def webview_available() -> bool:
    try:
        import webview  # noqa: F401
    except ImportError:
        return False
    return True
