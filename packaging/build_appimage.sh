#!/usr/bin/env bash
set -euo pipefail

APPDIR="dist/SiftFlow.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor/scalable/apps"

cp dist/siftflow-gui "$APPDIR/usr/bin/siftflow-gui"
chmod +x "$APPDIR/usr/bin/siftflow-gui"
cp siftflow/web/static/logo.svg "$APPDIR/siftflow.svg"
cp siftflow/web/static/logo.svg "$APPDIR/usr/share/icons/hicolor/scalable/apps/siftflow.svg"

cat << 'DESKTOP' > "$APPDIR/siftflow.desktop"
[Desktop Entry]
Type=Application
Name=SiftFlow
Comment=Local-first visual file automation
Exec=siftflow-gui
Icon=siftflow
Categories=Utility;FileManager;
Terminal=false
DESKTOP

cat << 'APPRUN' > "$APPDIR/AppRun"
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "${0}")")"
exec "$HERE/usr/bin/siftflow-gui" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

wget -q -O appimagetool "https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage"
chmod +x appimagetool
ARCH=x86_64 ./appimagetool --appimage-extract-and-run "$APPDIR" "dist/SiftFlow-x86_64.AppImage"
