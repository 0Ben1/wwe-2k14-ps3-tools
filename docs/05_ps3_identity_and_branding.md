# WWE 2K14 (PS3 `BLES01937`) — Standalone PS3 Identity & Visual Branding Spec

All offsets, structures, disassembly findings, and asset inventories below were verified directly against unmodified read-only files in `./game/` and decrypted `./mods/eboot/EBOOT.elf`.

---

## 1. Standalone PS3 Game Identity Architecture

### 1.1 Recommended New Title ID: `BLES91937`

- **Original Title ID:** `BLES01937` (EU / PAL Blu-ray disc).
- **Why NOT `BLES01938`:** Verified retail collision — `BLES01938` is the official PAL release of *Terraria* (505 Games, 2013).
- **Why `BLES91937`:**
  - Sony's commercial PAL Blu-ray `BLES` sequence topped out in the `BLES022xx` range (e.g., `BLES02241` *Odin Sphere: Leifthrasir*, 2016). The `BLES9xxxx` range has no official retail game releases (Yuke's own debug/test content IDs inside `EBOOT.elf` even use `BLES99998` / `BLUS99998` / `BLUS99999`).
  - Preserves the exact 9-character format (`BLES` = EU Blu-ray third-party disc, `91937` = clear lineage from `01937`), passes `PARAM.SFO` (`len=10/16`), `PS3_DISC.SFB` (`BLES-91937`, `len=16`), `LIC.DAT` (`BLES91937`), and `makeps3iso` ISO volume ID generation.
  - Because `BLES91937` is not registered on Sony's PSN update servers, real PS3 consoles will never prompt to download official WWE 2K14 v1.01/v1.02 patches over the mod.

### 1.2 Verified On-Disc Identity Files

#### A. `game/PS3_DISC.SFB`
- **Size:** `1,536` (`0x600`) bytes, big-endian, **no checksum or signature**.
- **Layout:**
  - `0x000..0x003`: Magic `".SFB"` (`2E 53 46 42`)
  - `0x004..0x007`: Version `0x00010000` (1.0)
  - `0x020..0x03F`: Entry 0 — key `"HYBRID_FLAG"` (16B padded), `val_off = 0x0200`, `val_len = 0x20` → value `"gu"` (`67 75 00...`, game + update)
  - `0x040..0x05F`: Entry 1 — key `"TITLE_ID"` (16B padded), `val_off = 0x0220`, `val_len = 0x10` → value **`"BLES-01937"`** (`42 4C 45 53 2D 30 31 39 33 37 00...`, **note the hyphen!**)
- **Required Update:** Replace `0x0220..0x0229` with `"BLES-91937"` (exact same 10-byte length, zero-padded to `0x022F`).

#### B. `game/PS3_GAME/PARAM.SFO`
- **Size:** `1,092` (`0x444`) bytes, little-endian `\x00PSF` v1.1 (`key_table=0xE4`, `data_table=0x174`, `13` entries).
- **Exact Entries:**

| # | Key | Format | Len / Max | Data Off | Current Value | Mod Action |
|---:|---|---|---:|---:|---|---|
| 0 | `APP_VER` | `0x0204` UTF-8 | 6 / 8 | `0x0174` | `"01.00"` | Keep `"01.00"` |
| 1 | `ATTRIBUTE` | `0x0404` u32 | 4 / 4 | `0x017C` | `0x00000000` | Keep |
| 2 | `BOOTABLE` | `0x0404` u32 | 4 / 4 | `0x0180` | `1` | Keep |
| 3 | `CATEGORY` | `0x0204` UTF-8 | 3 / 4 | `0x0184` | `"DG"` | Keep (Disc Game) |
| 4 | `LICENSE` | `0x0204` UTF-8 | 401 / 512 | `0x0188` | Sony standard license text | Keep |
| 5 | `NP_COMMUNICATION_ID` | `0x0204` UTF-8 | 13 / 16 | `0x0388` | `"NPWR05041_00"` | **Keep** (Mode 1) or **Remove entry** (Mode 2) |
| 6 | `PARENTAL_LEVEL` | `0x0404` u32 | 4 / 4 | `0x0398` | `7` | Keep |
| 7 | `PS3_SYSTEM_VER` | `0x0204` UTF-8 | 8 / 8 | `0x039C` | `"04.4600"` | Keep (or `"03.5500"` if re-signed to 3.55) |
| 8 | `RESOLUTION` | `0x0404` u32 | 4 / 4 | `0x03A4` | `0x26` (480p/576p/720p) | Keep |
| 9 | `SOUND_FORMAT` | `0x0404` u32 | 4 / 4 | `0x03A8` | `0x107` (LPCM 2/5.1/7.1 + DD) | Keep |
| 10 | `TITLE` | `0x0204` UTF-8 | 9 / 128 | `0x03AC` | `"WWE 2K14"` | **Update** (e.g. `"CJ 2K14"` or mod title, up to 127 bytes + NUL; update `d_len` in index table) |
| 11 | `TITLE_ID` | `0x0204` UTF-8 | 10 / 16 | `0x042C` | `"BLES01937"` | **Update** to `"BLES91937"` (no hyphen!) |
| 12 | `VERSION` | `0x0204` UTF-8 | 6 / 8 | `0x043C` | `"01.01"` | Keep |

