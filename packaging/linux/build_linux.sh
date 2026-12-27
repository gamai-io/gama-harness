#!/usr/bin/env bash
# Build Linux release artifacts from dist/GAMACODE (produced by packaging/build_desktop.py).
# Outputs: dist/GAMACODE-<ver>-linux-<arch>.tar.gz and .deb
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
VER="$(tr -d '[:space:]' < VERSION)"
ARCH="${GAMA_ARCH:-amd64}"
BUNDLE="dist/GAMACODE"
[ -x "$BUNDLE/gamacode" ] || { echo "ERROR: missing $BUNDLE/gamacode (run build_desktop.py first)" >&2; exit 1; }
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
NAME="GAMACODE-${VER}-linux-${ARCH}"
# --- portable tar.gz with installer ---
mkdir -p "$STAGE/${NAME}"
cp -a "$BUNDLE" "$STAGE/${NAME}/GAMACODE"
cp -a packaging/linux/install.sh "$STAGE/${NAME}/install.sh"
cp -a packaging/linux/gamacode.desktop "$STAGE/${NAME}/gamacode.desktop"
cp -a icon-512.png "$STAGE/${NAME}/gamacode.png"
tar -C "$STAGE" -czf "dist/${NAME}.tar.gz" "${NAME}"
echo "Built dist/${NAME}.tar.gz"
# --- .deb ---
DEBROOT="$STAGE/debroot"
mkdir -p "$DEBROOT/usr/lib/gamacode" "$DEBROOT/usr/bin" "$DEBROOT/usr/share/applications" "$DEBROOT/usr/share/icons/hicolor/512x512/apps" "$DEBROOT/DEBIAN"
cp -a "$BUNDLE/." "$DEBROOT/usr/lib/gamacode/"
install -m 755 packaging/linux/deb-wrapper.sh "$DEBROOT/usr/bin/gamacode"
install -m 644 packaging/linux/gamacode.desktop "$DEBROOT/usr/share/applications/gamacode.desktop"
install -m 644 icon-512.png "$DEBROOT/usr/share/icons/hicolor/512x512/apps/gamacode.png"
cat > "$DEBROOT/DEBIAN/control" <<EOF
Package: gamacode
Version: ${VER}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: GAMA <info@gamai.io>
Homepage: https://gamai.io
Description: GAMACODE - GAMA Harness self-hosted BYOK AI agent workbench
 Self-contained desktop bundle with web UI/PWA, agent tool loop, MCP gateway,
 memory, sessions and provider/API-key settings. No system Python required.
EOF
cat > "$DEBROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database -q /usr/share/applications || true; fi
exit 0
EOF
chmod 755 "$DEBROOT/DEBIAN/postinst"
dpkg-deb --build --root-owner-group "$DEBROOT" "dist/${NAME}.deb" >/dev/null
# Post-build guard: the payload must actually be inside the .deb (regression: DEBROOT~ typo made a 5 KB stub).
# Write the listing to a file instead of piping into grep -q (grep exits early -> SIGPIPE under pipefail).
DEB_LIST="$STAGE/deb_list.txt"
dpkg-deb -c "dist/${NAME}.deb" > "$DEB_LIST"
grep -q './usr/lib/gamacode/gamacode' "$DEB_LIST" || { echo "ERROR: .deb payload missing /usr/lib/gamacode/gamacode" >&2; exit 1; }
echo "Built dist/${NAME}.deb"
