#!/usr/bin/env bash
# Downloads and decrypts an encrypted build-log artifact (build-log-android or build-log-ios).
# Usage: bash scripts/kcapp/decrypt-build-log.sh <run_id> [build-log-android|build-log-ios]
set -euo pipefail
RUN=$1
ART=${2:-build-log-android}
REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
PRIV="$HOME/.mobile-agent-testers/${REPO//\//_}.pem"
OUT="runs/$RUN/$ART"
rm -rf "$OUT" && mkdir -p "$OUT/enc"
gh run download "$RUN" -n "$ART" -D "$OUT/enc"
KEY=$(ls "$OUT"/enc/*.key.bin | head -1)
NAME=$(basename "$KEY" .key.bin)
PASS=$(openssl pkeyutl -decrypt -inkey "$PRIV" -pkeyopt rsa_padding_mode:oaep -in "$KEY")
TGZ="$OUT/enc/$NAME.tgz"
openssl enc -d -aes-256-cbc -pbkdf2 -in "$OUT/enc/$NAME.tgz.enc" -pass "pass:$PASS" -out "$TGZ"
unset PASS
tar xzf "$TGZ" -C "$OUT"
rm -rf "$OUT/enc"
echo "Decrypted build log into $OUT"
