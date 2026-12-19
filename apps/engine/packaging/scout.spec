# PyInstaller recipe for the desktop app: `uv run pyinstaller packaging/scout.spec`
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH).parent
source = root / "src" / "scout"

datas = [
    (str(source / "adapters" / "http" / "static"), "scout/adapters/http/static"),
    (str(source / "domain" / "reference"), "scout/domain/reference"),
]
datas += collect_data_files("webview")
hidden = collect_submodules("uvicorn") + collect_submodules("keyring") + collect_submodules("webview")

analysis = Analysis(
    [str(root / "packaging" / "desktop_entry.py")],
    pathex=[str(root / "src")],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "mypy", "ruff"],
)
archive = PYZ(analysis.pure)
executable = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Scout",
    console=False,
    icon=str(root / "packaging" / "icons" / "scout.ico"),
)
bundle = COLLECT(executable, analysis.binaries, analysis.datas, name="Scout")
app = BUNDLE(
    bundle,
    name="Scout.app",
    icon=str(root / "packaging" / "icons" / "scout.icns"),
    bundle_identifier="cl.scout.desktop",
    info_plist={"CFBundleName": "Scout", "CFBundleShortVersionString": "0.1.0", "NSHighResolutionCapable": True},
)