- `makeps3iso` (`tools/src/ps3iso-utils/makeps3iso/makeps3iso.c:501`) reads `TITLE` and `TITLE_ID` directly from `PARAM.SFO` and automatically inserts the hyphen (`BLES-91937`) when authoring the ISO metadata.

#### C. `game/PS3_GAME/LICDIR/LIC.DAT`
- **Size:** `65,536` (`0x10000`) bytes, big-endian, **NO cryptographic signature** — validated purely via an IEEE 802.3 CRC-32 checksum!
- **Verified Binary Layout:**
  - `0x0000..0x0007`: Magic `"PS3LICDA"`
  - `0x0008..0x000B`: Version `0x00000001`
  - `0x000C..0x000F`: Flags `0x80000000` (CRC present)
  - `0x0010..0x0013`: Active length `0x00000900` (`2,304` bytes = `0x800` header + `1 × 0x100` entry)
  - `0x0014..0x0017`: Entry table offset `0x00000800`
  - `0x0018..0x001B`: Entry size `0x00000100`
  - `0x001C..0x001F`: Entry count `0x00000001`
  - `0x0020..0x0023`: **CRC-32 = `0x88EA1018`** — **verified exact match** with `zlib.crc32(data[0x0000:0x0020] + b"\x00\x00\x00\x00" + data[0x0024:0x0900]) & 0xFFFFFFFF`!
  - `0x0024..0x07FF`: Zero padding
  - `0x0800`: Entry type byte `0x01` (disc title)
  - `0x0801..0x0809`: ASCII Title ID **`"BLES01937"`** (9 bytes, **no hyphen**)
  - `0x080A..0xFFFF`: Zero padding
- **Validation Behavior:** Real PS3 firmware (`vsh.self` / Cobra ISO mount) checks that `LIC.DAT`'s Title ID matches `PARAM.SFO`'s `TITLE_ID` and that the CRC-32 at `0x20` is valid (mismatched `LIC.DAT` causes PS3 error `80010009` / invalid disc license on real hardware; RPCS3 is permissive but updating `LIC.DAT` ensures 100% real-hardware compatibility).
- **Required Update:** Write `b"BLES91937"` at `0x0801..0x0809`, zero `0x0020..0x0023`, compute `zlib.crc32(buf[:0x0900]) & 0xFFFFFFFF`, and write big-endian u32 to `0x0020..0x0023`.

#### D. `game/PS3_GAME/TROPDIR/NPWR05041_00/TROPHY.TRP`
- **Size:** `3,833,792` (`0x3A7FC0`) bytes, big-endian TRP v1 (`magic = 0xDCA24D00`, `version = 1`, `entries = 50`, `entry_size = 64`, `dev_flag = 0`, no TRP-level SHA-1 header).
- **Contents:** `TROPCONF.SFM`, 6 localized `TROP*.SFM` files, `ICON0.PNG` (`320×176`, 76,246 bytes — WWE 2K14 logo over red background, extracted to `mods/_research/ps3_branding/previews/trophy_ICON0.png`), and 42 trophy icons (`TROP000.PNG`..`TROP041.PNG`).
- **Cryptographic Constraint:** `TROPCONF.SFM` line 1 carries an RSA-2048 Sony signature (`<!--Sce-Np-Trophy-Signature: 4c39b98c...-->`) over the XML including `<npcommid>NPWR05041_00</npcommid>`. Real retail PS3 CFW/HEN firmware validates this signature AND checks it against the `SceNpCommunicationId` + `SceNpCommunicationSignature` hardcoded in `EBOOT.BIN`. You **cannot** rename `NPWR05041_00` in `TROPHY.TRP` on retail CFW/HEN without `sceNpTrophyRegisterContext` failing with `0x80022926` (`SCE_NP_TROPHY_ERROR_INVALID_SIGNATURE`).

#### E. `game/PS3_GAME/PS3LOGO.DAT`
- **Size:** `5,120` bytes (`0x1400`), standard `640×25` 8-bit RGBA PNG (PlayStation 3 boot wordmark). Leave untouched.

#### F. `game/PS3_GAME/SND0.AT3`
- **Size:** `964,056` bytes (`~941 KB`; PS3 XMB hard limit is ~2.4 MB / recommended ≤1–2 MB).
- **Format:** RIFF WAVE little-endian container, **ATRAC3+ (`atrac3p`)**, `48,000 Hz`, stereo (2ch, `FL FR`), `129 kbps` (132 kbps class), duration `0:59.707` (`2,865,936` samples), `smpl` chunk full-track loop (`0` → `2,865,936`).

---

## 2. `EBOOT.elf` & `EBOOT.BIN` Reverse-Engineering Findings

