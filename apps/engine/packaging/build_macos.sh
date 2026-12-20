#!/bin/sh
# Builds dist/Scout.app and dist/Scout.dmg (run from apps/engine on macOS).
# MACOS_SIGNING_IDENTITY selects a Developer ID certificate; without it the app is signed ad hoc.
set -eu
uv sync --locked --extra desktop --group build
uv run --no-sync pyinstaller packaging/scout.spec --noconfirm

identity="${MACOS_SIGNING_IDENTITY:--}"
if [ "$identity" = "-" ]; then
  codesign --force --deep --sign - dist/Scout.app
else
  codesign --force --deep --timestamp --options runtime \
    --entitlements packaging/macos/entitlements.plist --sign "$identity" dist/Scout.app
fi
codesign --verify --deep --strict dist/Scout.app

staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT
cp -R dist/Scout.app "$staging/"
ln -s /Applications "$staging/Applications"
rm -f dist/Scout.dmg
hdiutil create -volname Scout -srcfolder "$staging" -ov -format UDZO dist/Scout.dmg
echo "Built dist/Scout.dmg"
