# WWE 2K14 PS3 (BLES01937) — Roster Registration, Character Slots, POFO/PRO, Strings, `plistPS3`, and Character Selection Screen

> **Verification basis:** Every offset, struct layout, count, VA, and formula below was verified directly against read-only game files under `game/PS3_GAME/USRDIR/` and decrypted `mods/eboot/EBOOT.elf` (PS3 ELF64 big-endian; `.text`/`.rodata`/`.data` `vaddr = file_offset + 0x10000`).

---

## 1. Executive Summary & Recommended Slot for CJ

To add **CJ (Carl Johnson)** as a brand-new standalone fighter with his **own tile at the bottom-left of the Character Selection Screen**—without overwriting any base fighter, NPC, manager, CAW slot, or official DLC slot, and **without needing any `EBOOT.elf` binary patches**:

| Parameter | Verified Choice | Why |
|---|---|---|
| **Character ID (`char_id`)** | **`405`** (or any of the **56** zero-collision IDs in `405..499`) | Already whitelisted in stock `EBOOT.elf` (`Table 1` save slot `305`, `Table 2` reverse map, `Table 3 = 1`, `Table 4` 235-entry whitelist), already allocated in `chEtc.pac` (`CHAR/DAT`, `CHAR/PRO`, `CHAR/DSBD`), outside CAW (`0..99`, `500..599`), outside base/NPC (`100..375`), outside official DLC (`210`, `254`, `377..399`), and zero collision with Titantron/Motion IDs (`400..404`, `410`, `411`, `413`, etc.). |
| **Model Archive** | `pac/ch/ch405.pac` (EPK8, group `EMD `, entry `00040502` ring, optional `00040504` entrance) | Appended to `plistPS3.def` & `plistPS3_4x3.def` and rebuilt into `plistPS3.arc` / `plistPS3_4x3.arc`. Fits easily inside `EBOOT.elf` limits (172 PAC slots free, 3,168 B free in `.arc` buffer). |
| **POFO / Moveset / Signs** | `pac/ch/chEtc.pac` -> `CHAR/DAT[405]`, `CHAR/PRO[405]`, `CHAR/DSBD[405]` | Slot `405` already exists in all 3 PACHs (`0..500`). Set `CHAR/DAT[0x14] = 0x0001` (playable on-disc) for main Superstars grid, or `0x0201` for Downloaded Superstars tab. |
| **Strings** | `pac/string.pac` -> all 9 languages `5000..5008` (`id0000`) | Insert sorted entries `60405` (`0xEBF5` = `CJ`), `62405` (`0xF3C5` = `CJ`), `64405` (`0xFB95` = `CARL JOHNSON`), optional `79405` (`0x1362D` = `@GroveStreetCJ`). **Must remain strictly sorted ascending by `string_id`** (binary search in `EBOOT.elf` `0xb811dc`). |
| **Character Select Grid Position (Bottom-Left)** | `pac/menu/menu.pac` -> `MEFP/POSI` (`FTPS`), Grid 0 **(row 3, col 0)** at byte offset **`0x124`** (extreme bottom-left corner, panel `_69`) or **(row 3, col 2)** at **`0x12C`** (immediately left of Mr. McMahon, panel `_71`) | Write `i32 LE = 405` (`95 01 00 00`) into the empty `-1` cell. All 23×4 = 92 fighter panels (`_00.._91`) are already laid out in `MnLayHD.pac -> MLYE/CHSM`, and `EBOOT.elf` (`0x60d390`) automatically skips empty `-1` cells during D-pad navigation. |
| **Portraits / Renders** | `pac/menu/menuHD.pac` & `menuSD.pac` -> `SSFA/0405`, `SSFB/0405`, `SSFC/0405`, and `MENU/SSFD` PACH item `id=405` | `SSFA`/`SSFB`: 512×512 DXT5 HD (512×256 SD), BPE. `SSFC`: 256×256 DXT5, BPE. `MENU/SSFD`: 64×64 DXT5 raw inside ZLIB-wrapped inner PACH (`4,224` B) — **this is the grid face tile!** |

---

## 2. Complete Character ID Map (`0..999`) & Free Slot Inventory

### 2.1 Why `EBOOT.elf` Hard-Restricts Valid Character IDs

Disassembly of `mods/eboot/EBOOT.elf` revealed **four critical hardcoded tables/checks** that govern which `char_id` values work cleanly without patching `EBOOT.elf`:

1. **CAW Redirection (`0x86760c..0x867638`):** Any `0 <= char_id < 100` is **hard-redirected** when loading `/CHAR/DAT` to template `256` (male CAW `SUPERSTAR`) or `257` (female CAW `DIVA`). **Never assign a custom non-CAW fighter to IDs `0..99`.**
2. **Playable Range Check (`0x8a9a8` `IsCharacterPlayable`):** Accepts `100 <= char_id < 500` (`cmplwi` bounds `100` and `500`), looks up the in-memory save POFO via `0x5dc7ec` -> `0x8ad5c`, and checks `pofo_flag == 1`.
3. **Save Slot Tables (`0x8ad5c`, `0x8ad84`, `0x8adb4`, `0x8adf8`):**
   - **Table 1 — `char_id -> save_slot` (`VA 0x01756f0c`, `foff 0x01746f0c`, `u16 BE[500]`):** Maps `cid 100..499` linearly to `save_slot = cid - 100` (`0..399`). `0..99` contain `512` (`0x0200` = unmapped). Each save slot is `204` bytes (`208 - 4` POFO body) at `save_base + slot * 204` (`0x5dc868`).
   - **Table 2 — `save_slot -> char_id` (`VA 0x017572f4`, `foff 0x017472f4`, `u16 BE[500]`):** Reverse map (`0..399 -> 100..499`, `400..499 -> 0..99`).
   - **Table 3 — Valid Roster Flag (`VA 0x017576dc`, `foff 0x017476dc`, `u8[500]`):** Checked by `0x8adb4`. Exactly **235** IDs in `100..499` have `table3[cid] == 1`: the **112** on-disc roster/NPC/dev slots plus **every single ID `377..499`** (123 slots). **All unused gaps below 377 (e.g., `108`, `110..113`, `116..118`, `126`, `376`) have `table3[cid] == 0`!**
   - **Table 4 — 235-Entry Whitelist (`VA 0x013a9f70`, `foff 0x01399f70`, `u16 BE[235]`):** Searched linearly (`cmplwi 6, 235` at `0x8ae30`). Verified **byte-for-byte identical** to the 235 IDs where `Table 3 == 1` in `100..499`.

### 2.2 Breakdown of All 105 Files in `game/PS3_GAME/USRDIR/pac/ch/`

- **3 shared archives:** `chCommon.pac`, `chEtc.pac`, `chHeads.pac`
- **102 numbered character model archives (`chXXX.pac`):**
  - **82 Playable Base/Unlockable Fighters** (`CHAR/DAT[0x14] = 0x0001`): **75 Male Superstars** + **7 Divas** (`147, 228, 229, 230, 290, 298, 357`)
  - **2 On-Disc Pre-Order / Phenom Edition DLC Fighters** (`CHAR/DAT[0x14] = 0x0201`): **`210` Undertaker (Biker)** and **`254` Ultimate Warrior** (renders live in `pac/DLC_HD.pac` & `pac/DLC_SD.pac`)
  - **18 On-Disc Non-Playable NPCs / Managers / Referees / Announcers / Dancers** (`CHAR/DAT[0x14] = 0x0000`)

### 2.3 Complete Used Character ID Table (`0..999`)

#### A. Reserved CAW & Template Ranges
| ID Range | Category | Notes |
|---|---|---|
| `0` | Dummy Template (`DUMMY_RING_NAME_0000`) | `CHAR/DAT[0]`, `sort=1000`, `height=0x1000` (190 cm) |
| `0..99` | Runtime CAW Slots (100 slots) | Hard-redirected to `256`/`257` in `EBOOT.elf` `0x867614`; `Table 1 = 512` |
| `500..599` | CAW Asset / Titantron / Entrance IDs (100 slots) | `CHAR/DAT[500]` exists (`sort=2000`); `id0190[500..599] = 0`; `500..550.bik` generic CAW titantrons |
| `600..999` | Non-Character IDs (Entrance Motions, Mini-trons, Tag Teams, Arenas, Music) | Referenced in `CHAR/PRO`, `movies/titantron/`, `misc01_start id0190..0193`, `DLC.pac ENEX/LSD` |