### 2.1 Every Identity String & Constant in `mods/eboot/EBOOT.elf`

In `EBOOT.elf`, both `LOAD` segments map cleanly with `VA = file_offset + 0x10000` (`PHDR[0]`: file `0x0` → VA `0x10000`, `PHDR[1]`: file `0x16F0000` → VA `0x1700000`).

| File Offset | Virtual Addr | Exact Content / Struct | Usage Verified in Disassembly |
|---:|---:|---|---|
| `0x01398B24` | `0x013A8B24` | `"BLUS31277\0"` | `g_titleIdTable[0]` (`0x01756C0C`) — fallback & NA region check (`0x1A25C`) |
| `0x01398B34` | `0x013A8B34` | `"BLES01937\0"` | `g_titleIdTable[1]` (`0x01756C10`) — **EU region check** (`0x1A278`) |
| `0x01398B44` | `0x013A8B44` | `"NPUB31343\0"` | `g_titleIdTable[2]` (`0x01756C14`) — NA PSN digital HDD boot remap |
| `0x01398B54` | `0x013A8B54` | `"NPEB01815\0"` | `g_titleIdTable[3]` (`0x01756C18`) — EU PSN digital HDD boot remap |
| `0x01398B5E` | `0x013A8B5E` | `"NPWR05041\0\0\0"` (12B) | Hardcoded `SceNpCommunicationId` (`0x19E94` → `GameConfig+0x257` → `sceNpTrophyCreateContext`) |
| `0x01398B6A` | `0x013A8B6A` | 128B binary (`21 e8 9a 92...`) | Hardcoded `SceNpCommunicationPassphrase` (`0x19EBC` → `GameConfig+0x263`) |
| `0x01398BEA` | `0x013A8BEA` | 160B binary (`01 00 00 00...`) | Hardcoded `SceNpCommunicationSignature` (`0x19EEC` → `GameConfig+0x2E3` → `sceNpTrophyCreateContext`) |
| `0x01398C8C`–`0x01398D37` | `0x013A8C8C`–`0x013A8D37` | `UP1001-NPUB31343_00`, `EP1001-NPEB01815_00`, test IDs `BLUS99998`, `BLES99998`, `BLUS31015`, `BLUS99999` | PSN Store / Commerce / DLC lookup prefixes (`0x19F4C..0x1A05C`) |
| `0x01398D40` | `0x013A8D40` | `"WWE 2K14\0\0\0\0"` (max 11 chars + NUL) | Hardcoded GameData & SaveData display title (`0x1A29C` → `GameConfig+0x00C`) |
| `0x0139913C` | `0x013A913C` | `"/dev_bdvd/PS3_GAME/USRDIR/"` | Fallback disc USRDIR path |
| `0x013BA5B0` | `0x013CA5B0` | `"%s_SAVE\0"` | SaveData directory format string #1 (`0x59B5A0`) |
| `0x013C37EC` | `0x013D37EC` | `"%s_SAVE\0"` | SaveData directory format string #2 (`0x769F8C`) |
| `0x013C3A1C` / `0x013C3C10` | `0x013D3A1C` / `0x013D3C10` | `"SAVE.DAT\0"` | Main save payload filename inside `<TITLE_ID>_SAVE/` |

Zero occurrences of `/dev_hdd0`, `SAVEDATA`, `SYS-DATA`, `BLJM`, `BLAS`, `BLKS`, `TROPHY`, `TROPDIR`, `PARAM.SFO`, or `LIC.DAT` exist in `EBOOT.elf`.

### 2.2 Verified Runtime Isolation Behavior (Disassembly Proof)

1. **Boot Check (`0x00598B48`):**
   - Calls `cellGameBootCheck` (`0x598BA8`, stub `0x139F67C`).
   - Calls `cellGameGetParamString(CELL_GAME_PARAMID_TITLE_ID /* 0x64 */, 0x01827658, 11)` (`0x598C38`, stub `0x139F52C`) — **dynamically reads `TITLE_ID` from `PARAM.SFO`** into global `g_titleId` (`0x01827658`). Hardcoded `BLUS31277` fallback (`0x598C6C`) ONLY runs on `CELL_GAME_ERROR_PARAM` (`0x8002CB21`).
   - Calls `cellGameContentPermit` (`0x598DC8`, stub `0x139F59C`).

2. **`GameConfig` Init (`0x0001A0F4`):**
   - Copies `g_titleId` (`0x01827658`) directly into `GameConfig+0x0E7`, `+0x118`, `+0x1C3`, and `+0x1F4` when `g_bootType == 1` (`CELL_GAME_GAMETYPE_DISC`).
   - **Region check (`0x1A250..0x1A28C`):** Defaults `region = 1` (NA/US). Only sets `region = 3` (EU/PAL — enables 5-language EN/IT/FR/DE/ES check at `0x59A790` and EU DLC prefix `EP1001-NPEB01815_00`) if `strcmp(g_titleId, "BLES01937") == 0`.
   - Copies hardcoded `"WWE 2K14"` (`0x013A8D40`) → `GameConfig+0x00C`.
   - Copies hardcoded `NPWR05041` (`0x013A8B5E`), passphrase (`0x013A8B6A`), and signature (`0x013A8BEA`) → `GameConfig+0x257/+0x263/+0x2E3`.

