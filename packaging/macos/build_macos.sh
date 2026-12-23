#!/usr/bin/env bash
# Build macOS .app, .pkg and .dmg from dist/GAMACODE (produced by packaging/build_desktop.py).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
VER="$(tr -d '[:space:]' < VERSION)"
ARCH="${GAMA_ARCH:-$(uname -m)}"
BUNDLE="dist/GAMACODE"
[ -x "$BUNDLE/gamacode" ] || { echo "ERROR: missing $BUNDLE/gamacode" >&2; exit 1; }
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APP="$STAGE/dmgroot/GAMACODE.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp -a "$BUNDLE" "$APP/Contents/Resources/app"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>GAMACODE</string>
  <key>CFBundleDisplayName</key><string>GAMACODE</string>
  <key>CFBundleIdentifier</key><string>io.gamai.gamacode</string>
  <key>CFBundleVersion</key><string>@VERSION@</string>
  <key>CFBundleShortVersionString</key><string>@VERSION@</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>GAMACODE</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
sed -i '' "s/@VERSION@/${VER}/g" "$APP/Contents/Info.plist" 2>/dev/null || sed -i "s/@VERSION@/${VER}/g" "$APP/Contents/Info.plist"
if [ -f icon-512.png ] && command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
  ICONSET="$STAGE/AppIcon.iconset"; mkdir -p "$ICONSET"
  for sz in 16 32 128 256 512; do
    sips -z $sz $sz icon-512.png --out "$ICONSET/icon_${sz}x${sz}.png" >/dev/null
    dbl=$((sz*2)); sips -z $dbl $dbl icon-512.png --out "$ICONSET/icon_${sz}x${sz}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns" >/dev/null 2>&1 || true
fi
cat > "$APP/Contents/MacOS/GAMACODE" <<'LAUNCH'
#!/bin/bash
set -e
SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$SELF_DIR/../Resources/app"
if [ -w "$SRC" ]; then
  APP="$SRC"
else
  DATA="$HOME/Library/Application Support/GAMACODE"
  VER="$(cat "$SRC/VERSION" 2>/dev/null || echo unknown)"
  if [ ! -x "$DATA/gamacode" ] || [ "$(cat "$DATA/VERSION" 2>/dev/null || echo '')" != "$VER" ]; then
    mkdir -p "$DATA"
    cp -R "$SRC/." "$DATA/"
  fi
  APP="$DATA"
fi
export GAMACODE_OPEN_BROWSER="${GAMACODE_OPEN_BROWSER:-1}"
exec "$APP/gamacode" "$@"
LAUNCH
chmod +x "$APP/Contents/MacOS/GAMACODE" "$APP/Contents/Resources/app/gamacode"
# --- DMG (drag to Applications) ---
ln -s /Applications "$STAGE/dmgroot/Applications"
hdiutil create -volname "GAMACODE" -srcfolder "$STAGE/dmgroot" -ov -format UDZO \
  "dist/GAMACODE-${VER}-macOS-${ARCH}.dmg" >/dev/null
echo "Built dist/GAMACODE-${VER}-macOS-${ARCH}.dmg"
# --- PKG ---
PKGROOT="$STAGE/pkgroot"
mkdir -p "$PKGROOT/Applications" "$PKGROOT/usr/local/bin"
cp -R "$APP" "$PKGROOT/Applications/GAMACODE.app"
cat > "$PKGROOT/usr/local/bin/gamacode" <<'EOF'
#!/bin/sh
exec "/Applications/GAMACODE.app/Contents/MacOS/GAMACODE" "$@"
EOF
chmod +x "$PKGROOT/usr/local/bin/gamacode"
pkgbuild --root "$PKGROOT" --identifier io.gamai.gamacode --version "$VER" --install-location / \
  "dist/GAMACODE-${VER}-macOS-${ARCH}.pkg" >/dev/null
echo "Built dist/GAMACODE-${VER}-macOS-${ARCH}.pkg"
