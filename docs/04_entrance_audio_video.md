# WWE 2K14 (PS3 / BLES01937) — Entrance System, Wwise Audio & Bink Video Technical Reference

> **Verified against:** Retail `BLES01937` game files under `game/PS3_GAME/USRDIR/` (read-only) and decrypted `mods/eboot/EBOOT.elf` (PPC64 big-endian, TOC `r2 = 0x01757CF0`).  
> **Engine / Middleware:** Yuke's Engine, Audiokinetic Wwise SDK **2012.1** (SoundBank version **65** / `0x41`), RAD Game Tools **Bink 1 (`BIKi`)**.

---

## 1. Wwise Audio Architecture (`sound/*.pck` & `pac/sound.pac`)

### 1.1 AKPK Package Inventory & Binary Format

All four `.pck` files in `game/PS3_GAME/USRDIR/sound/` are **big-endian** Audiokinetic `AKPK` v1 archives.

| File | Size | Banks (`.bnk`) | Streams (`.wem`) | Block Align (`mult`) | Role |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `Game_Sound_E_S.pck` | 9,427,035 B | 43 | 0 | 2048 B | All **Events & Structures** (`_E_S`, `_E`, `_S`) + `Init.bnk` (`0x50C63A23`). Zero audio media (`DIDX=0`). |
| `Game_Sound_M.pck` | 878,878,573 B | 31 | 23,108 | 2048 B | All **Media** (`_M`) banks (750 embedded/prefetch WEMs) + all streamed Entrance Music, Ring Announcer, Crowd, Pyro, SFX `.wem`s. |
| `Comm.pck` | 415,302,075 B | 220 | 13,882 | 2048 B | Match commentary + character-specific (`CH_*`, `CAS_*`) banks (16 embedded WEMs) & mono 24 kHz voice streams. |
| `Game_Sound_RSX.pck` | 14,647,398 B | 0 | 1,398 | **128 B** | 1,398 small low-latency SFX streams (128-byte aligned). |

**Verified AKPK Header Layout (Big-Endian):**
```c
struct AkpkHeader {
    char     magic[4];      // "AKPK"
    uint32_t headerSize;    // Total bytes from offset 0x08 to end of tables
    uint32_t version;       // 1
    uint32_t langMapSize;   // 36 bytes in all 4 files
    uint32_t bankTableSize; // 4 + 20 * numBanks
    uint32_t wemTableSize;  // 4 + 20 * numStreams
    uint32_t extTableSize;  // 4 (0 external entries in all 4 files)
};

// Language section (36 bytes, verified raw in all 4 .pck files):
// IMPORTANT: PS3 AKPK language strings are NULL-TERMINATED ASCII (NOT UTF-16!).
//   lang_id = 0 -> "sfx"
//   lang_id = 1 -> "english(us)"

struct AkpkEntry {          // 20 bytes, sorted ascending by (id, lang_id)
    uint32_t id;            // Bank FNV-1 hash ID or WEM Source ID
    uint32_t blockAlign;    // 2048 (0x800) or 128 (0x80 in RSX)
    uint32_t size;          // Exact payload byte size
    uint32_t offsetBlocks;  // Byte offset = offsetBlocks * blockAlign
    uint32_t langId;        // 0 = "sfx", 1 = "english(us)"
};
```

> **Sorting rule:** Wwise's `CAkFilePackageLUT` performs binary search on the `AkpkEntry` arrays. When appending a new `.wem` to `Game_Sound_M.pck`, keep the WEM table sorted ascending by `id` (and `langId` if duplicate IDs exist), and pad payload offsets to `blockAlign = 2048` bytes.

---

### 1.2 Codec Audit Across All Game `.wem` Streams & `EBOOT.elf`

**Every single shipped `.wem`** across all 4 `.pck` files (38,388 streamed WEMs + 766 bank-embedded WEMs = **39,154 total**) is:
- Container: **`RIFX`** (big-endian RIFF `WAVE`)
- Format tag: **`0xFFFF`** (**Audiokinetic Custom Vorbis**, `fmt ` size = `0x42` / 66 bytes, `cbSize = 48`)
- Sample rates: Entrance music uses **32000 Hz** or **44100 Hz** stereo (`dwChannelMask = 0x3`, FL/FR); voice/announcer uses 24000 Hz or 32000 Hz mono.

#### Representative Entrance Theme `.wem` Inspection (`vgmstream-cli -m` + Binary Header)

| Music Event | Superstar | WEM Stream ID | Size (B) | Prefetch in `Entrance_Music_M.bnk` | SR / Ch | Loop Start → End (samples) | Duration / Bitrate |
| :--- | :--- | ---: | ---: | ---: | :---: | :--- | :--- |
| `Play_MUS_0100_0_0` | The Rock | `346044019` (`0x14A03673`) | 1,060,687 | 29,208 B (exact prefix) | 32 kHz / 2ch | `1,949,440` → `3,936,991` (1:00.92 → 2:03.03) | 2:03.03 / 68 kbps |
| `Play_MUS_0101_0_0` | Stone Cold | `509942438` (`0x1E651AA6`) | 1,096,799 | 30,767 B (exact prefix) | 32 kHz / 2ch | `1,898,336` → `3,934,207` (0:59.32 → 2:02.94) | 2:02.94 / 71 kbps |
| `Play_MUS_0102_0_0` | Triple H | `703601209` (`0x29F01A39`) | 864,562 | 29,084 B (exact prefix) | 32 kHz / 2ch | `667,370` → `3,197,403` (0:20.86 → 1:39.92) | 1:39.92 / 69 kbps |
| `Play_MUS_0103_0_0` | Undertaker | `565837836` (`0x21BA000C`) | 713,018 | 27,570 B (exact prefix) | 32 kHz / 2ch | `144,672` → `2,899,711` (0:04.52 → 1:30.62) | 1:30.62 / 62 kbps |
| `Play_MUS_0104_0_0` | Chris Jericho | `19507` (`0x00004C33`) | 872,245 | 29,427 B (exact prefix) | 32 kHz / 2ch | `140,603` → `3,275,093` (0:04.39 → 1:42.35) | 1:42.35 / 68 kbps |