3. **Installed Game Data (`/dev_hdd0/game/<DIR>`) (`0x0059B4B0`, `0x00B473D8`, `0x00B48D18`, `0x00B48E44`):**
   - Copies `GameConfig+0x1F4` (= **dynamic `PARAM.SFO` `TITLE_ID`**) into `g_gameDataCfg` (`0x1762710`) and passes it to `cellGameDataCheck(3, dirName, &size)` and `cellGameCreateGameData`.
   - **Result:** Automatically isolated to `/dev_hdd0/game/BLES91937/` with **zero EBOOT patching**.

4. **Save Data (`/dev_hdd0/home/<user>/savedata/<DIR>`) (`0x0059B554..0x0059B600`, `0x00769F7C..0x0076A788`, `0x0078A764..0x0078AEF4`):**
   - Uses `cellSysutil` save functions (`cellSaveDataAutoLoad2`, `cellSaveDataAutoSave2`, `cellSaveDataFixedLoad2`, `cellSaveDataFixedSave2`, `cellSaveDataListAutoLoad`, `cellSaveDataFixedDelete`, `cellSaveDataDelete2`) + `cellSaveData::cellSaveDataListDelete`.
   - Formats `dirName` via `snprintf(buf, 0x20, "%s_SAVE", g_titleId)` (`0x59B5EC` and `0x769FC0`).
   - **Result:** Automatically isolated to `/dev_hdd0/home/<user>/savedata/BLES91937_SAVE/` with **zero EBOOT patching**.

5. **Trophies (`0x009E50F0..0x009E51EC`, `0x009E4DAC..0x009E4FB4`, `0x005A5038..0x005A53F4`):**
   - `0x9E5140..0x9E5160` passes hardcoded `GameConfig+0x257` (`NPWR05041`) and `GameConfig+0x2E3` (160B Sony signature) to `sceNpTrophyCreateContext`, then `0x9E4E2C` calls `sceNpTrophyRegisterContext`.
   - **CRITICAL TRAP (`0x5A50D0` & `0x5A5280`):** In the boot trophy state machine (`0x5A5038`), if **either** `TrophyInit` (State 1) **or** `sceNpTrophyRegisterContext` (State 5) returns any non-zero error (`TrophyMgr+0x2B8 == 1`), the game displays a **fatal error dialog** (`0x5A5114` / `0x5A52D0`) and **halts permanently in State 8**.
   - Therefore, you **cannot** delete `TROPDIR/NPWR05041_00/` or change `NP_COMMUNICATION_ID` without patching `EBOOT.elf`!

### 2.3 Two Valid Deployment Modes (No-Patch vs. Full-Isolation EBOOT Patch)

| Dimension | Mode 1: Untouched `EBOOT.BIN` (Zero Re-Signing) | Mode 2: Patched & Re-Signed `EBOOT.BIN` (100% Isolated) |
|---|---|---|
| Separate XMB entry, Title, Icon, BG, Sound | **Yes** (`BLES91937`) | **Yes** (`BLES91937`) |
| Separate Save Data (`BLES91937_SAVE/`) | **Yes** (dynamic) | **Yes** (dynamic) |
| Separate Game Data (`/dev_hdd0/game/BLES91937/`) | **Yes** (dynamic) | **Yes** (dynamic) |
| Separate from official PSN patches/updates | **Yes** | **Yes** |
| Save/GameData XMB Title label | Still `"WWE 2K14"` | Custom (e.g. `"CJ 2K14"`) |
| EU 5-language region detection (`region = 3`) | Falls back to US (`region = 1`, English only) | **Preserved** (`region = 3`) |
| Trophies | Shares `NPWR05041_00` with unmodified `BLES01937` | **Cleanly disabled** (`TROPDIR` removed; zero collision, zero PSN risk) |
| Real PS3 CFW / HEN + RPCS3 boot risk | **Zero** (official Sony retail 4.46 SELF) | Requires proper 3.55 SELF or FSELF re-signing |

#### Exact Verified Byte Patches for Mode 2 (`mods/eboot/EBOOT.elf`)

