#!/usr/bin/env bash
# Decrypt EBOOT.BIN into mods/eboot/EBOOT.ELF for Ghidra / radare2 analysis and binary patching.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/game/PS3_GAME/USRDIR/EBOOT.BIN"
OUT_DIR="$ROOT/mods/eboot"
mkdir -p "$OUT_DIR"
cp -f "$SRC" "$OUT_DIR/EBOOT.BIN"
QT_QPA_PLATFORM=offscreen rpcs3 --headless --decrypt "$OUT_DIR/EBOOT.BIN"
ls -lh "$OUT_DIR"
