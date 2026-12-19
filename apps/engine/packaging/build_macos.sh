#!/bin/sh
# Builds Scout.app and a Scout.dmg in dist/ (run from apps/engine on macOS).
set -eu
uv sync --extra desktop --group build
uv run pyinstaller packaging/scout.spec --noconfirm
rm -f dist/Scout.dmg
hdiutil create -volname Scout -srcfolder dist/Scout.app -ov -format UDZO dist/Scout.dmg
echo "Built dist/Scout.dmg"
