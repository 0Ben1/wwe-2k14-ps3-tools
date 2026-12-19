# WWE 2K14 (PS3 / BLES01937) Character 3D Model (`ch*.pac` & `JBOY`) Specification

**Verified against real retail PS3 game files (`game/PS3_GAME/USRDIR/pac/ch/` & `mods/eboot/EBOOT.elf`)**
**Verification parser:** [`mods/_research/yobj/parse_yobj.py`](../mods/_research/yobj/parse_yobj.py) — parsed **47/47** unpacked `.yobj` (`JBOY`) binaries (378 meshes, 146,151 vertices, 225,723 triangles) across 6 archives with **0 errors**.

---

## 1. Character Archive Inventory & Naming Convention (`pac/ch/`)

`game/PS3_GAME/USRDIR/pac/ch/` contains **105** `.pac` archives:
- **102 numeric character archives** (`ch100.pac` – `ch371.pac`): all are **`EPK8` v7**, single group tag **`'EMD '`** (`flags = 0x1`, `reserved = 0x0`), containing **240** attire entries total. Every single entry is a **`PACH`** container, and every chunk inside every character `PACH` is **BPE-compressed (`'BPE '`)**.
- **3 shared/auxiliary archives**:
  - `chCommon.pac` (`EPAC` v7, group `'CHCM'`, entry `'DAT '`): shared character resources — common skin/mesh (`0x0000` `JBOY`), 54 blood/bruise decal textures + `.yda` (`0x000A`, `0x000B`), 294 sweat/tear decal textures + `.yda` (`0x000C`, `0x000D`), shared noise/sweat textures (`0x0014`: `noise`, `noise2`, `sweat_bump`), and shared cubemaps (`0x0015`: `CUBEMAP`, `CUBEMAP_eyes`).
  - `chEtc.pac` (`EPAC` v7, groups `'CHAR'` & `'MVCH'`): per-character metadata tables (`DAT`, `DSBD`, `PRO`, `WCM`, `PMLH`).
  - `chHeads.pac` (`EPK8` v7, group `'CASD'`): 6 Create-A-Superstar Superstar Head templates (`37302`, `15902`, `37402`, `37202`, `37204`, `37502`).

### 1.1 Character ID → Wrestler Name Resolution
Wrestler names live in `pac/string.pac` (English entries ending in `00`) at string ID **`60000 + ch_id`** (plus HUD/VS variants at `62000 + ch_id` and `64000 + ch_id`). Selected verified samples unpacked and inspected in detail:

| Archive | Char ID | Wrestler (`string.pac`) | Attire Entries (`EMD `) | Clothing / Features Verified |
|---|---:|---|---|---|
| `ch100.pac` | 100 | **THE ROCK** | `00010002`, `00010012`, `00010022` | Bare torso (`yCh_skin_flex` + `MF01`–`MF12`), trunks, boots, removable elbow pads (`0x001A`/`0x001B`) |
| `ch101.pac` | 101 | **STONE COLD** | `00010102`, `00010104`, `00010112`, `00010114`, `00010122` | Ring trunks + entrance vest/jorts (`00010104` has `Mask4` `0x0010`) |
| `ch103.pac` | 103 | **UNDERTAKER** | `00010302`, `00010304`, `00010312`, `00010314`, `00010322`, `00010324` | Long hair (`SpringHairSetting`/`Collision`), entrance coat with Havok 2012 cloth (`0x2328`–`0x2337`, `0x2904`) |
| `ch131.pac` | 131 | **CM PUNK** | `00013102`, `00013104` | Ring attire + entrance hoodie/t-shirt (`00013104` appends 10 `kami_b*` dynamic bones) |
| `ch139.pac` | 139 | **JOHN CENA** | `00013902`..`00013992` (17 entries) | Jorts + entrance t-shirt/cap |
| `ch210.pac` | 210 | **UNDERTAKER (Biker)** | `00021002`, `00021004` | Street clothes: tank top (`Clothes`), jeans (`Pants`), boots (`Shoes`), bandana/hair (`0x2710`) |
| `ch367.pac` | 367 | **DEAN AMBROSE** | `00036702` | Street/tactical attire: shirt, tactical vest, cargo pants, boots, anisotropic hair (`0x2710`) |

### 1.2 `EPK8` Entry Naming Convention (`000<ID><SLOT><TYPE>`)
Every entry inside group `'EMD '` has an 8-character ASCII name `000<ID><SLOT><TYPE>`:
- `000`: fixed zero-padding prefix.
- `<ID>`: 3-digit decimal character ID (`100`–`371`).
- `<SLOT>`: 1-digit attire slot index (`0`–`9`; e.g., `ch139.pac` uses `0`–`9`).
- `<TYPE>`: 1-digit attire/mode suffix (verified across all 240 entries):
  - **`0`** (8 entries): Non-playable NPCs (`ch187` Justin Roberts, `ch252` Howard Finkel, `ch255` Referee, `ch287`/`ch288` WWE Crew 1 & 2).
  - **`2`** (156 entries): **In-ring / wrestling attire** (standard playable attire).
  - **`4`** (71 entries): **Entrance attire** (jackets, vests, t-shirts, coats, hats, glasses).
  - **`6`** (5 entries): **Commentator desk attire** (`ch150` Michael Cole, `ch153` Jerry Lawler, `ch172` Jim Ross).

---

## 2. Complete Character `PACH` Chunk ID Catalog (All 43 IDs Across Roster)

Every `EPK8` attire entry is a Little-Endian `PACH` archive whose items are `BPE `-compressed. Scanning **all 102 `chXXX.pac` files (240 entries)** reveals **43 distinct chunk IDs**:

