#!/bin/bash
# Smoke test for CI: runs Quay with wallpaper matching on and checks the result. It changes the wallpaper, so do not run it on your own Mac.
set -euo pipefail
cd "$(dirname "$0")"
FOLDER="$HOME/Library/Application Support/Quay/Wallpaper"
wall() { osascript -l JavaScript -e 'ObjC.import("AppKit"); ObjC.unwrap($.NSWorkspace.sharedWorkspace.desktopImageURLForScreen($.NSScreen.mainScreen).path)'; }
echo "Before: $(wall)"
defaults write app.quay.desktop matchWallpaper -bool true
open build/Quay.app
sleep 25
pgrep -x Quay
ls -la "$FOLDER"
echo "Running: $(wall)"
FILE="$(ls -t "$FOLDER"/*.jpg | head -1)"
sips -g pixelWidth -g pixelHeight "$FILE"
[ "$(stat -f %z "$FILE")" -gt 150000 ] || { echo "Snapshot looks empty"; exit 1; }
case "$(wall)" in "$FOLDER"*) ;; *) echo "Wallpaper was not applied"; exit 1;; esac
cp "$FILE" snapshot.jpg
osascript -e 'tell application id "app.quay.desktop" to quit' || pkill -x Quay
sleep 4
echo "After quit: $(wall)"
