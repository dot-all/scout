# PyInstaller recipe for the desktop app: `uv run pyinstaller packaging/scout.spec`
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH).parent
source = root / "src" / "scout"
icons = root / "packaging" / "icons"
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]

datas = [
    (str(source / "adapters" / "http" / "static"), "scout/adapters/http/static"),
    (str(source / "domain" / "reference"), "scout/domain/reference"),
    (str(source / "desktop_chooser.html"), "scout"),
]
datas += collect_data_files("webview") + copy_metadata("scout-engine")
hidden = collect_submodules("uvicorn") + collect_submodules("keyring") + collect_submodules("webview")
if sys.platform.startswith("linux"):
    hidden += ["gi", "gi.repository.Gtk", "gi.repository.Gdk", "gi.repository.WebKit2"]

analysis = Analysis(
    [str(root / "packaging" / "desktop_entry.py")],
    pathex=[str(root / "src")],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "mypy", "ruff"],
)
if sys.platform.startswith("linux"):
    # Bundled copies of system libraries (libstdc++, ICU, GLib/GTK stack) clash with the newer
    # WebKitGTK on the host, so the host's own libraries must be used.
    analysis.binaries = [
        entry
        for entry in analysis.binaries
        if "/" in entry[0] or not entry[0].startswith("lib") or entry[0].startswith("libpython")
    ]
archive = PYZ(analysis.pure)
executable = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Scout",
    console=False,
    icon=str(icons / ("scout.icns" if sys.platform == "darwin" else "scout.ico")),
)
bundle = COLLECT(executable, analysis.binaries, analysis.datas, name="Scout")
if sys.platform == "darwin":
    app = BUNDLE(
        bundle,
        name="Scout.app",
        icon=str(icons / "scout.icns"),
        bundle_identifier="cl.scout.desktop",
        version=version,
        info_plist={
            "CFBundleName": "Scout",
            "CFBundleDisplayName": "Scout",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