| Purpose | File Offset | Virtual Addr | Original Bytes | Patched Bytes | Meaning |
|---|---:|---:|---|---|---|
| Restore EU region match | `0x01398B34` | `0x013A8B34` | `424C4553303139333700` (`"BLES01937\0"`) | `424C4553393139333700` (`"BLES91937\0"`) | `strcmp` sets `region = 3` (EU) |
| Save/GameData display title | `0x01398D40` | `0x013A8D40` | `57574520324B313400000000` (`"WWE 2K14\0..."`) | e.g. `434A20324B31340000000000` (`"CJ 2K14\0..."`, ≤11 chars + NUL) | XMB Save/GameData title |
| Bypass boot Trophy init/reg | `0x005950B4` | `0x005A50B4` | `484404B1 38600001` (`bl 0x9e5564; li r3, 1`) | `60000000 38600006` (`nop; li r3, 6`) | Skip `TrophyInit`, jump straight from State 0 → State 6 (boot continues!) |
| No-op Trophy unlock worker | `0x009D4BBC` | `0x009E4BBC` | `F821FF51` (`stdu r1, -0xb0(r1)`) | `4E800020` (`blr`) | Never calls `sceNpTrophyUnlockTrophy` |
| No-op `sceNpTrophyTerm` | `0x009D5694` | `0x009E5694` | `489BCA91` (`bl 0x13a2124`) | `60000000` (`nop`) | Safe shutdown without initialized trophy lib |

With Mode 2 applied, also **remove `NP_COMMUNICATION_ID`** from `PARAM.SFO` and **delete `PS3_GAME/TROPDIR/`**.

### 2.4 `EBOOT.BIN` SELF Header & Re-Signing Tooling Audit

Verified via `./tools/src/ps3tools/readself` and `./tools/src/ps3tools/readself2` on `game/PS3_GAME/USRDIR/EBOOT.BIN`:

- **Container:** Pure Blu-ray Disc Retail SELF (`magic = 0x53434500`, `header_ver = 2`, `header_type = 1`, **NO NPDRM Control Info type 3**).
- **`key_revision` (`sdk_type`):** `0x001C` (PS3 Firmware 4.30–4.46 retail keyset).
- **`auth_id`:** `0x1010000001000003` (Standard retail PS3 Game Application Auth ID).
- **`vendor_id`:** `0x01000002` (Standard third-party game vendor ID).
- **`app_type`:** `0x00000004` (`APP_TYPE_APP`).
- **`app_version`:** `0x0001000000000000` (`1.0.0`).
- **Control Info:** Type 1 (16-byte all-zero control flags) + Type 2 (file SHA-1 digest + SDK version `0x0000AE38` = decimal `44600` = PS3 SDK `04.4600`).
- **Segments:** 8 program headers (`PHDR[0]` `r-x` `0x16E69E8`B encrypted/uncompressed, `PHDR[1]` `rw-` `0x924C8`B encrypted/uncompressed, `PHDR[2..4]` empty, `PHDR[5]` TLS, `PHDR[6..7]` `LOOS1/LOOS2` PS3 proc/prx params).

**Local Tooling Status (`tools/src/ps3tools/` & `$PATH`):**
- Installed: fail0verflow `ps3tools` (`makeself`, `readself`, `readself2`, `unself`, `unself2`, `sceverify`, `self_rebuilder`, `pkg`, etc.) in `tools/ps3tools-prefix/bin/` and `~/.local/bin/makeself`, plus `rpcs3` (`rpcs3 --headless --decrypt`).
- **Important finding:** `~/.ps3/` key files do **not** currently exist on this machine, and neither `make_fself` nor `scetool` is installed yet.
- **Re-signing requirements if using Mode 2:**
  - **RPCS3:** Accepts an unencrypted ELF directly as `EBOOT.BIN` or an unencrypted FSELF (`key_revision = 0x8000`, `auth_id = 0x1010000001000003`, `vendor_id = 0x01000002`, `app_type = 4`).
  - **Real PS3 CFW (Evilnat/Rebug/Cobra) AND PS3HEN:** Requires either a **3.55-resigned retail Disc SELF** (`makeself app 355 1.0.0 01000002 1010000001000003 10 EBOOT.elf EBOOT.BIN` with 3.55 `app` keys, or `scetool` with `--key-revision=04 --self-type=APP --self-app-version=0001000000000000 --self-auth-id=1010000001000003 --self-vendor-id=01000002 --self-ctrl-flags=...`) **or** an **FSELF** (`make_fself` / `scetool --self-type=APP` fakesign) with HEN/CFW active. For universal CFW + PS3HEN + RPCS3 disc ISO compatibility, **3.55-resigned Disc SELF** (paired with `PS3_SYSTEM_VER = "03.5500"` or `"04.4600"` in `PARAM.SFO`) is the gold standard in PS3 disc modding; **Mode 1** avoids re-signing completely if sharing `NPWR05041_00` trophies is acceptable.

### 2.5 Standalone Identity Checklist (Files to Update)

