# WWE 2K14 (PS3 — BLES01937) Gameplay Mechanics, Moveset Format, Animation Format & Combat Calculations

> **Verification Scope**: Every file path, magic header, struct offset, endianness, count, ID, table value, Lua script reference, and PPC64 instruction address in this document was verified read-only directly against `./game/PS3_GAME/USRDIR/` and `./mods/eboot/EBOOT.elf`.

---

## 1. Shared vs. Per-Fighter Architecture

### 1.1 Archive Inventory & Role Map

WWE 2K14 (Yuke's Engine + Havok `hk_2012.2.0-r1` + JUDE AI + YASE Lua VM) separates **shared gameplay systems/animations** from **per-fighter assets** cleanly at the PAC level:

| Archive (`USRDIR/pac/...`) | Format | Size | Groups / Key Entries | Role |
|---|---|---|---|---|
| `mot00.pac` | `EPK8` | 11.6 MB | `ZMOT`: `RES0`, `RES1`, `RES2`, `CA00`, `CA01`, `DLC2` | **Shared core motions**: resident locomotion, navigation, idle, running, turn, Irish whip, selling, hit reactions, ring-in/out bases, core combat transitions (`RES0..2` always resident in RAM). |
| `mot01.pac` | `EPK8` | 13.7 MB | `ZMOT`: `CA02..CA05`, `RRMB`, `CAGE`, `CHMB`, `HIC`, `BRMA`, `CA90..94`, `UN00` | **Shared match-type & contextual motions**: Royal Rumble (`RRMB`), Steel Cage climb/escape (`CAGE`), Elimination Chamber (`CHMB`), Hell in a Cell (`HIC`), Backstage Brawl (`BRMA`), Pinfall/Submission/Escape/Crowd systems (`CA02..05`, `CA90..94`). |
| `mot02.pac` | `EPK8` | 9.5 MB | `ZMOT`: `WE00`, `WE01`, `WE02`, `WE04` | **Shared weapon animations**: pickup, hold, walk, swing, throw, break, ladder climb/grab, table lean/break, steel chair/kendo/sledgehammer/steps/trashcan. |
| `mot03.pac` | `EPK8` | 9.5 MB | `ZMBS`: `CA01`, `CA02` | **Shared base combat bank**: standing/ground/corner/apron/rope/grapple shared transition motions. |
| `mot04.pac` | `EPK8` | 13.5 MB | `MOT/WEID` (122 BPE tables), `ZCAF/MOT0..4`, `ZMOT/CAS` | **Shared weapon ID map (`WEID`), Create-A-Finisher (`ZCAF`), and Create-A-Superstar (`CAS`) preview poses**. |
| `mot05.pac`, `mot06.pac` | `EPK8` | 18 KB ea. | `DAMM` (0 entries) | Unused dummy placeholder PACs. |
| `mot07.pac` | `EPK8` | 37.0 MB | `ZMVM`: `WEAP`, `C000`, `C001`, `M001..M070` (19 banks) | **Moveset-selectable move animations** (Part 1): strikes, grapples, dives, signatures, finishers, taunts, springboards, tag moves — streamed per match based on participating fighters' `CHAR/PRO` move IDs (indexed by `createmode.pac -> MOVS/MOTC`). |
| `mot08.pac` | `EPK8` | 50.5 MB | `ZMVM`: `M080..M106`, `E032..E165` (23 banks) | **Moveset-selectable move animations** (Part 2): running attacks (`M080`), strong strikes, finishers, comeback sequences, DLC/extra banks (`E032..E165`). |
| `dlc_mot01.pac` | `EPK8` | 930 KB | `ZMOT/DLC0` (7 outer banks: `0x32..0x39`) | Additional DLC moveset animations (e.g. `0x9207 Fired Up`, `0x9208 Never Scared`, `0xC535 Standing Cutter`). |
| `m2.pac` | `EPAC` | 29.6 MB | `MOT`: `M3DA`, `M3DI`, `RING` (`YMKs`), `WEAP` (11.3 MB), `WEPB` (2.6 MB); `MVMT/WEAP`; `CMAI/CM00` | Shared motion/ring/weapon scripts (`YMKs` headers) + weapon motion banks + Match AI (`CM00`). |
| `m3.pac` | `EPAC` | 1.3 MB | `MDAT/PRM` (12 items, `0x0000` is 22-item sub-PACH), `MDAT/PRM2` | **Global Move Parameter & Frame-Event Database** (damage, limb targets, phases, reversal/cancel/hit frames, `PPLS`, `CTG`, `RTI`, `PLGR`, 87 tuning floats). |
| `nolu.pac` | `EPAC` | 36 KB | `GMDA/LIFT` (`0x0001`, 17,678 B = 2,946 × 6 B) | Global **No-Lift-Up / Weight Detection & Strike-Combo Tier** list (`CWazaChangeData::SetNoLiftUpList`). |
| `createmode.pac` | `EPK8` | 580 KB | `MOVS/WAZE` (456 KB), `MOVS/MOTC` (55 KB), `MOVS/MOT2` (48 KB), `CAHH/MHLT`, `MRME/MCCD` | **Complete 2,848-move catalog (`WAZE`)** + Move-ID-to-`mot07/08` bank lookup (`MOTC`/`MOT2`). |
| `menu/mvMot.pac` | `EPAC` | 706 KB | `MTDA/WAZA` (PACH of 3,664 BPE-wrapped CSV scripts) | Create-A-Moveset preview stage staging scripts (plain-text CSV: `posi`, `dire`, `motn`/`motd`, `sdef`, `quit`). |
| `evt/Entrance00..08.pac` | `EPK8` | 256 MB total | `EVP ` (BPE `0FOP` event script: cameras/pyro/lights/SFX) + `EVZ ` (BPE PACH of `YANM` tracks) | **Per-ID Entrance motions** (e.g., `Entrance00.pac` has 192 entries `100`, `101`, `102`...). Assigned via `CHAR/PRO` offset `0x0240..0x025F`. |
| `evt/Winning00..03.pac` | `EPK8` | 72 MB total | `EVP ` + `EVZ ` (IDs `6100`, `6101`, ...) | **Per-ID Victory motions** (`6000 + char_id`). |
| `evt/evtmot.pac` & `evtdata.pac` | `EPAC` | 3.4 MB / 1.2 MB | `CUTR/FULL`, `CUTR/MINI`; `CSDT/DATA`, `ASTL`, `U000..K005` | Shared cutscene/entrance helper motions and localized cutscene/event metadata. |
| `evtdsc/evtdsc0..4.pac` | `EPAC` | 464 KB total | `DSC0..4`: `R000` (`0FOP`), `M000..M019` (compiled `\x1bLua` bytecode) | Cutscene / Universe / WrestleMania Mode Lua director scripts. |
| `yase/InGameLua.pac` | `EPAC` | 1.1 MB | `YASE/GAME` (515,754 B **plain-text Lua source**, 20,802 lines) + `YASE/BIN ` (612,942 B Lua 5.1 bytecode) | **Entire in-match state machine** (navigation, strikes, grapples, reversals, weapons, cage, ladder, chamber, apron, corner, ring escape, Royal Rumble minigames, PS3 button maps, combat parameter tables). |
| `misc01_start.pac` | `EPK8` | 146 KB | `BATL/MSC1` (22 items: `STG`, `COS`, `HID`, `ULK`, `RUL`, `OPT`, `LOCT`, `WTMH`, `SubH`, `att`, `0x0258` 89×664 B) | Startup tables: stage list, costumes, match rules, submission header (`SubH`), attribute min/max bounds (`att`: 70..100 across 6 classes), unlockables. |
| `misc02_ingame.pac` | `EPK8` | 1.43 MB | `BATL/MSC2` (17 items: `0x0014` 1,173 move names, `0x0015`, `0x0016 PFBD`, `0x0017` attr curves, `0x0018 MROH`, `0x0019 PFCL`, `0x0065` XML stage shadows, `0x006E` blood DDS) + `RVSL/RPRM` | **In-game combat tuning tables**: pinfall kickout bar (`PFBD`), pinfall move classes (`PFCL`), attribute scaling curve (`0x0017`), damage multipliers (`0x0015`), reversal timing multipliers (`RVSL/RPRM`). |
| `misc03_hvk.pac` | `EPK8` | 52 KB | `BATL/MSC3` (11 items: `0x0072 HAVOM`, `0x007F` 19 KB BE floats, `0x0080` 3 KB BE floats, `0x008D` Shift-JIS bone angle limits) | **Havok physics & skeletal constraint parameters** (ragdoll/physics springs, bone angle/rate limits for `Bip-Neck`, `Bip-Head`, `Bip-Spine1`, `Bip-L/R-Clavicle/UpperArm/Forearm`). |
| `misc_mw.pac` | `EPK8` | 3.8 MB | `HAVK/HKX1` (`hk_2011.3.0-r1` legacy) & **`HAVK/HKX2` (`hk_2012.2.0-r1`, loaded by EBOOT via `/HAVK/HKX2`)** | **Shared Havok binary assets**: `0x0000` base skeleton (`Bip01`/`Bip02`), `0x0001` 4 shared ragdoll/capsule definitions (`hkaRagdollInstance`, `hkaSkeletonMapper`, `hkpCapsuleShape`), `0x000A` 9 ring/floor collision meshes (`Ring-RB_Only`, `RingTop`, `RingTop_Weapon`, `Floor_Weapon`), `0x0064` 70 weapon/prop rigid bodies (with `hkpLimitedHingeConstraintData` for chairs/ladders/tables). |
| `com.pac` | `EPK8` | 610 KB | `AIE/CMN` (`JUDEINTERFACE`, `JUDEACTORSTATE`), `D999/I999/M999/R999/S999/T999`, `AIDB/STR` (`JUDESTRCONTAINER`, 3,109 strings) | **Shared default JUDE AI behavior trees** used by all fighters lacking a custom entry in `ExclusiveAI.pac`, plus referees (`R999`), managers (`M999`), Divas (`D999`), tag (`T999`). |
| `ExclusiveAI.pac` | `EPAC` | 980 KB | `EXCB` (22 entries, 36 KB each) + `EXCL` (22 entries, ~124 KB each) | **Optional per-fighter JUDE AI overrides** for **21 specific superstars + `999` (`DEFAULT`)**: `100` The Rock, `104` Jericho, `123` Rey, `130` Flair (Retro), `131` CM Punk, `139` Cena, `145` HBK (Retro), `160` Batista, `176` Kofi, `219` Ryder, `267` Swagger, `322` Del Rio, `327` Gabriel, `342` Sin Cara, `343` Lesnar, `344` Rock (Retro), `347` Jericho (Retro), `356` Cena (Retro), `364` Flair, `365` HBK, `372` CM Punk, `999` Default. |
| `ch/chEtc.pac` | `EPAC` | 426 KB | `CHAR/DAT` (501×208 B POFO), `CHAR/PRO` (501×3,260 B Moveset), `CHAR/DSBD` (501×80 B Crowd Signs), `CHAR/WCM` (262 B); `MVCH/DAT` & `MVCH/PRO` (30 presets) | **Master per-fighter metadata & default movesets** (indexed by wrestler ID `0..500`, e.g., `100` = The Rock). |
| `ch/chXXX.pac` | `EPAC`/`EPK8` | ~5–15 MB ea. | `EMD` entries (`00010002` ring, `00010004` entrance): `0x0000` `JBOY` mesh+109-bone rig, `0x000A..0F` textures, `0x001A/1B` cloth/hair `JBOY`, **`0x006E` facial `YANM`** | **Per-fighter visual model + facial morph animation ONLY**. Contains **zero** combat moves, locomotion, or gameplay scripts. |

### 1.2 Automatic Shared Behaviors vs. Per-Fighter Assignments

Because every fighter shares the exact same 109-bone base `Bip` skeleton (`ch100.pac` `JBOY` has 109 bones; `Bip`, `Bip Pelvis`, `Bip Spine/Spine1/Neck/Head`, `Bip L/R Thigh/Calf/Foot/Toe0`, `Bip L/R Clavicle/UpperArm/Forearm/Hand` + fingers/facial/helper twist bones) and `YANM` binds tracks dynamically by `rotl7_xor(bone_name)`:

- **100% Automatically Shared by Every Fighter (Zero Per-Fighter Authoring Needed)**:
  - **Locomotion & Navigation**: idle, walking, strafing, running, turning 90°/180°, fatigue stances (`mot00.pac` `RES0..2`, speed scaled by `gNaviAnimeSpeed` and `SPD`/`ADR` attributes).
  - **Irish Whip**: send, rebound off ropes/turnbuckle, leapfrog/drop-down base reactions, whip-into-steps/barricade (`mot00.pac`, `mot01.pac`).
  - **All Weapons & Interactive Props**: picking up from under the ring, holding, walking, swinging, throwing, chair Con-Chair-To/pillmanizer, kendo stick, sledgehammer, steel steps, trash can, table setup/lean/stack/break/fire, announce table cover removal & climb, ladder pickup/setup/climb/top-grab/dangle/push-over (`mot02.pac` `WE00..04`, `m2.pac` `WEAP`/`WEPB`, `misc_mw.pac` `HKX2/0x0064`).
  - **Steel Cage / Hell in a Cell / Elimination Chamber**: cage wall climbing, sitting on top, cage escape minigames A & B (door crawl & catch), HIC door open/close & cell roof climbs, Chamber pod/wall climbs (`mot01.pac` `CAGE`/`CHMB`/`HIC`, `InGameLua_GAME.lua` lines 3538–4380).
  - **Escaping Pinfalls, Submissions & Royal Rumble**: kickout motions, rope break grabs, Breaking Point struggle loops & tap-outs, Royal Rumble rope/apron/corner elimination struggles (`mot01.pac` `CA02..05`/`RRMB`).
  - **Getting Hit, Selling & Havok Ragdoll**: strike/grapple sell poses, groggy staggers, knockdowns, fall-from-height/ladder/cell Havok ragdoll blending (`mot00.pac`, `mot03.pac`, `misc_mw.pac` `HKX2/0x0001`).
  - **Base Ring Entry/Exit, Apron, Referee & Crowd Systems**: default slide/step-in, apron walk/turn/climb, crowd signs/reactions (`mot00.pac`, `mot01.pac`).
  - **Default Match AI**: `com.pac` (`AIE/S999` + `AIE/CMN`) and `ExclusiveAI.pac` (`999`) automatically drive any fighter without a dedicated `ExclusiveAI.pac` entry, using their `CHAR/DAT` AI tendencies (`0x34..0x37`) and `CHAR/PRO` moveset!

- **Per-Fighter Data (What Differentiates CJ from The Rock)**:
  1. **Model & Facial Rig (`pac/ch/chXXX.pac`)**: `JBOY` mesh/rig (`0x0000`), DDS textures (`0x000A..0F`), and per-head facial expression `YANM` (`0x006E`, 33 facial bones: `miken`, `l/r_mayu_00..03`, `l/r_mabuta`, etc.).
  2. **Profile / POFO (`chEtc.pac -> CHAR/DAT`)**: 208 bytes — string IDs, height, weight class & exact weight in lbs, gender, 14 attributes, 4 AI tendency percentages, up to 6 abilities, up to 16 skills, allies/rivals, crowd signs.
  3. **Moveset & Entrance/Victory Assignment (`chEtc.pac -> CHAR/PRO`)**: 3,260 bytes — 262 move slot IDs (including custom ring-in/out styles, 5 taunts, strikes, grapples, ground, corner, apron, diving, running, comeback, signatures, finishers) + 23 weight-detection fallback moves + entrance/victory IDs (`0x0240..0x025F`).
  4. **Entrance & Victory Motion (`pac/evt/Entrance*.pac` & `Winning*.pac`)**: Selected by ID from `CHAR/PRO` — can reuse any existing ID or inject custom `EVP`/`EVZ` tracks.
  5. **Optional AI Override (`ExclusiveAI.pac`)**: Not required (falls back to `999`).

### 1.3 Ring Collision Bounds, Havok Physics & Multi-Height Grapple Alignment

The engine prevents clipping off the ring, interpenetration, and height-mismatch glitches via **four coordinated layers**:

1. **Discrete Arena Zones (`yChar.GetPlace(idx)`) & Root-Motion Boundary Clamping**:
   - The match space is partitioned into logical zones (`0` = inside ring, apron, ringside floor, stage/ramp, cell roof, chamber pod/wall, announce table, etc.) queried via `yChar.GetPlace(idx)` and `yGame.IsRingOutArea(my)`.
   - Navigation and move root motion (`Bip` translation track + `vector` track) are continuously clamped to the active zone's rectangular ring bounds (`gNaviParamF` defines turn/wall/rope snap radii, e.g., `150/200/240/300/400/700` cm-scale units) and vertical surface height via **`yGame.SetCharPosIntoRingHeight(idx)`** (verified in `InGameLua_GAME.lua` and `EBOOT.elf`). A fighter cannot walk or root-motion off the mat into midair; transitioning across the ropes requires an explicit state transition (`StateRingOut`, `StateRingIn`, `StateApronOut`, `StateApronToRingIn`, or an over-the-top-rope throw state).
2. **Havok `hk_2012.2.0-r1` Collision Meshes & Capsules (`misc_mw.pac -> HAVK/HKX2` + `misc03_hvk.pac`)**:
   - `HKX2/0x000A` (9 sub-PACHs) supplies static Havok `hkpMoppBvTreeShape` + `hkpBoxShape` collision hulls explicitly split by physics layer: **`Ring-RB_Only`** (rigid-body/ragdoll ring containment), **`RingTop`** (mat floor plane), **`RingTop_Weapon`** (weapon bounce on mat), and **`Floor_Weapon`** (ringside floor).
   - `HKX2/0x0001` (4 sub-PACHs) defines shared character **Havok Ragdoll & Capsule collision rigs** (`hkaRagdollInstance` + `hkpCapsuleShape` + `hkpBoxShape` + `hkaSkeletonMapper`) per body archetype.
   - `misc03_hvk.pac` supplies runtime physics tuning: `0x0072` (`HAVOM`), `0x007F` (19,424 B big-endian float parameters: capsule/spring radii & stiffness `5.0, 8.0, 6.0, 7.0, 4.5, 4.0...`), `0x0080` (3,124 B big-endian float joint/damping records: `0.1, 0.5, 0.05, 4.0, 2π=6.2832, 0.5, 0.3, 8.0`), and `0x008D` (4,245 B Shift-JIS table `ボーン名 / 最小角度 / 基準角度 / 最大角度 / 最小レート / 基準レート / 最大レート / 軸レート値` constraining joint bend/twist ranges on `Bip-Neck`, `Bip-Head`, `Bip-L/R-Clavicle`, `Bip-L/R-UpperArm`, `Bip-L/R-Forearm`, `Bip-Spine`, `Bip-Spine1`, thighs/calves so cloth/skin/ragdoll poses never invert unnaturally).
3. **Synchronized Two-Person Grapple Positioning (`SetMotionDouki`)**:
   - Every grapple/throw animation stores **paired tracks** (`track 0` = attacker, `track 1` = defender, verified in `m3.pac -> Sub 0x000A` and `mot*.pac` sub-clips `00100000` / `00100001`) authored in a shared origin coordinate frame.
   - Upon grapple lock-in (tested via `gGrappleHitVolume_base = {3, 1, 20, 20, 20}` and `gGrappleHitVolume_Prm`), `yGame.SetMotionDouki(my, act)` locks both fighters' root transforms to a common sync origin and blends them cleanly into frame 0 of tracks 0 and 1.
4. **Height & Proportion Retargeting Between Mismatched Fighters**:
   - Every fighter's physical stature is encoded in `CHAR/DAT` offset `0x16` (`uint16_t height_val`: e.g. AJ Lee `3513`, Daniel Bryan `3794`, John Cena `3988`, The Rock `4139`, Undertaker `4484`, Great Khali `4656`, André the Giant `4807`) alongside each model's exact bone rest-pose lengths in `JBOY` (`0x50`-byte bone structs at `bone_off`).
   - Because `YANM` stores **rotations** for all limbs/spine (`0x4000`/`0x5000`/`0x0800`) and **translation ONLY on `Bip` (pelvis/root)** (`0x4100`/`0x5100`/`0x5300`), local limb proportions are naturally preserved by each character's own `JBOY` rest-pose bone offsets!
   - During synchronized two-person grapples (`Douki`) and Havok ragdoll transfers, `hkaSkeletonMapper` (`HKX2/0x0001`) and Yuke's `Bip` translation height-ratio scaling scale the `Bip` translation track and apply contact/IK compensation so hands, shoulders, and lifts align cleanly even when a `5'6"` Cruiserweight grapples a `7'4"` Giant (while `nolu.pac -> GMDA/LIFT` automatically swaps impossible lifting slams for the 23 non-lifting fallback slots in `CHAR/PRO 0x020E..0x023B` whenever weight-class detection triggers!).

---

## 2. Moveset Binary Format, POFO & Move Database

### 2.1 Character Profile / POFO (`pac/ch/chEtc.pac -> CHAR/DAT`, 208 bytes = `0xD0`)

`chEtc.pac -> CHAR/DAT` is a 501-item PACH (`id = 0..500`, BPE-compressed). Each decompressed record is **208 bytes (`0xD0`), little-endian**:

| Offset | Size | Type | Verified Field (tested across 14 roster superstars) |
|---|---|---|---|
| `0x00` | 2 | `u16` | Format version (`2`) |
| `0x02` | 2 | `u16` | Struct size (`0x00D0` = 208) |
| `0x04` | 2 | `u16` | Wrestler ID (`100` = The Rock, `101` = Stone Cold, `139` = John Cena, `324` = Daniel Bryan) |
| `0x06` | 2 | `u16` | Alphabetical roster sort index (`1` = AJ Lee, `44` = John Cena, `80` = The Rock, `108` = Undertaker) |
| `0x08` | 2 | `u16` | Character model PAC ID (`chXXX.pac`, matches Wrestler ID) |
| `0x0A` | 2 | `u16` | String ID: Display Name (`string.pac 5000_0000`, `60000 + id`, e.g. `60100` = `"THE ROCK"`) |
| `0x0C` | 2 | `u16` | String ID: Short/HUD Name (`62000 + id`, e.g. `62100` = `"THE ROCK"`) |
| `0x0E` | 2 | `u16` | String ID: Ring Announcer / Full Name (`64000 + id`, e.g. `64101` = `"STONE COLD STEVE AUSTIN"`) |
| `0x10` | 4 | `u32` | String ID: Twitter Handle (`79100` = `"@TheRock"`, `79101` = `"@steveaustinBSR"`, `99999` = none) |
| `0x14` | 2 | `u16` | Active / Unlock status (`1` = active) |
| `0x16` | 2 | `u16` | **Internal Height Value** (e.g., AJ Lee `3513`, Bryan `3794`, Cena `3988`, Rock `4139`, Taker `4484`, André `4807`) |
| `0x18` | 2 | `u16` | Reserved (`0`) |
| `0x1A` | 1 | `u8` | **Weight Class**: `0` = Featherweight/Diva, `1` = Cruiserweight, `2` = Light Heavyweight, `3` = Heavyweight, `4` = Super Heavyweight |
| `0x1B` | 1 | `u8` | **Gender**: `0` = Male, `1` = Female |
| `0x1C` | 1 | `u8` | Crowd Reaction / Alignment flag (`0` = Cheer/Face, `1` = Boo/Heel) |
| `0x1D` | 1 | `u8` | Brand / Show / Secondary alignment flag |
| `0x1E` | 2 | `u16` | Roster slot / flags (`0x000F`) |
| `0x20` | 4 | `u8[4]` | Hometown / Call-name / Brand metadata (`0x20` region, `0x21` city, `0x22` show/brand e.g. `59` = WWE) |
| **`0x24`** | **14** | **`u8[14]`** | **14 Combat Attributes** (`0..100`, verified in `string.pac 0000_0003[446..459]` and `EBOOT.elf @ 0x004E99D4`):<br>`+0` Strike Power (`STP`), `+1` Grapple Power (`GRP`), `+2` Submission (`SUB`), `+3` Strike Defense (`STD`), `+4` Grapple Defense (`GRD`), `+5` Speed (`SPD`), `+6` Jump (`JMP`), `+7` Agility (`AGL`), `+8` Adrenaline (`ADR`), `+9` Recovery (`RCV`), **`+10` (`0x2E`) Toughness (`TGH`)**, `+11` Durability (`DUR`), `+12` Charisma (`CHA`), `+13` Tag Team (`TAG`). |
| `0x32` | 2 | `u16` | Padding (`0`) |
| **`0x34`** | **4** | **`u8[4]`** | **AI Tendency Weights** (4 bytes always summing to `100`%, e.g., Rock `[22, 32, 24, 22]`, Khali `[20, 40, 22, 18]`) |
| **`0x38`** | **6** | **`u8[6]`** | **Equipped Abilities** (up to 6 non-zero IDs, `0` = empty — exact ID table below) |
| `0x3E` | 2 | `u16` | Padding (`0`) |
| `0x40` | 20 | `u16[10]` | **Allies (5) & Rivals (5)** (`512` = none, otherwise Wrestler ID) |
| **`0x54`** | **16** | **`u8[16]`** | **Equipped Skills / OMG! / Combat Traits** (`0`/`0xFF` = empty; e.g. `0x27..0x2C`, `0x46`, `0x48`, `0x52`, `0x65`, `0x78`, `0x7A`, `0x8C`, signature-specific IDs `0x04..0x23`, `0x51..0x54`) |
| `0x64` | 12 | `u8[12]` | Unlocked attire / ring-entrance / match flags |
| `0x70` | 8 | `u16[4]` | Super Heavyweight / Diva physics override flags (`0x0101, 0x0101` for Andre, Big Show, Mark Henry, AJ Lee) |
| `0x78` | 24 | `u16[12]` | **Crowd Sign IDs** (4 signs × 3 default attires; extended to 10 attires in `CHAR/DSBD` = 80 B) |
| `0x90` | 56 | `u8[56]` | Reserved / extra attire/DLC crowd signs (`0xC0..0xC7` holds attire-4 crowd signs on Cena) |
| `0xC8` | 4 | `u16[2]` | Alternate costume / championship metadata |
| `0xCC` | 2 | `u16` | Wrestler ID mirror (`0x0064` = 100) |
| **`0xCE`** | **2** | **`u16`** | **Billed Weight in Pounds (lbs)** (Rock `260`, Austin `252`, Triple H `255`, Cena `240`, Punk `222`, Bryan `192`, Taker `299`, Kane `323`, Henry `418`, Khali `420`, Big Show `441`, André `476`, Divas `0`) |

#### Verified Ability IDs (`CHAR/DAT 0x38..0x3D`)
Matches `string.pac 5000_0000` via the exact formula `string_id = 24735 + (ability_id - 1) * 5`:
- `0x01` (1): **Dirty Pin** (feet on ropes near ropes)
- `0x07` (7): **Move Thief** (`L2 + Triangle` with stored Finisher to steal opponent's Finisher)
- `0x09` (9): **Hammer Throw** (hold `Circle` + L-Stick for powerful Irish Whip)
- `0x0B` (11): **Resiliency** (`Triangle` while pinned/submitted, once/match boost)
- `0x0C` (12): **Durability** (hold `Square` when prompted to restore limb health)
- `0x0E` (14): **Comeback** (`Square` when prompted at low health, fills momentum to 100%)
- `0x13` (19): **Outside Dive** (dive attack to ringside)
- `0x14` (20): **Springboard Dive** (spring off ropes)
- `0x16` (22): **Leverage Pin** (`R2` reversal / R-Stick into leverage pin)
- `0x17` (23): **Fired Up** (`L2 + Square` at full momentum for up to 3 Finishers)
- `0x18` (24): **Ring Escape** (`Triangle` when grounded near ropes, up to 3×/match)

---

### 2.2 Complete Moveset Binary Structure (`pac/ch/chEtc.pac -> CHAR/PRO`, 3,260 bytes = `0x0CBC`)

- **Full Roster Movesets**: `chEtc.pac -> CHAR/PRO` has 501 BPE-compressed entries (`id = 0..500`), each **3,260 bytes (`0x0CBC`), little-endian**.
- **Preset Movesets**: `chEtc.pac -> MVCH/PRO` has 30 presets (`id = 0..29`), each **1,276 bytes (`0x04FC`)** sharing the **exact same `0x0000..0x025F` layout** followed by a single tail block instead of the full CAF/extended tail.
- **Runtime Lookup (`EBOOT.elf @ 0x0026E724`, called by `yGame.GetWazaTbl`)**: loads `uint16_t move_id = *(uint16_t*)(wrestler->pMoveset + 0x1BC + slot_index * 2)`, where `slot_index` is `byte_offset / 2` (`0..261`).
- **Category Mask (`CHAR/WCM`, 262 bytes)** & **Pinfall Class Map (`MSC2/0x0019 PFCL`, 8-byte hdr + 262 bytes)** map 1-to-1 onto slots `0..261` (`0x0000..0x020B`).

#### Byte-Exact Slot Map of `CHAR/PRO` (Verified against Rock, Austin, Cena, Rey, Undertaker & `InGameLua_GAME.lua`)

| Byte Offset | Slot Idx | Count (`u16`) | Section / Situation & PS3 Button Mapping (`gPadTbl_TA_PS3`) | Verified Examples (The Rock `100` / Stone Cold `101` / John Cena `139`) |
|---|---|---|---|---|
| `0x0000` | `0` | 1 | Header version (`0x000E` = 14) | `0x000E` |
| `0x0002` | `1` | 1 | Standard moveset slot count (`0x0106` = 262) | `0x0106` |
| `0x0004..0x0009` | `2..4` | 3 | Header / reserved (`0`) | `0` |
| `0x000A..0x0015` | `5..10` | 6 | **Ring-In / Ring-Out / Apron Actions** (`L1` / `X` near ropes):<br>`+0` Ring-In Slide/Normal, `+2` Ring-Out, `+4` Apron Ring-In, `+6` Apron Ring-Out, `+8` Apron-to-Ring, `+A` Apron-to-Ringside | Rock: `9284` Slide Ring In 1, `9349` Handstand Ring Out, `92B0` Normal on Apron 3, `9376` Normal Ring Out 1, `92E0` Normal Ring In 1, `93A8` Normal Apron Out 1 |
| `0x0016..0x001F` | `11..15` | 5 | **Taunts (D-Pad Up / Right / Down / Left) + Wake-Up Taunt (`Up` when opp. down)**:<br>`0x16` Taunt 1, `0x18` Taunt 2, `0x1A` Taunt 3, `0x1C` Taunt 4, **`0x1E` Wake-Up Taunt** | Rock: `911E` The Rock 2, `916B` The Rock 1, `911E`, `916B`, **`91C8` The Rock 3 (Wake-Up)** |
| `0x0020` | `16` | 1 | **Comeback Sequence** (`Square` when prompted, requires Ability `0x0E`) | Cena: `A433` Cena Comeback (`0000` for Rock/Austin) |
| `0x0022..0x0025` | `17..18` | 2 | **Signature Moves 1 & 2** (`Triangle` when `S` icon active) | Rock: `E359` Sharpshooter, `C89A` Spinebuster 12; Cena: `821A` Five Knuckle Shuffle, `AFE1` Diving Five Knuckle Shuffle |
| `0x0026..0x002B` | `19..21` | 3 | **Finishing Moves 1, 2 & Alt/DLC Slot** (`Triangle` when `F` icon active) | Rock: `8217` People's Elbow, `C3E2` Rock Bottom, `C3E2`; Austin: `C52E` Stunner 3, `C476` Stunner 1, `C4BC`; Cena: `C496` AA 4, `E3EE` STF, `C46E` AA 3 |
| `0x002C` | `22` | 1 | Reserved / Tag Finisher link (`0`) | `0` |
| `0x002E` | `23` | 1 | **Leverage Pin / Quick Roll-Up** (`R2` reversal / `R-Stick` with Ability `0x16`) | Rock: `C531` School Boy 2; Austin: `C4C1` Small Package Hold; Cena: `C530` School Boy 1 |
| `0x0030` | `24` | 1 | Reserved (`0`) | `0` |
| `0x0032..0x0041` | `25..32` | 8 | **Royal Rumble Apron/Corner/Ring Strikes & Finishers**:<br>`0x32..38` 4 Quick Strikes (`Square`), `0x3A..3C` 2 Ring-Out Finishers (`Triangle`), `0x3E..40` 2 Running/Corner RR Finishers | `EA65` Toe Kick, `EA62` Elbow Smash, `EA68` Shoulder Thrust, `EA60` Backhand Chop; `EA95` Samoan Drop, `EAA1` Oklahoma Slam; `EAD3` Dropkick, `EAD0` Clothesline |
| `0x0042..0x0049` | `33..36` | 4 | **Royal Rumble / Elimination Struggle Base IDs** (`20B2, 20B3, 20A8, 20A9`) | Shared across roster |
| `0x004A..0x0059` | `37..44` | 8 | **Ladder / Hell in a Cell / Cage-Top Attacks & Finishers**:<br>`0x4A..4E` 3 Ladder/Cage Strikes, `0x50` Push Down Side, `0x52..54` 2 Ladder Finishers (`3CED` Rock Bottom, `3CEA` AA), `0x56..58` 2 Cell/Announce Finishers (`EBC3`, `EB8D`) | Rock: `3CC0` Punch to Head, `3CC8` Powerful Punch, `3CD5` Elbow Smash, `3CE0` Pushing Down Side, `3CED` Rock Bottom, `3CEF` Suplex, `EBC3` Pushing Down, `EB8D` Suplex |
| `0x005A..0x005F` | `45..47` | 3 | Reserved / padding (`0`) | `0` |
| **`0x0060..0x0071`** | **`48..56`** | **9** | **Standing Strike Combo Chains (`Square` tap 1→2→3 + Directional Strikes)**:<br>`0x60` 1st Strike (Neutral), `0x62` 1st Strike (Alt/Low), `0x64` 1st Strike (Kick/Dir), `0x66` 2nd Strike (Neutral), `0x68` 2nd Strike (Dir), `0x6A` 2nd Strike (Dir), `0x6C` 3rd Strike (Dir), `0x6E` 3rd Strike (Neutral), `0x70` 3rd/4th Strike | Rock: `9C64` Head Punch 1, `9CB4` Gut Kick 2, `9C66` People's Punch 1, `9C54` Backhand Chop 1, `9C47` Elbow Smash 1; Cena: `9470..9472` Cena Punch 1–3 |
| **`0x0072..0x0077`** | **`57..59`** | **3** | **Strong Strikes (Hold `Square` + Neutral / L-Stick Dir)**:<br>`0x72` Strong Strike 1 (Combo finisher/Neutral), `0x74` Strong Strike 2, `0x76` Strong Strike 3 | Rock: `9EC2` People's Punch 3, `9EC3` People's Punch 2, `9EC2`; Austin: `9C81`, `9E98` Haymaker 3, `9E9E` Clothesline 13; Cena: `9473`, `9EAB` Cena Punch 5, `9EBC` Dropkick 9 |
| `0x0078..0x007B` | `60..61` | 2 | **Strike Reversals (`R2` vs Strike / vs Kick)**: `0x78` Punch Reversal, `0x7A` Kick Reversal | Rock: `CD78` Clothesline Reversal 1, `CDAB` Dragon Screw Reversal |
| `0x007C` | `62` | 1 | Reserved (`0`) | `0` |
| `0x007E..0x0083` | `63..65` | 3 | **Submission / Grapple Reversal Slots**: `0x7E` Ground Breaking Point Sub, `0x80` Standing Breaking Point Sub, `0x82` Grapple Shove Reversal (`CDDE`) | Rock: `E358` Boston Crab, `E290` Abdominal Stretch, `CDDE` Shove Back Reversal |
| `0x0084..0x009B` | `66..77` | 12 | **Chain Grapple Lock-Up / Stance Base IDs** (`0320, 032A, 0384, 0067, 0066, 0064, 0065` — shared collar-and-elbow, side headlock, wrist lock, waist lock base entries) | Shared across roster |
| `0x009C` | `78` | 1 | Reserved (`0`) | `0` |
| **`0x009E..0x00A9`** | **`79..84`** | **6** | **Groggy Front Grapples (`X` vs Groggy/Stunned Opp. — Neutral + 4 Dirs + Hold `X` Sub)**:<br>`0x9E` Neutral, `0xA0` Up, `0xA2` Down, `0xA4` Left, `0xA6` Right, `0xA8` Breaking Point Sub | Rock: `C52D` Arm Wrench DDT, `C3B4` Samoan Drop 4, `C3F2` Swing Neckbreaker 1, `C410` DDT 7, `C39B` Fisherman Suplex 1, `E290` Abdominal Stretch |
| **`0x00AA..0x00B5`** | **`85..90`** | **6** | **Groggy Back Grapples (`X` from Behind — Neutral + 4 Dirs + Hold `X` Sub)** | Rock: `C774` Back Suplex 3, `C747` Saito Suplex, `C739` Atomic Drop, `C787` Super Atomic Drop 2, `C739`, `E2C3` Cobra Clutch |
| **`0x00B6..0x00ED`** | **`91..118`** | **28** | **4 Chain Grapple Positions (`X` + Dir: Front Facelock `0xB6..C3`, Side Headlock `0xC4..D1`, Wrist Lock `0xD2..DF`, Waist Lock/Rear `0xE0..ED`)**:<br>Each position = **7 slots**: `[+0]` Grapple Strike (`Square`), `[+2..+A]` 5 Directional Throws (`X` + Neutral/U/D/L/R), `[+C]` Breaking Point Sub (Hold `X`)! | Rock Front Facelock: `CBB6` Punch to Head 1, `C520` Vertical Suplex, `C40F` Gutbuster 1, `C47A` Side Headlock Takedown, `C416` Scoop Slam 1, `C37C` Pendulum Backbreaker, `E293` Snapmare & Chin Lock |
| `0x00EE..0x0105` | `119..130` | 12 | **Grapple Drag / Position-Switch Base IDs** (`03E9, 0564, 044D, 0565, 2828, 0566, 041B, 0567, 047F, 0568, 2832, 0569`) | Shared across roster |
| **`0x0106..0x011B`** | **`131..141`** | **11** | **Ground Attacks & Submissions**:<br>`0x106..108` 2 Ground Strikes (`Square` Neutral / Dir), `0x10A..10E` 3 Ground Grapples Upper (`X`: Face-Up Head, Face-Up Side, Face-Down), `0x110..114` 3 Ground Grapples Lower (Legs), `0x116..11A` 3 Ground Breaking Point Submissions (Head / Mid / Legs — Hold `X`) | Rock: `9F0A` People's Stomp (×2), `D6F1` Outlaw Stomp, `D742` Elbow Drop 8, `D7AA` Belly Stomp, `D8D0` Armbar 2, `D93E` Ground Punch 2, `D998` Knee Slam, `E2F4` Surfboard Stretch, `E3BC` Camel Clutch 2, `E358` Boston Crab |
| `0x011C..0x0121` | `142..144` | 3 | Reserved / ground transition (`0`) | `0` |
| **`0x0122..0x013D`** | **`145..158`** | **14** | **Ropes & Springboards**:<br>`0x122` Stunned Against Ropes (`X`), `0x124` Middle Rope / 619 Grapple, `0x126` Springboard vs Standing, `0x128` Out-of-Ring Dive (Run `L2+Square`), `0x12A` Out-of-Ring Dive (Stand), `0x12C` Springboard vs Downed, `0x12E..13C` Rope lockup base IDs (`0320, 032A`) | Rock: `DB58` Decavitator, `D9FD` Knee Drop 7, `B0FA` Springboard Body Splash, `B126` Vaulting Body Press 2, `B226` Vaulting Body Press 1 |
| `0x013E..0x0145` | `159..162` | 4 | Corner setup base (`0x142` = `050A`) | Shared |
| **`0x0146..0x0173`** | **`163..185`** | **23** | **Corner Attacks (Front / Back / Seated / Top Rope / Tree of Woe)**:<br>`0x146` Front Strike (`Square`), `0x148` Front Running Strike, `0x14A..14C` 2 Front Grapples (`X`), `0x14E` Back Strike, `0x150` Back Running Strike, `0x152..154` 2 Back Grapples, `0x156` Seated Strike, `0x158` Seated Running Strike, `0x15A` Seated Grapple, `0x15C` Corner-to-Center Strike, `0x15E` Running Strike, `0x160` Corner Springboard, `0x162..164` 2 Top-Rope Front Grapples (`DB88` Superplex), `0x166..168` 2 Top-Rope Back Grapples (`DBC0` Super Back Suplex), `0x16A` Seated Tree-of-Woe Grapple (`DBEE` Foot Choke 2), `0x16C` Lower Strike, `0x16E` Lower Running Strike, `0x170` Corner Dive, `0x172` Corner Grapple Base (`16A8`) | Rock: `A029` Punch to Head 3, `A4DF` Turnbuckle Clothesline, `EA13` Corner Right Hook Punch, `DADD` Shoulder Block 5, `DAFA` Toss Into Ring Post, `DB28` Stomp & Choke, `DB88` Superplex, `DBC0` Super Back Suplex, `DBEE` Foot Choke 2 |
| `0x0174..0x017D` | `186..190` | 5 | Reserved (`0`) | `0` |
| **`0x017E..0x0185`** | **`191..194`** | **4** | **Top-Rope Diving Attacks (`Square` on Turnbuckle)**:<br>`0x17E..180` 2 Diving vs. Downed Opp., `0x182..184` 2 Diving vs. Standing Opp. | Rock: `B02C`/`B02D` Diving Elbow Drop 1/2, `AFCC` Missile Dropkick 1, `AFCE` Diving Cross Body 1 |
| **`0x0186..0x01A1`** | **`195..208`** | **14** | **Apron Attacks (Strike / Springboard / Grapple / Ringside-to-Apron)**:<br>`0x186` Apron Strike to Ring (`A7F9` Right Jab), `0x188` Apron Springboard to Ring, `0x18A` Apron Grapple from Ring (`DEA8` Hotshot 1), `0x18E` Apron Strike to Ringside, `0x190..192` Apron Springboard/Clothesline, `0x194` Running Apron Strike, `0x196..19C` 4 Apron Grapples (`CF0A`, `CF3B`, `CF6D`, `CF9E`), `0x19E` Apron Ground Strike, `0x1A0` Apron Elbow Attack | Rock: `A7F9` Right Jab, `DEA8` Hotshot 1, `A82B` Axe Handle to Ringside, `CF0A` Apron Suplex 3, `CF6D` Cut Down, `A85F` Apron Fist Drop |
| **`0x01A2..0x01BB`** | **`209..221`** | **13** | **Running, Irish Whip Rebound & Pull-Back Attacks**:<br>`0x1A2..1A4` 2 Running Strikes (`L2+Square`), `0x1A6` Running Ground Strike, `0x1A8..1AA` 2 Running Front Grapples (`L2+X`), `0x1AC..1AE` 2 Running Back Grapples, `0x1B0..1B2` 2 Irish Whip Rebound Grapples, `0x1B4` Irish Whip Rebound Strike, `0x1B6` Rebound Evasion (`C8C9` Drop Down / `C8C8` Leapfrog), `0x1B8` Pull-Back Strike, `0x1BA` Pull-Back Grapple | Rock: `A41C` Clothesline 3, `A476` Elbow Drop 4, `D2F3` Float Over DDT 1, `C867` Samoan Drop 2, `A45C` Kitchen Sink, `CB29` Pull-Back Shoulder Block, `CB5C` Pull-Back Samoan Drop |
| `0x01BC..0x01C1` | `222..224` | 3 | Reserved (`0`) | `0` |
| **`0x01C2..0x01D1`** | **`225..232`** | **8** | **Tag Team Moves**: `0x1C2..1C8` 4 Standing Tag Grapples, `0x1CA..1D0` 4 Corner Tag Grapples | Rock: `84E2` Double Russian Leg Sweep, `84D1` Double DDT, `853E` Aided Cross Body, `853A` Hip Toss & Elbow |
| `0x01D2..0x01D7` | `233..235` | 3 | Reserved / Tag Finisher (`0`) | `0` |
| **`0x01D8..0x020B`** | **`236..261`** | **26** | **Limb-Target Grapples (`R1 + X` / Directional Limb Targeting)**:<br>`0x1D8..1DC` 3 Base strike-target IDs (`9E34, 9E35, A4A7`), `0x1DE..204` 20 Standing Limb-Target Grapples (4 limbs × 5 positions: Head / L-Arm / R-Arm / Legs), `0x206..20A` 3 Ground Limb-Target Attacks (Head / Arm / Leg) | Rock: `C455` Back Elbow, `C505` Shoulder Arm Breaker, `C50E` Dragon Screw, `C45D` Knee Breaker, `D8D3` Knee Attack 2, `D770` Armcrusher, `D7A5` Foot DDT |
| `0x020C` | `262` | 1 | Reserved (`0`) | `0` |
| **`0x020E..0x023B`** | **`263..285`** | **23** | **Weight-Detection Non-Lifting Fallback Moves**:<br>`0x020E` flags (`0x0040`/`0x0060`), `0x0210..0x023A` 22 guaranteed non-lifting fallback moves substituted automatically when attempting a lifting grapple (`nolu.pac` flag `0`) against a Super Heavyweight! | Rock: `C397` Clothesline 9, `C790` Chop Block 4, `C45E` Armbar 1, `C376` DDT 1, `C505` Shoulder Arm Breaker, `C50E` Dragon Screw, `2CF4` 10 Count Punch, `DB58` Decavitator, `C881` Drop Toe Hold 1 |
| `0x023C..0x023F` | `286..287` | 2 | Padding (`0`) | `0` |
| **`0x0240..0x024F`** | **`288..295`** | **8** | **Entrance Assignment Block 1 (Primary)**:<br>`+0` Intro Motion ID, `+2` Stage Motion ID, `+4` Ramp/Ring-In/Ring Motion ID, `+6` Titantron/Movie ID, `+8` Music/Theme ID, `+A` Champion/Victory Motion ID, `+C` `0x7FFF` (default lighting/pyro), `+E` `0` | Rock: `(100, 100, 100, 609, 609, 100, 0x7FFF, 0)`; Cena: `(139, 139, 139, 602, 602, 139, 0x7FFF, 0)` |
| **`0x0250..0x025F`** | **`296..303`** | **8** | **Entrance / Victory Block 2 (Mirror / Champion Entrance)** | Mirrors `0x0240..0x024F` by default |
| **`0x0260..0x0CBB`** | — | — | **Extended Advanced Entrance & Create-A-Finisher (CAF) Buffers**:<br>Contains 3 × `0x84`-byte (132 B) slot descriptors (`0x0B20`, `0x0BA4`, `0x0C28`, initialized to `0xFFFFFFFF`, plus `0x0CAD..0x0CB9` terminator `00 02 00 00 FF FF 00 00 00 02 00 00 FF FF 00 00`; DLC slots `377..399` also carry secondary CAF/entrance slot descriptors at `0x0310`, `0x0394`, `0x0418`). | Empty (`0xFFFFFFFF` sentinels) for standard roster superstars |

#### PS3 Default Controls Verified from `InGameLua_GAME.lua` (`gPadTbl_TA_PS3` & `eOpe*` enums)
- `Square` (`0x07` / `eOpeDageki`): Standing strike & 3–4 hit combo chain (hold `Square` = Strong Strike; `L2 + Square` = Running Strike; on turnbuckle = Diving Attack).
- `X` (`0x06` / `eOpeGrapple`): Front/Back/Chain Grapple (`X` + L-Stick dir enters 4 chain positions; hold `X` = Breaking Point Submission; `L2 + X` = Running Grapple; `R1 + X` = Limb-Target Grapple).
- `Circle` (`0x05` / `eOpeIrishWhip` / `eOpePinfall`): Irish Whip (hold = Hammer Throw), Pinfall vs. downed opp., Climb/Enter/Exit actions.
- `Triangle` (`0x04` / `eOpeSpecial`): Signature (`S`) / Finisher (`F`), OMG! Moments, Resiliency kickout/escape, Ring Escape.
- `R2` (`0x0D` / `eOpeReversalDageki` & `eOpeReversalGrapple`): Universal Strike/Grapple/Finisher Reversal.
- `L2` (`0x0C` / `eOpeDash`): Sprint / Run.
- `L1` (`0x0A` / `eOpeAction`): Pick up weapon, enter/exit ring, climb turnbuckle/cage/ladder.
- `R1` (`0x0B` / `eOpeShift`): Limb-target modifier (`R1 + X`), drag (`R2 + L2`), Wake-Up / Comeback modifier.
- `D-Pad`: 4 Taunts (`0x0016..0x001C`), Up vs. downed opponent = Wake-Up Taunt (`0x001E`).

---

### 2.3 Move Definition Databases (`WAZE`, `m3.pac -> PRM`, `nolu.pac -> LIFT`, `MOTC`)

Move properties are split across **four linked tables**:

1. **`createmode.pac -> MOVS/WAZE` (456,192 B, LE — Complete UI/Moveset Catalog)**:
   - Header (`0x0168` = 360 bytes): `u32 unk (255)`, `u32 move_count (2848 = 0x0B20)`, followed by category count array (`u16`s).
   - **2,848 fixed records × `0xA0` (160 bytes)** starting at `0x0168` (`2,437` named moves + `411` unnamed system/CAF entries):
     - `+0x00..0x5F` (96 B): Null-terminated ASCII Move Name (e.g., `"People's Elbow"`, `"Head Punch 1"`, `"Blackout"`).
     - `+0x60..0x6B`: Category/unlock/availability flags (`u16[6]`; `+0x62` = flags e.g. `0x0200` Pin, `0x0400` Breaking Point Sub, `0x1000` Running).
     - **`+0x6C..0x73`**: **`u16[4]` Limb Base Damage** — `(Head, Body, Arm, Leg)`! Matches `m3.pac -> Sub 0x000B` byte-for-byte!
     - **`+0x74..0x79`**: **`u16[3]` Momentum / Stamina / Impact ratings** (e.g. `Head Punch 1`: `5, 5, 5`; `Rock Bottom`: `16, 18, 0`; `Stone Cold Stunner 1`: `16, 18, 0`).
     - `+0x7A..0x7F`: Pinfall/Dirty/DLC/Special flags (`+0x7A=1` Finisher/Pin combo; `+0x7C` category bitmask).
     - **`+0x80..0x85`**: **`u16[3]` Primary Move ID + up to 2 linked variant IDs** (`0xFFFF` if unused).
     - `+0x86..0x9F`: 26-byte slot-eligibility bitmask controlling which `CHAR/PRO` slots can equip this move in Create-A-Moveset.
   - `misc02_ingame.pac -> MSC2 0x0014` (and `DLC.pac -> RGRP/MAGG 0x000A/0x000B`) additionally store 1,173 special/in-match HUD move-name records (`104 bytes` each: `u16 move_id`, 6 B flags, 96 B name) covering `0x80E8..0xEA2A`.

2. **`m3.pac -> MDAT/PRM -> 0x0000` (22-item sub-PACH — Core Gameplay Move Database)**:
   Stores **both Big-Endian (`0x0000..0x0007`, loaded directly on PS3)** and **Little-Endian (`0x000A..0x0011`)** mirrors of every gameplay move & phase (`PRM2` adds DLC overrides):
   - **`Sub 0x0000` (BE) / `0x000A` (LE) — 18,115 records × 40 bytes (`724,600 B`)**: **Action Phase & Motion Link Table**
     - Key: `(u16 act_id, u8 sub_no, u8 track_no)` (`track_no = 0` attacker, `1` defender).
     - Contains blend-in/blend-out frame counts, total phase frames, cancel/branch frame, linked sub-animation ID (e.g., `People's Elbow 0x8217` has 16 phase rows linking `0x1A91` rope-run phases), and motion flags.
   - **`Sub 0x0001` (BE) / `0x000B` (LE) — 6,434 records × 28 bytes (`180,152 B`)**: **Damage, Limb Target & Momentum Table**
     - `+0x00`: `u16 move_id`, `+0x02`: `u8 sub_no`, `+0x03`: `u8 track_no`.
     - **`+0x04..0x07`**: `u8[4]` **Base Limb Damage** `[Head, Body, Arm, Leg]` (e.g., `Head Punch 1`: `[7, 2, 1, 1]`; `People's Punch 1`: `[2, 7, 1, 1]`; `Rock Bottom`: `[0, 16, 0, 0]`; `Blackout` Curb Stomp: `[12, 0, 0, 0]`).
     - **`+0x08..0x0B`**: `u8` primary impact/knockdown power, `u8` hit-reaction/damage tier (`0..4`), `u8` stamina/chip, `u8` special/finisher/blood flags (`Rock Bottom` = `16, 3, 0, 12`).
     - **`+0x0E..0x0F`**: `u8` attacker momentum gain, `u8` defender momentum/stun (`Head Punch 1`: `5, 5`; `Rock Bottom`: `16, 18`; `People's Elbow`: `13, 15`).
     - `+0x12..0x13`: secondary impact/weapon/pin-combo flags.
   - **`Sub 0x0002` (BE) / `0x000C` (LE) — 856 records × 20 bytes (`17,120 B`)**: **Chain / Follow-Up / Reversal Move ID Links** (e.g., `Rock Bottom 0xC3E2` -> `0x18DA`, `0x1906`, `0x0C5A`; `People's Elbow 0x8217` -> `0xD6E3`).
   - **`Sub 0x0004` (BE) / `0x000E` (LE) — 14,617 records × 12 bytes (`175,404 B`)** + **`Sub 0x0005` (BE) / `0x000F` (LE) — 76,175 entries × 4 bytes (`304,700 B`)**: **Per-Phase Timing & Event Index Table**!
     - Each `0x000E` entry is `(u16 act_id, u8 sub_no, u8 track_no, u32 start_idx, u32 event_count)` indexing into `0x000F`, where each 4-byte entry is `(u16 event_type, u16 frame_or_param)`!
     - Verified examples: `Head Punch 1 (0x9C64)` has 4 events `[(102,115), (103,125), (101,146), (103,164)]`; `Rock Bottom (0xC3E2)` attacker has 10 events `[(114,22), (111,44), (101,44), (3012,46), (1,61), (103,72), ...]` and defender has 3 events `[(802,60), (3003,64), (102,74)]` (event types `101..114` = hit/damage/reversal/camera/SFX triggers, `1` = impact/knockdown, `802`/`3003`/`3012` = rumble/camera/finisher triggers).
   - **`Sub 0x0006` (BE) / `0x0010` (LE) — 8,613 records × 32 bytes (`275,616 B`)**: Hitbox/tracking/reversal-window/weapon property records.
   - **`Sub 0x0007` (BE) / `0x0011` (LE) — 10,100 records × 12 bytes (`121,200 B`)**: Auxiliary motion/transition constraints.
   - **`Sub 0x0014` (`PPLS`, 87,960 B)** + `m3.pac` `0x0001 CTG` (59 Shift-JIS motion categories: `アイドリング`, `ナビゲーション`, `ダウンつかみ`, `凶器`, `ケージ`, `ヘルインアセル`, `チェンバー`, etc.), `0x0004` (87 global combat tuning floats), `0x0008 RTI` (1,060 × 32 B range/target-box records).

3. **`nolu.pac -> GMDA/LIFT` (`17,678 B` = `u16 count (2946)` + `2946 × 6 B`)**:
   - Each 6-byte record: `(u16 move_id, u16 override_id, u16 flags)`.
   - `flags == 0x0000` (2,333 moves): Subject to **Weight Detection** if lifting (replaced by `CHAR/PRO 0x020E..0x023B` fallback when attempting to lift a heavier weight class).
   - `flags == 0x0001` (497 moves): **No-Lift-Up exempt** (e.g., `Stone Cold Stunner 1`, `10 Count Punch`, `Head Slam`, `Eye Poke` — always execute regardless of opponent weight).
   - `flags == 0x0400 / 0x0300 / 0x0200 / 0x0100` (52 / 35 / 24 / 5 moves): **Standing Strike Combo Chain Tiers** (Tier 1 opener `0x0400` -> Tier 2 `0x0300` -> Tier 3 `0x0200` -> Combo Finisher `0x0100`).

4. **`createmode.pac -> MOVS/MOTC` (55,040 B) & `MOT2` (48,384 B)**:
   - Maps every Move ID to the exact `mot07.pac`/`mot08.pac` container bank (`C000`, `C001`, `CA90`, `WEAP`, `M001..M106`, `E032..E165`) so the engine streams only the needed animation banks at match load!

---

### 2.4 Curated Catalog of Street-Brawler / Boxer / Martial-Arts / GTA-Style Move IDs

All IDs and `(Head, Body, Arm, Leg)` damage values verified directly from `createmode.pac -> WAZE` and `m3.pac -> Sub 0x000B`:

| Category | Move ID (Hex / Dec) | In-Game Move Name | Damage `(H, B, A, L)` | Notes / Ideal CJ Slot |
|---|---|---|---|---|
| **Boxing / Street Punches** | `0x9C40` (40000) | Boxing Jab | `(7, 2, 1, 1)` | Fast combo opener (Ganton Gym boxing!) |
| | `0x9C59` (40025) | Boxing Left Jab | `(7, 2, 1, 1)` | Standing 1st strike |
| | `0x9C43` (40003) | Boxing Straight Punch | `(7, 2, 1, 1)` | Standing 2nd strike |
| | `0x9C41` / `0x9C44` | Boxing Hook 1 / Boxing Hook 2 | `(7, 2, 1, 1)` | Standing 2nd/3rd strike |
| | `0x9EB8` (40632) | Boxing Right Hook | `(5, 1, 1, 1)` | Strong strike (knockdown) |
| | `0x9C64` (40036) | Head Punch 1 | `(7, 2, 1, 1)` | Classic brawler jab (Combo tier `0x0400`) |
| | `0x9C65` (40037) | Body Hook | `(2, 7, 1, 1)` | Directional body punch |
| | `0x9C5D` / `0x9E98` | Haymaker 1 / Haymaker 3 | `(7,2,1,1)` / `(5,1,1,1)` | Wild street haymaker (normal & strong) |
| | `0x9E9C` / `0xC360` | Uppercut 1 / High Impact Uppercut | `(5,1,1,1)` / `(16,0,0,0)` | Strong strike / Signature grapple strike |
| | `0xC54C` (50508) | Body Punches & Uppercut | `(6, 6, 0, 0)` | Boxing flurry grapple |
| | `0xA42C` (42028) | Boxing Dash Punch | `(1, 7, 1, 1)` | Running strike |
| | `0xDB5F` (56159) | Boxing Rope Body Rush | `(0, 10, 0, 0)` | Stunned against ropes |
| | `0xA7F9` / `0xA7FA` | Right Jab / Right Hook | `(6, 4, 4, 2)` | Apron strikes |
| **Kicks / Martial Arts** | `0x9CB4` (40116) | Gut Kick 2 | `(1, 6, 1, 1)` | Quick mid kick |
| | `0x9C75` / `0x9E9D` / `0xC550` | Roundhouse Kick 1 / 2 / 3 | `(7,2,1,1)` / `(5,1,1,1)` / `(12,0,0,0)` | Standing / Strong / Groggy Cobra Gym kick |
| | `0xC386` (50054) | Spinning Roundhouse Kick | `(12, 0, 0, 0)` | Martial arts grapple kick |
| | `0x9CA4` / `0x9CAB` / `0x9CBA` | Spin Kick 1 / 2 / Back Spin Kick | `(1,6,1,1)` | Martial arts combo strikes |
| | `0xA410` / `0x8223` | Big Boot 3 / Running Big Boot | `(3,7,1,1)` / `(12,0,0,0)` | Running strike / Signature |
| | `0xC366` / `0x9E99` | Enzuigiri 1 / Enzuigiri 2 | `(12,2,0,2)` / `(5,1,1,1)` | High martial-arts kick |
| **Curb Stomps / Ground Brawling** | **`0xD941` (55617)** | **Blackout (Curb Stomp)** | **`(12, 0, 0, 0)`** | **Finisher / Ground Head Curb Stomp!** |
| | `0xD6E0` / `0xD6FA` | Face Stomp 1 / Face Stomp 2 | `(10, 0, 0, 0)` | Brutal street face stomp (ground) |
| | `0x9EFC` (40700) | Angry Stomp | `(5, 5, 5, 5)` | Ground strike |
| | `0x9EFD` / `0xD6DE` | Boxing Down Punch / Boxing Ground Punch | `(5,5,5,5)` / `(8,0,0,0)` | Ground punch |
| | `0xD6F9` / `0xD93E` / `0xD756` | Ground Punch 1 / 2 / Mount Punch 1 | `(10, 0, 0, 0)` | Ground mount beatdown |
| | `0xDB24` / `0xDB28` | Mudhole Stomping / Stomp & Choke | `(10,0,0,0)` | Seated corner beatdown |
| | `0xDBEE` / `0xEA03` | Foot Choke 2 / Corner Foot Choke | `(12,0,0,0)` / `(10,0,0,0)` | Corner dirty beatdown |
| **Dirty Street Brawling & Grapples** | `0xC459` / `0xC45F` / `0x3CD2` | Eye Rake 1 / 2 / Eye Poke | `(8,0,0,0)` / `(6,0,0,0)` | Dirty street grapples (`0x3CD2` No-Lift) |
| | `0xCF9F` (53151) | Apron Low Blow | `(0, 12, 0, 0)` | Dirty apron grapple |
| | `0x9C4F` / `0xC36E` / `0x80F3` | Throat Thrust 1 / 3 / 4 | `(7,2,1,1)` / `(10,0,0,0)` | Street throat jab |
| | `0x2CF4` (11508) | 10 Count Punch | `(0, 10, 0, 0)` | Corner punch flurry (`No-Lift` flag `1`) |
| | `0xEA13` / `0xEA2A` | Corner Right Hook Punch / Consecutive Corner Punches | `(12, 0, 0, 0)` | Corner brawler grapples |
| | `0xC894` (51348) | 110th Street Slam | `(0, 12, 0, 0)` | Street-named slam |
| | `0x8569` (34153) | Ghetto Blaster | `(10, 6, 0, 0)` | Tag/Signature move |
| | `0xC75B` (51035) | Dream Street | `(4, 10, 0, 0)` | Back grapple / Finisher |
| | `0xA41C` / `0xA45D` / `0xC397` | Clothesline 3 / Clothesline From Hell / Clothesline 9 | `(7,2,1,1)` / `(16,0,0,0)` | Running & grapple clotheslines |
| | `0xC376` / `0xC476` / `0xC433` | DDT 1 / Stone Cold Stunner 1 / Powerbomb 3 | `(14,0,0,0)` / `(14,2,0,0)` | Heavy street finishers (`C476` is No-Lift!) |
| **Street / GTA Taunts** | **`0x922B` (37419)** | **Shadow Boxing** | `(0, 0, 0, 0)` | **CJ Ganton Gym taunt!** |
| | `0x9207` / `0x9208` | Fired Up / Never Scared | `(0, 0, 0, 0)` | Street hype taunts (`dlc_mot01.pac`) |
| | `0x9099` / `0x90A4` | Hold Up 1 / Hold Up 2 | `(0, 0, 0, 0)` | Street attitude taunts |

---

## 3. Animation Binary Format (`mot*.pac`, `evt/`, `ch*.pac`)

### 3.1 Container Nesting & Compression (`BPE` / `ZLIB` / `segs`)

Every animation in `mot00.pac..mot08.pac` and `dlc_mot01.pac` sits inside a **3-level PACH hierarchy**:

```
mot08.pac (EPK8)
 └─ Entry 'M080    ' (Outer PACH: indexed by motion bank ID, e.g. 0x009C)
     └─ Middle PACH: paired LOD banks!
         ├─ 0x0000 (Leaf PACH, BPE-compressed):  LOW-LOD / Decimated Animation (21 bones, 2–8 keyframes/bone)
         └─ 0x0001 (Leaf PACH, segs or ZLIB):    FULL-DETAIL Animation (24+ bones, 10–45+ keyframes/bone, includes Hands & Toes)
             └─ Leaf Entry indexed by Move/Act ID (e.g. 0xA410 = Big Boot 3)
```

- **Important discovery (`segs` compression)**: Full-detail move banks (`mot07`, `mot08`, `dlc_mot01` `mid=0x0001`) use **PS3 EdgeZlib `segs`** (`73 65 67 73`, big-endian):
  - `0x00`: `char magic[4] = "segs"`
  - `0x04`: `u16 comp_type` (`5` = raw deflate, `zlib.decompress(chunk, -15)`)
  - `0x06`: `u16 num_segments`
  - `0x08`: `u32 uncomp_total_size` (BE)
  - `0x0C`: `u32 comp_total_size` (BE)
  - `0x10 + i*8`: Segment table `(u16 comp_sz, u16 uncomp_sz, u32 offset_and_flag)` — `0` in `u16` means `0x10000`; bit `0` of `offset` = `1` if raw-deflate compressed (`real_off = offset & ~1`).
  - Verified on `Big Boot 3 (0xA410)`: `7,488 B` (`segs`) decompresses cleanly to exact `10,112 B` (`0x2780`).
- **Entrances (`pac/evt/Entrance*.pac`) & Victories (`Winning*.pac`)**:
  - Group `EVP ` contains BPE-compressed `0FOP` event timelines (camera cuts, lighting, pyro, music cues).
  - Group `EVZ ` contains a BPE-compressed PACH of 16 animation containers (`0x0000` = main wrestler 5-stage entrance: `00000000` intro, `00050000` stage, `00100000` ramp, `00150000` ring-in, `00200000` ring — `453,600 B`, 61 bones including fingers & face; `0x000A..0x000E` = camera/prop/title-belt animations).

### 3.2 Outer Clip Container Header (Big-Endian — Identical for `mot*.pac` and `EVZ`)

Verified on `Big Boot 3 (0xA410)`, `mot00 RES0 0x2EE0`, and `Entrance00 '100' EVZ 0x0000`:

```c
// All fields Big-Endian!
struct YukeMotContainerHeader {
    uint32_t table_size;   // e.g. 0x000000C8 (200 B) for Big Boot 3; 0x00000118 (280 B) for Entrance00 '100'
    uint32_t data_size;    // Total payload bytes (e.g. 0x2680 = 9856 B; 0x6EAA0 = 453,280 B)
    uint32_t table_offset; // Always 0x00000020
    uint32_t data_offset;  // align_up(0x20 + table_size, 0x20), e.g. 0x0100 or 0x0140
    uint32_t version;      // 1
    uint32_t pad[3];       // 0
};
// At table_offset (0x20):
//   +0x00: u16 flags (0x008E low-LOD / 0x0073 full-detail / 0x007F entrance), u16 count (1), "root\0..."
//   +0x1C: Shift-JIS "エラー" (0x8347 8389 815B), u32 sub_clip_count (e.g. 3 for Big Boot 3, 5 for Entrance)
//   +0x2C: ASCII animation ID string (e.g. "4200042000_def" or "25000100_A00_def")
//   +0x50: Array of sub_clip_count × 40-byte (0x28) descriptors:
//          u8 type (0xFF or 0x01), u24 size_in_32B_units (clip_bytes = val * 32),
//          char sub_name[32] (e.g. "00000000", "00100000", "00100001" = attacker/defender!),
//          u32 rel_byte_offset_from_data_offset (0x0000, 0x0CC0, 0x1740...)
```

### 3.3 Frame Rate (Verified in `EBOOT.elf @ 0x00020B2C`!)

- **Canonical animation & simulation timebase = 60 FPS**!
- Verified directly in `EBOOT.elf` (`0x00020B2C..0x00020B4C`): the engine reads `fps_i = *(uint32_t*)(0x01B92490 + 8)` (exposed to Lua as `yGame.GetFPSi()`). On every render frame it advances the animation clock by `+1` at 60 FPS, and if `fps_i == 30` (or `25` PAL half-rate — used during entrances and 6-man matches), it executes `addic r4, r5, 2` (`+2` animation frames per render frame) so animation duration remains identical in real time!
- Concrete verification: `Big Boot 3 (0xA410)` is **86 frames (`0x56`) = 1.43 seconds @ 60 FPS**; `Entrance00 '100'` sub-clip 0 (`00000000`) is **240 frames = 4.00 seconds @ 60 FPS**.

### 3.4 `YANM` v4 + `POF0` + `YAT2` Binary Format (Big-Endian)

Each sub-clip at `data_offset + sub_clip.rel_offset` contains **three sequential blocks**:

#### A. `YANM` v4 Block (Skeletal Keyframe Animation)
```c
struct YANMHeader { // 16 bytes, Big-Endian
    char     magic[4];      // "YANM" (0x59414E4D)
    uint32_t yanm_size;     // Byte size of YANM payload (excludes trailing POF0 + YAT2)
    uint8_t  version;       // 4
    uint24_t track_count;   // e.g. 21 (low-LOD), 24 (full move), 61 (entrance), 33 (ch100 facial 0x006E)
    uint32_t header_base;   // 8 — ALL stream offsets inside track descriptors are relative to (YANM + 8)!
};
```
- **Bone Binding Hash (`rotl7_xor`, 100% Verified against `ch100.pac` JBOY 109-bone table!)**:
  ```python
  def yanm_bone_hash(name: bytes) -> int:
      h = 0
      for b in name:
          h = (((h << 7) | (h >> 25)) ^ b) & 0xFFFFFFFF
      return h
  ```
  - Verified exact matches: `Bip` = `0x0010B4F0`, `Bip Pelvis` = `0x347D3654`, `Bip L Thigh` = `0xBD5B5259`, `Bip L Calf` = `0x6198F425`, `Bip L Foot` = `0x613B75B7`, `Bip L Toe0` = `0x637B70F3`, `Bip R Thigh` = `0xBD5B2A59`, `Bip R Calf` = `0x6198F4D5`, `Bip R Foot` = `0x613B7547`, `Bip R Toe0` = `0x637B7003`, `Bip Spine` = `0x7CC9B660`, `Bip Spine1` = `0x64DB300F`, `Bip Neck` = `0x095CD669`, `Bip Head` = `0x099CD766`, `Bip L Clavicle` = `0x5B214D4E`, `Bip L UpperArm` = `0x6865B2CF`, `Bip L Forearm` = `0x64D45E02`, `Bip L Hand` = `0x60F8F527`, `Bip R Clavicle` = `0x5B214D41`, `Bip R UpperArm` = `0x6865B2C0`, `Bip R Forearm` = `0x7AD45E02`, `Bip R Hand` = `0x60F8F5D7`, `vector` = `0x5C7D3444`, `base` = `0x0C5879E5`, plus all 32 facial bones in `ch100.pac 0x006E` (`miken` = `0xDD3AF2E8`, `r_mayu_00..03` = `0xEC086F3F..3C`, `l_mayu_00..03` = `0xF2086F3F..3C`, `r_mabuta` = `0x1CB8050F`, `l_mabuta` = `0x1C84050F`).
- **Variable-Length Track Descriptors** (starting at `YANM + 0x10`):
  Each starts with `u16 flags`, `u16 desc_size`, `u32 bone_hash`:
  - **`0x4000` (`sz=0x10`)** — Quantized 3-axis rotation stream: `(u32 off, u32 key_count)`. Each keyframe at `(YANM + 8 + off)` is **4 bytes**: `3 × int8` quantized rotation components (`rx, ry, rz`) + `1 × uint8 frame_delta`! (Verified on `Big Boot 3`: summing `frame_delta` across all keys of `Bip` = `0+5+8+4+16+8+8+12+8+16+1 = 86 = 0x56`, the exact clip length!)
  - **`0x5000` (`sz=0x18`)** — Dual-stream rotation (high-precision / quaternion + delta): `(u32 off1, u32 cnt1, u32 off2, u32 cnt2)`.
  - **`0x4100` (`sz=0x28`) / `0x5100` (`sz=0x30`)** — **Root Motion Track (`Bip` & `vector`)**: rotation stream(s) + quantized translation stream `(u32 pos_off, u32 pos_cnt)` + **`float[4]` `(scale, base_x, base_y, base_z)`** (e.g., `Bip` in `Big Boot 3` has `scale=0.0004..0.0016, base_y=18.425`!).
  - **`0x5200`/`0x5300`/`0x4300` (`sz=0x20..0x38`)** — Full-precision Entrance/Camera tracks (`base`, `Bip`, limbs in `EVZ`).
  - **`0x0800` (`sz=0x10`) / `0x0001` (`sz=0x10`)** — Single-axis hinge joint track (used exclusively on knees `Bip L/R Calf`, elbows `Bip L/R Forearm`, and toes `Bip L/R Toe0` — 1-DOF flexion + `frame_delta`!).
  - **`0xA000` (`sz=0x28`)** — Facial morph/bone translation track (`ch100.pac 0x006E`, 62 frames).
- **Clip Length**: Track 0 (`0x1E796CF7` in moves, `base` = `0x0C5879E5` in entrances) stores `(u32 start_frame, u32 end_frame, [u32 flags])` at `(YANM + 8 + off)` (e.g., `(0, 85, 1)` for `Big Boot 3`; `(0, 240)` for `Entrance00 '100'`).

#### B. `POF0` Relocation Footer (after `YANM`)
- `u32 pad`, `u32 flags/end_frame`, `"POF0"`, `u32 pof0_size`, packed pointer-fixup offset bytes (`'A'/'B'/'C'/'D'/'E'/'H'` delta table allowing in-place pointer patching on PS3).

#### C. `YAT2` Embedded Frame-Event Track (after `POF0` inside every combat move sub-clip)
- Header (`16 bytes`, BE): `"YAT2"`, `u32 block_size`, `u16 version (1)`, `u16 keyframe_count`, `u32 table_off (0x0C)`, `u32 cmd_data_off (0x6C)` (offsets relative to `YAT2 + 8`).
- Keyframe index (`keyframe_count × 8 B` at `YAT2 + 0x14`): `(u16 frame, u16 cmd_byte_offset, u16 cmd_count, u16 pad)`.
- Event commands at `YAT2 + 8 + cmd_data_off`: typed variable-length commands (`4 B` / `8 B` / `12 B`, e.g., `size=0x0C type=3` SFX/VFX/footstep/impact triggers, `size=0x08 type=1` hitbox/state flags, `size=0x04 type=0` frame marker). `Big Boot 3` fires events at frames `0, 23, 24, 32, 36, 39, 46, 68, 73, 74, 75, 85`.

### 3.5 Feasibility Assessment: Custom Blender Animations for CJ vs. Hybrid/Existing Animations

| Target Asset | Feasibility | Engineering Requirements & Risks | Verdict |
|---|---|---|---|
| **1. Custom CJ Entrance Motion** (`evt/Entrance*.pac` `EVZ` + `EVP`) | **HIGH (Best Custom Target)** | Single-character timeline (no opponent sync, no hitboxes, no reversal windows!). Export 60 FPS poses of the 24–61 `Bip` bones from Blender -> encode `YANM` v4 (`rotl7_xor` hashes, `0x4000` 4-byte keys + `Bip` `0x4100` root motion) -> generate valid `POF0` -> wrap in `EVZ` PACH + BPE/ZLIB -> match camera cuts/timing in `EVP` (`0FOP`). Zero combat desync risk! | **Recommended for genuine custom CJ walk/swagger!** |
| **2. Custom CJ Taunts** (`mot07`/`mot08`/`dlc_mot01` single-track move) | **HIGH** | Single-character clip (`00000000` only, ~90–150 frames @ 60 FPS), no defender track, no hit frames. Must write matching `mid=0x0000` (low-LOD BPE) and `mid=0x0001` (full-detail `segs`/ZLIB), valid `POF0` + minimal `YAT2` (start/end/footstep frames), keep `Bip` start & end poses smoothly matched to idle (`frame 0` & `last frame` near neutral stance for 6–10f blend-in/out). | **Very feasible & high visual payoff!** |
| **3. Custom CJ Single-Target Strike** (e.g., custom punch/kick) | **MEDIUM** | Requires **3 synchronized edits**: (1) `YANM` `mid0` + `mid1` clips with smooth neutral start/end + forward `Bip` root step; (2) `YAT2` embedded hitbox/SFX frames; (3) **`m3.pac -> MDAT/PRM`** (`Sub 0x0000`/`0x000A` blend/cancel/total frames, `Sub 0x0001`/`0x000B` damage/momentum, `Sub 0x0004..0x0005`/`0x000E..0x000F` hit/reversal/combo-window event frames — BOTH BE & LE!). If `YAT2` & `m3.pac` frames don't match the visual apex of the punch, hits feel ghosted or un-reversable. | **Feasible if replacing an existing strike ID with matching frame count & apex frame.** |
| **4. Custom CJ Two-Person Grapple / Finisher** | **LOW–MEDIUM (High Polish Risk)** | Requires authoring **two coupled skeletons simultaneously** (`track 0` attacker + `track 1` defender in `00100000`/`00100001` sub-clips), matching `Bip` sync origin, ground-contact elevation (`SetCharPosIntoRingHeight`), `YAT2` + `m3.pac` impact/camera/pin/reversal frames (`Sub 0x0000/01/02/04/05/06` BE+LE), AND testing across height classes (`5'2"` to `7'4"`). Any 2-frame drift causes floating hands or body clipping. | **Strongly prefer combining/swapping existing 2,437 curated moves (`Blackout`, `Boxing` series, `Haymaker`, `Ghetto Blaster`, `110th Street Slam`) + editing `m3.pac` damage/speed, reserving Blender authoring for CJ's Entrance & Taunts!** |

---

## 4. Combat & Damage Calculations (`EBOOT.elf` + Data Tables + `InGameLua`)

### 4.1 Health Model, Limb Damage & Attribute Scaling

Verified via PPC64 disassembly of **`GetPartsDamagePercent` (`0x002CD984`)**, **`AddHealth` (`0x004E970C`)**, **`AddMomentum` (`0x002CDBB0`)**, and **`GetToughnessRate` (`0x004E999C`)** in `EBOOT.elf`:

1. **4-Limb Health Struct (`"CHP "` component, tag `0x43485020`)**:
   - `+0x34` (`52`): `int16_t current_hp[4]` — `[0] Head, [1] Body, [2] Arm, [3] Leg` (`E_PART_HEAD..E_PART_LEG`).
   - `+0x3C` (`60`): `int16_t max_hp[4]` — scaled by the defender's **Durability (`DUR`, `CHAR/DAT 0x2F`)** attribute.
   - `GetPartsDamagePercent(chp, part)` (`0x002CD9C8..0x002CD9D8`) computes exact integer percentage:
     ```c
     int cur = max((int)chp->current_hp[part], 0);
     return (cur * 100) / chp->max_hp[part]; // PPC: ((cur*33)*4 - cur*32) / max_hp
     ```
   - **4 Visual & Mechanical Damage Tiers (`InGameLua_GAME.lua` `gHpTbl`)**:
     - `Blue (0)`: `> 71%` HP (`100..72%`)
     - `Yellow (1)`: `71%..42%` HP (`0x47 = 71`)
     - `Orange (2)`: `41%..12%` HP (`0x29 = 41`)
     - `Red / Critical (3)`: `<= 11%` HP (`0x0B = 11`)
2. **Attribute Scaling Curve (`misc02_ingame.pac -> MSC2 0x0017`, 416 B)**:
   - Contains 4 lookup tables × 100 bytes (`attr = 0..99`):
     $$\text{AttrScale}(a) = \left\lfloor 51 + 0.5 \cdot a \right\rfloor \% \quad \text{(range } 51\% \text{ at } a=0 \text{ to } 100\% \text{ at } a=99\text{)}$$
   - Applied to attacker's **Strike Power (`STP`)** for strikes, **Grapple Power (`GRP`)** for grapples, **Tag Team (`TAG`)** for double-team moves, and **Submission (`SUB`)** for Breaking Point holds, multiplying each move's base per-limb power from `m3.pac -> Sub 0x0001/0x000B` (`[Head, Body, Arm, Leg]`, e.g., `7/2/1/1` for punches up to `14..16` for Finishers).
3. **Move-Type & Situation Multipliers (`misc02_ingame.pac -> MSC2 0x0015` + `m3.pac -> 0x0004`)**:
   - `MSC2 0x0015` (292 B): holds base momentum thresholds `[40, 50, 60]` and two 128-entry move-category multiplier tables of **`100%` (`1.0×`)** vs **`150%` (`1.5×`)** (for Signature/Finisher/Weapon/Critical amplification), plus 4 difficulty scaling factors `[140, 150, 160, 170]` (`1.4×..1.7×`) and 4 difficulty timing windows `[12, 10, 8, 6]` frames.
   - `m3.pac -> 0x0004` (87 floats): holds weight/tier speed/power scaling `[20.0, 17.0, 15.0, 13.0, 10.0]`, `[40.0, 55.0, 70.0]`, damage/combo scale multipliers `[1.0, 1.0, 1.0, 1.4, 1.5, 1.4, 1.3, 1.0]`, limb-tier thresholds `[25.0, 45.0, 65.0, 85.0]`, `[30.0, 50.0, 70.0, 90.0]`, `[35.0, 55.0, 75.0, 95.0]`, and scaling decay `[1.0, 1.0, 0.9, 0.8]`.
4. **Momentum / Adrenaline / Finisher Gain (`AddMomentum @ 0x002CDBB0`)**:
   - Momentum is stored as a `float` at `status_obj + 0x54` (`stfs f31, 84(r31)`).
   - Each landed attack awards base momentum from `m3.pac -> Sub 0x0001/0x000B` offset `+0x0E` (e.g., `+5` for punches, `+13..16` for Signatures/Finishers), scaled by attacker's **Charisma (`CHA`)** and Match Pace (`MSC2 0x0015`: Quick/Normal/Epic). Reaching `100%` activates Signature (`S`); hitting a Signature immediately converts into a stored Finisher (`F`), or hitting `150%` / `Fired Up` stores up to 3 Finishers.
   - **Adrenaline (`ADR`)** controls sprint duration (`L2`), while **Recovery (`RCV`)** scales groggy/down recovery timer (`restore_frame = chara_restore_frame * yGame.GetFPSi()`).

### 4.2 Combo Chaining, Attack Speed & Reversal Timing Windows

1. **Attack Speed Scaling by Weight Class (`InGameLua_GAME.lua`)**:
   - `gAttackSpd_min = gAttackSpd_mid = gAttackSpd_max = {100, 103, 100, 96, 84, 84}` (% playback speed across Weight Classes `0..5`: Diva `100%`, Cruiserweight `103%`, Light Heavy `100%`, Heavyweight `96%`, Super Heavy `84%`, Giant `84%`).
2. **Strike Combo Chaining**:
   - `CHAR/PRO 0x0060..0x0071` defines 1st/2nd/3rd strike slots; `nolu.pac -> GMDA/LIFT` tags combo chain tiers (`0x0400` -> `0x0300` -> `0x0200` -> `0x0100`).
   - `InGameLua_GAME.lua` executes `StateStrikeCombination_Enter` -> `Second_Enter` -> `Third_Enter`, checking `yPad.IsAttack()` inside the cancel/branch frame window defined by `m3.pac -> Sub 0x0000/0x000A` and `YAT2`.
   - Hit-stun / Groggy timers are expressed in `yGame.GetFPSi()` seconds (e.g., `yChar.SetShock(my, 3 * yGame.GetFPSi())` = 180 frames @ 60 FPS; `gDownTbl` and `gDownAbilityFromDamage = {10, 20, 10, 20}` govern knockdown duration by damage tier).
3. **Reversal Windows (`EBOOT.elf @ 0x004DABCC -> 0x00260A2C`, `RVSL/RPRM`, `InGameLua`)**:
   - `IsReversal` (`0x004DABCC`) invokes `0x00260A2C(defender, rev_type, 0, attacker, 1)`.
   - Base reversal windows (in 60 FPS frames) are set per move in `m3.pac -> Sub 0x0004/0x0005` (`0x000E/0x000F`) and `Sub 0x0006/0x0010`, and for grapple chain stage `sub=10` by **`gSub10ReversalFrame = {23, 22, 21, 20, 19, 18, 5, 5, 0, 10, 15, 20}`** (18–23 frames = `0.30–0.38s` base window at 60 FPS; `5` frames = `0.083s` late/tight reversal window!).
   - **`misc02_ingame.pac -> RVSL/RPRM` (28 B)**: 6 reversal-category multipliers **`[100, 100, 125, 125, 100, 100]`%** (giving `+25%` wider windows on categories 2 & 3, e.g. running/diving/chain attacks), further modulated by defender's **Strike Defense (`STD`)** (vs. strikes) or **Grapple Defense (`GRD`)** (vs. grapples) and the difficulty tier `[12, 10, 8, 6]` from `MSC2 0x0015`.

### 4.3 Escape & Minigame Mechanics

| Mechanic | Verified Engine Tables, Constants & Logic |
|---|---|
| **Pinfall Kickout Bar & Resiliency** | Driven by **`misc02_ingame.pac -> 0x0016 PFBD` (1,288 B)** + **`0x0019 PFCL` (270 B, 1 byte per moveset slot `0..261`, Pinfall Classes `0..8`)**:<br>- Base meter width = `66`, base speed = `60`.<br>- `PFBD` defines 5×5 damage/pin-class tiers (`48-byte` records): at `dmg_thr = 0` (fresh), kickout target zones across successive counts are `width = 23 → 22 → 21 → 20` at `speed = 30`; at `dmg_thr = 500`, zone narrows to `21 → 20 → 19 → 18` (`offset = -15..-20`), shrinking down to `17 → 16 → 15 → 14` (`offset = -35..-50`) under heavy damage / Finishers (`PFCL` classes `4..8`).<br>- **Resiliency** (Ability `0x0B`, once per match): pressing `Triangle` triggers an immediate boosted kickout override. **Dirty Pin** (`0x01`) and **Leverage Pin** (`0x16`) shift into higher difficulty `PFBD` rows (`-5 / -10` zone penalties). |
| **Breaking Point Submission** | Governed by attacker **Submission (`SUB`)** vs. defender **Toughness (`TGH`)** (`GetToughnessRate @ 0x004E999C = toughness * 0.01f`) + **target limb HP %** (`GetPartsDamagePercent @ 0x002CD984`) + `InGameLua_GAME.lua` **`gSubmissionReleaseHp = {100, 120}`** + `misc01_start.pac -> 0x008C SubH`:<br>- Lower target limb HP (especially Orange `<=41%` / Red `<=11%`) drastically accelerates Breaking Point fill per button mash by attacker and reduces defender escape gain.<br>- **Resiliency (`0x0B`)** grants a one-time instant Breaking Point escape boost. |
| **Steel Cage Climb & Door Escape** | Driven by `InGameLua_GAME.lua` (`StateCageClimb`, `StateCageMiniGameA_Climb`, `StateCageMiniGameB_Crawl`, `StateCageSit`, `StateCageWinBarrier`, `StateCageWinDoor`):<br>- **Wall Climb (MiniGame A)**: climbs to `ActNo 1531` (`ClimbWait`), then transitions to `1533/1517` (`StateCageSit` at top) or `1556` (`StateCageDrop` if knocked off); climb speed scales with remaining HP / Speed (`SPD`).<br>- **Door Crawl (MiniGame B)**: opponent catches crawler when **`yGame.CageCatchDistance() < 175.0`** (`StateCageMiniGameB_Capture`), while crawler wins via door when **`yGame.CageDoorDistance() < 200.0`** (`StateCageWinDoor`). |
| **Ring Escape** | Requires Ability `0x18` (`Ring Escape`, max 3 uses/match). When grounded near the ropes (`yGame.IsRingEscapeTrigger(my)` -> `EBOOT.elf @ 0x004F42D8`), pressing `Triangle` enters `StateRingEscape` (`0x004F4200`), rolling cleanly under the bottom rope to ringside (`GetPlace` switches from ring `0` to ringside). |
| **Ladder Climb & Belt/Briefcase Grab** | Driven by `InGameLua_GAME.lua` (`CaseLadder*` APIs, `mot02.pac` `WE01/02`, `misc_mw.pac` `HKX2/0x0064`):<br>- `yGame.CaseLadderBeltHangingWaitDangle_Add(my)` and `CaseLadderCheckDangleCount` track hanging stamina/dangle timer when the ladder is pushed out from under a fighter; `GameParamLadderStrongStrikeCount` & `GameParamLadderNageStartFrame` control knock-off thresholds and ladder-top throw start frames. |
| **Royal Rumble Elimination** | Exact constants in `InGameLua_GAME.lua` **`RRMiniGameParam`**:<br>- **Button-Mash (`Renda`)**: Attacker HP power by color `[Blue=8, Yellow=6, Orange=4, Red=2]`; Defender escape resistance `[Blue=3, Yellow=4, Orange=5, Red=6]`; `Weight=1`, `Toughness=1`, `TimeLimit=10s` (`+4s` ally assist), `Penalty=0.5s`, `AddMomentum=0.2`, `DownCondition=0.5`.<br>- **Fastest-Button (`Fastest`)**: `DefEscapeCountMax=1`, `TimeLimit=20s`, `Penalty=0.5s`, `InputWait=0..2s`.<br>- **Timing Bar (`Timing`)**: `AtkMeterSub=0.5`, `DefMeterSub=0.001`, `TimeLimit=15s`, `Penalty=0.5s`, `AddMomentum=0.2`.<br>- Eliminating an opponent restores a portion of the health bar (`string.pac 0000_0003[24946]`). |
