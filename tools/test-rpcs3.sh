#!/usr/bin/env bash
# Boot the modded working copy of WWE 2K14 (BLES01937) directly in RPCS3.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
EBOOT="$ROOT/game/PS3_GAME/USRDIR/EBOOT.BIN"
if [ ! -f "$EBOOT" ]; then
  echo "ERROR: $EBOOT not found. Run tools/reset-game.sh first." >&2
  exit 1
fi
# Keep Mesa disk/runtime shader cache bounded on 8 GB shared-VRAM systems
export MESA_SHADER_CACHE_MAX_SIZE="${MESA_SHADER_CACHE_MAX_SIZE:-512M}"
exec rpcs3 --no-gui "$EBOOT" "$@"
