# wwe-2k14-ps3-tools

Reverse-engineering format documentation and Python modding tools for **WWE 2K14** on PlayStation 3 (`BLES01937`, Yuke's engine).

## Features

- **Archive & metadata tools (`tools/`)** — `pac_tool.py` (`EPAC`/`EPK8`/`PACH`/`BPE`/`ZLIB`), `arc_sync.py` (`plistPS3.arc` offset/size sync), `pck_tool.py` (big-endian Wwise `AKPK`), and `sfo_tool.py` (`PARAM.SFO`).
- **3D model & animation compilers (`tools/`, `anims/`)** — `jboy_tool.py` (`JBOY`/`YOBJ` character models), `yanm_tool.py` (PS3 `YANM` v4 + `POF0` + `YAT2`), `ifp_parser.py` / `ifp_to_yanm.py` (`.ifp` retargeting to the 109-bone rig), and `build_modern_emotes.py` (60 FPS procedural emote compiler).
- **Workflow helpers (`tools/*.sh`)** — Shell wrappers for ARC syncing, EBOOT decryption, RPCS3 testing, and PS3 ISO building.
- **Format specifications (`docs/`)** — Technical references covering roster slots (`01`), `YOBJ`/`JBOY` models (`02`), movesets & `YANM` v4 (`03`), Wwise/Bink entrances (`04`), and PS3 disc identity (`05`).

## Requirements

- Python 3
- Standard PS3 tooling (`rpcs3`, `makeps3iso`, `vgmstream-cli`, `ffmpeg`) as needed
- Your own clean retail WWE 2K14 PS3 dump (`BLES01937`)

## Status

Shared **as-is / not maintained**. No game assets, ISOs, EBOOTs, or copyrighted files are included.
