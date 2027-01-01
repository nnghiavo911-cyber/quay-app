#!/bin/bash
# Builds Quay.app, installs it and opens it.
set -euo pipefail
cd "$(dirname "$0")"
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Command Line Tools are missing. Click Install in the window that opens, then run this again."
  xcode-select --install || true
  exit 1
fi
APP="build/Quay.app"
rm -rf build
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
echo "Compiling…"
swiftc -O -swift-version 5 -parse-as-library -target "$(uname -m)-apple-macos14.0" \
  Sources/Quay.swift -o "$APP/Contents/MacOS/Quay"
cp Resources/Info.plist "$APP/Contents/Info.plist"
[ -z "${GITHUB_RUN_NUMBER:-}" ] || /usr/libexec/PlistBuddy -c "Set :CFBundleVersion $GITHUB_RUN_NUMBER" "$APP/Contents/Info.plist"
cp -R Resources/scene.html Resources/art Resources/Quay.icns "$APP/Contents/Resources/"
xattr -cr "$APP"
codesign --force --sign - "$APP"
if [ "${1:-}" = "--build-only" ]; then echo "Built $APP"; exit 0; fi
pkill -x Quay 2>/dev/null || true
DEST="$HOME/Applications"
mkdir -p "$DEST"
rm -rf "$DEST/Quay.app"
cp -R "$APP" "$DEST/"
open "$DEST/Quay.app"
echo "Done. Quay is in $DEST. Look for the record icon in the menu bar."