### 2.1 3D Geometry Chunks (All Big-Endian `JBOY`)
| Hex ID | Dec ID | Count /240 | Magic | Purpose & Verified Group Names / Shaders |
|---|---:|---:|---|---|
| **`0x0000`** | 0 | 240 | `JBOY` | **Main character body/head/attire 3D model** (`EYE`, `tooth`, `body`, `shorts`/`Pants`/`Clothes`/`boots`/`coat`) |
| `0x001A` | 26 | 7 | `JBOY` | Removable prop/attire part A — e.g. `ch100` `l_elbow` (The Rock's left elbow pad, `yCh_gear`, no tangents) |
| `0x001B` | 27 | 7 | `JBOY` | Removable prop/attire part B — e.g. `ch100` `r_elbow` (The Rock's right elbow pad, `yCh_gear`, no tangents) |
| `0x001C` | 28 | 3 | `JBOY` | Special character prop — e.g. `ch144` Mick Foley `sockko` (Mr. Socko, `yCh_gear`) |
| `0x001D` | 29 | 8 | `JBOY` | Tearable/removable entrance shirt — e.g. `ch109` Hulk Hogan `Shirt` (`yCh_gear`) |
| **`0x2710`** | 10000 | 178 | `JBOY` | **Alpha/transparent hair & fur mesh** (`transA_hair`, `yCh_Aniso_trans` or `yCh_trans`) |
| `0x271A` | 10010 | 1 | `JBOY` | Extra alpha feather/boa mesh (`ch363` Hollywood Hogan `transA_feather`, `yCh_trans`) |
| `0x2904` | 10500 | 9 | `JBOY` | **Havok cloth mesh #1** (`yCh_cloth`, `flags=0x0` no tangents — e.g. `ch103` `B_cloth_flap` + `B_cloth`) |
| `0x2905` | 10501 | 3 | `JBOY` | **Havok cloth mesh #2** (`yCh_cloth` — secondary cloth part for entrance robes/coats) |
| `0x4E20` | 20000 | 4 | `JBOY` | Transparent glasses lenses (`ch172` Jim Ross `transB_glass`, `yCh_trans`) |
| `0x4E21` | 20001 | 6 | `JBOY` | Transparent sunglasses lenses (`ch197` Randy Savage `transB_lens`, `yCh_trans`) |
| **`0x4E22`** | 20002 | 230 | `JBOY` | **Eyelashes / eye-wetness alpha overlay** (`transB_eyelash` / `transB_eye`, `yCh_trans`, rigged to facial eyelid bones) |
| `0x5208`–`0x520A` | 21000–21002 | 1 ea | `JBOY` | Animated entrance glow/LED layers (`ch104` Chris Jericho `00010404` `transB_p_001`..`003`, `yCh_trans`) |
| `0x5212`–`0x5213` | 21010–21011 | 1 ea | `JBOY` | Referee transparent logo decals (`ch255` `transA_logo02`, `yCh_trans`) |
| `0x521C` | 21020 | 2 | `JBOY` | Transparent eye effect (`ch364`/`ch365` `transB_redeye`, `yCh_trans`) |

### 2.2 Texture Archive Chunks (All Little-Endian Yuke's Texture Container)
| Hex ID | Dec ID | Count /240 | Contents | Format |
|---|---:|---:|---|---|
| **`0x000A`** | 10 | 240 | **Main material/normal texture pack**: `normal` (2048×1024 DXT5), `wrinkles_n` (256×256 DXT5nm), `Mask` (512×512 DXT1), `hair_shift` & `hair_noise` (256×256 DXT1), plus optional `MF01`–`MF12` muscle-flex normal maps (DXT5) | LE TexArchive of DDS |
| **`0x000C`** | 12 | 240 | **`color`** (main diffuse/albedo atlas, 2048×1024, 4 mips, **DXT1**) | LE TexArchive (1 DDS) |
| `0x000D` | 13 | 213 | **`Mask1`** — Superstar Threads recolor zone mask #1 (4 zones in RGBA) | 2048×1024 `A4R4G4B4` (4,194,432 B) |
| `0x000E` | 14 | 206 | **`Mask2`** — Superstar Threads recolor zone mask #2 (4 zones in RGBA) | 2048×1024 `A4R4G4B4` (4,194,432 B) |
| `0x000F` | 15 | 160 | **`Mask3`** — Superstar Threads recolor zone mask #3 (4 zones in RGBA) | 2048×1024 `A4R4G4B4` (4,194,432 B) |
| `0x0010` | 16 | 74 | **`Mask4`** — Superstar Threads recolor zone mask #4 (4 zones in RGBA) | 2048×1024 `A4R4G4B4` (4,194,432 B) |

### 2.3 Animation, Facial Rig, Physics, Decal & Metadata Chunks
| Hex ID | Dec ID | Count /240 | Format / Magic | Purpose (Verified) |
|---|---:|---:|---|---|
| `0x0028` | 40 | 218 | ASCII text | 7 × 3D float vectors + 1 scalar float (per-character symmetric body/accessory/pose offset tuning in cm) |
| `0x0032` | 50 | 224 | Shift-JIS text | `;バネ系筋肉の設定` — **Spring-muscle / jiggle physics** parameters (viscosity, gravity, spring k, damping, time, limit X/Y/Z) for `koshi` (hips), `mune` (chest), `kubi` (neck), `sakotsu` (clavicle), `momo`/`momo_x` (thighs), `sakotsu_m`, `ninoude_m` (upper arm), `kote_m` (forearm) |
| `0x003C` | 60 | 122 | ASCII text | `; SpringHairSetting` (`Version2`) — 4 LOD/speed presets (`Setting1`–`Setting4`) + `ReferenceHair` configuring spring parameters for `kami_b00`..`kami_b12` dynamic hair/string bones |
| `0x003D` | 61 | 122 | ASCII text | `; SpringHairCollision` — Capsule/sphere collision primitives attached to `Bip L/R Clavicle`, `Bip Spine1`, `Bip Head`, `Bip L/R UpperArm`, `Bip Neck`, `Bip L/R Hand` (`bone, x1, y1, z1, r1, x2, y2, z2, r2, type`) |
| `0x0050` | 80 | 235 | Binary LE (2,816 B) | **176 × 16-byte** per-character surface/grapple contact anchor points: `struct { u16 body_bone_id (0..20); u16 point_id (10..2021, L/R paired); f32 offset[3]; }` |
| `0x0064` | 100 | 18 | Nested `PACH` | 2 subchunks: `0x0` `JUDEACTIVITY` + `0x1` `JUDESTATEMACHINE` — entrance/special-effect animation state machine (e.g. Jericho LED jacket) |
| **`0x006E`** | 110 | 240 | **`YANM`** (BE + `POF0`) | **Per-character 62-pose facial expression bone animation library** (27,800 B, **33 tracks**, `0x3E` = 62 frames per facial bone; calibrated to each wrestler's face proportions) |
| `0x2328`, `0x232A` (`0x2332`, `0x2334`) | 9000, 9002 (9010, 9012) | 9 ea | Havok `hk_2012.2.0-r1` (`57 E0 E0 57 10 C0 C0 10`) | **Havok Cloth 2012.2** packfiles for cloth mesh #1 (`0x2904`): cloth sim asset + collider/rig packfile (duplicated in `9010`/`9012` for variant/backup) |
| `0x2329` | 9001 | 9 | **`Y2HC`** (BE) | **Yuke's-to-Havok Cloth** vertex mapping table linking `0x2904` `JBOY` mesh vertices to Havok cloth simulation particles |
| `0x232B`–`0x232D` (`0x2335`, `0x2337`) | 9003–9005 (9013, 9015) | 3 ea | Havok `hk_2012.2.0-r1` & `Y2HC` | Secondary Havok Cloth packfiles + `Y2HC` (`0x232C`) paired with cloth mesh #2 (`0x2905`) |
| `0x9C40` | 40000 | 137 | `DUMY` + `POF0` (BE) | **Blood/bruise decal UV rect table** (54 entries matching `chCommon.pac` `0x000A`/`0x000B` blood decals: `u32 name_ptr, f32 u0, v0, u1, v1`) |
| `0x9C4A` | 40010 | 202 | `DUMY` + `POF0` (BE) | **Sweat/tear decal UV rect table** (312 entries matching `chCommon.pac` `0x000C`/`0x000D` sweat/tear decals: `u32 name_ptr, f32 u0, v0, u1, v1`) |

---

## 3. Exact PS3 `JBOY` (Big-Endian YOBJ) Binary Specification

### 3.1 Endianness, Magic & Pointer Base
- **PS3 uses Big-Endian `JBOY`** (magic bytes `4A 42 4F 59` = `"JBOY"`, which is `"YOBJ"` byte-swapped as a 32-bit integer for PowerPC Cell PPU big-endian!). Every integer and IEEE-754 float inside `JBOY` is **Big-Endian (`>`)**.
- **Outer 8-byte wrapper (`0x00..0x07`)**:
  - `+0x00` (`char[4]`): `"JBOY"`
  - `+0x04` (`u32 BE`): `body_size` — byte length from file offset `0x08` up to the `"POF0"` footer.
- **CRITICAL POINTER BASE**: **Every internal offset/pointer inside `JBOY` is relative to file offset `0x08`** (`file_offset = 0x08 + rel_offset`).
- **Footer at `0x08 + body_size`**: Standard Yuke's/Sega **`POF0`** relocation table (`char[4] "POF0"`, `u32 BE pof0_size`, variable-length delta-encoded pointer offsets in 4-byte units relative to `0x08`: top 2 bits `00`=end, `01`=6-bit delta×4, `10`=14-bit delta×4, `11`=30-bit delta×4). At runtime the PS3 loader walks `POF0` to patch every relative offset into an absolute memory pointer — **any modded/rebuilt `JBOY` MUST emit a valid `POF0` covering every pointer field**!

### 3.2 Main Header (`file 0x08..0x47`, i.e., `rel 0x00..0x3F`, 64 bytes)
| File Off | Rel Off | Type | Field | Verified Values / Notes |
|---:|---:|---|---|---|
| `0x08` | `0x00` | `u32` | `flags` | `0x00000010` = **has Tangent stream (Stream D)**; `0x00000000` = no tangents (used by cloth `0x2904`, elbow pads `0x001A`/`0x001B`, `chCommon`) |
| `0x0C` | `0x04` | `u32` | `body_size_2` | Always equals outer `body_size` (`file 0x04`) |
| `0x10` | `0x08` | `u32` | `reserved_08` | Always `0` |
| `0x14` | `0x0C` | `u32` | `reserved_0C` | Always `0` |
| `0x18` | `0x10` | `u32` | `mesh_count` | Number of `0xB8`-byte mesh headers (e.g. `27` in `ch100`, `13` in `ch367`) |
| `0x1C` | `0x14` | `u32*` | `mesh_table_off` | Always `0x00000040` (`file 0x48`); **in POF0** |
| `0x20` | `0x18` | `u32` | `bone_count` | Standard male = **`109`** (`0x6D`); +extra `kami_b*` hair/string bones or `l_breast`/`r_breast` |
| `0x24` | `0x1C` | `u32` | `tex_count` | Number of 16-byte texture name slots |
| `0x28` | `0x20` | `u32*` | `bone_table_off` | Offset to `bone_count × 0x50` bone array; **in POF0** |
| `0x2C` | `0x24` | `u32*` | `tex_table_off` | Offset to `tex_count × 0x10` texture name array; **in POF0** |
| `0x30` | `0x28` | `u32*` | `group_table_off` | Offset to `group_count × 0x20` object group array; **in POF0** |
| `0x34` | `0x2C` | `u32` | `group_count` | Number of named object groups (`EYE`, `body`, `shorts`, etc.) |
| `0x38`–`0x47` | `0x30`–`0x3F` | `u32[4]` | `padding` | Always `0` |

### 3.3 Object Group Table (`group_count × 0x20` bytes at `group_table_off`)
| Off | Type | Field | Notes |
|---:|---|---|---|
| `0x00` | `char[16]` | `name` | Null-padded ASCII group name (e.g. `"EYE"`, `"body"`, `"shorts"`, `"boots"`, `"kneepad"`, `"tooth"`, `"transA_hair"`, `"transB_eyelash"`) |
| `0x10` | `u32` | `visible_flag` | Always `1` |
| `0x14` | `u32` | `reserved_14` | Always `0` |
| `0x18` | `u32` | `submesh_count` | Number of meshes belonging to this group. Sum over all groups **always equals `mesh_count`**. |
| `0x1C` | `u32` | `reserved_1C` | Always `0` |

### 3.4 Texture Name Table (`tex_count × 0x10` bytes at `tex_table_off`)
Each entry is a null-padded `char[16]` texture base name (without `.dds`), matched **case-insensitively** against `0x000C`, `0x000A`, and `chCommon.pac` `0x0014`/`0x0015`. Unused sampler slots reference the literal 2-char string `'""'` (`0x22 0x22 0x00 ...`).

### 3.5 Mesh Header Table (`mesh_count × 0xB8` = 184 bytes each, at `rel 0x40`)
Because PS3 vertex skinning limits each draw call to **20 bones**, large skinned groups like `body` are split into multiple `0xB8` mesh headers (each with `≤ 20` bones in its palette).

| Off | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `0x00` | 4 | `u32` | `vertex_count` | Number of vertices in all streams (`== vertex_count_2` at `+0xA0`) |
| `0x04` | 4 | `u32` | `face_group_count` | Number of 12-byte strip descriptors at `face_groups_off` (`1` for standard meshes; `2` observed in Havok cloth `0x2904`) |
| `0x08` | 4 | `u32` | `bone_palette_count` | Number of active bones in `bone_palette` (`1..20`) |
| `0x0C` | 80 | `i32[20]` | `bone_palette` | **1-BASED bone indices!** Actual 0-based index into Bone Table is **`bone_palette[slot] - 1`**. Unused entries are `-1` (`0xFFFFFFFF`). |
| `0x5C` | 4 | `u32` | `weights_per_vertex` | Max bone influences per vertex: **`1`, `2`, `3`, or `4`** (Stream B stride = `weights_per_vertex × 8` bytes) |
| `0x60` | 4 | `u32` | `group_index` | 0-based index into Object Group Table |
| `0x64` | 4 | `u32` | `pos_stream_count` | Always `1` (number of indirect stream pointers at `stream_a_ptr_off`) |
| `0x68` | 4 | `u32*` | `stream_a_ptr_off` | **in POF0** — points to a `u32*` (also **in POF0**) which points 4 bytes later to Stream A (`pos + normal + color`) |
| `0x6C` | 4 | `u32*` | `stream_b_off` | **in POF0** — Stream B: skinning weights (`vertex_count × weights_per_vertex × 8` bytes) |
| `0x70` | 4 | `u32*` | `stream_c_off` | **in POF0** — Stream C: UV0 (`vertex_count × 8` bytes) |
| `0x74` | 4 | `u32*` | `stream_d_off` | **in POF0** — Stream D: Tangent (`vertex_count × 12` bytes) if `hdr.flags & 0x10`; equals `face_groups_off` (0 bytes) when `hdr.flags == 0` |
| `0x78` | 4 | `u32` | `material_id` | Material/muscle-part ID (`0..21`; on `ch100`, `10..21` correspond 1:1 with `yCh_skin_flex` `MF01`..`MF12`) |
| `0x7C` | 16 | `char[16]` | `shader_name` | Null-padded shader name: `yCh_skin`, `yCh_skin_flex`, `yCh_gear`, `yCh_Reflect`, `yCh_trans`, `yCh_Aniso_trans`, `yCh_cloth` |
| `0x8C` | 4 | `u32` | `render_flags` | Verified values: `0x006` (opaque body/gear/eye), `0x004` (cloth), `0x114` (alpha-blended hair/eyelash) |
| `0x90` | 4 | `u32` | `body_zone` | Skin region ID: `0` = gear/eye/tooth, `1` = head/face skin, `2` = torso/arms skin, `3` = legs skin |
| `0x94` | 4 | `u32` | `shader_param_count` | Number of entries in shader parameter pointer array |
| `0x98` | 4 | `u32*` | `shader_params_off` | **in POF0** — array of `shader_param_count` `u32*` pointers (each **in POF0**) to tagged shader parameter structs |
| `0x9C` | 4 | `u32*` | `face_groups_off` | **in POF0** — array of `face_group_count × 12`-byte strip headers |
| `0xA0` | 4 | `u32` | `vertex_count_2` | Always equals `vertex_count` |
| `0xA4` | 4 | `u32` | `reserved_A4` | Always `0` |
| `0xA8` | 16 | `f32[4]` | `bounding_sphere` | `(center_x, center_y, center_z, radius)` in raw model-space cm |

### 3.6 Vertex Streams (SoA — 4 Separate Streams per Mesh)

1. **Stream A — Position, Normal, Vertex Color (`28` bytes/vertex, indirect via `*(u32*)(base + stream_a_ptr_off)`)**:
   ```c
   struct JBoyVertexA {       // 28 bytes (0x1C), Big-Endian
       float32 pos[3];        // +0x00: Bind-pose position in cm (see §3.9 coordinate convention!)
       float32 normal[3];     // +0x0C: Unit normal vector (|N| = 1.0)
       uint8   color[4];      // +0x18: ARGB/RGBA vertex color (e.g. FF 80 80 80 on EYE, FF FF FF FF on gear,
                              //        or per-vertex AO/muscle mask on skin/hair)
   };
   ```
2. **Stream B — Skinning Weights (`weights_per_vertex × 8` bytes/vertex, at `stream_b_off`)**:
   ```c
   struct JBoyWeightSlot {    // 8 bytes per influence (1..4 slots per vertex)
       uint8   palette_slot;  // +0x00: 0-based index into mesh.bone_palette (0..bone_palette_count-1),
                              //        or 0xFF if unused slot! (Note: stored at byte 0 even on BE PS3!)
       uint8   pad[3];        // +0x01: Always 00 00 00
       float32 weight;        // +0x04: Influence weight (sum of active weights per vertex == 1.000;
                              //        unused 0xFF slots may contain ±1e-8 float rounding noise)
   };
   // Final skeleton bone index = mesh.bone_palette[palette_slot] - 1
   ```
3. **Stream C — UV0 (`8` bytes/vertex, at `stream_c_off`)**:
   ```c
   struct JBoyUV {            // 8 bytes, Big-Endian
       float32 u;             // +0x00: Horizontal texture coord [0.0..1.0]
       float32 v;             // +0x04: Vertical texture coord [0.0..1.0], TOP-LEFT origin (V=0 at top of DDS; NO flip!)
   };
   ```
4. **Stream D — Tangent (`12` bytes/vertex, at `stream_d_off`, ONLY present when `hdr.flags & 0x10`)**:
   ```c
   struct JBoyTangent {       // 12 bytes, Big-Endian
       float32 tx, ty, tz;    // Unit tangent vector orthogonal to normal (|T| = 1.0, N·T ≈ 0)
   };
   ```

### 3.7 Face / Index Buffer (`face_group_count × 12` bytes at `face_groups_off`)
```c
struct JBoyFaceGroup {        // 12 bytes, Big-Endian
    uint8  prim_type;         // +0x00: 0x06 = CELL_GCM_PRIMITIVE_TRIANGLE_STRIP (all 47 files verified: 0x06000000!)
    uint8  pad[3];            // +0x01: 00 00 00
    uint32 index_count;       // +0x04: Number of uint16 indices
    uint32 indices_off;       // +0x08: Relative offset (in POF0) to uint16[index_count] (Big-Endian)
};
```
- **Primitive format**: Single **degenerate-stitched Triangle Strip** of Big-Endian **`uint16`** indices (repeated indices stitch strips together; skip any triple `(i0, i1, i2)` with duplicate vertices, flipping winding on odd `k % 2 == 1`).
- Verified across `ch100`: `100%` of non-degenerate strip triangles (`1,104/1,104` on `EYE`, `496/496` on `shorts`, `1,193/1,193` on `body` head) have CCW cross-product `(v1 - v0) × (v2 - v0)` pointing in the **exact same hemisphere** as `stored_N`.

### 3.8 Shader Parameter Table & Material-to-Texture Binding
Each pointer in `shader_params_off` (`shader_param_count` pointers) points to a self-describing parameter block:
```c
struct JBoyShaderParam {
    char   name[16];          // +0x00: Null-padded Cg uniform name (e.g. "g_mDiffusePrm", "g_fSpecPow")
    uint16 param_type;        // +0x10: Type enum (verified across all 47 JBOYs)
    uint16 struct_size;       // +0x12: Total struct size in bytes (0x18 or 0x24)
    // Payload at +0x14:
    //   type 0x0005 (size 0x18): int32   (e.g. g_iMuscleId = -1 or 1..12, g_f4NoiseTCnt)
    //   type 0x000A (size 0x18): float32 (e.g. g_fSpecLev, g_fSpecPow, g_fFairy, g_fRimAtnDsMin)
    //   type 0x000D (size 0x24): float32[4] (e.g. g_f4MatAmbCol, g_f4MatDifCol, g_f4SpecCol, g_f3SSSSinCol)
    //   type 0x000F (size 0x18): uint32  -> 0-based index into JBOY Texture Name Table!
    //   type 0x0010 (size 0x18): uint32  bool (g_bDisableBFNF)
};
```
Key texture sampler bindings (`type == 0x000F`) verified in `JBOY` and `EBOOT.elf`:
- `g_mDiffusePrm` → `color` (from `0x000C`)
- `g_mNormalFxPrm` → `normal` (from `0x000A`)
- `g_mMaskPrm` → `mask` / `Mask` (from `0x000A`)
- `g_mNormalWklPrm` → `wrinkles_n` (from `0x000A`, head/face `yCh_skin` meshes only)
- `g_mMusclePrm` → `mf01`–`mf12` (from `0x000A`, paired with `g_iMuscleId = 1..12` on `yCh_skin_flex`)
- `g_mSweatPrm` → `sweat_bump` (shared in `chCommon.pac` `0x0014`)
- `g_mNoiseTilePrm` → `noise2` / `noise` (shared in `chCommon.pac` `0x0014`)
- `g_mEnvLPrm` → `cubemap_eyes` / `CUBEMAP_eyes` (shared in `chCommon.pac` `0x0015`, `yCh_Reflect`)
- `g_mHairShiftPrm` / `g_mHairNoisePrm` → `hair_shift` / `hair_noise` (from `0x000A`, `yCh_Aniso_trans`)

### 3.9 Coordinate System, Scale, and Inverted-Position/Normal Convention (CRITICAL!)
Verified mathematically on extreme vertices (`ch100` The Rock: `X ∈ [-92.26, +92.26]`, `Y ∈ [-196.12, -2.42]`, `Z ∈ [-25.68, +16.34]`) and FK bone world positions:
- **Units**: **Centimeters (cm)** — **all wrestlers** (even 7'4" André the Giant `ch119`, 5'6" Rey Mysterio `ch123`, and Diva AJ Lee `ch298`) are authored in a **canonical ~195 cm T-pose** with root hip **`Bip.y = -96.551 cm`** (`height ≈ 191–196 cm`). Runtime height scaling is applied externally by POFO character data.
- **Raw stored space vs Standard 3D space (CRITICAL FOR EXPORTERS!)**:
  - In raw `JBOY` bytes, **positions & bone translations are point-reflected `(-x, -y, -z)`** relative to standard Right-Handed Y-up/+Z-forward space:
    - Floor/boot soles at `Y ≈ -2.4 cm`, Hips at `Y = -96.55 cm`, Eyes at `Y = -184.2 cm`, Crown of head at `Y = -196.1 cm` (**`-Y` is UP**).
    - Face/toes point toward **`-Z`** (`Z = -25.7 cm`), back is at **`+Z`** (`Z = +16.3 cm`).
    - Character's left arm/eye is at **`+X`**, character's right arm/eye is at **`-X`**.
  - **HOWEVER, stored vertex normals `N` are NOT negated!** For example, at top of head `pos = (0.01, -196.12, -5.52)`, stored `N = (+0.030, +1.000, +0.004)` (`+Y`); at boot sole `pos = (-31.26, -2.42, -15.11)`, stored `N = (+0.011, -1.000, +0.028)` (`-Y`); at back `pos = (+5.80, -153.69, +16.34)`, stored `N = (+0.010, +0.113, -0.994)` (`-Z`).
  - **Conversion to/from Standard Right-Handed Space (`+X = char's right, +Y = up, +Z = char's front`, Blender/glTF/Maya)**:
    - **Import (JBOY → Standard 3D)**: `pos_std = (-pos.x, -pos.y, -pos.z)`, **keep `normal_std = (nx, ny, nz)` unchanged**, **keep CCW triangle winding unchanged!** (Proof: negating all 3 vertex coordinates leaves `(v1' - v0') × (v2' - v0') = +(v1 - v0) × (v2 - v0)`, which matches `normal_std` and now points 100% outward!)
    - **Export (Standard 3D → JBOY)**: Negate vertex positions `pos_jboy = (-x, -y, -z)` and bone translations, while leaving outward normals and CCW triangle strip winding **unchanged**!

---

## 4. Exact Bone Structure & Complete 109-Bone Standard Male Hierarchy

### 4.1 Bone Struct (`0x50` = 80 bytes per bone, Big-Endian)
| Off | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `0x00` | 16 | `char[16]` | `name` | Null-padded ASCII bone name |
| `0x10` | 16 | `f32[4]` | `local_pos` | `(x, y, z, 0.0)` local translation in parent bone space (cm) |
| `0x20` | 16 | `f32[4]` | `local_rot` | `(rx, ry, rz, 0.0)` local Euler angles in **radians** |
| `0x30` | 4 | `i32` | `parent_index` | 0-based parent bone index (`-1` for roots `vector` `[0]` and `null` `[1]`) |
| `0x34` | 12 | `u32[3]` | `reserved` | Always `(0, 0, 0)` |
| `0x40` | 16 | `f32[4]` | `bsphere` | `(cx, cy, cz, radius)` world-space bounding sphere of vertices skinned to this bone (all 0 if none) |

### 4.2 Verified Forward Kinematics (Bind Pose Formula)
Tested all 6 Euler rotation orders against `l_eye`, `r_eye`, `Bip Head`, `Bip L/R Foot` bounding spheres; **only one order matches** (0.34 cm error on eyes vs 40–148 cm for all others):
$$M_{\text{local}} = T(p_x, p_y, p_z) \cdot R_z(r_z) \cdot R_y(r_y) \cdot R_x(r_x)$$
$$M_{\text{world}}[i] = \begin{cases} M_{\text{local}}[i] & \text{if } \text{parent}[i] = -1 \\ M_{\text{world}}[\text{parent}[i]] \cdot M_{\text{local}}[i] & \text{otherwise} \end{cases}$$

### 4.3 Complete 109-Bone Hierarchy (Standard Male Wrestler — Identical Names & Parents Across Roster)
Verified 100% identical across `ch100` (The Rock), `ch131` (CM Punk), `ch210` (Biker Taker), `ch367` (Dean Ambrose), `ch103` (Undertaker), `ch119` (André), `ch139` (John Cena). Characters with long hair/hoodie strings append `kami_b00`..`kami_b*` at index `109+`; female wrestlers (`ch298` AJ Lee) append `l_breast` `[109]`, `r_breast` `[110]`.

| Idx | Bone Name | Par | Parent Name | Region / Role | Idx | Bone Name | Par | Parent Name | Region / Role |
|---:|---|---:|---|---|---:|---|---:|---|---|
| 0 | `vector` | -1 | ROOT | Motion root | 55 | `r_u_kuchi` | 24 | `Bip Head` | Face: R upper lip |
| 1 | `null` | -1 | ROOT | Character root | 56 | `l_u_kuchi` | 24 | `Bip Head` | Face: L upper lip |
| 2 | `Bip` | 1 | `null` | Hips (`Y=-96.55`) | 57 | `Bip L Clavicle` | 17 | `Bip Spine1` | Left clavicle |
| 3 | `Bip Pelvis` | 2 | `Bip` | Pelvis | 58 | `L_Shoulder_m` | 57 | `Bip L Clavicle` | L deltoid helper |
| 4 | `R_Thigh_u` | 3 | `Bip Pelvis` | R glute/hip helper | 59 | `Bip L UpperArm` | 57 | `Bip L Clavicle` | Left upper arm |
| 5 | `L_Thigh_u` | 3 | `Bip Pelvis` | L glute/hip helper | 60 | `L_UpperArm_x` | 59 | `Bip L UpperArm` | L upper arm twist |
| 6 | `Bip L Thigh` | 3 | `Bip Pelvis` | Left thigh | 61 | `L_UpperArm_m` | 60 | `L_UpperArm_x` | L bicep muscle |
| 7 | `L_Thigh_x` | 6 | `Bip L Thigh` | L thigh twist | 62 | `l_Elbow_j` | 60 | `L_UpperArm_x` | L elbow joint |
| 8 | `Bip L Calf` | 7 | `L_Thigh_x` | Left calf | 63 | `Bip L Forearm` | 60 | `L_UpperArm_x` | Left forearm |
| 9 | `Bip L Foot` | 8 | `Bip L Calf` | Left foot | 64 | `L_Wrist_x` | 63 | `Bip L Forearm` | L wrist twist 1 |
| 10 | `Bip L Toe0` | 9 | `Bip L Foot` | Left toes | 65 | `L_Wrist_x2` | 64 | `L_Wrist_x` | L wrist twist 2 |
| 11 | `Bip R Thigh` | 3 | `Bip Pelvis` | Right thigh | 66 | `Bip L Hand` | 65 | `L_Wrist_x2` | Left hand |
| 12 | `R_Thigh_x` | 11 | `Bip R Thigh` | R thigh twist | 67 | `Bip L Finger4` | 66 | `Bip L Hand` | L pinky 1 |
| 13 | `Bip R Calf` | 12 | `R_Thigh_x` | Right calf | 68 | `Bip L Finger41` | 67 | `Bip L Finger4` | L pinky 2 |
| 14 | `Bip R Foot` | 13 | `Bip R Calf` | Right foot | 69 | `Bip L Finger42` | 68 | `Bip L Finger41` | L pinky 3 |
| 15 | `Bip R Toe0` | 14 | `Bip R Foot` | Right toes | 70 | `Bip L Finger3` | 66 | `Bip L Hand` | L ring 1 |
| 16 | `Bip Spine` | 2 | `Bip` | Lower spine | 71 | `Bip L Finger31` | 70 | `Bip L Finger3` | L ring 2 |
| 17 | `Bip Spine1` | 16 | `Bip Spine` | Upper chest | 72 | `Bip L Finger32` | 71 | `Bip L Finger31` | L ring 3 |
| 18 | `R_Chest_Dummy` | 17 | `Bip Spine1` | R pec spring root | 73 | `Bip L Finger2` | 66 | `Bip L Hand` | L middle 1 |
| 19 | `R_Clavicle_m` | 18 | `R_Chest_Dummy` | R pec muscle | 74 | `Bip L Finger21` | 73 | `Bip L Finger2` | L middle 2 |
| 20 | `L_Chest_Dummy` | 17 | `Bip Spine1` | L pec spring root | 75 | `Bip L Finger22` | 74 | `Bip L Finger21` | L middle 3 |
| 21 | `L_Clavicle_m` | 20 | `L_Chest_Dummy` | L pec muscle | 76 | `Bip L Finger1` | 66 | `Bip L Hand` | L index 1 |
| 22 | `Bip Neck` | 17 | `Bip Spine1` | Neck | 77 | `Bip L Finger11` | 76 | `Bip L Finger1` | L index 2 |
| 23 | `Neck_x` | 22 | `Bip Neck` | Neck twist | 78 | `Bip L Finger12` | 77 | `Bip L Finger11` | L index 3 |
| 24 | `Bip Head` | 23 | `Neck_x` | Head | 79 | `Bip L Finger0` | 66 | `Bip L Hand` | L thumb 1 |
| 25 | `l_mayu_03` | 24 | `Bip Head` | Face: L forehead | 80 | `Bip L Finger01` | 79 | `Bip L Finger0` | L thumb 2 |
| 26 | `r_mayu_03` | 24 | `Bip Head` | Face: R forehead | 81 | `Bip L Finger02` | 80 | `Bip L Finger01` | L thumb 3 |
| 27 | `r_hoho02` | 24 | `Bip Head` | Face: R lower cheek | 82 | `L_Elbow_m` | 60 | `L_UpperArm_x` | L elbow muscle |
| 28 | `l_hoho02` | 24 | `Bip Head` | Face: L lower cheek | 83 | `Bip R Clavicle` | 17 | `Bip Spine1` | Right clavicle |
| 29 | `r_meziri` | 24 | `Bip Head` | Face: R outer eye | 84 | `Bip R UpperArm` | 83 | `Bip R Clavicle` | Right upper arm |
| 30 | `l_hoho01` | 24 | `Bip Head` | Face: L mid cheek | 85 | `R_UpperArm_x` | 84 | `Bip R UpperArm` | R upper arm twist |
| 31 | `l_hoho` | 24 | `Bip Head` | Face: L upper cheek | 86 | `R_UpperArm_m` | 85 | `R_UpperArm_x` | R bicep muscle |
| 32 | `r_hoho01` | 24 | `Bip Head` | Face: R mid cheek | 87 | `R_Elbow_m` | 85 | `R_UpperArm_x` | R elbow muscle |
| 33 | `r_hoho` | 24 | `Bip Head` | Face: R upper cheek | 88 | `r_Elbow_j` | 85 | `R_UpperArm_x` | R elbow joint |
| 34 | `hana` | 24 | `Bip Head` | Face: nose | 89 | `Bip R Forearm` | 85 | `R_UpperArm_x` | Right forearm |
| 35 | `l_meziri` | 24 | `Bip Head` | Face: L outer eye | 90 | `R_Wrist_x` | 89 | `Bip R Forearm` | R wrist twist 1 |
| 36 | `l_mayu_02` | 24 | `Bip Head` | Face: L brow outer | 91 | `R_Wrist_x2` | 90 | `R_Wrist_x` | R wrist twist 2 |
| 37 | `l_mayu_01` | 24 | `Bip Head` | Face: L brow mid | 92 | `Bip R Hand` | 91 | `R_Wrist_x2` | Right hand |
| 38 | `l_mayu_00` | 24 | `Bip Head` | Face: L brow inner | 93 | `Bip R Finger4` | 92 | `Bip R Hand` | R pinky 1 |
| 39 | `r_mayu_02` | 24 | `Bip Head` | Face: R brow outer | 94 | `Bip R Finger41` | 93 | `Bip R Finger4` | R pinky 2 |
| 40 | `r_mayu_01` | 24 | `Bip Head` | Face: R brow mid | 95 | `Bip R Finger42` | 94 | `Bip R Finger41` | R pinky 3 |
| 41 | `r_mayu_00` | 24 | `Bip Head` | Face: R brow inner | 96 | `Bip R Finger3` | 92 | `Bip R Hand` | R ring 1 |
| 42 | `miken` | 24 | `Bip Head` | Face: glabella | 97 | `Bip R Finger31` | 96 | `Bip R Finger3` | R ring 2 |
| 43 | `l_mabuta` | 24 | `Bip Head` | Face: L upper eyelid | 98 | `Bip R Finger32` | 97 | `Bip R Finger31` | R ring 3 |
| 44 | `r_mabuta` | 24 | `Bip Head` | Face: R upper eyelid | 99 | `Bip R Finger2` | 92 | `Bip R Hand` | R middle 1 |
| 45 | `l_eye` | 24 | `Bip Head` | Face: L eyeball | 100 | `Bip R Finger21` | 99 | `Bip R Finger2` | R middle 2 |
| 46 | `r_eye` | 24 | `Bip Head` | Face: R eyeball | 101 | `Bip R Finger22` | 100 | `Bip R Finger21` | R middle 3 |
| 47 | `u_kuchi` | 24 | `Bip Head` | Face: upper mouth root | 102 | `Bip R Finger1` | 92 | `Bip R Hand` | R index 1 |
| 48 | `u_kuchi_00` | 47 | `u_kuchi` | Face: upper lip center | 103 | `Bip R Finger11` | 102 | `Bip R Finger1` | R index 2 |
| 49 | `d_kuchi` | 24 | `Bip Head` | Face: jaw root | 104 | `Bip R Finger12` | 103 | `Bip R Finger11` | R index 3 |
| 50 | `d_kuchi_t` | 49 | `d_kuchi` | Face: lower teeth/tongue | 105 | `Bip R Finger0` | 92 | `Bip R Hand` | R thumb 1 |
| 51 | `d_kuchi_00` | 50 | `d_kuchi_t` | Face: lower mouth | 106 | `Bip R Finger01` | 105 | `Bip R Finger0` | R thumb 2 |
| 52 | `d_kuchi_01` | 51 | `d_kuchi_00` | Face: lower lip | 107 | `Bip R Finger02` | 106 | `Bip R Finger01` | R thumb 3 |
| 53 | `l_kuchi` | 49 | `d_kuchi` | Face: L mouth corner | 108 | `R_Shoulder_m` | 83 | `Bip R Clavicle` | R deltoid helper |
| 54 | `r_kuchi` | 49 | `d_kuchi` | Face: R mouth corner | | | | | |

---

## 5. Facial Animation, Eyes, Blinking & Mouth Rig (Verified)

**Conclusion: 100% Bone-Driven + Wrinkle Normal Blending — ZERO Vertex Morph Targets / Blendshapes.**
1. **No vertex blendshapes**: Across all 47 unpacked `JBOY` models, `pos_stream_count == 1` everywhere, and `0x000F` is a `Mask3` Superstar Threads texture (NOT morphs).
2. **32 Facial Bones (`bones[25..56]`)**: Parented under `Bip Head` (`24`), driving eyebrows (`l/r_mayu_00..03`, `miken`), eyelids (`l/r_mabuta`, `l/r_meziri`), eyeballs (`l_eye`, `r_eye`), cheeks (`l/r_hoho*`), nose (`hana`), upper lip (`u_kuchi*`, `l/r_u_kuchi`), jaw/lower lip/teeth (`d_kuchi`, `d_kuchi_t`, `d_kuchi_00..01`, `l/r_kuchi`).
   - `EYE` mesh (`yCh_Reflect`) is 100% rigid-skinned (`w/v=1`) to `l_eye` (`45`) and `r_eye` (`46`).
   - `tooth` mesh (`yCh_skin`) is rigid-skinned to `Bip Head` / `d_kuchi_t`.
   - `0x4E22` (`transB_eyelash` / `transB_eye`) is a separate 11-bone `JBOY` rigged to `Bip Head`, `l/r_mabuta`, `l/r_meziri`, so eyelashes follow blinking cleanly.
3. **Chunk `0x006E` (`YANM`, 27,800 B, present in 240/240 attires)**: Big-Endian `YANM` + `POF0` containing **33 tracks** (stride `0x28` = 40 B each, bone-name hashed — e.g. `l_mayu_00..03` = `0xEC086F3F..3C`, `r_mayu_00` = `0xF2086F3F`) with **`0x3E` = 62 keyframe poses** per facial bone. Comparing `ch100` vs `ch367` confirms identical file size (`27,800` B) and track structure, with `1,299` byte diffs calibrating the 62 facial expression poses (blinks, grimaces, shouts, smiles, lip-sync) to each character's facial bone rest positions.
4. **Dynamic Wrinkle Map**: Head/face `yCh_skin` meshes bind `g_mNormalWklPrm` → `wrinkles_n` (`256×256 DXT5nm`) to blend expression creases dynamically on top of the base normal map.

---

## 6. Texture Archive Format & DDS Channel Layouts (`0x000A`, `0x000C`–`0x0010`)

### 6.1 Yuke's Texture Archive Binary Layout (**Little-Endian!**)
Unlike `JBOY` (Big-Endian), texture containers (`0x000A`, `0x000C`, `0x000D`–`0x0010`, and `chCommon` `0x000A`–`0x0015`) use **Little-Endian** headers:
```c
struct TexArchiveHeader {     // 16 bytes (0x00..0x0F), Little-Endian
    uint32 count;             // Number of embedded files (e.g. 17 in ch100 0x000A, 1 in 0x000C..0x0010)
    uint32 flags;             // 0x00000100 (256)
    uint32 reserved;          // 0x00000000
    uint32 dir_offset;        // 0x00000010 (16)
};

struct TexArchiveEntry {      // 32 bytes (0x20) each starting at dir_offset, Little-Endian
    char   name[16];          // Null-padded ASCII texture name (e.g. "normal", "color", "Mask1")
    char   ext[4];            // "dds\0" (or "yda\0" for decal data in chCommon)
    uint32 size;              // Exact byte length of DDS file
    uint32 offset;            // Byte offset from start of texture archive (16-byte aligned)
    uint32 reserved;          // 0x00000000
};
```

### 6.2 Verified DDS Formats, Resolutions, Mipmaps & Channel Layouts
| Texture | Chunk | Dimensions | Mips | DDS Format | Exact Channel Layout (Verified by Pixel Decoding) |
|---|---|---:|---:|---|---|
| **`color`** | `0x000C` | `2048×1024` | 4 | **`DXT1`** (1,392,768 B) | sRGB Albedo/Diffuse (`U ∈ [0,0.5]` face/eyes/teeth/body skin, `U ∈ [0.5,1.0]` attire/hair/gear; no alpha!) |
| **`normal`** | `0x000A` | `2048×1024` | 4 | **`DXT5`** (2,785,408 B) | **Standard unswizzled RGB tangent normal**: `R = Nx` (avg ~127), `G = Ny` (avg ~127), `B = Nz` (avg ~246). **Dual-purpose `A` channel**: **Specular intensity** on opaque shaders (`yCh_skin`/`yCh_gear`, e.g. matte jeans avg 1.8, skin avg 31, wet eye avg 150–174), AND **Alpha opacity/cutout** (`0..255`) on transparent shaders (`yCh_trans`/`yCh_Aniso_trans` hair & eyelashes)! |
| **`wrinkles_n`** | `0x000A` | `256×256` | 9 | **`DXT5`** (87,536 B) | **Swizzled `DXT5nm`!** (`|R-B| = 0.00`, `R=G=B=Ny`, `A=Nx`, reconstruct `Nz = sqrt(1 - Nx² - Ny²)`) |
| **`Mask`** | `0x000A` | `512×512` | 10 | **`DXT1`** (174,904 B) | Material/shader region mask (`R`, `G`, `B`: e.g. `EYE` uniquely has `G ≈ 112` vs `255` elsewhere; `B` varies by skin/cloth/boot reflectivity) |
| **`MF01`–`MF12`** | `0x000A` | `128×256` to `256×256` / `128×512` | 9–10 | **`DXT5`** | Optional muscle-flex detail normal maps (only on bare-skin characters): `R = Nx`, `G = Ny`, `B = 255` (constant 1.0), `A = flex blend mask` |
| **`hair_shift`**, **`hair_noise`** | `0x000A` | `256×256` | 9 | **`DXT1`** (43,832 B) | Grayscale (`R=G=B`) Kajiya-Kay anisotropic tangent shift & highlight noise for `yCh_Aniso_trans` |
| **`Mask1`–`Mask4`** | `0x000D`–`0x0010` | `2048×1024` | 0 | **Uncompressed 16-bit `A4R4G4B4`** (4,194,432 B) | **Superstar Threads color-zone masks** (`R=0x0F00`, `G=0x00F0`, `B=0x000F`, `A=0xF000`). Up to 16 editable 4-bit color zones mapped directly onto attire UVs (never skin/eye/hair). |
| **`sweat_bump`**, **`noise`**, **`noise2`** | `chCommon` `0x0014` | `128×128`, `64×64`, `128×64` | 4–8 | `DXT1` / `DXT5` | Shared tiling micro-bump & noise textures |
| **`CUBEMAP`**, **`CUBEMAP_eyes`** | `chCommon` `0x0015` | `128×128` (6 faces) | 8 | `DXT1` Cubemap | Shared reflection cubemap for `yCh_Reflect` eyes/metal |

---

## 7. Verified Parser Output (`mods/_research/yobj/parse_yobj.py`)

Running `parse_yobj.py` directly on retail game files proves 100% accuracy of every struct offset, POF0 table, bone hierarchy, vertex stream, weight palette, shader param, and triangle strip:

```text
=== JBOY: ch100.pac:00010002:0x0000 === (THE ROCK - ring attire)
  Header     : flags=0x10 (tangents=True) body=0xB2AD0 POF0_ptrs=1707
  Counts     : groups=6 meshes=27 bones=109 textures=20
  Geometry   : vertices=8,448 strip_indices=22,285 non_degen_triangles=13,622
  BBox (raw) : X=[ -92.26,   92.26] (W=184.53 cm)  Y=[-196.12,   -2.42] (H=193.70 cm)  Z=[ -25.68,   16.34] (D= 42.02 cm)
  Groups     : [('EYE', 1), ('shorts', 1), ('boots', 1), ('body', 22), ('kneepad', 1), ('tooth', 1)]

=== JBOY: ch210.pac:00021002:0x0000 === (UNDERTAKER Biker - tank top/jeans/boots)
  Header     : flags=0x10 (tangents=True) body=0xB80B0 POF0_ptrs=1662
  Counts     : groups=6 meshes=27 bones=109 textures=19
  Geometry   : vertices=8,493 strip_indices=22,473 non_degen_triangles=13,707
  BBox (raw) : X=[ -92.36,   92.38] (W=184.73 cm)  Y=[-197.85,   -1.64] (H=196.21 cm)  Z=[ -23.16,   18.17] (D= 41.34 cm)
  Groups     : [('EYE', 1), ('Clothes', 1), ('Pants', 1), ('Shoes', 1), ('tooth', 1), ('Body', 22)]

=== JBOY: ch367.pac:00036702:0x0000 === (DEAN AMBROSE - shirt/vest/pants/boots)
  Header     : flags=0x10 (tangents=True) body=0xDDC20 POF0_ptrs=788
  Counts     : groups=3 meshes=13 bones=109 textures=11
  Geometry   : vertices=10,720 strip_indices=25,802 non_degen_triangles=15,818
  BBox (raw) : X=[ -93.02,   93.02] (W=186.03 cm)  Y=[-195.61,   -2.01] (H=193.60 cm)  Z=[ -25.95,   15.79] (D= 41.74 cm)
  Groups     : [('eye', 1), ('body', 11), ('tooth', 1)]

=== JBOY: ch131.pac:00013104:0x0000 === (CM PUNK - entrance hoodie/shirt + 10 dynamic bones)
  Header     : flags=0x10 (tangents=True) body=0xB73A0 POF0_ptrs=1095
  Counts     : groups=4 meshes=18 bones=119 textures=9
  Geometry   : vertices=8,917 strip_indices=23,773 non_degen_triangles=14,686
  BBox (raw) : X=[ -92.42,   92.41] (W=184.83 cm)  Y=[-199.15,   -2.91] (H=196.24 cm)  Z=[ -23.34,   15.44] (D= 38.78 cm)
  Groups     : [('body', 12), ('EYE', 1), ('tooth', 1), ('clothes', 4)]

VERIFIED ALL 47/47 JBOY files cleanly with ZERO errors! (total meshes=378, vertices=146,151, triangles=225,723)
```

---

## 8. Key Takeaways for Authoring Custom Character `chXXX.pac` Mods

1. **Skeleton & Scale**: Always rig custom male characters to the **canonical 109-bone skeleton** in T-pose at **~195 cm height** (`Bip.y = -96.551 cm`). Reposition only the 32 facial bones (`25..56`) to match the custom character's head/eyes/mouth, and adjust/re-use a matching `0x006E` (`YANM`) facial animation chunk.
2. **Coordinate Export Trap**: Remember PS3 `JBOY` stores **point-reflected positions `(-x, -y, -z)`** while keeping **outward normals `(nx, ny, nz)` and CCW triangle strip winding UNCHANGED**! Failing to account for this will turn the character upside-down or invert lighting!
3. **20-Bone Mesh Splitting & 1-Based Palette**: Split skinned meshes into submeshes referencing `≤ 20` bones each, store **1-based** bone indices in `bone_palette[20]` (`bone_idx + 1`), and store 0-based palette slot indices in byte 0 of each 8-byte Stream B weight entry (`0xFF` for unused slots).
4. **Separate Alpha Meshes**: Keep opaque body/clothing in `0x0000` (`yCh_skin` / `yCh_gear` / `yCh_Reflect`), alpha hair in `0x2710` (`yCh_Aniso_trans` or `yCh_trans`), and eyelashes in `0x4E22` (`yCh_trans`).
5. **Dual-Purpose `normal.A` & `DXT1` Color**: Put diffuse in `0x000C` (`color`, `2048×1024 DXT1`, 4 mips) and tangent normal + specular/alpha in `0x000A` (`normal`, `2048×1024 DXT5`, 4 mips; RGB = unswizzled tangent normal, A = specular for opaque / opacity for hair & eyelashes). `wrinkles_n` uses `DXT5nm` (`R=G=B=Ny, A=Nx`).
6. **POF0 & Compression**: Every rebuilt `JBOY` **must** append an exact `POF0` pointer table (offsets relative to `0x08`). Inner `PACH` chunks can be repacked with `ZLIB` via `tools/pac_tool.py` (which WWE 2K14 PS3 accepts natively in place of `BPE `).