1. `PS3_GAME/PARAM.SFO` → `TITLE_ID = "BLES91937"`, `TITLE = "<Mod Title>"`; (Mode 2: remove `NP_COMMUNICATION_ID`).
2. `PS3_DISC.SFB` → `0x0220`: `"BLES-91937"` (with hyphen).
3. `PS3_GAME/LICDIR/LIC.DAT` → `0x0801`: `"BLES91937"` (no hyphen) + recompute BE CRC-32 at `0x0020` over `0x0000..0x0900` (with `0x0020..0x0023` zeroed).
4. `PS3_GAME/TROPDIR/NPWR05041_00/` → Keep untouched (Mode 1) **or** delete directory (Mode 2).
5. `PS3_GAME/USRDIR/EBOOT.BIN` → Keep untouched (Mode 1) **or** apply Mode 2 patches to `EBOOT.elf` and re-sign as Disc SELF/FSELF (Mode 2).
6. `PS3_GAME/ICON0.PNG`, `PS3_GAME/PIC1.PNG`, optional `PS3_GAME/PIC0.PNG`, `PS3_GAME/SND0.AT3` → Replace with CJ branding assets (specs in §3.1).
7. `PS3_GAME/PS3LOGO.DAT` → Keep untouched.
8. Build ISO with `makeps3iso` (auto-reads `BLES-91937` from `PARAM.SFO`).

---

## 3. Branding & "Rock Screaming" Visual Asset Inventory

### 3.1 PS3 XMB Assets (`game/PS3_GAME/`)

| File | Current Specs (Verified) | PS3 XMB Requirements & Limits | Current Visual Content |
|---|---|---|---|
| `ICON0.PNG` | `320×176`, 8-bit **RGBA** (alpha), non-interlaced, `41,892` B | Must be `320×176` 32-bit PNG (RGBA supported; keep ≤ ~500 KB) | Transparent **WWE 2K14** logo |
| `PIC1.PNG` | `1920×1080`, 8-bit **RGB** (no alpha), non-interlaced, `2,705,889` B | `1920×1080` 24-bit PNG (RGB recommended; PS3 XMB supports up to ~3–4 MB, keep ≤ 2.7 MB) | **The Rock screaming into WWE mic** over red smoke (full cover art) |
| `PIC0.PNG` | *Not present* (optional) | Optional `1000×560` 32-bit RGBA PNG (rendered over `PIC1.PNG` on right side of XMB) | Can be added for mod title/credits overlay |
| `SND0.AT3` | RIFF WAVE ATRAC3+, `48 kHz` stereo, `129 kbps`, `59.707s`, `964,056` B, looped | ATRAC3 (`66/105/132 kbps`) or ATRAC3+ (`48 kHz` stereo), must be `< 2.4 MB` | WWE 2K14 XMB theme loop |
| `PS3LOGO.DAT` | `640×25`, 8-bit RGBA PNG, `5,120` B | Keep untouched | Standard PS3 boot logo |

### 3.2 Animated Title Logo Video (`game/PS3_GAME/USRDIR/movies/`)

- **`movies/title_logo.bik`** (`13.0 MB`):
  - **Codec:** Bink Video 1 (`BIKi`), **`yuva420p` (WITH ALPHA CHANNEL!)**, `512×256`, `29.97 fps`, `21.52s`, `4,801 kb/s`, no audio stream.
  - **Visual Content (verified via `bik_title_logo_02s/08s/16s.png`):** Shimmering animated **WWE 2K14** logo overlaid on the Title / Press Start screen and Main Menu!
  - *(Note: `movies/season/0500–0700.bik` are 30 Years of WrestleMania era cards, not title branding.)*

### 3.3 Yuke's Inner Texture Pack Format (`0x00000100` Container)

Almost all UI/title/loading textures sit inside:
`EPAC/EPK8` → `Group:Entry` → `PACH[chunk_id]` → `ZLIB` or `BPE ` → **Yuke's Resource Pack (`0x00000100`)**:

```c
// Little-endian header (0x10 bytes)
struct YukesPackHeader {
    uint32_t count;      // number of embedded files
    uint32_t version;    // always 0x00000100
    uint32_t reserved;   // 0
    uint32_t table_off;  // always 0x00000010
};
// Followed by `count` entries of 32 (0x20) bytes each:
struct YukesPackEntry {
    char     name[16];   // null-padded ASCII stem (e.g. "the_rock01")
    char     ext[4];     // null-padded ASCII ext (e.g. "dds\0")
    uint32_t size;       // exact byte size of DDS file
    uint32_t offset;     // byte offset from start of YukesPackHeader (16-byte aligned)
    uint32_t reserved;   // 0
};
```

> **CRITICAL HD vs. SD WARNING:** In `MnLayHD.pac` vs. `MnLaySD.pac`, the DDS textures inside `PACH[0x1B59]` have **identical dimensions and pixel formats**, but `PACH[0x1B58]` (`YXMLBIN VER0003`) holds **different 16:9 HD vs. 4:3 SD layout coordinates**! Never copy whole `EM00`/`CRDI`/`TITL`/`LGAL`/`DOTI` PACH entries between HD and SD — always patch only the DDS entries inside `PACH[0x1B59]` (and mirror to both `*HD.pac` and `*SD.pac`, then run `./tools/sync-arc.sh`).

### 3.4 Priority 1 — "The Rock Screaming" & Title / Main Menu / Credits Artwork

All sample PNG previews are saved in `./mods/_research/ps3_branding/previews/`.