**Verified `RIFX` Vorbis `.wem` Chunk Layout (Entrance Themes, Big-Endian):**
- `0x0000`: `RIFX` + `uint32_be riffSize` (`fileSize - 8`) + `WAVE`
- `0x000C`: `fmt ` (size `0x42` = 66 B):
  - `+0x00`: `wFormatTag = 0xFFFF`, `nChannels = 2`, `nSamplesPerSec = 32000`, `nAvgBytesPerSec`, `nBlockAlign = 0`, `wBitsPerSample = 0`, `cbSize = 48`
  - `+0x12`: `u16 = 0x0010`, `dwChannelMask = 0x00000003` (FL|FR)
  - `+0x18..+0x41` (42 B Wwise Vorbis v65 header): `dwTotalPCMFrames`, `dwLoopStartPacketOffset`, `dwLoopEndPacketOffset`, `uLoopBeginExtra/EndExtra`, `dwSeekTableSize`, `dwVorbisDataOffset`, `uMaxPacketSize/Header`, `dwSetupPacketOffset (0x33F4)`, `dwFirstAudioPacketOffset (0x3594)`, `uCodebookHash (0x60839BF7)`, `bBlocksize0Pow (0x08=256)`, `bBlocksize1Pow (0x0B=2048)`
- `0x0056`: `cue ` (52 B): 2 cue points (loop start, loop end)
- `0x0092`: `smpl` (60 B): 1 loop region (`loopStart`, `loopEnd = totalSamples - 1`)
- `0x00D6`: `data` (payload starts at `0x00DE`)
- **Prefetch mechanism:** `Entrance_Music_M.bnk` (`0x9A4847CB`, 3,808,186 B in `Game_Sound_M.pck`) contains 143 `DIDX`/`DATA` entries. Each prefetch blob is a **byte-for-byte exact prefix** (first 27–31 KB) of its corresponding `.wem` stream in `Game_Sound_M.pck`, matching `SoundSFX.uInMemoryMediaSize` when `stream_type = 2`.

#### Assembly-Verified Supported Codecs in `EBOOT.elf` (NO Patching Required!)

Disassembly of `AkFileParser::Parse` (`0x00F31914`) and `CAkEffectsMgr::AllocCodecSrc` (`0x00F13340`) proves WWE 2K14 PS3 natively accepts **three** big-endian `RIFX` codecs (and rejects little-endian `RIFF` at `0x00F31A3C`):

| Codec | HIRC `plugin_id` | `fmt ` `wFormatTag` | Bank Class (`EBOOT.elf`) | File/Stream Class (`EBOOT.elf`) | `EBOOT.elf` Check / Dispatch | Linux Pure-Python Encode? |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| **Wwise PCM (16-bit BE)** | `0x00010001` | **`0xFFFE`** | `CAkSrcBankPCM` (`0x00F2C2B4`, vt `0x017033D8`) | `CAkSrcFilePCM` (`0x00F2E754`, vt `0x017034D8`) | Hardcoded `codecID == 1` at `0x00F133B4`, `cmpw 0xFFFE` at `0x00F2E7D8` | **YES** (zero deps + `ffmpeg`) |
| **Wwise 4-bit IMA ADPCM** | `0x00020001` | **`0x0002`** *(NOT `0x8311`!)* | `CAkSrcBankADPCM` (`0x00F2AE38`, vt `0x01703328`) | `CAkSrcFileADPCM` (`0x00F2B660`, vt `0x01703378`) | Hardcoded `codecID == 2` at `0x00F133C8`, **`cmpwi r9, 2`** at `0x00F2B6E4`, IMA step table at `0x016BD120` | **YES** (4:1 ratio, verified!) |
| **Wwise Custom Vorbis** | `0x00040001` | **`0xFFFF`** | `CAkSrcBankVorbis` (`0x00F464E4`, vt `0x01703F08`) | `CAkSrcFileVorbis` (`0x00F47200`, vt `0x01703F58`) | Registered plugin lookup (`0x00F133D8`), `cmpw 0xFFFF` at `0x00F47294` | Needs Wwise 2012.1 `WwiseCLI.exe` under Wine |

> **Critical Warning on ADPCM Format Tag:** Later Wwise SDKs (2015+) changed Wwise IMA ADPCM's `wFormatTag` to `0x8311`, **but WWE 2K14 PS3 (Wwise 2012.1 / Bank v65) strictly requires `wFormatTag = 0x0002`**, verified directly at `0x00F2B6E4` (`cmpwi cr7, r9, 2`). Both synthetic `0xFFFE` (PCM) and `0x0002` (Wwise IMA ADPCM) `.wem` files were generated and verified error-free with `vgmstream-cli -m` and decoded to WAV.

**Verified Binary Specs for Self-Encoded PS3 `.wem` Files:**
- **Wwise 4-bit IMA ADPCM (`0x0002`, RECOMMENDED — 4:1 compression, ~7.2 MB for 3:22 @ 32 kHz stereo):**
  - `RIFX` + `riffSize` (BE) + `WAVE`
  - `fmt ` (24 B BE): `wFormatTag=0x0002`, `nChannels=2`, `nSamplesPerSec=32000` (or `44100`), `nAvgBytesPerSec=(sr * 72)//64`, `nBlockAlign=72` (`36 * nChannels`), `wBitsPerSample=4`, `cbSize=6`, `wSamplesPerBlock=64 (0x0040)`, `dwChannelMask=0x00000003`
  - `smpl` (60 B BE, optional for looping): `numLoops=1`, `loopStart=0`, `loopEnd=totalSamples - 1`
  - `data` (BE size + payload): interleaved 36-byte per-channel blocks (`36 B Left` + `36 B Right` = `72 B` = **64 PCM samples**; verified via `0x00F2B7CC: slwi r9, r8, 6; divwu r9, r9, r11`). Each 36-byte channel block has a 4-byte header `struct.pack(">hBB", predictor_s16be, step_index_0_to_88, 0)` (verified **big-endian `int16`** via `vgmstream-cli`) followed by 32 bytes of 4-bit IMA nibbles (**low nibble first**, high nibble second).
- **Wwise 16-bit Big-Endian PCM (`0xFFFE`, SIMPLEST — ~25.8 MB for 3:22 @ 32 kHz stereo):**
  - `fmt ` (24 B BE): `wFormatTag=0xFFFE`, `nChannels=2`, `nSamplesPerSec=32000`, `nAvgBytesPerSec=128000`, `nBlockAlign=4`, `wBitsPerSample=16`, `cbSize=6`, `wValidBits=0`, `dwChannelMask=0x00000003`
  - `smpl` (60 B BE, optional) + `data` (raw interleaved `s16be` from `ffmpeg -f s16be -ac 2 -ar 32000`).

---

### 1.3 Complete Entrance Music Mapping Chain (Character → Wwise Event → `.wem`)

The complete runtime resolution chain was verified across `pac/ch/chEtc.pac`, `pac/DLC.pac`, `pac/misc05_save.pac`, `pac/sound.pac`, `EBOOT.elf`, and `Game_Sound_E_S.pck`:

