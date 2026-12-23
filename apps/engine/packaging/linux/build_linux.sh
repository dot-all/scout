#!/bin/sh
# Wraps the PyInstaller bundle in dist/Scout into an AppImage and a .deb (run from apps/engine).
# Usage: packaging/linux/build_linux.sh VERSION   (needs appimagetool on PATH, or APPIMAGETOOL)
set -eu
version="$1"
arch="$(uname -m)"
case "$arch" in
  x86_64) deb_arch=amd64 ;;
  aarch64) deb_arch=arm64 ;;
  *) echo "unsupported architecture: $arch" >&2; exit 1 ;;
esac
here="$(cd "$(dirname "$0")" && pwd)"
icon="$here/../icons/scout.png"
[ -x dist/Scout/Scout ] || { echo "dist/Scout/Scout is missing; run pyinstaller first" >&2; exit 1; }

appdir="build/Scout.AppDir"
rm -rf "$appdir"
mkdir -p "$appdir/usr/lib" "$appdir/usr/share/applications" "$appdir/usr/share/icons/hicolor/512x512/apps"
cp -R dist/Scout "$appdir/usr/lib/scout"
cp "$here/scout.desktop" "$appdir/scout.desktop"
cp "$here/scout.desktop" "$appdir/usr/share/applications/scout.desktop"
cp "$icon" "$appdir/scout.png"
cp "$icon" "$appdir/usr/share/icons/hicolor/512x512/apps/scout.png"
cat > "$appdir/AppRun" <<'RUN'
#!/bin/sh
here="$(dirname "$(readlink -f "$0")")"
exec "$here/usr/lib/scout/Scout" "$@"
RUN
chmod 755 "$appdir/AppRun"
ARCH="$arch" "${APPIMAGETOOL:-appimagetool}" --no-appstream "$appdir" "dist/Scout-linux-$arch.AppImage"

root="build/deb"
rm -rf "$root"
mkdir -p "$root/DEBIAN" "$root/opt" "$root/usr/bin" "$root/usr/share/applications" \
  "$root/usr/share/icons/hicolor/512x512/apps"
cp -R dist/Scout "$root/opt/scout"
ln -s /opt/scout/Scout "$root/usr/bin/scout"
cp "$here/scout.desktop" "$root/usr/share/applications/scout.desktop"
cp "$icon" "$root/usr/share/icons/hicolor/512x512/apps/scout.png"
size="$(du -sk "$root/opt" | cut -f1)"
cat > "$root/DEBIAN/control" <<CONTROL
Package: scout
Version: $version
Section: misc
Priority: optional
Architecture: $deb_arch
Maintainer: Scout <https://github.com/dot-all/scout>
Installed-Size: $size
Depends: libgtk-3-0t64 | libgtk-3-0, libwebkit2gtk-4.1-0 | libwebkit2gtk-4.0-37, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 | gir1.2-webkit2-4.0
Homepage: https://github.com/dot-all/scout
Description: Find Chilean public tenders and Compra Agil purchases
 Scout watches Mercado Publico, matches new tenders against a business
 profile and opens them in its own window.
CONTROL
find "$root" -type d -exec chmod 755 {} +
dpkg-deb --build --root-owner-group "$root" "dist/scout_${deb_arch}.deb"
echo "Built dist/Scout-linux-$arch.AppImage and dist/scout_${deb_arch}.deb"