| Asset Description | PAC Path (Mirror HD + SD) | EPAC `Group:Entry` | PACH ID & Codec | Pack Index & Name | Dimensions | DDS Format | Mips | Byte Size | Verified Preview |
|---|---|---|---|---|---|---|---:|---:|---|
| **THE ROCK SCREAMING (with WWE mic cutout!)** | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `MLYE:CRDI` | `0x1B59` (`ZLIB`) | `[3]` (EM00), `[7]` (CRDI): `the_rock01.dds` | **`512×1024`** | **`A8R8G8B8`** (uncompressed 32-bit!) | `0` | `2,097,280` | `em00_the_rock01.png` |
| **The Rock fist-raised + red lightning (pose 2)** | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `MLYE:CRDI` | `0x1B59` (`ZLIB`) | `[5]` (EM00), `[9]` (CRDI): `the_rock03.dds` | `512×1024` | `DXT5` | `0` | `524,416` | `em00_the_rock03.png` |
| **The Rock fist-raised + wide red aura (pose 3)** | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `MLYE:CRDI` | `0x1B59` (`ZLIB`) | `[6]` (EM00), `[10]` (CRDI): `the_rock04.dds` | `1024×1024` | `DXT5` | `0` | `1,048,704` | `em00_the_rock04.png` |
| Red spotlight glow behind Rock | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `MLYE:CRDI` | `0x1B59` (`ZLIB`) | `[2]` (EM00), `[6]` (CRDI): `the_rock00.dds` | `256×256` | `DXT5` | `0` | `65,664` | `em00_the_rock00.png` |
| Red bokeh particles overlay | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `MLYE:EMBG`, `MLYE:CRDI` | `0x1B59` (`ZLIB`) | `[4]`/`[1]`/`[8]`: `the_rock02.dds` | `1024×512` | `DXT5` | `0` | `524,416` | `em00_the_rock02.png` |
| Red smoky menu background | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `EMBG`, `CRDI`, `CAEI`, `OLCF` (×5) | `0x1B59` (`ZLIB`) | `BGtex00.dds` | `1024×512` | `DXT5` | `0` | `524,416` | `em00_BGtex00.png` |
| Wavy red-white menu ribbon | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:EM00`, `MLYE:EMBG` | `0x1B59` (`ZLIB`) | `[7]`/`[2]`: `trance_main.dds` | `1024×512` | `DXT5` | `0` | `524,416` | `em00_trance_main.png` |
| **The Rock loading screen (Brahma Bull)** | `pac/menu/LoadHD.pac` + `LoadSD.pac` | `LOAD:GN01` | `0x0003` (`ZLIB`) | `[0]` `SS01.dds` (`1024×512`), `[1]` `SS02.dds` (`1024×256`), `[2]` `SS03.dds` (`256×128`), `[3..4]` `SS04/SS05.dds` (`128×1024`) | See left | `DXT5` | `0` | `524,416` (SS01) | `load_gn01_SS01.png`, `load_gn00_31_sheet.png` |

> **Important `the_rock01.dds` format note:** Unlike every other texture in `EM00` (which are `DXT5`), `the_rock01.dds` is **uncompressed 32-bit `A8R8G8B8`** (`512×1024`, `2,097,280` bytes = `128`B DDS header + `512×1024×4`). Preserve `A8R8G8B8` (or verify `DXT5` works if size-constrained — `ZLIB` compresses `A8R8G8B8` easily so keeping `A8R8G8B8` guarantees crisp alpha edges for CJ!).

### 3.5 Priority 2 — Title Screen, Splash Screens & Menu WWE 2K14 Logos

| Asset Description | PAC Path (Mirror HD + SD) | EPAC `Group:Entry` (All Languages!) | PACH ID & Codec | Texture Name | Dimensions | Format | Mips | Byte Size | Verified Preview |
|---|---|---|---|---|---|---|---:|---:|---|
| **Press Start text** ("PRESS START BUTTON") | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE/I/F/G/S:TITL` (×5 langs) | `0x1B59` (`ZLIB`) | `[2]` `press_start01.dds` (+ `[1]` `press_start00.dds` `64×8`) | `256×128` | `DXT5` | `0` | `32,896` | `titl_press_start01.png` |
| **Title screen company logo strip** (WWE / 2K / Yuke's) | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE/I/F/G/S:TITL` (×5 langs) | `0x1B59` (`ZLIB`) | `[0]` `comp_logo.dds` | `256×64` | `DXT5` | `0` | `16,512` | `titl_comp_logo.png` |
| **Legal / Copyright splash screen** | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE/I/F/G/S:LGAL` (×5 langs) | `0x1B59` (`ZLIB`) | `[0]` `regaltex.dds` | `1024×512` | `DXT5` | `0` | `524,416` | `lgal_regaltex.png` |
| **"Please Do Not Try This At Home" splash** | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE/I/F/G/S:DOTI` (×5 langs) | `0x1B59` (`ZLIB`) | `[0..5]` `warning01` (`1024×512`), `warning02` (`1024×256`), `warning05/08` (`256×256`), `warning07` (`256×128`), `warning06` (`256×16`) | See left | `DXT5` | `0` | `524,416` (01) | `doti_warning01.png` |
| **Menu header WWE 2K14 logo** | `pac/menu/MnLayHD/SD.pac` (×34), `pac/menu/MnUIHD/SD.pac` (×10), `pac/game2dHD/SD.pac` (×5) | `MLYE:CMSM[40]`, `BESL`, `CAEI`, `CABI`, `CARI`, `IGML`, `OL*`/`OM*` (5 langs); `MENU:UI01/03/04/05/09*/10`; `GA2D..GF2D:BASE/PACH[0x0029][BPE][27]` | `0x1B59` (`ZLIB`) / `0x0001` (`BPE`) / `0x0029` (`BPE`) | `header_logo.dds` | `256×128` | `DXT5` | `0` | `32,896` | `cmsm_header_logo.png` |
| **Loading screen WWE 2K14 logo** | `pac/menu/LoadHD.pac` + `LoadSD.pac` | `LOAD:SC00..SC04`, `SC06..SC10` (×10) | `0x0003` (`ZLIB`) | `[0]` `loadtex_logo.dds` | `256×128` | `DXT5` | `0` | `32,896` | `load_sc00_loadtex_logo.png` |
| **Spinning WWE scratch loading icon + ring** | `pac/_startup.pac` (×2, top-level `PACH[0x1B59]` & `[0x1B5B]`, `BPE`), `MnLayHD/SD` (×9), `MnUIHD/SD` (`UI10`), `LoadHD/SD` (×109), `game2dHD/SD` (×5) | Global loading spinner across boot, menus, and matches | `BPE` / `ZLIB` | `wwelogo_move.dds` (`128×128`) + `wwe_circle.dds` (`256×256`) (+ `CMSM`: `wwe_logo_tex`/`wwe_loop_tex` `128×128`) | `128×128` / `256×256` | `DXT5` | `0` | `16,512` / `65,664` | `startup_wwelogo_move.png` |
| Shop / DLC WWE logo | `pac/menu/MnUIHD.pac` + `MnUISD.pac` | `MENU:UI10` | `0x0001` (`BPE`) | `[30,32,33,34]` `shop_logo{,_s,_i,_f}.dds` | `256×128` | `DXT5` | `0` | `32,896` | `ui10_shop_logo.png` |
| Credits logos | `pac/menu/MnLayHD.pac` + `MnLaySD.pac` | `MLYE:CRDI` | `0x1B59` (`ZLIB`) | `[0]` `2Klogo.dds`, `[2]` `BINKvideo.dds`, `[11]` `Yukeslogo.dds` | `128×128` | `DXT5` | `0` | `16,512` | `crdi_2Klogo.png`, `crdi_Yukeslogo.png` |

### 3.6 Summary of High-Impact "CJ-ification" Targets

To completely rebrand WWE 2K14 into a standalone CJ edition with maximum visual impact and minimal churn:
1. **XMB Identity & Cover:** `ICON0.PNG` (`320×176` RGBA), `PIC1.PNG` (`1920×1080` RGB — CJ replacing Rock screaming!), optional `PIC0.PNG` (`1000×560` RGBA), `SND0.AT3` (ATRAC3+ 48kHz stereo loop), plus `PARAM.SFO` + `PS3_DISC.SFB` + `LIC.DAT` (`BLES91937`).
2. **In-Game Title Screen & Main Menu Rock Cutouts:** Replace `the_rock01.dds` (`512×1024` `A8R8G8B8`), `the_rock03.dds` (`512×1024` `DXT5`), and `the_rock04.dds` (`1024×1024` `DXT5`) in `MLYE:EM00` and `MLYE:CRDI` inside both `MnLayHD.pac` and `MnLaySD.pac` (plus optional `BGtex00.dds` color-shift to Grove Street green!).
3. **Animated Title Logo:** Replace `movies/title_logo.bik` (`512×256` `yuva420p` Bink video with alpha).
4. **Splash & Menu Logos:** Replace `MLYE..MLYS:LGAL` (`regaltex.dds`), `TITL` (`comp_logo.dds`, `press_start01.dds`), `DOTI` (`warning01.dds`), `header_logo.dds` (batch-patched across `MnLayHD/SD`, `MnUIHD/SD`, `game2dHD/SD`), `wwelogo_move.dds` (batch-patched across `_startup.pac`, `MnLay*`, `MnUI*`, `Load*`, `game2d*`), and `LOAD:GN01` (`SS01..SS05.dds` in `LoadHD/SD.pac`).
5. **Post-Edit Sync:** Run `./tools/sync-arc.sh` after any `.pac` edit so `plistPS3.arc` and `plistPS3_4x3.arc` match the new sizes/offsets (`pac/_startup.pac` is a standalone top-level `PACH` loaded directly by `EBOOT.BIN`, check `plistPS3.def` if modified).