```
CHAR/PRO (chEtc.pac, 3260 B/char)
  └─ offset +0x0240 (u16 LE): Music ID (e.g. 100 = The Rock, 558 = unused slot, 903 = Shield)
       │
       ├─ If standard ID (100..599, e.g. 100, 558): (base_id = id, variation = 0)
       └─ If variation/faction alias (e.g. 669→363_1, 753→351_1, 903→367_9, 902→278_9, 904→370_9):
            resolved via ENEX/LSD[0x02] (pac/DLC.pac) ↔ MEMU (pac/misc05_save.pac) by string_id
       │
       ▼  EBOOT.elf @ 0x013DC17C ("%04d", "%MUSICID%", "%VARIATION%", "%MUSICMODE%", "_Patch%d")
       │  (Optional patch suffix from pac/sound.pac -> DUPL/0000/0x000C = Generic\MusicPatch.bin)
       ▼
  Event String: "Play_MUS_%04d_%d_%d"
       │   ├─ MUSICMODE = 0: Entrance playback (immediate Play from 0:00)
       │   ├─ MUSICMODE = 1: Victory / Winning playback (Play + Wwise Seek action 0x1E03 into chorus, e.g. 4750.0 ms)
       │   └─ MUSICMODE = 2: Delayed / Fade-in playback (Play with Action prop 0x0D = 15000 ms)
       │
       ▼  Wwise FNV-1 32-bit lowercase hash (init=0x811C9DC5, prime=0x01000193)
       ▼
  Game_Sound_E_S.pck -> Bank "Entrance_Music_E_S" (id=0xE85DDA21, 55,591 B, 1,883 HIRC objects)
       ├─ Type 4 Event       (889 total; 876/889 cracked!)
       ├─ Type 3 EventAction (685 total: 0x0403 Play, 0x1E03 Seek, 0x0102 Stop)
       ├─ Type 5 RanSeqCntr  (163 total; child of ActorMixer 0x078CE9F2)
       └─ Type 2 SoundSFX    (143 total; plugin_id=0x00040001, stream_type=2 Prefetch)
            ├─ Prefetch (first ~28 KB): Game_Sound_M.pck -> Bank "Entrance_Music_M" (0x9A4847CB, 143 DIDX entries)
            └─ Full stream:             Game_Sound_M.pck -> WEM stream (id=source_id, lang=0 "sfx")
```

#### Supporting Tables in `pac/sound.pac` & `pac/misc05_save.pac`

- **`pac/sound.pac`** (`EPAC`, Group `SOND` → `DUPL` + `GCOM`; developer manifest embedded in `DUPL/007_id0309/0x00C8`):
  - `DUPL/000_id0000`: `0x000A` = `CrowdsRating.bin`, `0x000B` = `SSWeight.bin`, `0x000C` = `MusicPatch.bin` (16 B, empty on base disc — overrides `Play_MUS_*` with `_Patch%d`).
  - `DUPL/001_id0064`: `0x000A` = `SFXConvert.bin` (2,176 × 68 B mapping numeric SFX IDs like `400200` → Wwise event names like `Play_306_SVR11_pyro_RobVanDam`), `0x000B` = `SFXSettingsID.bin` (538 × 8 B), `0x000C` = `SFXSettingsString.bin` (538 × 68 B menu/UI event names), `0x000E` = `HavokEventName.bin`, `0x000F` = `ObjectConvert.bin`.
  - `DUPL/002_id00C8`: All 16 Ring Announcer (`RA*1001`) tables (see Section 3.4).
  - `DUPL/003_id012C` & `004_id012D`: Match Commentary scripts & tables.
  - `DUPL/005_id0190`: Crowd Chants (`CrowdChantsScript.bin`, `ChantsConvert.bin`).
  - `DUPL/006_id0258`: `VOLTAGEDATA.BIN` (`DSTV0001`, crowd voltage).
  - `GCOM/000_id0064`: `GCMG`/`GCMA`/`GCMS` (244 `.bnk` SoundBank loading map).
- **`pac/misc05_save.pac` → `004_id0006_RAW.bin` (`MEMU`, 1,808 B):** Jukebox / Menu Music registry. Header `b"MEMU"` + `u32 count = 150`, followed by 150 × 12-byte records:
  ```c
  struct MemuEntry { // 12 bytes LE
      uint32_t stringId;   // pac/string.pac SDB ID (0x2455..0x24DD; 0 = empty)
      uint32_t reserved;   // 0
      uint16_t musicId;    // Base MUS ID (0xFFFF = unused/DLC slot)
      uint8_t  variation;  // 0, 1, 2, 3, or 9 (faction themes: 367_9 Shield, 278_9 3MB, 370_9 PTP)
      uint8_t  flags;      // 0 = enabled, 1 = default/unlockable, 2 = disabled/empty
  };
  ```
  - **121 active tracks**, **29 empty (`0xFFFF`) slots** (14 reserved DLC names + **15 completely blank slots `[135..149]`**), plus 23 placeholder strings in `pac/string.pac` (`sid 9438` `'T_9438 (MUSIC 138)'` .. `sid 9460` `'T_9460 (MUSIC 160)'`).

---

### 1.4 Cleanest Zero-Overwrite Injection Method for CJ's Entrance Theme

**Input file verified (`ffprobe`):** `/path/to/entrance_theme.mp4` — Duration `3:22.00`, Video H.264 1280×720 29.97 fps, Audio AAC-LC 44100 Hz stereo 127 kbps.

#### Available Pre-Wired Unused Slots (Zero Overwrite of Any Fighter or DLC!)

`Entrance_Music_E_S.bnk` contains **27 completely unused, pre-wired 3-mode Original Theme slots** whose Events (`Play_MUS_XXXX_0_0`, `_0_1`, `_0_2`), EventActions, and `RanSeqCntr` objects **already exist and are already parented under `ActorMixer 0x078CE9F2`** (so they automatically inherit the Entrance Music volume slider, arena reverb toggle, and `Stop_Entrance_Music`):

`MUS_0520`, `0535`, `0540`, `0541`, `0542`, `0545`, `0546`, `0551`, `0553`, **`0558`**, `0559`–`0576`.

**Recommended Slot for CJ: `Music ID = 558` (`MUS_0558`, `variation = 0`)**
- Existing Event IDs in `Entrance_Music_E_S.bnk`:
  - `Play_MUS_0558_0_0` = `0x06259530` → Action `0x1766E5A2` (Play `0x060DAE43`)
  - `Play_MUS_0558_0_1` = `0x06259531` → Action `0x20F98213` (Play `0x060DAE43`)
  - `Play_MUS_0558_0_2` = `0x06259532` → Action `0x3A232309` (Play `0x060DAE43`, prop `0x0D = 15000 ms`)