#### B. All 82 Playable On-Disc Fighters (`chXXX.pac` present, `CHAR/DAT[0x14] = 0x0001`, `SSFA/B/C/D` in `menuHD.pac`)
| ID | Name (`60000+id`) | Ring Name (`64000+id`) | G | Wt | Attires (`COS`) | Sort (`0x06`) | FTPS Cell `(r,c)` |
|---:|---|---|:---:|:---:|---:|---:|:---:|
| 100 | THE ROCK | THE ROCK | M | 3 | 3 | 80 | (1, 8) |
| 101 | STONE COLD | STONE COLD STEVE AUSTIN | M | 3 | 3 | 100 | (3, 14) |
| 102 | TRIPLE H | TRIPLE H | M | 3 | 1 | 106 | (1, 18) |
| 103 | UNDERTAKER | UNDERTAKER | M | 3 | 3 | 108 | (1, 19) |
| 104 | CHRIS JERICHO | CHRIS JERICHO | M | 2 | 1 | 15 | (0, 6) |
| 107 | KANE | KANE | M | 4 | 1 | 49 | (1, 2) |
| 109 | HULK HOGAN | HULK HOGAN | M | 3 | 7 | 38 | (2, 14) |
| 114 | JBL | JBL | M | 3 | 1 | 40 | (2, 16) |
| 115 | MR. McMAHON | MR. McMAHON | M | 3 | 2 | 66 | (3, 3) |
| 119 | ANDRÉ THE GIANT | ANDRÉ THE GIANT | M | 4 | 2 | 4 | (2, 3) |
| 123 | REY MYSTERIO | REY MYSTERIO | M | 1 | 1 | 75 | (1, 7) |
| 125 | BIG SHOW | BIG SHOW | M | 4 | 1 | 8 | (0, 3) |
| 130 | RIC FLAIR (Retro) | RIC FLAIR | M | 3 | 1 | 77 | (3, 7) |
| 131 | CM PUNK | CM PUNK | M | 2 | 1 | 18 | (0, 8) |
| 136 | TED DiBIASE | TED DiBIASE | M | 3 | 2 | 102 | (3, 15) |
| 138 | SGT. SLAUGHTER | SGT. SLAUGHTER | M | 3 | 1 | 93 | (3, 11) |
| 139 | JOHN CENA | JOHN CENA | M | 3 | 10 | 44 | (0, 21) |
| 144 | MICK FOLEY | MICK FOLEY | M | 3 | 2 | 58 | (3, 4) |
| 145 | SHAWN MICHAELS (Retro) | SHAWN MICHAELS | M | 2 | 2 | 96 | (3, 12) |
| 147 | STEPHANIE McMAHON | STEPHANIE McMAHON | F | 0 | 1 | 99 | Diva (2, 10) |
| 156 | EDDIE GUERRERO | EDDIE GUERRERO | M | 2 | 1 | 31 | (2, 11) |
| 160 | BATISTA | BATISTA | M | 3 | 2 | 6 | (2, 4) |
| 161 | RANDY ORTON | RANDY ORTON | M | 3 | 2 | 71 | (1, 6) |
| 166 | THE GREAT KHALI | THE GREAT KHALI | M | 4 | 1 | 34 | (0, 17) |
| 176 | KOFI KINGSTON | KOFI KINGSTON | M | 2 | 1 | 52 | (1, 3) |
| 177 | BRET HART | BRET “HIT MAN” HART | M | 2 | 4 | 11 | (2, 7) |
| 179 | MARK HENRY | MARK HENRY | M | 4 | 1 | 56 | (1, 4) |
| 196 | KING KONG BUNDY | KING KONG BUNDY | M | 4 | 1 | 51 | (2, 19) |
| 197 | RANDY SAVAGE | “MACHO MAN” RANDY SAVAGE | M | 2 | 4 | 72 | (3, 5) |
| 198 | YOKOZUNA | YOKOZUNA | M | 4 | 1 | 113 | (3, 18) |
| 201 | SANTINO MARELLA | SANTINO MARELLA | M | 2 | 1 | 86 | (1, 12) |
| 205 | CODY RHODES | CODY RHODES | M | 2 | 1 | 19 | (0, 9) |
| 215 | BIG JOHN STUDD | BIG JOHN STUDD | M | 4 | 1 | 7 | (2, 5) |
| 218 | THE MIZ | THE MIZ | M | 2 | 2 | 60 | (1, 5) |
| 219 | ZACK RYDER | ZACK RYDER | M | 2 | 1 | 114 | (1, 21) |
| 228 | LAYLA | LAYLA | F | 0 | 1 | 53 | Diva (1, 10) |
| 229 | KAITLYN | KAITLYN | F | 0 | 1 | 48 | Diva (1, 9) |
| 230 | AKSANA | AKSANA | F | 0 | 1 | 2 | Diva (0, 10) |
| 267 | JACK SWAGGER | JACK SWAGGER | M | 3 | 1 | 39 | (0, 19) |
| 272 | R-TRUTH | R-TRUTH | M | 2 | 1 | 84 | (1, 10) |
| 275 | DOLPH ZIGGLER | DOLPH ZIGGLER | M | 2 | 1 | 29 | (0, 15) |
| 276 | CHRISTIAN | CHRISTIAN | M | 2 | 1 | 17 | (0, 7) |
| 278 | DREW McINTYRE | DREW McINTYRE | M | 3 | 1 | 30 | (0, 16) |
| 279 | SHEAMUS | SHEAMUS | M | 3 | 1 | 97 | (1, 14) |
| 290 | NATALYA | NATALYA | F | 0 | 1 | 68 | Diva (1, 11) |
| 298 | AJ LEE | AJ LEE | F | 0 | 1 | 1 | Diva (0, 9) |
| 318 | JINDER MAHAL | JINDER MAHAL | M | 2 | 1 | 43 | (0, 20) |
| 319 | BRODUS CLAY | BRODUS CLAY | M | 4 | 1 | 14 | (0, 5) |
| 322 | ALBERTO DEL RIO | ALBERTO DEL RIO | M | 3 | 2 | 3 | (0, 1) |
| 324 | DANIEL BRYAN | DANIEL BRYAN | M | 2 | 1 | 23 | (0, 11) |
| 325 | WADE BARRETT | WADE BARRETT | M | 3 | 1 | 110 | (1, 20) |
| 326 | DAVID OTUNGA | DAVID OTUNGA | M | 2 | 1 | 25 | (0, 13) |
| 327 | JUSTIN GABRIEL | JUSTIN GABRIEL | M | 1 | 1 | 46 | (1, 1) |
| 334 | RAZOR RAMON | RAZOR RAMON | M | 3 | 1 | 73 | (3, 6) |
| 335 | DIESEL | DIESEL | M | 3 | 2 | 27 | (2, 10) |
| 336 | RICKY STEAMBOAT | RICKY “THE DRAGON” STEAMBOAT | M | 2 | 1 | 79 | (3, 9) |
| 339 | HEATH SLATER | HEATH SLATER | M | 2 | 1 | 35 | (0, 18) |
| 342 | SIN CARA | SIN CARA | M | 1 | 1 | 98 | (1, 15) |
| 343 | BROCK LESNAR | BROCK LESNAR | M | 3 | 1 | 12 | (0, 4) |
| 344 | THE ROCK (Retro) | THE ROCK | M | 3 | 5 | 81 | (3, 10) |
| 346 | UNDERTAKER (Retro) | UNDERTAKER | M | 3 | 2 | 109 | (3, 17) |
| 347 | CHRIS JERICHO (Retro) | CHRIS JERICHO | M | 2 | 2 | 16 | (2, 9) |
| 348 | KANE (Retro) | KANE | M | 4 | 1 | 50 | (2, 18) |
| 349 | EDGE | EDGE | M | 3 | 3 | 32 | (2, 12) |
| 351 | BIG SHOW (Retro) | BIG SHOW | M | 4 | 3 | 9 | (2, 6) |
| 353 | RYBACK | RYBACK | M | 3 | 1 | 85 | (1, 11) |
| 356 | JOHN CENA (Retro) | JOHN CENA | M | 3 | 4 | 45 | (2, 17) |
| 357 | LITA | LITA | F | 0 | 1 | 54 | Diva (2, 9) |
| 358 | TRIPLE H (Retro) | TRIPLE H | M | 3 | 4 | 107 | (3, 16) |
| 359 | ANTONIO CESARO | ANTONIO CESARO | M | 2 | 1 | 5 | (0, 2) |
| 360 | DAMIEN SANDOW | DAMIEN SANDOW | M | 3 | 1 | 20 | (0, 10) |
| 361 | GOLDBERG | GOLDBERG | M | 3 | 1 | 33 | (2, 13) |
| 362 | BROCK LESNAR (Retro) | BROCK LESNAR | M | 3 | 1 | 13 | (2, 8) |
| 363 | HOLLYWOOD HULK HOGAN | HOLLYWOOD HULK HOGAN | M | 3 | 1 | 36 | (2, 15) |
| 364 | RIC FLAIR | RIC FLAIR | M | 3 | 1 | 76 | (3, 8) |
| 365 | SHAWN MICHAELS | SHAWN MICHAELS | M | 2 | 4 | 94 | (3, 13) |
| 366 | TENSAI | TENSAI | M | 4 | 1 | 103 | (1, 16) |
| 367 | DEAN AMBROSE | DEAN AMBROSE | M | 2 | 1 | 26 | (0, 14) |
| 368 | ROMAN REIGNS | ROMAN REIGNS | M | 3 | 1 | 83 | (1, 9) |
| 369 | SETH ROLLINS | SETH ROLLINS | M | 2 | 1 | 92 | (1, 13) |
| 370 | DARREN YOUNG | DARREN YOUNG | M | 3 | 1 | 24 | (0, 12) |
| 371 | TITUS O'NEIL | TITUS O'NEIL | M | 3 | 1 | 105 | (1, 17) |

