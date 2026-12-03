#!/usr/bin/env bash
# Builds an Android debug APK wrapping kcapp-core/apps/mobile-x H5 via Capacitor 6.
# Invoked by scripts/build/android.sh with cwd = apps/mobile-x.
# Output artifact: $PWD/.kcapp-cap-out/app-debug.apk
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TESTERS_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SHELL_DIR="$TESTERS_ROOT/cap-shell"
APP_PWD="$PWD"

bash "$SCRIPT_DIR/build-h5.sh"

cd "$SHELL_DIR"
export CAPACITOR_TELEMETRY=false

echo "[kcapp] Installing Capacitor shell dependencies"
if [ -f package-lock.json ]; then
  npm ci --no-audit --no-fund
else
  npm install --no-audit --no-fund
fi

echo "[kcapp] Syncing Capacitor Android project"
npx cap sync android

echo "[kcapp] Building Android debug APK"
cd android
chmod +x gradlew
./gradlew assembleDebug --build-cache

APK="$(find app/build/outputs/apk/debug -maxdepth 2 -name '*.apk' -not -name '*androidTest*' -not -name '*unaligned*' | head -1)"
if [ -z "$APK" ] || [ ! -f "$APK" ]; then
  echo "Android debug APK not found under $PWD/app/build/outputs/apk/debug" >&2
  exit 1
fi

mkdir -p "$APP_PWD/.kcapp-cap-out"
cp "$APK" "$APP_PWD/.kcapp-cap-out/app-debug.apk"
echo "[kcapp] APK ready at $APP_PWD/.kcapp-cap-out/app-debug.apk"
