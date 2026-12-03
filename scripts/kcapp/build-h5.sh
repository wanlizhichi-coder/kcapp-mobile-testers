#!/usr/bin/env bash
# Builds kcapp-core/apps/mobile-x H5 bundle and syncs it into cap-shell/www.
# Expected cwd: apps/mobile-x (inside source_repo checkout or local kcapp-core).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TESTERS_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SHELL_DIR="$TESTERS_ROOT/cap-shell"
APP_PWD="$PWD"

if [ ! -f "$APP_PWD/package.json" ]; then
  echo "Expected apps/mobile-x package.json in $APP_PWD" >&2
  exit 1
fi

echo "[kcapp] Installing mobile-x dependencies in $APP_PWD"
if [ -f "$APP_PWD/package-lock.json" ]; then
  npm ci --no-audit --no-fund
else
  npm install --no-audit --no-fund --no-package-lock
fi

echo "[kcapp] Building mobile-x H5 bundle"
npm run build:h5

if [ ! -f "$APP_PWD/dist/h5/index.html" ]; then
  echo "H5 build did not produce $APP_PWD/dist/h5/index.html" >&2
  exit 1
fi

rm -rf "$SHELL_DIR/www"
mkdir -p "$SHELL_DIR/www"
cp -R "$APP_PWD/dist/h5/." "$SHELL_DIR/www/"
echo "[kcapp] Synced dist/h5 -> $SHELL_DIR/www"