#### C. On-Disc Pre-Order / Collector's Edition DLC Fighters (`chXXX.pac` present, `CHAR/DAT[0x14] = 0x0201`)
| ID | Name | Renders | Notes |
|---:|---|---|---|
| 210 | UNDERTAKER (Biker) | `DLC_HD.pac` / `DLC_SD.pac` (`SSFA/B/C 0210`) | Phenom Edition DLC; `sort=120`; not in `FTPS` |
| 254 | ULTIMATE WARRIOR | `DLC_HD.pac` / `DLC_SD.pac` (`SSFA/B/C 0254`) + `menuHD.pac MENU/SSFD` | Pre-order DLC; `sort=121`; 1 attire in `COS`; not in `FTPS` |

#### D. On-Disc Non-Playable NPCs / Managers / Announcers / Referees / Dancers (`chXXX.pac` present, `CHAR/DAT[0x14] = 0x0000`)
| ID | Name | Role | In `EBOOT` `IsManager` (`0x8b3a4`)? | `SSFA` in `menuHD`? |
|---:|---|---|:---:|:---:|
| 150 | MICHAEL COLE | Commentator | No | Yes |
| 153 | JERRY LAWLER | Commentator (2 attires) | No | Yes |
| 172 | JIM ROSS | Commentator (2 attires) | No | Yes |
| 187 | JUSTIN ROBERTS | Ring Announcer | No | Yes |
| 192 | MOVE-SET MAN | Create-a-Moveset dummy | No | No |
| 193 | MR. PERFECT | Manager (1 attire) | **Yes** | Yes |
| 246 | MANKIND | Cutscene / WM NPC | No | No |
| 249 | BOBBY HEENAN | Manager (2 attires) | **Yes** | Yes |
| 250 | MR. FUJI | Manager | **Yes** | Yes |
| 251 | PAUL BEARER | Manager | **Yes** | Yes |
| 252 | HOWARD FINKEL | Ring Announcer (3 attires) | No | No |
| 253 | MISS ELIZABETH | Manager (4 attires) | **Yes** | Yes |
| 255 | REFEREE | Referee | No | Yes |
| 287 | WWE CREW 1 | Crew NPC | No | Yes |
| 288 | WWE CREW 2 | Crew NPC | No | Yes |
| 323 | RICARDO RODRIGUEZ | Manager | **Yes** | Yes |
| 354 | DANCER 1 CAMERON | Entrance Dancer (Brodus Clay) | No | No |
| 355 | DANCER 2 NAOMI | Entrance Dancer (Brodus Clay) | No | No |

#### E. `CHAR/DAT`-Only Slots (No `chXXX.pac` on disc, `CHAR/DAT[0x14] = 0x0000`)
| ID | Name | Notes |
|---:|---|---|
| 105, 106, 126 | MOTION TEST 01 / 02 / 03 | Dev animation test slots (`105, 106` have `Table 3 = 1`; `126` has `Table 3 = 0`) |
| 159 | RODDY PIPER | Leftover POFO/string from WWE '13 (no model on disc) |
| 256, 257 | SUPERSTAR / DIVA | Male/Female CAW base templates (hardcoded in `0x867620/0x867630`) |
| 299 | TEST CENA | Dev test slot |
| 372 | CM PUNK | Alt/cutscene POFO pointing to `model_id = 131` |
| 373, 375 | SHAWN MICHAELS | Cutscene/alt slots (in `IsShawnMichaels` `0x8b414`) |
| 374 | PAUL HEYMAN | Manager (`IsManager` `0x8b3a4`, has `SSFA/B/C/D` in `menuHD.pac`, model comes from DLC/patch or WM) |

#### F. Official DLC Reserved Slots (`377..399` — ALL 21 ZEROED in `chEtc.pac CHAR/DAT`, DO NOT OVERWRITE!)
| ID | Name (`60000+id`) | Ring Name (`64000+id`) | `CHAR/DAT` Status | DLC Pack |
|---:|---|---|---|---|
| 377 | KEVIN NASH (n.W.o.) | KEVIN NASH | Zeroed (`COS` has 2 attires) | nWo Pack |
| 378 | SCOTT HALL (n.W.o.) | SCOTT HALL | Zeroed (`COS` has 2 attires) | nWo Pack |
| 379 | RANDY SAVAGE (n.W.o.) | “MACHO MAN” RANDY SAVAGE | Zeroed | nWo Pack |
| 380 | SYXX PAC (n.W.o.) | SYXX PAC | Zeroed | nWo Pack |
| 381 | CURT HENNIG (n.W.o.) | CURT HENNIG | Zeroed | nWo Pack |
| 382 | SCOTT STEINER (n.W.o.) | SCOTT STEINER | Zeroed | nWo Pack |
| 383 | THE GIANT (n.W.o.) | THE GIANT | Zeroed | nWo Pack (Free) |
| 384 | BIG E LANGSTON | BIG E LANGSTON | Zeroed | WWE Superstars & Moves Pack |
| 385 | FANDANGO | FANDANGO | Zeroed | WWE Superstars & Moves Pack |
| 386 | BRIE BELLA | BRIE BELLA | Zeroed | WWE Superstars & Moves Pack |
| 387 | NIKKI BELLA | NIKKI BELLA | Zeroed | WWE Superstars & Moves Pack |
| 388 | DUSTY RHODES | DUSTY RHODES | Zeroed | WWE Legends & Creations Pack |
| 389 | SUMMER RAE | SUMMER RAE | Zeroed | WWE Superstars & Moves Pack (Free) |
| 390 | BRUNO SAMMARTINO | BRUNO SAMMARTINO | Zeroed | WWE Legends & Creations Pack |
| 391 | RICK RUDE | “RAVISHING” RICK RUDE | Zeroed | WWE Legends & Creations Pack |
| 392 | JAKE ROBERTS | JAKE “THE SNAKE” ROBERTS | Zeroed | WWE Legends & Creations Pack |
| 393 | VIRGIL | VIRGIL | Zeroed | WWE Legends & Creations Pack (Free) |
| 394 | SUMMER RAE DANCER | SUMMER RAE DANCER | Zeroed | Fandango/Summer Rae entrance NPC |
| 395, 396, 399 | *(unnamed)* | *(unnamed)* | Zeroed (`Table 3 = 1`) | Reserved DLC slots |
| 397, 398 | *(unnamed)* | *(unnamed)* | Dummy (`Table 3 = 1`) | Unused inside DLC range (avoid for safety) |

