#!/usr/bin/env bash
# Builds an unsigned arm64 iOS Simulator .app wrapping kcapp-core/apps/mobile-x H5 via Capacitor 6.
# Invoked by scripts/build/ios.sh with cwd = apps/mobile-x.
# Output artifact: $PWD/.kcapp-cap-out/App.app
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

echo "[kcapp] Syncing Capacitor iOS project"
npx cap sync ios

cd ios/App
if [ -f Podfile ]; then
  echo "[kcapp] Running pod install"
  pod install
fi

XC_ARGS=()
if [ -d App.xcworkspace ]; then
  XC_ARGS=(-workspace App.xcworkspace)
else
  XC_ARGS=(-project App.xcodeproj)
fi

DD="${RUNNER_TEMP:-/tmp}/kcapp-ios-dd"
rm -rf "$DD"

echo "[kcapp] Building iOS Simulator .app (arm64, unsigned)"
xcodebuild "${XC_ARGS[@]}" \
  -scheme App \
  -configuration "${IOS_CONFIGURATION:-Release}" \
  -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath "$DD" \
  EXCLUDED_ARCHS=x86_64 \
  ONLY_ACTIVE_ARCH=YES \
  CODE_SIGNING_ALLOWED=NO \
  build

APP="$(find "$DD/Build/Products" -maxdepth 2 -path '*iphonesimulator/*.app' -not -name '*Tests*' | head -1)"
if [ -z "$APP" ] || [ ! -d "$APP" ]; then
  echo "iOS Simulator .app not found under $DD/Build/Products" >&2
  exit 1
fi

rm -rf "$APP_PWD/.kcapp-cap-out/App.app"
mkdir -p "$APP_PWD/.kcapp-cap-out"
cp -R "$APP" "$APP_PWD/.kcapp-cap-out/App.app"
echo "[kcapp] Simulator .app ready at $APP_PWD/.kcapp-cap-out/App.app"
