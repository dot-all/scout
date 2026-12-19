import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.cli import build_app
from scout.config import DATABASE_VARIABLE, Settings

APP_NAME = "Scout"
LOCK_PORT = 47293
LOCK_PORT_VARIABLE = "SCOUT_LOCK_PORT"
WINDOW_SIZE = (1280, 840)
WINDOW_MIN_SIZE = (900, 600)
START_TIMEOUT_SECONDS = 20.0


def user_data_dir(platform: str = sys.platform, env: dict[str, str] | None = None) -> Path:
    """Where each system expects an app to keep its data."""
    values = os.environ if env is None else env
    home = Path(values.get("HOME") or Path.home())
    if platform == "win32":
        return Path(values.get("APPDATA") or home / "AppData" / "Roaming") / APP_NAME
    if platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    return Path(values.get("XDG_DATA_HOME") or home / ".local" / "share") / APP_NAME.lower()


def database_path_for(settings: Settings, env: dict[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    return settings.database_path if values.get(DATABASE_VARIABLE) else user_data_dir() / "scout.db"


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


class LocalServer:
    def __init__(self, app: object, port: int) -> None:
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")  # type: ignore[arg-type]
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self.url = f"http://127.0.0.1:{port}"

    def start(self) -> bool:
        self._thread.start()
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if self._server.started:
                return True
            time.sleep(0.05)
        return False

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)


def open_window(url: str) -> bool:
    """Shows Scout in a native window; False when the system has no web view available."""
    try:
        import webview
    except ImportError:
        return False
    webview.create_window(
        APP_NAME, url, width=WINDOW_SIZE[0], height=WINDOW_SIZE[1], min_size=WINDOW_MIN_SIZE
    )
    webview.start()
    return True


def run_desktop(settings: Settings) -> int:
    lock = SingleInstance(int(os.environ.get(LOCK_PORT_VARIABLE) or LOCK_PORT))
    if not lock.acquire():
        print("Scout is already open.", file=sys.stderr)
        return 1
    database_path = database_path_for(settings)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    server = LocalServer(
        build_app(SqliteTenderRepository(database_path), database_path, settings), free_port()
    )
    try:
        if not server.start():
            print("error: Scout could not start its local server.", file=sys.stderr)
            return 1
        if not open_window(server.url):
            print(f"Scout is running at {server.url}. Press Ctrl+C to quit.")
            webbrowser.open(server.url)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
    finally:
        server.stop()
        lock.release()
    return 0