#### G. Genuinely FREE, `EBOOT.elf`-Whitelisted, Save-Mapped Expansion Slots (`400..499`)
Every ID in `400..499` has `Table 1[cid] = cid - 100`, `Table 3[cid] = 1`, is inside `Table 4`, and already has dummy slots in `chEtc.pac` (`CHAR/DAT`, `CHAR/PRO`, `CHAR/DSBD`):
- **Avoid `400..404`:** Used as Titantron / Tag-Team entrance IDs (`400.bik` = 3MB, `402.bik` = Prime Time Players, `403.bik` = The Shield, `404.bik` = tag tron; flagged in `misc01_start id0190/0191`).
- **Secondary namespace note (`ENEX/LSD` entrance motion IDs):** `410, 411, 413, 415, 418, 422, 450..463, 480..494, 496..499` are used as CAE entrance motion IDs (e.g., `413` = Hollywood Hogan entrance motion) — a separate namespace from `char_id`, so they do not conflict with `chXXX.pac`, but avoiding them also avoids any titantron/music/motion cross-namespace confusion.
- **56 Completely Zero-Collision, 100% Free, Stock-`EBOOT`-Whitelisted Character Slots:**
  `405, 406, 407, 408, 409, 412, 414, 416, 417, 419, 420, 421, 423..449, 464..479, 495`.
  **Recommended primary slot for CJ: `405`** (with `406..409` or `420..449` available for any additional custom characters).

> **Note on unused gaps below `377` (`108, 110..113, 116..118, ...`):** Do **NOT** use them without patching `EBOOT.elf` because `Table 3` (`0x017576dc`) = `0` and they are absent from `Table 4` (`0x013a9f70`). Using `405` avoids touching `EBOOT.elf` entirely!

---

## 3. Binary Formats of POFO, Moveset, `misc01_start`, `misc05_save`, and `DLC.pac`

### 3.1 `pac/ch/chEtc.pac` — Master Character Database

`pac/ch/chEtc.pac` (`EPAC v7`) contains two groups:
- **`CHAR/DAT`** — `PACH` of **501** BPE-compressed chunks (IDs `0..500`), each decompressing to **`208` bytes (`0xD0`)** = **POFO (Character Profile / Info Record)**.
- **`CHAR/PRO`** — `PACH` of **501** BPE-compressed chunks (IDs `0..500`), each decompressing to **`3,260` bytes (`0xCBC`)** = **Moveset + Default Entrance/Music/Titantron Record**.
- **`CHAR/DSBD`** — `PACH` of **501** raw chunks (IDs `0..500`), each **`80` bytes (`0x50`)** = **Default Crowd Sign Board Data** (verified identical to `CHAR/DAT[0x78..0xC7]` in all 501/501 slots!).
- **`CHAR/WCM`** — `PACH` of 1 BPE-compressed chunk (`262` bytes decompressed).
- **`MVCH/DAT`**, **`MVCH/PRO`**, **`MVCH/PMLH`** — 30 preset movesets (`0..29`) for Create-a-Moveset.

> **Important:** `EBOOT.elf` reads `/CHAR/DAT` (`0x867500`, `0x11f39e4`), `/CHAR/PRO` (`0x867220`), and `/CHAR/DSBD` (`0x5d2688`) directly from `chEtc.pac`, byte-swapping the little-endian fields into memory (`0x867654..0x867720`). Note that an existing PS3 save file (`SYS-DATA`) caches the 204-byte POFOs (`slot = cid - 100`), so when testing a new character mod, either delete/start a fresh save or update the cached save slot!

#### Exact Binary Layout of `CHAR/DAT` (POFO — 208 bytes, Little-Endian)