- Existing `RanSeqCntr`: `0x060DAE43` (66 bytes, already registered in `ActorMixer 0x078CE9F2` children, currently ends with `00000000 0000` = 0 children, 0 playlist items).

#### Exact Step-by-Step Injection Recipe

1. **Encode CJ's audio to big-endian `RIFX` Wwise IMA ADPCM (`0x0002`) `.wem` (or PCM `0xFFFE`):**
   - Extract PCM with `ffmpeg -i "/path/to/entrance_theme.mp4" -vn -ac 2 -ar 32000 -f s16be cj_theme.raw` (or keep 44100 Hz; 32000 Hz stereo ADPCM is ~7.2 MB and matches official themes).
   - Encode to `RIFX` Wwise 4-bit IMA ADPCM (`wFormatTag = 0x0002`, `nBlockAlign = 72`, `int16_be` predictor per 36 B channel block, low-nibble first, with `smpl` loop chunk `0 .. totalSamples-1`) — OR wrap raw `s16be` directly as Wwise PCM (`wFormatTag = 0xFFFE`, ~25.8 MB).
   - Pick an unused 32-bit WEM ID (e.g. `0x7F000558` = `2130707800`, verify not in `Game_Sound_M.pck`).
   - Verify output with `vgmstream-cli -m` and test-decode to `.wav`.
