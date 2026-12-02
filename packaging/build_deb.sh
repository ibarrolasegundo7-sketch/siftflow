#!/usr/bin/env bash
set -euo pipefail

VERSION="1.3.0-beta.5"
DEB_PKG="1.3.0~beta5"
ARCH="amd64"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGE="${ROOT_DIR}/dist/deb_stage"

rm -rf "${STAGE}"
mkdir -p "${STAGE}/DEBIAN" "${STAGE}/opt/siftflow" "${STAGE}/usr/bin" "${STAGE}/usr/share/applications"

cp "${ROOT_DIR}/dist/siftflow-gui" "${STAGE}/opt/siftflow/siftflow-gui"
chmod 755 "${STAGE}/opt/siftflow/siftflow-gui"

cat <<'EOF' > "${STAGE}/usr/bin/siftflow"
#!/usr/bin/env bash
exec /opt/siftflow/siftflow-gui "$@"
EOF
chmod 755 "${STAGE}/usr/bin/siftflow"

cat <<EOF > "${STAGE}/DEBIAN/control"
Package: siftflow
Version: ${DEB_PKG}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: SiftFlow Contributors <https://github.com/ibarrolasegundo7-sketch/siftflow>
Description: Local-first visual file and folder automation engine (Beta)
 Free and open-source rule-based file organizer with dry-run simulation,
 transactional SQLite WAL, backups, and crash recovery.
EOF

cat <<'EOF' > "${STAGE}/usr/share/applications/siftflow.desktop"
[Desktop Entry]
Type=Application
Name=SiftFlow
Comment=Local-first visual file automation
Exec=/usr/bin/siftflow
Terminal=false
Categories=Utility;FileTools;
EOF

dpkg-deb --build "${STAGE}" "${ROOT_DIR}/dist/siftflow-amd64.deb"
echo "Built ${ROOT_DIR}/dist/siftflow-amd64.deb"
