#!/usr/bin/env bash
# Instant zero-extra-space Btrfs CoW reset of game/ from the untouched clean backup.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLEAN="${WWE_2K14_CLEAN_DIR:-$HOME/Games/ps3/games/WWE_2K14_BLES01937_clean}"
TARGET="$ROOT/game"

if [ ! -d "$CLEAN/PS3_GAME" ]; then
  echo "ERROR: Clean backup not found at $CLEAN" >&2
  exit 1
fi

rm -rf "$TARGET"
cp -a --reflink=auto "$CLEAN" "$TARGET"
echo "Reset $TARGET cleanly from $CLEAN (Btrfs reflink — 0 extra space)."