2. **Inject the new `.wem` into `sound/Game_Sound_M.pck`:**
   - Append the new `.wem` payload aligned to a 2048-byte (`0x800`) boundary at the end of `Game_Sound_M.pck`.
   - Insert its 20-byte `AkpkEntry(id=0x7F000558, mult=2048, size=wem_len, offsetBlocks=off//2048, langId=0)` into the WEM table in **sorted ascending `id` order**, incrementing `wemTableSize` by 20, `headerSize` by 20, and updating `offsetBlocks` of all banks/streams shifted if the header grows past a 2048-byte sector boundary! (Note: `Game_Sound_M.pck`'s current header is `0x71000` bytes; check padding at end of header before shifting data.)
3. **Wire `MUS_0558` in `sound/Game_Sound_E_S.pck` → `Entrance_Music_E_S.bnk` (`0xE85DDA21`):**
   - **Append one 56-byte HIRC Type 2 (`SoundSFX`) object** (using `stream_type = 1` **Pure Streaming without prefetch** — so `Entrance_Music_M.bnk` does **NOT** need to be touched at all!):
     - Choose unused HIRC ID, e.g. `0x7F010558`.
     - **Important v65 byte layout difference:** Unlike `stream_type = 2` (64 B), **`stream_type = 1` omits the 8-byte `uFileOffset` + `uInMemoryMediaSize` fields** (total payload = **56 bytes**):
       - `+0x00` (`u32`): `0x7F010558` (SoundSFX ID)
       - `+0x04` (`u32`): `0x00020001` (Wwise IMA ADPCM) or `0x00010001` (Wwise PCM)
       - `+0x08` (`u32`): `0x00000001` (`stream_type = 1`, Streamed without prefetch)
       - `+0x0C` (`u32`): `0x7F000558` (`audioID` = WEM ID)
       - `+0x10` (`u32`): `0x7F000558` (`sourceID` = WEM ID)
       - `+0x14` (`u8`):  `0x00` (`sourceBits`: non-language-specific `sfx`, `lang=0`)
       - `+0x15..+0x37` (35 B): `NodeBaseParams` copied from an active `Entrance_Music_E_S` `SoundSFX` (`0x09477532[0x1D:]`), replacing `directParentId` (`+0x15+0x06` = `+0x1B`) with `0x060DAE43` (`RanSeqCntr` ID).
   - **Extend `RanSeqCntr 0x060DAE43` by +12 bytes** (66 B → 78 B): replace the trailing 6 zero bytes (`00000000 0000`) with `00000001 7F010558 0001 7F010558 0000C350` (`numChildren=1, child=0x7F010558, numPlaylist=1, playID=0x7F010558, weight=50000`).
   - Increment `HIRC` object count (`1883 → 1884`), `HIRC` chunk size, and update `Entrance_Music_E_S`'s size/offset in `Game_Sound_E_S.pck`.
4. **Assign `558` to CJ:**
   - Set `CHAR/PRO +0x0240 = 558` (and mirror `+0x0250 = 558`) in `pac/ch/chEtc.pac` (and CJ's save/POFO/moveset if created via CAS).
   - *(Optional UI visibility)* Add `(val=558, unk=0xFFFF, sid=9438)` to `pac/DLC.pac` → `ENEX/LSD[0x02]`, add `(sid=9438, 0, mid=558, var=0, flag=0)` to an empty slot in `pac/misc05_save.pac` → `MEMU[135]`, and edit string `9438` (`'T_9438 (MUSIC 138)'`) in `pac/string.pac` to `'CJ - HERE WE GO AGAIN'` so it is also selectable in Create-An-Entrance & WWE Jukebox! (Remember to run `./tools/sync-arc.sh` after editing any `.pac`.)

---

## 2. Titantron, Minitron & Stage Video System (`.bik`)

### 2.1 File Locations, Naming Conventions & Resolutions

Every entrance video in WWE 2K14 PS3 is **Bink 1 (`BIKi`)** with **`num_audio = 0` (100% silent — all entrance audio comes exclusively from Wwise)**.

| Container / Path | EBOOT Format String | Entry Count | Resolution | Pixel Format & `flags` | Frame Rate | Purpose |
| :--- | :--- | ---: | :---: | :---: | :---: | :--- |
| `movies/titantron/*.bik` | `movies/titantron/%03d%s` (`@0x013A9EAC`) | 115 (+1 w/ alpha: `685.bik`) | **320 × 320** | `yuv420p` (`flags=0x00000000`) | 29.97 fps (`10000000/333667`) | **Superstar & Generic Titantrons** (`100.bik`–`366.bik` = char ID, `400`–`404` = stables, `600`–`822` = legends/shows, `999.bik` = None/blank 34 KB). Stretched to screen UVs. |
| `movies/titantron/500..550`, `950..972` | `movies/titantron/%s%s` (`@0x013A9E8C`) | 41 | **880 × 720** | `yuva420p` (`flags=0x00100000`, **alpha**) | 30.00 / 29.97 fps | **Matchup / Show / Arena Graphic Video Overlays** (`500`–`550` = 19 files, `950`–`972` = 22 files). |
| `movies/title_logo.bik` | `movies/title_logo.bik` | 1 | **512 × 256** | `yuva420p` (`flags=0x00100000`, **alpha**) | 29.97 fps | Title screen animated logo (645 frames, 12.9 MB). |
| `movies/season/*.bik` | `%smovies/season/%04d.bik` | 6 (`0500`–`0505`) | **1024 × 512** | `yuv420p` (`flags=0x00000000`) | 29.97 fps | 30 Years of WrestleMania mode bumpers (`.pam` holds the 27 full-length H.264/PAMF video packages). |
| `pac/evt/evtmov.pac` → `MVSW` | `MVSW/M%03d` (`@0x0139A5D8`) | 49 (`M100`–`M909`) | **256 × 256** | `yuv420p` (`flags=0x00000000`) | 29.97 fps | **Superstar Walltron / Side-Tron** (raw un-compressed `BIKi` inside EPAC; `M909` = generic default). |
| `pac/evt/evtmov.pac` → `MVSB` | `MVSB/M%03d` (`@0x0139A5F4`) | 54 (`M100`–`M991`) | **256 × 128** | `yuv420p` (`flags=0x00000000`) | 29.97 fps | **Superstar Minitron / Ribbon / Stage Banner** (raw `BIKi`; `M909` = generic default). |
| `pac/evt/evtmov.pac` → `MOV ` | `MOV/M%03d` (`@0x0139A5D8`) | 30 (`M000`–`M056`) | **256 × 256** | `yuv420p` (`flags=0x00000000`) | 29.97 / 30 fps | **Arena Stage Background Movies** (assigned per arena in `misc01_start.pac` → `STG`). |
| `pac/evt/evtmov.pac` → `MOVT` | `/MOVT/M%03d` (`@0x01398B19`) | 27 (`M000`–`M055`) | **640 × 640** | `yuva420p` (`flags=0x00100000`, **alpha**) | 29.97 fps | **Arena Show Transition Stingers** (32–48 frames). |
| `pac/evt/evtmov_2.pac` → `MVAB` | `MVAB/M%03d` (`@0x0139A5E4`) | 25 (`M000`–`M056`) | **256 × 128** | `yuv420p` (`flags=0x00000000`) | 29.97 fps | **Arena Apron / Banner Movies**. |
| `pac/evt/evtmov2.pac` & `evtmov2_2.pac` → `MOVN` | `MOVN/M%03d` (`@0x0139A670`) | 56 + 33 | **1280 × 400** | `yuva420p` (`flags=0x00100000`, **alpha**) | 30 / 29.97 fps | **Entrance Nameplate Video Overlays**. |
| `pac/evt/evtmov3.pac` → `MOVL` | `MOVL/M%03d` (`@0x0139A678`) | 45 (`M000`–`M055`) | **1280 × 280** | `yuva420p` (`flags=0x00100000`, **alpha**) | 30 / 29.97 fps | **Lower-Third / Championship Matchup Overlays**. |

### 2.2 Bink 1 (`BIKi`) Header Specification (Little-Endian, 44 Bytes)

Verified across all 157 `movies/titantron/*.bik` files and `evtmov*.pac` entries:
```c
struct Bink1Header {            // 44 bytes, Little-Endian
    char     magic[4];          // "BIKi" (Bink 1 rev i; NOT KB2 / Bink 2!)
    uint32_t fileSizeMinus8;    // Exact file size - 8
    uint32_t numFrames;         // Titantrons: 120 .. 2391 frames (typically 530..900 = 18..30s)
    uint32_t maxFrameSize;      // Largest compressed frame in bytes
    uint32_t numFrames2;        // Same as numFrames
    uint32_t width;             // 320 (titantron), 256 (MVSW/MVSB), 880 (overlay)
    uint32_t height;            // 320 (titantron), 256 (MVSW), 128 (MVSB), 720 (overlay)
    uint32_t fpsNumerator;      // 10000000
    uint32_t fpsDenominator;    // 333667 (29.97003 fps) or 333333 (30.00003 fps)
    uint32_t videoFlags;        // 0x00000000 (opaque YUV420) or 0x00100000 (alpha plane)
    uint32_t numAudioTracks;    // 0 (ALWAYS 0 — silent video!)
};
```
- Typical titantron (`320×320`) bitrate: **~2,400 kbps** (~300 KB/sec, 5.3–9.2 MB per 18–30s loop).
- `movies/titantron/` is loaded directly from loose filesystem (`movies/titantron/%03d.bik`) — **NOT** indexed in `plistPS3.arc`! Adding a brand-new `movies/titantron/558.bik` (or CJ's character ID `<cid>.bik`) requires zero `.arc` rebuilds.
- Conversely, `pac/evt/evtmov.pac` (`MVSW`/`MVSB` minitrons/walltrons) IS an `EPAC` archive indexed in `plistPS3.arc`, so adding/editing `M<cid>` inside `evtmov.pac` requires repacking + `./tools/sync-arc.sh`.

### 2.3 Encoding `.bik` Files on Linux (Verified Toolchain Status)

- **`ffmpeg` (`ffprobe` installed at `/usr/bin/ffmpeg`):** Supports **decoding** `binkvideo`, **does NOT have a Bink encoder** (confirmed via `ffmpeg -encoders | grep -i bink` → empty; no open-source Bink 1 encoder exists).
- **Required Encoder:** **RAD Video Tools** (freeware Windows CLI `binkc.exe` / GUI `radvideo.exe` from RAD Game Tools — **must be Bink 1, NOT Bink 2**).
- **`/usr/bin/wine` IS installed** on this Linux system, so `binkc.exe` runs directly headlessly under Wine!
- **Verified Linux → Bink 1 Pipeline:**
  1. Prepare silent intermediate video with `ffmpeg`:
     - **Titantron:** `ffmpeg -i input.mp4 -an -vf "scale=320:320" -r 30000/1001 -c:v rawvideo -pix_fmt bgr24 titantron_320.avi` (or uncompressed/MJPEG AVI).
     - **Walltron (`MVSW`):** `-vf "scale=256:256"`; **Minitron (`MVSB`):** `-vf "scale=256:128"`.
  2. Encode with RAD Video Tools under Wine:
     - `wine binkc.exe titantron_320.avi 558.bik /D300000 /L0 /#` (`/D300000` ≈ 300 KB/s = 2.4 Mbps target data rate, `/L0` no audio, Bink 1 `BIKi` format).
  3. Verify header matches `magic=BIKi, 320x320, num_audio=0, flags=0x0` with `ffprobe` and `inspect_bik.py`.

---

## 3. Entrance Definitions, Motions, Presets & Ring Announcer

### 3.1 Per-Superstar Entrance Assignment Struct (`pac/ch/chEtc.pac`)

Every default roster slot (`0..500`, 501 total) is stored in **`game/PS3_GAME/USRDIR/pac/ch/chEtc.pac`** (`EPAC`, Group `CHAR`):
- **`CHAR/DAT`** (PACH of 501 BPE-compressed **208-byte POFO** structs, IDs `0x0000..0x01F4`):
  - `+0x04` (`u16` LE): Character ID (`100` = The Rock, `103` = Undertaker, `322` = Alberto Del Rio, etc.)
  - `+0x08` (`u16` LE): Slot / Model ID
  - `+0x0A` (`u16` LE): Name String ID 1 (`0xEAC4` = `60100` `'THE ROCK'` in `string.pac` `5000`)
  - `+0x0C` (`u16` LE): Name String ID 2 (`0xF294` = `62100`, lowercase/HUD)
  - `+0x0E` (`u16` LE): Name String ID 3 (`0xFA64` = `64100`, short/announce)
  - `+0x10` (`u16` LE): Hometown / Call-name reference
  - `+0xCC` (`u16` LE): Ring Announcer Superstar ID (matches `pac/sound.pac` `RASS1001`, e.g. `100`)
  - `+0xCE` (`u16` LE): Billed weight in lbs (`260` Rock, `252` Austin, `299` Undertaker, `240` Cena, `295` Goldberg)
- **`CHAR/PRO`** (PACH of 501 BPE-compressed **3,260-byte Moveset + Entrance** structs, IDs `0x0000..0x01F4`):

| Offset (`CHAR/PRO`) | Mirror Offset | Type | Verified Meaning | Verified Real Examples (`Rock=100`, `Austin=101`, `BigShowRetro=351`, `Shield=367`) |
| :---: | :---: | :---: | :--- | :--- |
| **`+0x0240`** | `+0x0250` | `u16` LE | **Entrance Music ID** | `100` (Rock), `101` (Austin), `753` (Big Show WM20 → `351_1`), `903` (Shield → `367_9`), `669` (Hogan WM18 → `363_1`), `255` (NPC/None) |
| **`+0x0242`** | `+0x0252` | `u16` LE | **Titantron Video ID** (`movies/titantron/%03d.bik`) | `100`, `101`, `351`, `403` (Shield `403.bik`), `400` (3MB `400.bik`), `798` (Sgt. Slaughter `798.bik`), `999` (None) |
| **`+0x0244`** | `+0x0254` | `u16` LE | **Single Entrance Motion ID** (`pac/evt/Entrance00..08.pac`) | `100`, `101`, `415` (`Big Show WM16 ver`), `413` (`Hollywood_Hulk_Hogan`), `367` (Ambrose) |
| **`+0x0246`** | `+0x0256` | `u16` LE | **Champion Entrance Motion ID** (`Entrance06.pac` `600..677`, or equals `+0x0244`) | `609` (Rock Champ), `661` (Austin Champ), `617` (CM Punk Champ), `602` (Cena Champ), `601` (Big Show Champ) |
| **`+0x0248`** | `+0x0258` | `u16` LE | **Fallback Champion Title Entrance ID** (`Entrance06.pac`) | `609`, `661`, `610` (Undertaker), `611` (Heel Title), `612` (Face Title), `614` (Diva Title) |
| **`+0x024A`** | `+0x025A` | `u16` LE | **Minitron / Walltron Movie ID** (`evtmov.pac` `MVSW`/`MVSB`) | `100` (Rock), `909` (Austin/Goldberg/Hogan generic WWE), `403` (Shield `M403`), `400` (3MB `M400`) |
| **`+0x024C`** | `+0x025C` | `u16` LE | **Custom Soundtrack Sentinel** | `0x7FFF` (`32767` = in-game Wwise music; index when using PS3 XMB `cellMusicUtility` custom soundtrack) |
| **`+0x0260..+0x0CBC`** | — | struct | **Advanced Creation Entrance Override Block** | Zeroed (`0x00` with `0xFFFF` sentinels at `0x0B20`, `0x0BA4`, `0x0C28`) for Easy Creation; stores per-segment Intro/Stage/Ramp/Ring-In/Ring motions, Pyro, Lighting, Screen Effects, and Nameplate timing when customized. |

- **Tag Team / Stable Entrances:** Stored in `pac/misc05_save.pac` → `000_id0002_RAW.bin` (`LBTS`, 10,240 B) — e.g. at `0x038C`: 3MB (`music=902`, `titantron=400`, `trio_entrance=778`, `sentinel=0x7FFF`).

---

### 3.2 Create-An-Entrance Catalogs (`pac/DLC.pac` `ENEX` & `pac/menu/CAE.pac`)

1. **`pac/menu/CAE.pac` (`EPAC`, 3.87 MB) — UI Preview Thumbnails ONLY:**
   Every entry is a BPE-compressed **DXT5 `.dds` icon** (`64×64` for "None", `256×128` for presets):
   - Group `CAE ` (5 entries: `0000`–`0004`): Category placeholders
   - Group `CAE0` (104 entries: `5000`–`5263`): **Pyro** preview thumbnails (`5000` = None)
   - Group `CAE1` (19 entries: `0000`–`0018`): **Screen Effect** preview thumbnails (`0000` = None)
   - Group `CAE2` (97 entries: `0100`–`0199`): **Lighting Preset** preview thumbnails (`0100` = None)

2. **`pac/DLC.pac` → Group `ENEX` (`LSD`, `BIN`, `PRP`, `CAME`) — Master CAE Database** (loaded by `CreateEntranceSequence` via `/ENEX/LSD` & `/ENEX/BIN` in `EBOOT.elf` `@0x01399349`):
   - **`ENEX/LSD`** (`PACH` of **19 dropdown lists**, format `u16 count` + `count × 8 B { u16 id, u16 unlockFlag, u32 stringId }`):

     | `LSD` Item | Count | Meaning | ID Range |
     | :---: | ---: | :--- | :--- |
     | `0x00` | 112 | Titantron Movies (`movies/titantron/%03d.bik`) | `999` (None), `100`–`822` |
     | `0x01` | 49 | Minitron / Walltron Movies (`evtmov.pac` `MVSW`/`MVSB`) | `100`–`404`, `909` |
     | `0x02` | 123 | Entrance Music (`Play_MUS_*` / `MEMU`) | `9998` (Custom), `9999` (None), `100`–`904` |
     | `0x03` | 194 | Easy Creation Single Entrance Motions | `100`–`599` |
     | `0x04` | 44 | Tag Team Entrance Motions (`Entrance07.pac`) | `700`–`774` (`700`=DX, `702`=BoD) |
     | `0x05` | 11 | Trio / Stable Entrance Motions (`Entrance07.pac`) | `775`–`780` (`778`=3MB, `779`=Shield) |
     | `0x06` | 109 | CAS / Announcer Preset Categories (`sid 6000+`) | `0`–`108` |
     | `0x08` | 192 | **Stage** Motions (`11000 + ID`) | `11100`–`11599` |
     | `0x09` | 192 | **Ramp** Motions (`12000 + ID`) | `12100`–`12599` |
     | `0x0A` | 192 | **Ring-In** Motions (`13000 + ID`) | `13100`–`13599` |
     | `0x0B` | 192 | **Ring** Motions (`14000 + ID`) | `14100`–`14599` |
     | `0x0C` | 1 | Dummy (`0` = None) | `0` |
     | `0x0D` | 104 | **Pyro Presets** (matches `CAE.pac` `CAE0`) | `5000` (None), `5001`–`5263` |
     | `0x0E` | 19 | **Screen Effects** (matches `CAE.pac` `CAE1`) | `0` (None), `1`–`18` |
     | `0x0F` | 97 | **Lighting Presets** (matches `CAE.pac` `CAE2`) | `100` (None), `101`–`199` |
     | `0x10` | 192 | **Intro** Motions (`10000 + ID`) | `10100`–`10599` |
     | `0x11` | 215 | **Champion Entrance Motions** (`Entrance06.pac` + std) | `600`–`677`, `100`–`599` |
     | `0x12` | 15 | **Multi-Title / Special Champion Entrances** | `601`, `602`, `605`, … |
     | `0x13` | 1,086 | **Ring Announcer CAS Call Names** (1:1 w/ `RACS1001`) | `0`–`1085` (`sid 17000+`) |

   - **`ENEX/BIN`** (`PACH` of 6 tables, 16-byte header `u16 count` + `0xBEEF × 7`):
     - `BIN[0x00..0x04]` (193 × 20 B each — Intro, Stage, Ramp, Ring-In, Ring): `{ u32 idx, u32 sid, u16 motionId, u16 defaultPyro (5000=None), u16 defaultScreenFx (0=None), u16 defaultLighting (100=None), u16 unlockFlag, u16 flags }`.
     - **`BIN[0x05]` (402 × 16 B):** Master `EntranceID → 5-Segment Motion Split` table: `{ u16 id, u16 flags (0x0FBF), u16 introId (10000+id), u16 stageId (11000+id), u16 rampId (12000+id), u16 ringInId (13000+id), u16 ringId (14000+id), u16 reserved (0xFFFF) }`.

---

### 3.3 Entrance Motions, Victory Motions, Timelines & Event Scripts (`pac/evt/` & `pac/evtdsc/`)

1. **`pac/evt/Entrance00.pac` .. `Entrance08.pac` (`EPK8`) — Entrance Timelines & Animations:**
   Each archive contains two paired groups (`EVP ` = Event Parameter/Timeline Script, `EVZ ` = Event Animation Pack):
   - **Archive ID Ranges:**
     - `Entrance00.pac` (192 pairs): Base IDs `100`–`198` + segments `10100`–`14198`
     - `Entrance01.pac` (108 pairs): Base IDs `201`–`298` + segments `10201`–`14298`
     - `Entrance02.pac` (174 pairs): Base IDs `318`–`371` + segments `10318`–`14371`
     - `Entrance03.pac` (294 pairs): Base IDs `409`–`499` + segments `10409`–`14499` (WM/Retro entrances, e.g. `413` = Hollywood Hogan, `415` = Big Show WM16)
     - `Entrance04.pac` (186 pairs): Base IDs `500`–`538` + segments `10500`–`14538`
     - `Entrance05.pac` (288 pairs): Base IDs `539`–`599` + segments `10539`–`14599`
     - `Entrance06.pac` (62 pairs): **Champion Entrances** (`600`–`677`, e.g. `601`=Big Show, `602`=Cena, `609`=Rock, `610`=Undertaker, `611`=Heel, `612`=Face, `614`=Diva, `617`=CM Punk, `661`=Austin)
     - `Entrance07.pac` (58 pairs): **Tag Team & Trio Entrances** (`700`–`780`)
     - `Entrance08.pac` (20 pairs): **Special / Manager / Arena Entrances** (`800`–`855`)
   - **6-Part Segment Naming Formula (verified on `100` = The Rock):**
     - `XXX` (`EVP 100` = 73,352 B, `EVZ 100` = 664,104 B) = Full Easy Entrance
     - `10XXX` (`EVP 10100` = 4,020 B) = **Intro**
     - `11XXX` (`EVP 11100` = 20,980 B) = **Stage**
     - `12XXX` (`EVP 12100` = 37,940 B) = **Ramp**
     - `13XXX` (`EVP 13100` = 54,900 B) = **Ring-In**
     - `14XXX` (`EVP 14100` = 71,860 B) = **Ring**
   - **`EVP` Binary Layout (BPE → Big-Endian `0FOP` / `EV\0\0` + `POF0`):**
     - `+0x00`: `"0FOP"`, `+0x04`: `u32 dataSize`, `+0x08`: `"EV\0\0"`, `+0x0C`: `u32 evSize`, `+0x20`: `u16 entranceId`, `+0x22..+0x3F`: ASCII superstar label (`"The_Rock "`, `"The Undertaker "`), `+0x40`: `u32 trackCount` (`16` for Rock), `+0x44`: `trackCount × 32-byte` track descriptors pointing to camera, character motion, lighting, pyro (`type 5009`), prop (`type 2038`), nameplate, tron, and sound-trigger tracks, followed by trailing `POF0` pointer-relocation table.
   - **`EVZ` Binary Layout (BPE → `PACH` of 16 chunks):** Contains `YANM` skeletal/camera animation binaries (`25000100_A00_def`, `YAT2`, `POF0`).
2. **`pac/evt/Winning00.pac` .. `Winning03.pac` (`EPK8`, `EVP` + `EVZ`) — Victory Motions:**
   - `Winning00.pac` (71 pairs): **Single Victory Motions** (`6100`–`6800`, typically `6000 + char_id`, e.g. `6100`=Rock, `6101`=Austin, `6102`=HHH, `6103`=Undertaker)
   - `Winning01.pac` (63 pairs): **Champion Victory Motions** (`7000`–`7900`)
   - `Winning02.pac` (50 pairs): **Tag / Trio / Special Victory Motions** (`8000`–`8803`)
   - `Winning03.pac` (10 pairs): **Special WrestleMania / Legend Victory Motions** (`9101`–`9500`)
3. **`pac/evt/evtgdhd.pac` / `evtgdsd.pac` (`ETEX`, 105 entries `0000..`):** ZLIB-compressed DDS entrance nameplate / HUD textures (`/ETEX/%04d`).
4. **`pac/evt/evtobj.pac` (`SOBJ`, 350 entries `2033..`):** BPE-compressed 3D entrance props (vehicles, bikes, guitars, chairs, microphones).
5. **`pac/evt/evtdata.pac` (`CSDT`, 44 entries):** Cutscene subtitles & story asset lists (`DATA`, `ASTL`, localized `U/I/F/G/S/J/K 000..005`).
6. **`pac/evtdsc/evtdsc0.pac` .. `evtdsc4.pac` (`DSC0`–`DSC4`):**
   - `R000`–`R004`: BPE-compressed `0FOP`/`SCEX` scenario & 30 Years of WrestleMania match definitions.
   - `M000`–`M419`: Compiled **Lua 5.1 (`\x1bLuaQ`)** scripts (`Init`, `Action`, `Draw`, `yFrame`, `yMatch`, `CallFunction`) controlling scripted story/WM match events (NOT standard exhibition entrances).

---

### 3.4 Ring Announcer Call Names (`pac/sound.pac` + `Game_Sound_E_S.pck` + `Game_Sound_M.pck`)

Ring Announcer introductions do **NOT** live in `Comm.pck` (which is strictly match commentary); they use **Wwise Dynamic Dialogue (`HIRC Type 15 = DialogueEvent`)** split across `pac/sound.pac`, `Game_Sound_E_S.pck`, and `Game_Sound_M.pck`:

1. **Mapping Tables in `pac/sound.pac` → `DUPL/002_id00C8_ZLIB.pach` (16 `RA*1001` binaries, 16-byte header `{ char magic[8], u32 bodySize, u32 count }`):**
   - `0x0015` **`RASS1001` (`RA_SuperstarName.bin`, 113 × 8 B):** Maps `{ u32 char_id, u32 wwise_arg_hash }` — verified `char_id = 100 → 0x7FD0653A = fnv1_32("rock")`.
   - `0x0016` **`RACS1001` (`RA_CASName.bin`, 1,086 × 8 B):** Maps `{ u32 cas_callname_id (0..1085), u32 wwise_arg_hash }` — 1:1 with `ENEX/LSD[0x13]` (Create-A-Superstar Call Names).
   - `0x0017` **`RAHT1001` (`RA_HomwTown.bin`, 448 × 8 B):** Maps `{ u32 hometown_id, u32 wwise_arg_hash }`.
   - `0x001C` **`RATT1001` (`RA_TriggerTiming.bin`, 422 × 8 B):** Maps `{ u32 entrance_id, u32 trigger_timing }` (when the announcer begins speaking during each entrance, e.g. `100 → 50060`).
   - Additional tables: `RADE` (330 DialogueEvents), `RAAG` (264 Argument hashes), `RAEA` (330 EventArgs), `RASH` (1,719 Sequences), `RABT` (48 BeltTypes), `RASN` (130 StableNames), `RAST` (147 SpecialTeams), `RAMT` (119 MatchTypes), `RACN` (88 CABNames).
2. **Announcer SoundBanks in `Game_Sound_E_S.pck` (verified FNV-1 hashes):**
   - **Justin Roberts (`ra_jr_*`):** `ra_jr_intro_E` (`0x1D80F0C2`, 2.07 MB, 252 `DialogueEvent`s) + `ra_jr_intro_S` (`0x1D80F0D4`, 271 KB, 4,169 `SoundSFX`) + `ra_jr_win_E/S` + `ra_jr_match_E/S`.
   - **Tony Chimel (`ra_tc_*`):** `ra_tc_intro_E` (`0x65616FA5`, 2.07 MB, 252 `DialogueEvent`s) + `ra_tc_intro_S` (`0x65616FB3`, 271 KB, 4,169 `SoundSFX`) + `ra_tc_win_E/S` + `ra_tc_match_E/S`.
   - **Ricardo Rodriguez (`ra_rr_*`):** `ra_rr_intro_E` (`0x6AB55B4A`, 5 `DialogueEvent`s) + `ra_rr_intro_S` (`0x6AB55B5C`) + `ra_rr_win_E/S`.
   - All announcer voice `.wem` streams (`lang=1 "english(us)"`, mono 24/32 kHz) live inside **`Game_Sound_M.pck`** (with `ra_jr_intro_M = 0x1D80F0CA` & `ra_tc_intro_M = 0x65616FAD` holding 2 prefetch blobs each).
3. **For CJ's Call Name:** Either assign built-in CAS call names via `RACS1001` / `ENEX/LSD[0x13]` (e.g. `"C"` + `"J"` or `"Carl"` + `"Johnson"` — the 1,086 CAS call-name parts include individual letters `A`..`Z` starting at `sid 17000` `'A'`!), OR add a new custom `SoundSFX` + `DialogueEvent` leaf in `ra_jr_intro_E/S` & `ra_tc_intro_E/S` + entry in `RASS1001` pointing to a custom big-endian ADPCM/PCM `.wem` in `Game_Sound_M.pck` (`lang=1`).

---

## 4. Quick Checklist for Modding CJ's Complete Entrance (Zero Overwrites)

| Asset | File(s) Modified | Key IDs / Format | Sync `plistPS3.arc`? |
| :--- | :--- | :--- | :---: |
| **Entrance Music** | `sound/Game_Sound_M.pck` + `sound/Game_Sound_E_S.pck` | Slot **`MUS_0558`** (`RanSeqCntr 0x060DAE43`), new `RIFX` Wwise IMA ADPCM (`0x0002`, `plugin_id=0x00020001`, `stream_type=1`) or PCM (`0xFFFE`, `0x00010001`) `.wem` | No |
| **Titantron Video** | `movies/titantron/<CJ_ID>.bik` (new file!) | `BIKi`, `320×320`, `29.97 fps`, `flags=0x0`, `num_audio=0` (encode via RAD `binkc.exe` under Wine) | No |
| **Walltron / Minitron** *(opt.)* | `pac/evt/evtmov.pac` (`MVSW/M<CJ_ID>`, `MVSB/M<CJ_ID>`) | `BIKi`, `256×256` (`MVSW`) & `256×128` (`MVSB`), silent; or set `+0x024A = 909` for generic WWE | Yes |
| **Entrance Assignment** | `pac/ch/chEtc.pac` → `CHAR/PRO[<CJ_ID>]` | `+0x0240=558` (Music), `+0x0242=<CJ_ID>` (Titantron), `+0x0244=<motion>`, `+0x0246=<champ>`, `+0x024A=<minitron>` (+ mirror `+0x0250..+0x025A`) | Yes |
| **CAE / Jukebox Menu** *(opt.)* | `pac/DLC.pac` (`ENEX/LSD[0x02]`), `pac/misc05_save.pac` (`MEMU`), `pac/string.pac` | Register `558` with `sid=9438` (`'CJ - HERE WE GO AGAIN'`) | Yes |
