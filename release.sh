#!/bin/bash
# CI only: publishes the built app, then checks that an older copy can update itself to it.
set -euo pipefail
cd "$(dirname "$0")"
N="$GITHUB_RUN_NUMBER"
rm -f Quay-app.zip latest.json
ditto -c -k --keepParent build/Quay.app Quay-app.zip
printf '{"build": %s, "sha256": "%s"}\n' "$N" "$(shasum -a 256 Quay-app.zip | cut -d' ' -f1)" > latest.json
cat latest.json
gh release create "build-$N" Quay-app.zip latest.json --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --title "Build $N" --notes "Automatic build." --latest

# A release that older copies cannot install is withdrawn again.
LOG=/tmp/quay-update.log
withdraw() {
  echo "--- Quay log"; cat "$LOG" || true
  sample Quay 1 -mayDie 2>/dev/null | head -60 || true
  gh release delete "build-$N" --repo "$GITHUB_REPOSITORY" --cleanup-tag --yes || true
}
trap withdraw ERR

OLD="$HOME/Applications/Quay.app"
version() { /usr/libexec/PlistBuddy -c "Print :CFBundleVersion" "$OLD/Contents/Info.plist"; }
pkill -x Quay || true
mkdir -p "$HOME/Applications"; rm -rf "$OLD"; cp -R build/Quay.app "$OLD"
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion 0" "$OLD/Contents/Info.plist"
codesign --force --sign - "$OLD"
sleep 5
OLDPID=""
open --stdout "$LOG" --stderr "$LOG" "$OLD" --args --install-update
sleep 2; OLDPID="$(pgrep -x Quay || true)"
for _ in $(seq 30); do [ "$(version)" = "$N" ] && break; sleep 2; done
sleep 6
echo "Updated to: $(version), pid before: $OLDPID, pid now: $(pgrep -x Quay || true)"
cat "$LOG" || true
[ "$(version)" = "$N" ]
codesign --verify --deep --strict "$OLD"
pgrep -x Quay
