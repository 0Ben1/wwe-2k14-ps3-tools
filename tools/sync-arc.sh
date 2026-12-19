#!/usr/bin/env bash
# Re-sync plistPS3.arc and plistPS3_4x3.arc after modifying any .pac files in game/PS3_GAME/USRDIR/pac/
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT/tools/arc_sync.py" "$ROOT/game/PS3_GAME/USRDIR" --write
