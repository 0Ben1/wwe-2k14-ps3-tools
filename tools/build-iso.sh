#!/usr/bin/env bash
# Build a real-hardware PS3 ISO from game/ into build/WWE_2K14_BLES01937_mod.iso
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/build/WWE_2K14_BLES01937_mod.iso}"
mkdir -p "$(dirname "$OUT")"
makeps3iso "$ROOT/game" "$OUT"
ls -lh "$OUT"