| Offset | Size | Type | Verified Meaning & Values |
|---:|---:|---|---|
| `0x00` | 2 | `u16` | Record version / type = `2` (`0x0002`) |
| `0x02` | 2 | `u16` | Record size = `208` (`0x00D0`) |
| `0x04` | 2 | `u16` | **Character ID (`char_id`)** (e.g., `100` Rock, `405` CJ) |
| `0x06` | 2 | `u16` | **Alphabetical Roster Sort Index** (`1` AJ Lee .. `114` Zack Ryder; `120..121` pre-order DLC; `1000` Dummy; `2000` CAW base). Used for list views (e.g., Universe, Edit Superstars, DLC list); main grid position is controlled by `MEFP/POSI`! |
| `0x08` | 2 | `u16` | **Model / PAC ID** (maps to `/EMD/%06d%02d` & `/SSFA/%04d`; equals `char_id`, except slot `372` points to `131`) |
| `0x0A` | 2 | `u16` | **Display / Menu Name String ID** (`60000 + cid`, e.g., `0xEAC4 = 60100` `'THE ROCK'` in `string.pac` page `50`) |
| `0x0C` | 2 | `u16` | **Short / HUD Name String ID** (`62000 + cid`, e.g., `0xF294 = 62100` `'THE ROCK'`, `62384` `'LANGSTON'`) |
| `0x0E` | 2 | `u16` | **Ring / Entrance Full Name String ID** (`64000 + cid`, e.g., `0xFA65 = 64101` `'STONE COLD STEVE AUSTIN'`) |
| `0x10` | 4 | `u32` | **Twitter Handle String ID** (`79000 + cid`, e.g., `0x000134FC = 79100` `'@TheRock'`; `99999` = `0x0001869F` for none) |
| `0x14` | 2 | `u16` | **Playable / Slot Status Bitmask**: `0x0000` = Non-playable (NPC/Mgr/Ref/Unused); `0x0001` = Playable on-disc fighter; `0x0201` (Bit 0 \| Bit 9) = Playable DLC / Downloaded Superstars tab (`210`, `254`). |
| `0x16` | 2 | `u16` | **Height (fixed-point)**: Exact verified formula `floor(height_cm * 4096 / 190)` (`0x1000 = 4096` = 190 cm; Layla 159 cm = `3427`, Rey 165 cm = `3557`, CM Punk 183 cm = `3945`, Cena 185 cm = `3988`, Rock 192 cm = `4139`, Taker 208 cm = `4484`, André 223 cm = `4807`). **For CJ (6'0" / 183 cm): `3945` (`0x0F69`).** |
| `0x18` | 2 | `u16` | Reserved (`0x0000` on all 114 active entries) |
| `0x1A` | 1 | `u8` | **Weight Class**: `0` = Diva/Featherweight, `1` = Cruiserweight, `2` = Light Heavyweight, `3` = Heavyweight, `4` = Super Heavyweight |
| `0x1B` | 1 | `u8` | **Gender**: `0` = Male (Superstar), `1` = Female (Diva) |
| `0x1C` | 1 | `u8` | Special animation / stance flag (`0` normal; `1` Austin/Big Show/Brodus/Jericho Retro/Big Show Retro; `2` Rey Mysterio) |
| `0x1D` | 1 | `u8` | Era / roster flag (`0` or `1`; e.g., Shield/AJ/Rey/Big Show/Taker Biker = `1`, Rock/Austin/Punk/Cena/Lesnar = `0`) |
| `0x1E` | 1 | `u8` | Constant `0x0F` (`15`) across all 114 active entries |
| `0x1F` | 1 | `u8` | Skin / special flag (`0` for 113 entries, `2` for Sheamus) |
| `0x20` | 3 | `u8[3]` | **Hometown (`City`, `State`, `Country`)** indexed into `misc01_start` `LOCT`: e.g., `0x22 = 0x3B (59)` = USA (`0x14` France, `0x1A` India, `0x13` Parts Unknown); California/USA e.g. Rey `0B 05 3B` (San Diego, CA), Rock `03 0A 3B` (Miami, FL) |
| `0x23` | 1 | `u8` | Padding (`0x00`) |
| `0x24` | 14 | `u8[14]` | **14 Base Attributes (0..100)**: Strike Power, Grapple Power, Submission, Strike Defense, Grapple Defense, Speed, Agility, Adrenaline, Recovery, Toughness, Durability, Charisma, Tag Team, Momentum (e.g., Rock `[90,85,85,85,85,85,80,75,90,90,85,85,100,80]`, Dummy all `100`) |
| `0x32` | 2 | `u8[2]` | Zero padding (`00 00`) |
| `0x34` | 4 | `u8[4]` | **4 AI / Personality tendencies** (e.g., Rock `16 20 18 16`, Dummy `19 19 19 19`) |
| `0x38` | 6 | `u8[6]` | **Up to 6 Abilities** (zero-terminated ID list, e.g., Rock `07 09 0B 16 00 00`; abilities correspond to `string.pac` `24735+` Dirty Pin, Ring Escape, Resiliency, Comeback, etc.) |
| `0x3E` | 2 | `u8[2]` | Zero padding (`00 00`) |
| `0x40` | 10 | `u16[5]` | **5 Ally Character IDs** (`0x0200 = 512` = None; e.g., Roman Reigns has `369` Seth Rollins & `367` Dean Ambrose) |
| `0x4A` | 10 | `u16[5]` | **5 Rival Character IDs** (`0x0200 = 512` = None; e.g., Roman Reigns has `139, 324, 103, 353, 107`) |
| `0x54` | 15 | `u8[15]` | **Skills / OMG Moments / Comeback / Physics flags** (always starts `27 28 29 2C 8C 48 ...` for male wrestlers) |
| `0x63` | 1 | `u8` | Commentary / promo voice index (`0x00` or `0xFF` for most; `4` HHH, `9` CM Punk, `14` Cena, `19` Orton, `24` Jericho, `29` Kane) |
| `0x64` | 1 | `u8` | **Crowd / Alignment preset**: `0` Diva/NPC, `1` Undertaker special, `2` Male Heel/Boo, `3` Male Face/Cheer |
| `0x65` | 1 | `u8` | Constant `0x00` |
| `0x66` | 6 | `u8[6]` | **Title / Brand Eligibility Flags** (Face male `01 00 00 01 01 00`, Heel male `00 01 01 00 00 01`, Diva/NPC `00 00 00 00 00 00`) |
| `0x6C` | 4 | `u8[4]` | **Default Brand / Show ID** (4 identical bytes): `0x00` Raw, `0x01` SmackDown, `0x04` Legends/WM, `0x05` Taker Biker, `0x06` Referee |
| `0x70` | 4 | `u8[4]` | **Crowd Reaction (4 identical bytes)**: `0x00` = **Cheer (Face)**, `0x01` = **Boo (Heel)** |
| `0x74` | 4 | `u8[4]` | Zero padding (`00 00 00 00`) |
| `0x78` | 80 | `u16[40]` | **Crowd Signs** (10 attires × 4 `u16` sign texture IDs; e.g., Rock attire 0 = `10001..10004`, Dummy = generic `40001, 40101, 40401, 40601`). Identical to `CHAR/DSBD[cid]`. |
| `0xC8` | 4 | `u16[2]` | **30 Years of WrestleMania / Special Showcase IDs** (`0, 0` for non-WM characters; `1..19` for showcase superstars) |
| `0xCC` | 2 | `u16` | **Voice / Commentary / Asset Base ID** (matches `char_id`, except `372` -> `131`, `500` -> `1000`) |
| `0xCE` | 2 | `u16` | **Announced Weight in Pounds (`lbs`)** (`260` Rock, `240` Cena, `222` Punk, `175` Rey, `295` Lesnar, `476` André; `0` for Divas & NPCs). **For CJ: e.g. `195` (`0x00C3`).** |

#### Exact Entrance / Music / Titantron Offsets Inside `CHAR/PRO` (3,260 bytes, Little-Endian)

Verified against `pac/DLC.pac -> ENEX/LSD` dropdown tables (`id0000..0012`):
- `0x000..0x003`: Header `0E 00 06 01`
- `0x00A..0x23F`: Moveset tables (standing strikes, grapples, signatures, finishers, taunts, etc.)
- **`0x240..0x24F` (Primary Entrance Block)** and **`0x250..0x25F` (Duplicate/Default Entrance Block)**:

| Offset | Type | Verified Meaning | Proven Examples |
|---:|---|---|---|
| `0x240` / `0x250` | `u16` | **Entrance Music ID** (matches `ENEX/LSD id0002`, Wwise `Game_Sound_M.pck`) | `100` Rock, `669` Hollywood Hogan, `902` 3MB, `903` The Shield, `904` PTP |
| `0x242` / `0x252` | `u16` | **Titantron Movie ID** (`movies/titantron/%d.bik`, matches `ENEX/LSD id0000`) | `100` (`100.bik`), `363` (`363.bik`), `400` 3MB, `402` PTP, `403` Shield, `999` None |
| `0x244` / `0x254` | `u16` | **Entrance Motion ID** (matches `ENEX/LSD id0003`) | `100` Rock, `367` Ambrose, `368` Reigns, `413` Hollywood Hogan |
| `0x246` / `0x256` | `u16` | **Champion Entrance Motion ID** (matches `ENEX/LSD id0011`) | `609` Rock (Champ), `602` Cena (Champ), `617` Punk (Champ), `368` Reigns |
| `0x248` / `0x258` | `u16` | **Alternate / Multi-Title Champion Motion ID** (matches `ENEX/LSD id0012`) | `609`, `610` The Giant, `611` Showing Off the Gold, `612` Proud Champion |
| `0x24A` / `0x25A` | `u16` | **Mini-tron / Ribbon / Wall-tron Movie ID** (matches `ENEX/LSD id0001`) | `100` Rock, `403` Shield, `909` WrestleMania (used by all Retro/Legends) |
| `0x24C` / `0x25C` | `u16` | Sentinel / unused (`32767` = `0x7FFF`) | `0x7FFF` |

### 3.2 `pac/misc01_start.pac` (`EPK8`, `BATL/MSC1`, 22 PACH items)

| Chunk ID | Magic / Size | Verified Purpose |
|---:|---|---|
| `0x0002` | `STG\0` (7,896 B) | Arena / Stage definitions (73 entries) |
| `0x0005` | `COS\0` (8,104 B) | **Costume / Attire Table** (`u32 count = 92`, then 92 × 88 B: `u32 cid`, `u32 num_attires`, then 10 × `(u32 attire_name_str_id, i32 hid_unlock_id)` where `-1` = unlocked by default). Only needed if adding >1 attire (1-attire characters like `210` Undertaker Biker are not even listed in `COS`, though adding a 1-attire entry `(cid, 1, 9 ['Original Attire'], -1)` is clean and trivial). |
| `0x0006` | `HID\0` (4,712 B) | **Unlockables Table** (`u32 count = 196`, 196 × 24 B; identical to `misc05_save id0003`) |
| `0x0007` | `ULK\0` (26 B) | Unlock flags |
| `0x0008` / `0x0009` | `RUL\0` / `OPT\0` | Match rules (119 entries) & options (119 entries) |
| `0x000A` | `LOCT` (3,128 B) | Hometown location table (`count = 156`, 156 × 20 B) |
| `0x001B` | `WTMH` (8,888 B) | Match/WM table (`444` entries) |
| `0x00D2` | Nested `PACH` (12 items) | Universe mode tables (`WRD`, `WRO`, `WUM`, `WUD`, `WUB`, `UBD`) |
| `0x0190` | Raw `1,000` B | **Entrance / Titantron / Movie Asset Availability Table (`0..999`)**: `0` = CAW/Arena slot (`500..599`, `950..989`), `1` = Active superstar/tag/movie ID (`168` IDs), `2` = Unused (`692` IDs) |
| `0x0191`..`0x0193` | 3 × `125` B (`1,000` bits LSB-first) | Three `1000`-bit availability bitmasks (`175`, `158`, `140` bits set) for entrance/titantron/mini-tron/music IDs `0..999` (e.g., `803..822, 999` match `movies/titantron/803..999.bik`) |
| `0x0258` | `u16 count=89` + `89 × 664` B | **Superstar Threads** default color palettes (89 characters, starts with `u16 char_id`) |

### 3.3 `pac/misc05_save.pac` (`EPAC`, `BATL/SAVE`, 5 PACH items)

Default data used to initialize a fresh `SYS-DATA` save file:
- `0x0002` (`LBTS`, 10,240 B): Default Tag Teams & Stables (e.g., entry 0 has `368, 369, 367, 512, 512` = The Shield)
- `0x0003` (`HID\0`, 4,712 B): Unlockables table (byte-for-byte identical to `misc01_start id0006`)
- `0x0004` (Nested `PACH`, 7 items): Universe defaults (`WUD`, `WDR` default allies/rivals, `WUB` default shows/rosters)
- `0x0005` (`4 + 91 × 676` = 61,520 B): **91 Championship Belt definitions** (`WWE Championship`, `World Heavyweight Championship`, etc.)
- `0x0006` (`MEMU`, `8 + 150 × 12` = 1,808 B): **Jukebox / Menu Music List** (`u32 str_id`, `u32 flags`, `u32 music_id`)

### 3.4 `pac/DLC.pac`, `pac/DLC_HD.pac`, `pac/DLC_SD.pac`

- **`pac/DLC.pac` (`EPAC`):**
  - `ENEX/LSD` (19 PACH items): Create-an-Entrance dropdown lists (`u16 count` + `count × (u16 id, u16 unlock_id, u32 str_id)`): `id0000` Titantron Movies (112), `id0001` Mini-trons (49), `id0002` Entrance Music (123), `id0003` Entrance Motions (194), `id0004` Tag Motions (44), `id0005` Trio Motions (11), `id0008..0010` Advanced Stage/Ramp/Ring-In/Ring/Intro Motions (192 each), `id0011` Champion Motions (215), `id0012` Multi-Title Motions (15), `id0013` Call Name Words (1,086).
  - `ENEX/BIN`, `ENEX/PRP`, `ENEX/CAME`: Entrance stage/prop/camera data.
  - `RGRP/MAGG`: Move list strings (2 × 122,000 B BPE).
  - `IGST/VOL1`: In-game store / volume header.
- **`pac/DLC_HD.pac` & `pac/DLC_SD.pac` (`EPAC`):**
  - Groups `SSFA`, `SSFB`, `SSFC` containing **only `0210` (Undertaker Biker) and `0254` (Ultimate Warrior)**, plus `IGST/TEX` (7 in-game store banners).

---

## 4. Exact Binary Format of `pac/string.pac`

### 4.1 Archive & Language/Page Organization

`pac/string.pac` (`EPAC v7`, single group `'SDB '`) contains **136 entries**:
- **9 Language Suffixes (`LL` = `00..08`) × 15 Scene Pages (`PP` = `00..09, 11..14, 50`) = 135 PACHs**, named `PPLL` (e.g., `0000`, `5000`, `5002`), plus 1 timestamp entry `TIME` (`09/16/2013 14:37:50 START Y-take...`).
- **Verified Languages (`LL`):**
  - `00`: English (US/Default) — `5000`: `'PLAY'`
  - `01`: English (UK/Alt) — `5001`: `'PLAY'`
  - `02`: Italian — `5002`: `'ESIBIZIONE'`
  - `03`: French — `5003`: `'EXHIBITION'`
  - `04`: German — `5004`: `'EXHIBITION'`
  - `05`: Spanish (EU) — `5005`: `'EXHIBICIÓN'`
  - `06`: Japanese/Mixed (`決定` in `0006`) — `5006`: `'PLAY'`
  - `07`: Spanish (LatAm) — `5007`: `'EXHIBICIÓN'`
  - `08`: French (CA) — `5008`: `'EXHIBITION'`
- **PACH Chunk IDs inside each `PPLL` entry:**
  - Pages `00`, `02..09`, `11..14`: 3 ZLIB-compressed SDB chunks: `0x0001` (system/save messages `50000..60000`, 990 strings), `0x0002` (button/icon glyphs `45000..45454`, 275 strings), `0x0003` (scene-specific UI strings `0..36999`). *(Note: `1400..1408` `id0003` is an 8-byte empty placeholder).*
  - Page `01`: 1 ZLIB chunk (`0x0003`, in-match HUD strings).
  - **Page `50` (`5000..5008`) — MASTER ROSTER / GLOBAL STRING TABLE:** 1 ZLIB-compressed SDB chunk (`0x0000`, **3,583 strings** in stock game), holding **all wrestler names, match types, arenas, belts, brands, and Twitter handles**!

### 4.2 Exact SDB Chunk Binary Layout (Little-Endian)

```c
struct SdbHeader {
    uint32_t version;   // always 0
    uint32_t count;     // number of string entries (e.g. 3583 in 5000/id0000)
};

struct SdbEntry {       // 12 bytes each, starting at offset 0x08
    uint32_t offset;    // byte offset from start of SDB file to UTF-8 string
    uint32_t length;    // byte length INCLUDING null terminator '\0'
    uint32_t string_id; // unique string ID (MUST BE STRICTLY ASCENDING!)
};
// String blob begins immediately at offset: 8 + count * 12
// Strings are UTF-8 encoded, null-terminated (supports PUA icons like \uE018 = WWE logo).
```

### 4.3 Critical Requirement Proved from `EBOOT.elf` (`0xb811dc..0xb8122c`)

Disassembly of the SDB lookup routine at `0xb81178..0xb81250` proved it performs a **binary search** (`mid = lo + ((hi - lo) >> 1)`, comparing `target_id` against `entry[mid].string_id`). **Every single stock SDB chunk across all 9 languages is strictly sorted ascending by `string_id`.**

### 4.4 How to Safely Add New Strings for CJ (Zero Collisions)

In `pac/string.pac` -> **all 9 language entries `5000`..`5008` (`id0000`)**, insert the following 4 new entries at their **exact sorted `string_id` positions** (and recompute all `offset` fields starting at `8 + new_count * 12`, then re-wrap with ZLIB via `pac_tool.py`):

| String ID (Dec) | Hex | POFO Field (`CHAR/DAT`) | Recommended Text for CJ |
|---:|---|---|---|
| `60405` (`60000 + 405`) | `0xEBF5` | `0x0A` Display / Menu Name | `CJ` (or `CARL JOHNSON`) |
| `62405` (`62000 + 405`) | `0xF3C5` | `0x0C` Short / HUD Name | `CJ` |
| `64405` (`64000 + 405`) | `0xFB95` | `0x0E` Ring / Entrance Name | `CARL JOHNSON` |
| `79405` (`79000 + 405`) | `0x1362D` | `0x10` Twitter Handle | `@GroveStreetCJ` (or omit & set `0x10 = 99999`) |

*(Optional: if adding a custom entrance/titantron dropdown label or hometown `"GROVE STREET"`, pick unused IDs in the same sorted table and update all 9 language copies `5000..5008` so every system locale renders cleanly.)*

---

## 5. Registering a Brand-New `pac/ch/ch405.pac` in `plistPS3.def` & `plistPS3.arc`

### 5.1 How `EBOOT.elf` Loads Models & `plistPS3`

- **Models are NEVER opened by `chXXX.pac` filename.** Instead, `EBOOT.elf` (`0x2af0f0`, string `VA 0x013b872c`) formats the virtual path **`/EMD/%06d%02d`** (e.g., `/EMD/00040502` for Attire 0 Ring, `/EMD/00040504` for Attire 0 Entrance; `attire * 10 + 2` for ring, `attire * 10 + 4` for entrance) and looks it up in the unified virtual directory loaded from `plistPS3.arc`!
- **`EBOOT.elf` DOES read `plistPS3.def` and `plistPS3.arc` dynamically at startup (`0x5a5c2c..0x5a5d3c`)**:
  - `0xb45cc0` loads `plistPS3.arc` (or `plistPS3_4x3.arc` in 4:3 SD mode).
  - `0xb46010` -> `0xb45db4` parses `plistPS3.def` (skipping `;` comment lines at `0xb45f74`).
  - `0xb46154` pairs each `0xFFFF <idx>` block in `plistPS3.arc` with line `<idx>` of `plistPS3.def` and registers it into the virtual archive manager (`0xb455a8`).
- **What is the hardcoded 423-entry PAC table in `EBOOT.elf` (`VA 0x01762074`, 10 dirs + 413 files)?**
  Disassembly at `0x59b50c..0x59b544` -> `0xb47380` -> `0xb47424` (`0x8002b105` `cellGameBootCheck`) proved that table is **exclusively for PS3 BDVD-to-HDD mandatory game data installation**, NOT runtime virtual archive lookup! *(Caveat: if playing from an already-installed `/dev_hdd0/game/BLES01937` cache, `0xb47c4c` compares `plistPS3.arc` file size against the HDD install metadata; when running directly from unpacked folder / rebuilt ISO in RPCS3 with clean game data, `plistPS3.def` + `plistPS3.arc` are read directly from `USRDIR`.)*

### 5.2 Exact Hardcoded Buffer Limits Verified in `EBOOT.elf`

| Resource | Hard Limit in `EBOOT.elf` | Disassembly Address | Stock Usage | Available Headroom |
|---|---:|---|---:|---:|
| **`plistPS3.def` Entry Count** | **`576` PAC files** (`42,624 / 74` B stride) | `0xb46074` (`42628` B alloc), `0xb45f4c` (`+74` B/entry) | `404` entries | **`172` new `.pac` files** |
| **`plistPS3.def` File Size** | **`10,240` bytes** (`0x2800`) | `0xb45e20` (`li 3, 10240`) | `7,542` bytes | **`2,698` bytes** (~140 lines) |
| **`plistPS3.arc` Buffer Size** | **`184,320` bytes** (`0x0002D000`, 90 sectors) | `0x59ad60` / `0x59ad70` / `0x59ad80` / `0x59ad88` | `181,152` bytes (`0x2C3A0`) | **`3,168` bytes** (~90 single-attire `chXXX.pac` entries; 32 B each!) |

> **Critical Warning:** `0xb45d40` rounds `plistPS3.arc`'s read length UP to a 2,048-byte (`0x800`) sector boundary (`184,320` is already sector-aligned). Never exceed `184,320` bytes in `plistPS3.arc` without patching the 4 `lis`/`ori` immediates at `0x59ad60, 0x59ad70, 0x59ad80, 0x59ad88` (e.g., to `0x00040000`). Adding `pac/ch/ch405.pac` adds only **+32 bytes** to `plistPS3.arc` (total `181,184` B) and **+18 bytes** to `plistPS3.def` (total `7,560` B), completely safe with **zero `EBOOT.elf` patches**!
> **Tooling note:** Always append `pac/ch/ch405.pac` to **both** `plistPS3.def` and `plistPS3_4x3.def`, then run `python3 tools/arc_sync.py <USRDIR> --write` to rebuild both `.arc` files.

---

## 6. Character Selection Screen Layout, Bottom-Left Placement & Portraits

### 6.1 Exact Grid Architecture (`pac/menu/menu.pac -> MEFP/POSI` + `MnLayHD.pac -> MLYE/CHSM`)

WWE 2K14's Character Selection Screen is a **2D Portrait Grid** driven by **`pac/menu/menu.pac -> MEFP/POSI`** (PACH item `0`, 1,128 bytes, magic `'FTPS'`), rendered onto YXML layout **`pac/menu/MnLayHD.pac -> MLYE/CHSM`** (`CHaracter Select Menu`; localized variants in `MLYI`/`MLYF`/`MLYG`/`MLYS`, single-select variant `CHS1`).

#### Exact Binary Format of `MEFP/POSI` (`FTPS`, 1,128 bytes, Little-Endian)
```c
struct FtpsFile {
    char     magic[4];         // "FTPS" (0x00..0x03)
    uint32_t version;          // 1      (0x04..0x07)
    // Grid 0 — Male Superstars (starts at 0x008):
    uint32_t cols0;            // 23     (0x008)
    uint32_t rows0;            // 6      (0x00C)
    int32_t  grid0[6][23];     // 138 × i32 (0x010..0x237); -1 = empty cell, >=0 = char_id
    // Grid 1 — Divas (starts at 0x238):
    uint32_t cols1;            // 23     (0x238)
    uint32_t rows1;            // 6      (0x23C)
    int32_t  grid1[6][23];     // 138 × i32 (0x240..0x467); -1 = empty cell, >=0 = char_id
};
```

#### Exact Verified Screen Map (`EBOOT.elf` `0x013cc8fc`, `0x608ea8..0x609084`, `0x60b16c..0x60b390`)

`EBOOT.elf` defines row column bounds at `VA 0x013cc8fc` and YXML panel IDs at `VA 0x013cc92c` / `0x013cc940`:

- **Row 0 (`cols 0..22`, YXML `_00.._22`, panel IDs `602..624`, `FTPS` `0x010..0x06B`):**
  - Occupied: `cols 1..21` = 21 Current Superstars (`Alberto Del Rio` .. `John Cena`).
  - **Empty playable cells:** `(0, 0)` @ `0x010`, `(0, 22)` @ `0x068`.
- **Row 1 (`cols 0..22`, YXML `_23.._45`, panel IDs `625..647`, `FTPS` `0x06C..0x0C7`):**
  - Occupied: `cols 1..21` = 21 Current Superstars (`Justin Gabriel` .. `Zack Ryder`).
  - **Empty playable cells:** `(1, 0)` @ `0x06C`, `(1, 22)` @ `0x0C4`.
- **Row 2 (`cols 0..22`, YXML `_46.._68`, panel IDs `648..670`, `FTPS` `0x0C8..0x123`):**
  - Occupied: `cols 3..19` = 17 Legends/Retro (`André the Giant` .. `King Kong Bundy`).
  - **Empty playable cells:** `(2, 0..2)` @ `0x0C8..0x0D0`, `(2, 20..22)` @ `0x118..0x120`.
- **Row 3 — BOTTOM FIGHTER ROW (`cols 0..22`, YXML `_69.._91`, panel IDs `671..693`, `FTPS` `0x124..0x17F`):**
  - Occupied: `cols 3..18` = 16 Legends/Retro (`Mr. McMahon` .. `Yokozuna`).
  - **Empty playable cells at BOTTOM LEFT:**
    - **`(row=3, col=0)`** — `FTPS` offset **`0x124`**, YXML panel `_69` (**extreme bottom-left corner of the fighter grid!**)
    - **`(row=3, col=1)`** — `FTPS` offset **`0x128`**, YXML panel `_70`
    - **`(row=3, col=2)`** — `FTPS` offset **`0x12C`**, YXML panel `_71` (immediately left of `Mr. McMahon`)
  - **Empty playable cells at bottom right:** `(3, 19..22)` @ `0x170..0x17C`.
- **Row 4 (`panel_base = -1`, NO fighter portrait panels in YXML):**
  - Hardcoded in `0x60b16c` (`GetCellCategory`) for the 4 wide sub-roster category buttons: `cols 0..2` (Cat 2), `cols 3..5` (Cat 3), `cols 17..19` (Cat 1), `cols 20..22` (Cat 4) — `panel_SS` / `panel_Diva` / `panel_CAS` / `panel_DLC` / `panel_MNG`. Do **not** place fighters in Row 4 (no YXML portrait nodes exist there!).
- **Row 5 (`col 11` ONLY, YXML `_93`, panel ID `699`):** Hardcoded **RANDOM (`?`)** button (`0x60b22c`, `0x60b340`).

```text
Superstars Grid 0 (MEFP/POSI, 23 cols × 6 rows; "." = empty -1 cell):
Col:  0    1    2    3    4    5    6    7    8    9   10   11   12   13   14   15   16   17   18   19   20   21   22
R0:   .  322  359  125  343  319  104  276  131  205  360  324  370  326  367  275  278  166  339  267  318  139    .
R1:   .  327  107  176  179  218  161  123  100  368  272  353  201  369  279  342  366  371  102  103  325  219    .
R2:   .    .    .  119  160  215  351  177  362  347  335  156  349  361  109  363  114  356  348  196    .    .    .
R3: [CJ]   .    .  115  144  197  334  130  364  336  344  138  145  365  101  136  358  346  198    .    .    .    .
     ^-- 0x124 (Row 3, Col 0 = extreme bottom-left) OR 0x12C (Row 3, Col 2 = adjacent left of Mr. McMahon)
R4: [  Cat 2  ] [  Cat 3  ]  .    .    .    .    .    .    .    .    .    .    .  [  Cat 1  ] [  Cat 4  ]
R5:   .    .    .    .    .    .    .    .    .    .    .  [RND]  .    .    .    .    .    .    .    .    .    .    .
```

#### Verified Placement Options for CJ
1. **Option A (RECOMMENDED — Extreme Bottom-Left of Main Superstars Grid):**
   - Set `CHAR/DAT[405]` offset `0x14 = 0x0001` (playable on-disc) and `0x06 = 14` (alphabetical sort index for `'CJ'`/`'CARL JOHNSON'` in list menus).
   - Write `i32 LE = 405` at `MEFP/POSI` (`FTPS`) offset **`0x124`** (`row=3, col=0`, extreme bottom-left corner directly above the left category button) **OR** offset **`0x12C`** (`row=3, col=2`, bottom-left flush with `Mr. McMahon` so there is no visual gap).
   - Verified in `EBOOT.elf` `0x60b350` & `0x60d390`: `IsCellSelectable` immediately returns `1` for any valid playable `char_id` in `FTPS`, and D-pad Left/Right automatically wraps and skips over `-1` empty cells!
2. **Option B (Downloaded Superstars Sub-Menu Only):**
   - Set `CHAR/DAT[405]` offset `0x14 = 0x0201` (same flag as `210` Undertaker Biker & `254` Ultimate Warrior), leave `MEFP/POSI` untouched, and CJ appears in the **Downloaded Superstars** category (`panel_DLC`) sorted by `CHAR/DAT[0x06]`.
   - Note: Option A is far better for the user's explicit request (*"his own place on the fighters selection screen, ideally at the bottom left"*), as CJ is immediately visible on the main Character Selection Screen without opening a sub-menu!

### 6.2 Character Select Portraits, Renders & Thumbnails (Exact Locations & Formats)

All 4 portrait/render assets map **directly by `char_id`** (`CHAR/DAT[0x08]` = `model_id`). There are **4 distinct textures** per character across `pac/menu/menuHD.pac` and `pac/menu/menuSD.pac`:

| Virtual Path / Group | Archive File | Entry Name / Chunk ID | Compression | HD Dimensions & DDS Format | SD Dimensions & DDS Format | Uncompressed Size | Purpose (Verified) |
|---|---|---|---|---|---|---:|---|
| `/SSFA/%04d` | `pac/menu/menuHD.pac` (`menuSD.pac` for SD) | `0405` (4-char ASCII, zero-padded `char_id`) | **Direct BPE** (no PACH wrapper!) | **512×512 DXT5**, 0 mipmaps, `pitch=262144` | **512×256 DXT5**, 0 mipmaps | `262,272` B (HD) / `131,200` B (SD) | **Primary Large Render A** (Character Select preview & VS Matchup screen; full-torso cutout with alpha) |
| `/SSFB/%04d` | `pac/menu/menuHD.pac` (`menuSD.pac` for SD) | `0405` | **Direct BPE** (no PACH wrapper!) | **512×512 DXT5**, 0 mipmaps, `pitch=262144` | **512×256 DXT5**, 0 mipmaps | `262,272` B (HD) / `131,200` B (SD) | **Secondary Large Render B** (Alternate/Secondary matchup/selection render pose, full-torso cutout with alpha) |
| `/SSFC/%04d` | `pac/menu/menuHD.pac` (`menuSD.pac` for SD) | `0405` | **Direct BPE** (no PACH wrapper!) | **256×256 DXT5**, 0 mipmaps, `pitch=65536` | **256×256 DXT5**, 0 mipmaps | `65,664` B | **Medium Render C** (Compact matchup / Universe / menu status portrait, cutout with alpha) |
| `/MENU/SSFD` | `pac/menu/menuHD.pac` (`menuSD.pac` for SD) | Outer `PACH` (`id=0`, **ZLIB**) -> Inner `PACH` (`id = char_id`, e.g. `405` = `0x0195`) | Outer ZLIB, inner chunks **RAW DDS** | **64×64 DXT5**, 0 mipmaps | **64×64 DXT5**, 0 mipmaps | `4,224` B (`128` B hdr + `4,096` B DXT5) | **Character Select Grid Face Tile!** (Used for the 23×4 grid tiles in `MLYE/CHSM`; stock contains 96 items: 90 selectable characters + `10000..10005` category icons) |

> **Important Technical Notes on Portraits:**
> 1. `SSFA`, `SSFB`, and `SSFC` entries are stored **directly as BPE-compressed DDS blobs** in the EPAC directory (`pac/menu/menuHD.pac` and `pac/menu/menuSD.pac`)—they are **NOT** wrapped in a `PACH`! (Because `tools/pac_tool.py` currently only checks `BPE`/`ZLIB` inside PACHs, when inserting `SSFA/0405`, `SSFB/0405`, `SSFC/0405` into `menuHD.pac`/`menuSD.pac`, store them as `RAW` EPAC entries containing a `ZLIB` or `BPE` header—verify ZLIB acceptance vs BPE or store raw `BPE_RAW` with `comp_sz == uncomp_sz` which `pac_tool.py` / Yuke's BPE reader handles cleanly, or compress with BPE/ZLIB!).
> 2. **Do NOT forget `MENU/SSFD`!** Adding `SSFA/B/C` alone gives CJ his large preview & VS matchup render, while adding PACH item `id = 405` (raw `64×64` DXT5 DDS, `4,224` bytes) inside `MENU/SSFD` gives CJ his **64×64 face icon tile** at bottom-left `(row=3, col=0)` on the Character Select Grid!
> 3. Also update **`pac/menu/menuSD.pac`** alongside `menuHD.pac` (and rebuild both `plistPS3.arc` and `plistPS3_4x3.arc`) so 4:3 SD mode never crashes or shows missing portraits.
> 4. Stock `menuHD.pac` has 99 entries in `SSFA`/`SSFB`/`SSFC` (`0100..0374` + `9000..9002` silhouette placeholders) and 96 entries in `MENU/SSFD` (missing the 7 non-selectable commentators/referee/crew `150, 153, 172, 187, 255, 287, 288`, plus `254` Ultimate Warrior and `10000..10005` special grid icons).

---

## 7. Complete End-to-End Checklist to Add CJ (Slot `405`)

1. **Create `pac/ch/ch405.pac`** (`EPK8 v7`, group `EMD `, entry `00040502` containing CJ's PACH with YOBJ model & textures).
2. **Register `ch405.pac`**: Append `pac/ch/ch405.pac` to `plistPS3.def` and `plistPS3_4x3.def`.
3. **Populate POFO, Moveset, Signs in `pac/ch/chEtc.pac`**:
   - `CHAR/DAT[405]`: `208` B POFO (`cid=405`, `sort=14`, `model_id=405`, strings `60405 / 62405 / 64405 / 99999`, `flags=0x0001`, `height=3945`, `weight_class=2` or `3`, `gender=0`, `weight_lbs=195`, `crowd_reaction=0` Cheer, custom attributes/abilities, `DSBD` signs `40001/40101/40401/40601`).
   - `CHAR/PRO[405]`: `3,260` B Moveset + Entrance (`0x240`/`0x250` music ID, `0x242`/`0x252` titantron `405`, `0x244`/`0x254` entrance motion, `0x24A`/`0x25A` mini-tron).
   - `CHAR/DSBD[405]`: `80` B matching `CHAR/DAT[405][0x78..0xC7]`.
4. **Add Strings in `pac/string.pac`**: Insert sorted `60405`, `62405`, `64405` (and optional `79405`) into `5000..5008` (`id0000`).
5. **Add Optional Attire Name in `pac/misc01_start.pac`**: Append `(405, 1, 9, -1)` to `BATL/MSC1` `id0005` (`COS\0`) and increment `count` (`92 -> 93`); optionally set `id0190[405] = 1` and bit `405` in `id0191..0193` if adding `movies/titantron/405.bik`.
6. **Place CJ at Bottom-Left of Character Select Grid in `pac/menu/menu.pac`**: Write `i32 LE = 405` into `MEFP/POSI` (`FTPS`) offset **`0x124`** (`row=3, col=0`, extreme bottom-left) or **`0x12C`** (`row=3, col=2`).
7. **Add Portraits in `pac/menu/menuHD.pac` & `menuSD.pac`**: Add `SSFA/0405`, `SSFB/0405`, `SSFC/0405`, and `MENU/SSFD` inner PACH item `id=405` (64×64 DXT5).
8. **Sync Archives**: Run `python3 tools/arc_sync.py <USRDIR> --write` to update `plistPS3.arc` & `plistPS3_4x3.arc` (verify `plistPS3.arc <= 184,320` bytes!), and test with a fresh save (or updated `SYS-DATA`).
