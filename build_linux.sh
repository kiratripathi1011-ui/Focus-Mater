#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="1.0.0"
PKG_NAME="focus-master"
WORK_DIR="$ROOT_DIR/build/linux_pkg"
OUT_DIR="$ROOT_DIR/downloads"

rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR" "$OUT_DIR"

# 1. Build Debian/Ubuntu .deb package
DEB_DIR="$WORK_DIR/${PKG_NAME}_${VERSION}_all"
mkdir -p \
  "$DEB_DIR/DEBIAN" \
  "$DEB_DIR/opt/focus-master" \
  "$DEB_DIR/usr/bin" \
  "$DEB_DIR/usr/share/applications" \
  "$DEB_DIR/usr/share/icons/hicolor/scalable/apps"

cp "$ROOT_DIR/focus_master_client.py" "$DEB_DIR/opt/focus-master/focus_master_client.py"
cp "$ROOT_DIR/focus_config.json" "$DEB_DIR/opt/focus-master/focus_config.json"
cp "$ROOT_DIR/linux/focus-master.svg" "$DEB_DIR/usr/share/icons/hicolor/scalable/apps/focus-master.svg"
chmod 0644 "$DEB_DIR/opt/focus-master/focus_master_client.py" "$DEB_DIR/opt/focus-master/focus_config.json" "$DEB_DIR/usr/share/icons/hicolor/scalable/apps/focus-master.svg"

cat > "$DEB_DIR/usr/bin/focus-master" <<'EOF'
#!/usr/bin/env bash
exec python3 /opt/focus-master/focus_master_client.py "$@"
EOF
chmod 0755 "$DEB_DIR/usr/bin/focus-master"

cat > "$DEB_DIR/usr/share/applications/focus-master.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Focus Master
GenericName=Study Lockdown & Focus Tracker
Comment=Block distracting websites and apps while tracking real study hours
Exec=/usr/bin/focus-master
Icon=focus-master
Terminal=false
Categories=Education;Utility;
StartupNotify=true
EOF
chmod 0644 "$DEB_DIR/usr/share/applications/focus-master.desktop"

cat > "$DEB_DIR/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.8), python3-psutil, python3-requests, python3-gi, gir1.2-gtk-3.0
Maintainer: Focus Master <https://github.com/kiratripathi1011-ui/Focus-Mater>
Homepage: https://github.com/kiratripathi1011-ui/Focus-Mater
Description: Focus Master study lockdown and distraction blocker for Ubuntu Linux
 Focus Master enforces strict website and application allowlists during
 study sessions while tracking study and break hours.
EOF

cat > "$DEB_DIR/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "$DEB_DIR/DEBIAN/postinst"

dpkg-deb --build --root-owner-group "$DEB_DIR" "$OUT_DIR/focus-master.deb"

# 2. Build portable .tar.gz bundle
TAR_DIR="$WORK_DIR/FocusMaster-Linux"
mkdir -p "$TAR_DIR"
cp "$ROOT_DIR/focus_master_client.py" "$TAR_DIR/focus_master_client.py"
cp "$ROOT_DIR/focus_config.json" "$TAR_DIR/focus_config.json"
cp "$ROOT_DIR/linux/focus-master.svg" "$TAR_DIR/focus-master.svg"

cat > "$TAR_DIR/run.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$DIR/focus_master_client.py" "$@"
EOF
chmod 0755 "$TAR_DIR/run.sh"

cat > "$TAR_DIR/README-LINUX.txt" <<'EOF'
Focus Master for Ubuntu Linux
=============================

Quick Start:
  ./run.sh

Requirements (pre-installed on Ubuntu Desktop):
  - python3
  - python3-psutil
  - python3-requests
  - python3-gi + gir1.2-gtk-3.0 (or python3-tk with --tk)

If any package is missing:
  sudo apt update && sudo apt install -y python3-psutil python3-requests python3-gi gir1.2-gtk-3.0
EOF

tar -C "$WORK_DIR" -czf "$OUT_DIR/FocusMaster-Linux.tar.gz" "FocusMaster-Linux"
echo "Built:"
ls -lh "$OUT_DIR/focus-master.deb" "$OUT_DIR/FocusMaster-Linux.tar.gz"
