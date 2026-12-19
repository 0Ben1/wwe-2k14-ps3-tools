#!/usr/bin/env python3
"""WWE 2K14 PS3 (BLES01937) YANM v4 + POF0 + YAT2 Animation Inspector & Compiler.

Verified directly against retail PS3 EBOOT.elf disassembly (0x19B398..0x1A7CE0,
0xB4F750, 0xB4F870) and 104 retail YANM clips across mot*.pac, Entrance00.pac,
and ch100.pac (0x006E).

Subcommands:
    inspect  <yanm_file> [--subclip IDX] [--all-subclips] [--jboy PATH] [--dump-json OUT] [--verbose]
    build    <json_anim> <template_yanm_or_none> <out_yanm> [--subclip IDX] [--wrap-container]
    verify   <yanm_file> [--subclip IDX]
    selftest
"""

from __future__ import annotations

import argparse
import json
import math
import os
import struct
import sys
import tempfile
import zlib
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Constants (Verified from PS3 EBOOT.elf rodata @ 0x14A72A0..0x14A7310)
# ---------------------------------------------------------------------------

CANONICAL_FPS = 60.0
SCALE_ROT_COARSE = math.pi / 128.0                # 0x3CC90FDB (0x4000, 0x0800: +-180 deg in int8)
SCALE_ROT_FINE_5 = (5.0 * math.pi / 180.0) / 128.0  # 0x3A32B8C3 (0x1000: +-5 deg residual in int8)
SCALE_ROT_FINE_2 = (2.0 * math.pi / 180.0) / 128.0  # 0x398EFA35 (0x0010: +-2 deg residual in int8)
SCALE_ROT_HIGH16 = math.pi / 32768.0              # 0x38C90FDB (0x2000: +-180 deg in int16)
SCALE_FIXED_8_8 = 1.0 / 256.0                     # 0x0200 scale stream (256 == 1.0)

# Standard 109-bone WWE 2K14 male skeleton + auxiliary/female/hair/special names
STANDARD_BONE_NAMES: list[str] = [
    "vector", "null", "Bip", "Bip Pelvis", "R_Thigh_u", "L_Thigh_u",
    "Bip L Thigh", "L_Thigh_x", "Bip L Calf", "Bip L Foot", "Bip L Toe0",
    "Bip R Thigh", "R_Thigh_x", "Bip R Calf", "Bip R Foot", "Bip R Toe0",
    "Bip Spine", "Bip Spine1", "R_Chest_Dummy", "R_Clavicle_m", "L_Chest_Dummy",
    "L_Clavicle_m", "Bip Neck", "Neck_x", "Bip Head", "l_mayu_03", "r_mayu_03",
    "r_hoho02", "l_hoho02", "r_meziri", "l_hoho01", "l_hoho", "r_hoho01", "r_hoho",
    "hana", "l_meziri", "l_mayu_02", "l_mayu_01", "l_mayu_00", "r_mayu_02",
    "r_mayu_01", "r_mayu_00", "miken", "l_mabuta", "r_mabuta", "l_eye", "r_eye",
    "u_kuchi", "u_kuchi_00", "d_kuchi", "d_kuchi_t", "d_kuchi_00", "d_kuchi_01",
    "l_kuchi", "r_kuchi", "r_u_kuchi", "l_u_kuchi", "Bip L Clavicle", "L_Shoulder_m",
    "Bip L UpperArm", "L_UpperArm_x", "L_UpperArm_m", "l_Elbow_j", "Bip L Forearm",
    "L_Wrist_x", "L_Wrist_x2", "Bip L Hand", "Bip L Finger4", "Bip L Finger41",
    "Bip L Finger42", "Bip L Finger3", "Bip L Finger31", "Bip L Finger32",
    "Bip L Finger2", "Bip L Finger21", "Bip L Finger22", "Bip L Finger1",
    "Bip L Finger11", "Bip L Finger12", "Bip L Finger0", "Bip L Finger01",
    "Bip L Finger02", "L_Elbow_m", "Bip R Clavicle", "Bip R UpperArm",
    "R_UpperArm_x", "R_UpperArm_m", "R_Elbow_m", "r_Elbow_j", "Bip R Forearm",
    "R_Wrist_x", "R_Wrist_x2", "Bip R Hand", "Bip R Finger4", "Bip R Finger41",
    "Bip R Finger42", "Bip R Finger3", "Bip R Finger31", "Bip R Finger32",
    "Bip R Finger2", "Bip R Finger21", "Bip R Finger22", "Bip R Finger1",
    "Bip R Finger11", "Bip R Finger12", "Bip R Finger0", "Bip R Finger01",
    "Bip R Finger02", "R_Shoulder_m",
    # Extra common bones across roster/entrances/props
    "base", "root", "l_breast", "r_breast",
    *[f"kami_b{i:02d}" for i in range(16)],
]

SPECIAL_HASH_NAMES: dict[int, str] = {
    0x1E796CF7: "<clip_timing>",
    0x000030BA: "<aux_root>",
    0xCD89A39E: "<camera_pos>",
    0x0E5BF865: "<camera_target>",
}


def yanm_bone_hash(name: str | bytes) -> int:
    """WWE 2K14 rotl7_xor 32-bit bone name hash (100% verified against JBOY & YANM)."""
    raw = name.encode("latin1") if isinstance(name, str) else name
    h = 0
    for b in raw:
        h = (((h << 7) | (h >> 25)) ^ b) & 0xFFFFFFFF
    return h


def build_bone_hash_map(jboy_path: str | None = None) -> dict[int, str]:
    hmap = dict(SPECIAL_HASH_NAMES)
    for nm in STANDARD_BONE_NAMES:
        hmap[yanm_bone_hash(nm)] = nm
    if jboy_path and os.path.exists(jboy_path):
        with open(jboy_path, "rb") as f:
            buf = f.read()
        if buf[:4] == b"JBOY":
            bone_cnt = struct.unpack_from(">I", buf, 0x20)[0]
            bone_off = struct.unpack_from(">I", buf, 0x28)[0] + 8
            for i in range(bone_cnt):
                nm = buf[bone_off + i * 0x50 : bone_off + i * 0x50 + 16].split(b"\x00", 1)[0].decode("latin1")
                if nm:
                    hmap[yanm_bone_hash(nm)] = nm
    return hmap


# ---------------------------------------------------------------------------
# Quaternion & Euler Math (Verified ZYX Intrinsic: q = qZ * qY * qX, Hamilton)
# ---------------------------------------------------------------------------


def euler_zyx_to_quat(rx: float, ry: float, rz: float) -> tuple[float, float, float, float]:
    """Convert Euler (rx, ry, rz) rad to unit quaternion (x, y, z, w) matching EBOOT 0xB4F870."""
    hx, hy, hz = rx * 0.5, ry * 0.5, rz * 0.5
    cx, sx = math.cos(hx), math.sin(hx)
    cy, sy = math.cos(hy), math.sin(hy)
    cz, sz = math.cos(hz), math.sin(hz)
    # qZ * qY * qX
    w = cz * cy * cx + sz * sy * sx
    x = cz * cy * sx - sz * sy * cx
    y = cz * sy * cx + sz * cy * sx
    z = sz * cy * cx - cz * sy * sx
    return (x, y, z, w)


def quat_mul(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    """Hamilton quaternion product a * b matching EBOOT 0xB4F750."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def quat_conj(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (-q[0], -q[1], -q[2], q[3])


def quat_to_euler_zyx(q: tuple[float, float, float, float]) -> tuple[float, float, float]:
    """Convert unit quaternion (x, y, z, w) back to Euler (rx, ry, rz) radians (Rz*Ry*Rx)."""
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w)
    if n > 1e-12:
        x, y, z, w = x / n, y / n, z / n, w / n
    # Rz * Ry * Rx matrix elements
    sin_p = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    ry = math.asin(sin_p)
    rx = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    rz = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return (rx, ry, rz)


def quat_angle_deg(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> float:
    """Geodesic angular difference between two unit quaternions in degrees."""
    dot = abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3])
    dot = max(-1.0, min(1.0, dot))
    return math.degrees(2.0 * math.acos(dot))


def axis_angle_to_quat(axis: int, angle: float) -> tuple[float, float, float, float]:
    s, c = math.sin(angle * 0.5), math.cos(angle * 0.5)
    if axis == 0:
        return (s, 0.0, 0.0, c)
    if axis == 1:
        return (0.0, s, 0.0, c)
    return (0.0, 0.0, s, c)


# ---------------------------------------------------------------------------
# POF0 & EdgeZlib `segs` Utilities
# ---------------------------------------------------------------------------


def decode_pof0(buf: bytes, pof_off: int) -> list[int]:
    if buf[pof_off : pof_off + 4] != b"POF0":
        raise ValueError(f"Expected POF0 at 0x{pof_off:X}, got {buf[pof_off:pof_off+4]!r}")
    pof_sz = struct.unpack_from(">I", buf, pof_off + 4)[0]
    stream = buf[pof_off + 8 : pof_off + 8 + pof_sz]
    ptrs: list[int] = []
    cur = 0
    i = 0
    n = len(stream)
    while i < n:
        b0 = stream[i]
        tag = b0 >> 6
        if tag == 0:
            break
        elif tag == 1:
            delta = (b0 & 0x3F) * 4
            i += 1
        elif tag == 2:
            delta = (((b0 & 0x3F) << 8) | stream[i + 1]) * 4
            i += 2
        else:
            delta = (
                ((b0 & 0x3F) << 24)
                | (stream[i + 1] << 16)
                | (stream[i + 2] << 8)
                | stream[i + 3]
            ) * 4
            i += 4
        cur += delta
        ptrs.append(cur)
    return ptrs


def encode_pof0(offsets: list[int]) -> bytes:
    offs = sorted(set(offsets))
    payload = bytearray()
    cur = 0
    for o in offs:
        if o < 0 or (o & 3) != 0:
            raise ValueError(f"Unaligned POF0 offset 0x{o:X}")
        delta = (o - cur) // 4
        if delta < 0x40:
            payload.append(0x40 | delta)
        elif delta < 0x4000:
            payload.append(0x80 | (delta >> 8))
            payload.append(delta & 0xFF)
        else:
            payload.append(0xC0 | ((delta >> 24) & 0x3F))
            payload.append((delta >> 16) & 0xFF)
            payload.append((delta >> 8) & 0xFF)
            payload.append(delta & 0xFF)
        cur = o
    while len(payload) % 4 != 0:
        payload.append(0)
    return b"POF0" + struct.pack(">I", len(payload)) + bytes(payload)


def segs_decompress(buf: bytes) -> bytes:
    """Decompress PS3 EdgeZlib `segs` container."""
    if buf[:4] != b"segs":
        return buf
    _comp_type, num_segs = struct.unpack_from(">HH", buf, 4)
    uncomp_total, _comp_total = struct.unpack_from(">II", buf, 8)
    out = bytearray()
    for i in range(num_segs):
        c_sz, u_sz, off = struct.unpack_from(">HHI", buf, 16 + i * 8)
        if u_sz == 0:
            u_sz = 0x10000
        if c_sz == 0:
            c_sz = 0x10000
        is_comp = off & 1
        real_off = off & ~1
        chunk = buf[real_off : real_off + c_sz]
        out.extend(zlib.decompress(chunk, -15) if is_comp else chunk[:u_sz])
    return bytes(out[:uncomp_total])


# ---------------------------------------------------------------------------
# YukeMotContainer & YAT2 Parsers / Builders
# ---------------------------------------------------------------------------


@dataclass
class MotSubClipEntry:
    index: int
    clip_type: int
    name: str
    rel_offset: int
    byte_size: int
    data: bytes


@dataclass
class MotContainer:
    table_size: int
    data_size: int
    table_offset: int
    data_offset: int
    version: int
    raw_table_prefix: bytes  # bytes from table_offset .. table_offset + 0x50
    anim_id: str
    sub_clips: list[MotSubClipEntry]


def is_mot_container(buf: bytes) -> bool:
    if len(buf) < 0x80 or buf[:4] == b"YANM":
        return False
    tbl_sz, dat_sz, tbl_off, dat_off, ver = struct.unpack_from(">5I", buf, 0)
    return (
        tbl_off == 0x20
        and ver == 1
        and dat_off >= 0x40
        and dat_off <= len(buf)
        and (tbl_sz > 0)
        and (dat_off + dat_sz <= len(buf) + 0x20)
    )


def parse_mot_container(buf: bytes) -> MotContainer:
    tbl_sz, dat_sz, tbl_off, dat_off, ver = struct.unpack_from(">5I", buf, 0)
    sub_cnt = struct.unpack_from(">I", buf, tbl_off + 0x28)[0]
    anim_id = buf[tbl_off + 0x2C : tbl_off + 0x50].split(b"\x00", 1)[0].decode("latin1")
    raw_prefix = buf[tbl_off : tbl_off + 0x50]
    subs: list[MotSubClipEntry] = []
    for si in range(sub_cnt):
        so = tbl_off + 0x50 + si * 0x28
        raw_sz = struct.unpack_from(">I", buf, so)[0]
        stype = raw_sz >> 24
        clip_sz = (raw_sz & 0xFFFFFF) * 32
        sname = buf[so + 4 : so + 36].split(b"\x00", 1)[0].decode("latin1")
        rel_off = struct.unpack_from(">I", buf, so + 36)[0]
        clip_data = buf[dat_off + rel_off : dat_off + rel_off + clip_sz]
        subs.append(MotSubClipEntry(si, stype, sname, rel_off, clip_sz, clip_data))
    return MotContainer(tbl_sz, dat_sz, tbl_off, dat_off, ver, raw_prefix, anim_id, subs)


def build_mot_container(
    sub_clips: list[tuple[int, str, bytes]],
    raw_table_prefix: bytes | None = None,
    anim_id: str = "custom_anim",
) -> bytes:
    """Wrap one or more YANM+POF0(+YAT2) clips in a Big-Endian YukeMotContainer."""
    sub_cnt = len(sub_clips)
    tbl_off = 0x20
    if raw_table_prefix is not None and len(raw_table_prefix) == 0x50:
        prefix = bytearray(raw_table_prefix)
        struct.pack_into(">I", prefix, 0x28, sub_cnt)
    else:
        prefix = bytearray(0x50)
        struct.pack_into(">HH", prefix, 0x00, 0x0073, 1)
        prefix[0x04:0x08] = b"root"
        prefix[0x1C:0x22] = b"\x83\x47\x83\x89\x81\x5b"  # Shift-JIS エラー
        struct.pack_into(">II", prefix, 0x24, 1, sub_cnt)
        aid_b = anim_id.encode("latin1")[:35]
        prefix[0x2C : 0x2C + len(aid_b)] = aid_b

    table = bytearray(prefix)
    payload = bytearray()
    for stype, sname, clip_raw in sub_clips:
        # Each sub-clip in container is padded to 32-byte boundary
        padded_len = (len(clip_raw) + 31) & ~31
        clip_padded = clip_raw + b"\x00" * (padded_len - len(clip_raw))
        rel_off = len(payload)
        units32 = padded_len // 32
        raw_sz = ((stype & 0xFF) << 24) | (units32 & 0xFFFFFF)
        nm_b = sname.encode("latin1")[:31]
        nm_b = nm_b + b"\x00" * (32 - len(nm_b))
        table.extend(struct.pack(">I", raw_sz) + nm_b + struct.pack(">I", rel_off))
        payload.extend(clip_padded)

    tbl_sz = len(table)
    dat_off = (tbl_off + tbl_sz + 31) & ~31
    dat_sz = len(payload)

    hdr = struct.pack(">8I", tbl_sz, dat_sz, tbl_off, dat_off, 1, 0, 0, 0)
    out = bytearray(hdr)
    out.extend(table)
    if len(out) < dat_off:
        out.extend(b"\x00" * (dat_off - len(out)))
    out.extend(payload)
    return bytes(out)


@dataclass
class Yat2Command:
    cmd_id: int
    size: int
    cmd_type: int
    payload_hex: str


@dataclass
class Yat2Event:
    frame: int
    commands: list[Yat2Command]


@dataclass
class Yat2Block:
    version: int
    events: list[Yat2Event]


def parse_yat2(buf: bytes, off: int) -> Yat2Block:
    if buf[off : off + 4] != b"YAT2":
        raise ValueError(f"Expected YAT2 at 0x{off:X}")
    block_sz, ver, cnt, tbl_off, cmd_off = struct.unpack_from(">IHHII", buf, off + 4)
    yat = buf[off : off + 8 + block_sz]
    events: list[Yat2Event] = []
    for i in range(cnt):
        fr, doff, ecnt, _pad = struct.unpack_from(">HHHH", yat, 8 + tbl_off + i * 8)
        p = 8 + cmd_off + doff
        cmds: list[Yat2Command] = []
        for _ in range(ecnt):
            cid, csz, ctype = struct.unpack_from(">HBB", yat, p)
            cmds.append(Yat2Command(cid, csz, ctype, yat[p + 4 : p + csz].hex()))
            p += csz
        events.append(Yat2Event(fr, cmds))
    return Yat2Block(ver, events)


def encode_yat2(yat: Yat2Block) -> bytes:
    events = sorted(yat.events, key=lambda e: e.frame)
    cnt = len(events)
    tbl_off = 0x0C
    cmd_off = tbl_off + cnt * 8

    tbl_bytes = bytearray()
    cmd_pool = bytearray()
    for ev in events:
        ev_off = len(cmd_pool)
        for c in ev.commands:
            payload = bytes.fromhex(c.payload_hex)
            csz = 4 + len(payload)
            cmd_pool.extend(struct.pack(">HBB", c.cmd_id, csz, c.cmd_type) + payload)
        tbl_bytes.extend(struct.pack(">HHHH", ev.frame, ev_off, len(ev.commands), 0))

    body = struct.pack(">HHII", yat.version, cnt, tbl_off, cmd_off) + bytes(tbl_bytes) + bytes(cmd_pool)
    while len(body) % 4 != 0:
        body += b"\x00"
    return b"YAT2" + struct.pack(">I", len(body)) + body


def rescale_yat2(yat: Yat2Block, old_frames: int, new_frames: int) -> Yat2Block:
    """Proportionally rescale YAT2 event frames to fit a new animation duration."""
    if old_frames <= 0 or old_frames == new_frames:
        return Yat2Block(yat.version, [Yat2Event(e.frame, list(e.commands)) for e in yat.events])
    scaled: dict[int, list[Yat2Command]] = {}
    for ev in yat.events:
        if ev.frame == 0:
            nf = 0
        elif ev.frame >= old_frames:
            nf = new_frames
        else:
            nf = max(1, min(new_frames, int(round(ev.frame * (new_frames / float(old_frames))))))
        scaled.setdefault(nf, []).extend(ev.commands)
    return Yat2Block(yat.version, [Yat2Event(fr, cmds) for fr, cmds in sorted(scaled.items())])


# ---------------------------------------------------------------------------
# YANM v4 Channel Flag Ordering & Decoder
# ---------------------------------------------------------------------------
# Exact MSB->LSB channel descriptor order verified in EBOOT 0x19B398..0x19BA50:
#   0x8000 (24B): ptr(u32 POF0), cnt(u32), scale(f32), base(3*f32)  | 4B/key (3*i8, u8 dt) delta-pos
#   0x4000 ( 8B): ptr(u32 POF0), cnt(u32)                           | 4B/key (3*i8, u8 dt) coarse rot (pi/128)
#   0x2000 ( 8B): ptr(u32 POF0), cnt(u32)                           | 8B/key (3*i16, u16 dt) 16-bit rot (pi/32768)
#   0x1000 ( 8B): ptr(u32 POF0), cnt(u32)                           | 4B/key (3*i8, u8 dt) fine 5deg residual rot
#   0x0800 ( 8B): ptr(u32 POF0), cnt(u16), axis(u16)                | 2B/key (i8, u8 dt) 1-DOF hinge (pi/128)
#   0x0200 ( 8B): ptr(u32 POF0), cnt(u32)                           | 8B/key (3*i16, u16 dt) scale (/256)
#   0x0100 (24B): ptr(u32 POF0), cnt(u32), scale(f32), base(3*f32)  | 8B/key (3*i16, u16 dt) delta-pos
#   0x0010 ( 8B): ptr(u32 POF0), cnt(u32)                           | 4B/key (3*i8, u8 dt) fine 2deg residual rot
#   0x0002 ( 8B): ptr(u32 POF0), cnt(u32)                           | aux/sub-pointer stream
#   0x0001 ( 8B): hdr(u16), cnt(u16), ptr(u32 POF0 at +4!)          | compressed quat/hinge stream

CHANNEL_FLAG_NAMES = {
    0x8000: "trans8",
    0x4000: "rot_coarse8",
    0x2000: "rot_high16",
    0x1000: "rot_fine5",
    0x0800: "hinge8",
    0x0200: "scale16",
    0x0100: "trans16",
    0x0010: "rot_fine2",
    0x0002: "aux_0002",
    0x0001: "comp_rot0001",
}


def flags_to_str(fl: int) -> str:
    parts = [CHANNEL_FLAG_NAMES.get(1 << b, f"bit{b}") for b in range(15, -1, -1) if fl & (1 << b)]
    return "+".join(parts) if parts else "none"


@dataclass
class ParsedTrack:
    index: int
    flags: int
    desc_size: int
    bone_hash: int
    bone_name: str
    channels: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedYanm:
    body_size: int
    version: int
    hdr_flags: int
    track_count: int
    header_base: int
    frame_count: int
    fps: float
    tracks: list[ParsedTrack]
    pof0_offsets: list[int]
    pof0_valid: bool
    yat2: Yat2Block | None = None


def parse_yanm_clip(buf: bytes, bone_map: dict[int, str] | None = None) -> ParsedYanm:
    """Parse a standalone YANM v4 + POF0 (+ optional YAT2) clip."""
    if bone_map is None:
        bone_map = build_bone_hash_map()
    if len(buf) < 0x10 or buf[:4] != b"YANM":
        raise ValueError(f"Not a YANM clip (magic={buf[:4]!r})")

    base = 8
    body_sz = struct.unpack_from(">I", buf, 4)[0]
    ver, hflags, ntracks, hbase = struct.unpack_from(">BBHI", buf, 8)
    if ver != 4:
        raise ValueError(f"Unsupported YANM version {ver} (expected 4)")
    if hbase != 8:
        raise ValueError(f"Unexpected YANM header_base {hbase} (expected 8)")

    pof_off = base + body_sz
    pof_ptrs = decode_pof0(buf, pof_off)
    pof_sz = struct.unpack_from(">I", buf, pof_off + 4)[0]

    # Parse optional YAT2 right after POF0
    yat2: Yat2Block | None = None
    after_pof = pof_off + 8 + pof_sz
    if after_pof + 20 <= len(buf) and buf[after_pof : after_pof + 4] == b"YAT2":
        yat2 = parse_yat2(buf, after_pof)

    # Shared-header low-LOD clip (hdr_flags == 0x02) has no per-track hash/flag table
    if hflags != 0:
        max_fr = max((e.frame for e in yat2.events), default=0) if yat2 else 0
        pof_valid = (0x04 in pof_ptrs) and all(0 < struct.unpack_from(">I", buf, base + p)[0] < body_sz for p in pof_ptrs)
        return ParsedYanm(body_sz, ver, hflags, ntracks, hbase, max_fr, CANONICAL_FPS, [], pof_ptrs, pof_valid, yat2)

    # First pass: collect all channel pointers across all tracks so we know exact stream bounds
    # for variable-size raw channels (0x0001 and 0x0002).
    track_headers: list[tuple[int, int, int, int, int]] = []
    pos = 0x10
    all_stream_starts: list[int] = [body_sz]
    expected_pof: set[int] = {0x04}

    for ti in range(ntracks):
        fs, bh = struct.unpack_from(">II", buf, pos)
        fl, sz = fs >> 16, fs & 0xFFFF
        track_headers.append((ti, pos, fl, sz, bh))

        cpos = pos + 8
        for bit in (0x8000, 0x4000, 0x2000, 0x1000, 0x0800, 0x0200, 0x0100, 0x0010, 0x0002, 0x0001):
            if not (fl & bit):
                continue
            if bit in (0x8000, 0x0100):
                ptr = struct.unpack_from(">I", buf, cpos)[0]
                expected_pof.add(cpos - base)
                all_stream_starts.append(ptr)
                cpos += 24
            elif bit == 0x0001:
                ptr = struct.unpack_from(">I", buf, cpos + 4)[0]
                expected_pof.add(cpos + 4 - base)
                all_stream_starts.append(ptr)
                cpos += 8
            else:
                ptr = struct.unpack_from(">I", buf, cpos)[0]
                expected_pof.add(cpos - base)
                all_stream_starts.append(ptr)
                cpos += 8
        if cpos != pos + sz:
            raise ValueError(f"Track[{ti}] fl=0x{fl:04X}: parsed size {cpos - pos} != desc_size {sz}")
        pos += sz

    sorted_starts = sorted(set(all_stream_starts))

    def _next_bound(ptr: int) -> int:
        for s in sorted_starts:
            if s > ptr:
                return s
        return body_sz

    # Second pass: decode every channel of every track
    tracks: list[ParsedTrack] = []
    max_frame = 0
    pof_set = set(pof_ptrs)

    for ti, tpos, fl, sz, bh in track_headers:
        bname = bone_map.get(bh, f"0x{bh:08X}")
        ch: dict[str, Any] = {}
        cpos = tpos + 8

        if fl & 0x8000:
            ptr, cnt, sc, bx, by, bz = struct.unpack_from(">II4f", buf, cpos)
            t = 0
            x, y, z = bx, by, bz
            keys = []
            for k in range(cnt):
                dx, dy, dz, dt = struct.unpack_from(">bbbB", buf, base + ptr + k * 4)
                t += dt
                x += dx * sc
                y += dy * sc
                z += dz * sc
                keys.append({"frame": t, "pos": [round(x, 6), round(y, 6), round(z, 6)], "raw": [dx, dy, dz, dt]})
            max_frame = max(max_frame, t)
            ch["trans8"] = {"scale": sc, "base": [bx, by, bz], "keys": keys}
            cpos += 24

        if fl & 0x4000:
            ptr, cnt = struct.unpack_from(">II", buf, cpos)
            t = 0
            keys = []
            for k in range(cnt):
                rx, ry, rz, dt = struct.unpack_from(">bbbB", buf, base + ptr + k * 4)
                t += dt
                keys.append(
                    {
                        "frame": t,
                        "euler": [rx * SCALE_ROT_COARSE, ry * SCALE_ROT_COARSE, rz * SCALE_ROT_COARSE],
                        "raw": [rx, ry, rz, dt],
                    }
                )
            max_frame = max(max_frame, t)
            ch["rot_coarse8"] = {"keys": keys}
            cpos += 8

        if fl & 0x2000:
            ptr, cnt = struct.unpack_from(">II", buf, cpos)
            t = 0
            keys = []
            for k in range(cnt):
                rx, ry, rz, dt = struct.unpack_from(">hhhH", buf, base + ptr + k * 8)
                t += dt
                keys.append(
                    {
                        "frame": t,
                        "euler": [rx * SCALE_ROT_HIGH16, ry * SCALE_ROT_HIGH16, rz * SCALE_ROT_HIGH16],
                        "raw": [rx, ry, rz, dt],
                    }
                )
            max_frame = max(max_frame, t)
            ch["rot_high16"] = {"keys": keys}
            cpos += 8

        if fl & 0x1000:
            ptr, cnt = struct.unpack_from(">II", buf, cpos)
            t = 0
            keys = []
            for k in range(cnt):
                rx, ry, rz, dt = struct.unpack_from(">bbbB", buf, base + ptr + k * 4)
                t += dt
                keys.append(
                    {
                        "frame": t,
                        "euler": [rx * SCALE_ROT_FINE_5, ry * SCALE_ROT_FINE_5, rz * SCALE_ROT_FINE_5],
                        "raw": [rx, ry, rz, dt],
                    }
                )
            max_frame = max(max_frame, t)
            ch["rot_fine5"] = {"keys": keys}
            cpos += 8

        if fl & 0x0800:
            ptr, cnt, axis = struct.unpack_from(">IHH", buf, cpos)
            t = 0
            keys = []
            for k in range(cnt):
                ang, dt = struct.unpack_from(">bB", buf, base + ptr + k * 2)
                t += dt
                keys.append({"frame": t, "angle": ang * SCALE_ROT_COARSE, "raw": [ang, dt]})
            max_frame = max(max_frame, t)
            ch["hinge8"] = {"axis": axis, "keys": keys}
            cpos += 8

        if fl & 0x0200:
            ptr, cnt = struct.unpack_from(">II", buf, cpos)
            keys = []
            last_f = 0
            for k in range(cnt):
                sx, sy, sz, abs_fr = struct.unpack_from(">hhhH", buf, base + ptr + k * 8)
                last_f = abs_fr
                keys.append(
                    {
                        "frame": abs_fr,
                        "scale": [sx * SCALE_FIXED_8_8, sy * SCALE_FIXED_8_8, sz * SCALE_FIXED_8_8],
                        "raw": [sx, sy, sz, abs_fr],
                    }
                )
            max_frame = max(max_frame, last_f)
            ch["scale16"] = {"keys": keys}
            cpos += 8

        if fl & 0x0100:
            ptr, cnt, sc, bx, by, bz = struct.unpack_from(">II4f", buf, cpos)
            t = 0
            x, y, z = bx, by, bz
            keys = []
            for k in range(cnt):
                dx, dy, dz, dt = struct.unpack_from(">hhhH", buf, base + ptr + k * 8)
                t += dt
                x += dx * sc
                y += dy * sc
                z += dz * sc
                keys.append({"frame": t, "pos": [round(x, 6), round(y, 6), round(z, 6)], "raw": [dx, dy, dz, dt]})
            max_frame = max(max_frame, t)
            ch["trans16"] = {"scale": sc, "base": [bx, by, bz], "keys": keys}
            cpos += 24

        if fl & 0x0010:
            ptr, cnt = struct.unpack_from(">II", buf, cpos)
            t = 0
            keys = []
            for k in range(cnt):
                rx, ry, rz, dt = struct.unpack_from(">bbbB", buf, base + ptr + k * 4)
                t += dt
                keys.append(
                    {
                        "frame": t,
                        "euler": [rx * SCALE_ROT_FINE_2, ry * SCALE_ROT_FINE_2, rz * SCALE_ROT_FINE_2],
                        "raw": [rx, ry, rz, dt],
                    }
                )
            max_frame = max(max_frame, t)
            ch["rot_fine2"] = {"keys": keys}
            cpos += 8

        if fl & 0x0002:
            ptr, cnt = struct.unpack_from(">II", buf, cpos)
            end = _next_bound(ptr)
            raw_slice = buf[base + ptr : base + end]
            # Detect any internal POF0 relocations inside this aux block (e.g. ch100_006E hana)
            inner_pofs = [p - ptr for p in pof_ptrs if ptr <= p < end]
            for ip in inner_pofs:
                expected_pof.add(ptr + ip)
            ch["aux_0002"] = {
                "count": cnt,
                "raw_hex": raw_slice.hex(),
                "inner_pof_rel": inner_pofs,
                "orig_ptr": ptr,
            }
            cpos += 8

        if fl & 0x0001:
            hdr_u16, cnt, ptr = struct.unpack_from(">HHI", buf, cpos)
            end = _next_bound(ptr)
            raw_slice = buf[base + ptr : base + end]
            ch["comp_rot0001"] = {
                "hdr_u16": hdr_u16,
                "count": cnt,
                "raw_hex": raw_slice.hex(),
            }
            cpos += 8

        tracks.append(ParsedTrack(ti, fl, sz, bh, bname, ch))

    # Validate POF0 matches expected pointer locations AND every pointer lies in body
    pof_valid = (
        pof_set == expected_pof
        and all(0 < struct.unpack_from(">I", buf, base + p)[0] < body_sz for p in pof_ptrs)
        and encode_pof0(pof_ptrs) == buf[pof_off : pof_off + 8 + pof_sz]
    )

    return ParsedYanm(body_sz, ver, hflags, ntracks, hbase, max_frame, CANONICAL_FPS, tracks, pof_ptrs, pof_valid, yat2)


# ---------------------------------------------------------------------------
# Curve Evaluation Helper (Exact Engine Match for Round-Trip Verification)
# ---------------------------------------------------------------------------


def _sample_rot_stream_quat(keys: list[dict[str, Any]], frame: float) -> tuple[float, float, float, float]:
    """Sample a 3-axis Euler keyframe stream using quaternion SLERP like EBOOT 0x1A08C0."""
    if not keys:
        return (0.0, 0.0, 0.0, 1.0)
    if frame <= keys[0]["frame"] or len(keys) == 1:
        e = keys[0]["euler"]
        return euler_zyx_to_quat(e[0], e[1], e[2])
    if frame >= keys[-1]["frame"]:
        e = keys[-1]["euler"]
        return euler_zyx_to_quat(e[0], e[1], e[2])
    for i in range(len(keys) - 1):
        f0, f1 = keys[i]["frame"], keys[i + 1]["frame"]
        if f0 <= frame <= f1:
            q0 = euler_zyx_to_quat(*keys[i]["euler"])
            if f1 == f0:
                return q0
            q1 = euler_zyx_to_quat(*keys[i + 1]["euler"])
            t = (frame - f0) / float(f1 - f0)
            dot = q0[0] * q1[0] + q0[1] * q1[1] + q0[2] * q1[2] + q0[3] * q1[3]
            if dot < 0.0:
                q1 = (-q1[0], -q1[1], -q1[2], -q1[3])
                dot = -dot
            if dot > 0.9995:
                rx = q0[0] + t * (q1[0] - q0[0])
                ry = q0[1] + t * (q1[1] - q0[1])
                rz = q0[2] + t * (q1[2] - q0[2])
                rw = q0[3] + t * (q1[3] - q0[3])
            else:
                theta = math.acos(max(-1.0, min(1.0, dot)))
                st = math.sin(theta)
                s0 = math.sin((1.0 - t) * theta) / st
                s1 = math.sin(t * theta) / st
                rx = s0 * q0[0] + s1 * q1[0]
                ry = s0 * q0[1] + s1 * q1[1]
                rz = s0 * q0[2] + s1 * q1[2]
                rw = s0 * q0[3] + s1 * q1[3]
            n = math.sqrt(rx * rx + ry * ry + rz * rz + rw * rw)
            return (rx / n, ry / n, rz / n, rw / n)
    return euler_zyx_to_quat(*keys[-1]["euler"])


def eval_track_rotation_quat(trk: ParsedTrack, frame: float) -> tuple[float, float, float, float] | None:
    """Evaluate a track's effective local rotation quaternion at `frame` matching PS3 EBOOT."""
    ch = trk.channels
    if "rot_high16" in ch:
        return _sample_rot_stream_quat(ch["rot_high16"]["keys"], frame)
    if "rot_coarse8" in ch:
        q = _sample_rot_stream_quat(ch["rot_coarse8"]["keys"], frame)
        if "rot_fine5" in ch:
            q = quat_mul(q, _sample_rot_stream_quat(ch["rot_fine5"]["keys"], frame))
        elif "rot_fine2" in ch:
            q = quat_mul(q, _sample_rot_stream_quat(ch["rot_fine2"]["keys"], frame))
        return q
    if "hinge8" in ch:
        h = ch["hinge8"]
        keys = h["keys"]
        axis = h["axis"]
        if not keys:
            return (0.0, 0.0, 0.0, 1.0)
        if frame <= keys[0]["frame"] or len(keys) == 1:
            return axis_angle_to_quat(axis, keys[0]["angle"])
        if frame >= keys[-1]["frame"]:
            return axis_angle_to_quat(axis, keys[-1]["angle"])
        for i in range(len(keys) - 1):
            f0, f1 = keys[i]["frame"], keys[i + 1]["frame"]
            if f0 <= frame <= f1:
                t = (frame - f0) / float(f1 - f0) if f1 > f0 else 0.0
                ang = keys[i]["angle"] + t * (keys[i + 1]["angle"] - keys[i]["angle"])
                return axis_angle_to_quat(axis, ang)
    return None


def eval_track_translation(trk: ParsedTrack, frame: float) -> tuple[float, float, float] | None:
    ch = trk.channels
    tdict = ch.get("trans16") or ch.get("trans8")
    if not tdict:
        return None
    keys = tdict["keys"]
    if not keys:
        return tuple(tdict["base"])
    if frame <= keys[0]["frame"] or len(keys) == 1:
        p = keys[0]["pos"]
        return (p[0], p[1], p[2])
    if frame >= keys[-1]["frame"]:
        p = keys[-1]["pos"]
        return (p[0], p[1], p[2])
    for i in range(len(keys) - 1):
        f0, f1 = keys[i]["frame"], keys[i + 1]["frame"]
        if f0 <= frame <= f1:
            t = (frame - f0) / float(f1 - f0) if f1 > f0 else 0.0
            p0, p1 = keys[i]["pos"], keys[i + 1]["pos"]
            return (p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]), p0[2] + t * (p1[2] - p0[2]))
    p = keys[-1]["pos"]
    return (p[0], p[1], p[2])


# ---------------------------------------------------------------------------
# YANM v4 Binary Compiler
# ---------------------------------------------------------------------------


def _wrap_i8_angle(rad: float, scale: float) -> int:
    """Quantize periodic angle (full circle = 256 steps) into signed int8 [-128, 127]."""
    q = int(round(rad / scale))
    q = ((q + 128) % 256) - 128
    return q


def _clamp_i8(val: int) -> int:
    return max(-128, min(127, val))


def _wrap_i16_angle(rad: float, scale: float) -> int:
    q = int(round(rad / scale))
    q = ((q + 32768) % 65536) - 32768
    return q


def _clamp_i16(val: int) -> int:
    return max(-32768, min(32767, val))


def _ensure_u8_dt_vec(keys: list[tuple[int, list[float]]], max_dt: int = 128) -> list[tuple[int, list[float]]]:
    """Split any frame gap > 255 into linearly interpolated steps <= max_dt (for uint8 dt streams)."""
    if not keys:
        return []
    keys = sorted(keys, key=lambda x: x[0])
    out: list[tuple[int, list[float]]] = [keys[0]]
    for fr, val in keys[1:]:
        prev_fr, prev_val = out[-1]
        if fr < prev_fr:
            continue
        gap = fr - prev_fr
        if gap <= 255:
            out.append((fr, val))
        else:
            steps = (gap + max_dt - 1) // max_dt
            for s in range(1, steps + 1):
                alpha = s / float(steps)
                nf = prev_fr + int(round(gap * alpha))
                if s == steps:
                    nf = fr
                nv = [prev_val[i] + alpha * (val[i] - prev_val[i]) for i in range(len(val))]
                out.append((nf, nv))
    return out


def _encode_trans16(keys_in: list[tuple[int, list[float]]]) -> tuple[bytes, int, float, tuple[float, float, float]]:
    """Encode 0x0100 delta-accumulated 16-bit translation with zero-drift error diffusion."""
    keys = sorted(keys_in, key=lambda x: x[0])
    if not keys:
        return struct.pack(">hhhH", 0, 0, 0, 0), 1, 0.0, (0.0, 0.0, 0.0)
    # Ensure first key starts at frame 0 (prepend frame 0 hold if needed)
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys

    bx, by, bz = float(keys[0][1][0]), float(keys[0][1][1]), float(keys[0][1][2])
    # Compute max per-step delta to choose optimal scale
    max_d = 0.0
    for k in range(1, len(keys)):
        for a in range(3):
            d = abs(keys[k][1][a] - keys[k - 1][1][a])
            if d > max_d:
                max_d = d

    if max_d < 1e-7:
        # Constant translation: emit keys with 0 deltas and scale=0.0
        buf = bytearray()
        prev_f = 0
        for k, (fr, _) in enumerate(keys):
            dt = 0 if k == 0 else max(0, fr - prev_f)
            buf.extend(struct.pack(">hhhH", 0, 0, 0, min(65535, dt)))
            prev_f = fr
        return bytes(buf), len(keys), 0.0, (bx, by, bz)

    # Use float32 scale with 1-LSB safety margin so error diffusion never saturates int16
    scale = float(struct.unpack(">f", struct.pack(">f", max_d / 32760.0))[0])
    if scale <= 0.0:
        scale = 1e-7

    buf = bytearray()
    acc = [bx, by, bz]
    prev_f = 0
    for k, (fr, pos) in enumerate(keys):
        if k == 0:
            buf.extend(struct.pack(">hhhH", 0, 0, 0, 0))
            prev_f = fr
            continue
        dt = max(0, fr - prev_f)
        # If dt > 65535 (impossible in practice) clamp
        dx = _clamp_i16(int(round((pos[0] - acc[0]) / scale)))
        dy = _clamp_i16(int(round((pos[1] - acc[1]) / scale)))
        dz = _clamp_i16(int(round((pos[2] - acc[2]) / scale)))
        acc[0] += dx * scale
        acc[1] += dy * scale
        acc[2] += dz * scale
        buf.extend(struct.pack(">hhhH", dx, dy, dz, min(65535, dt)))
        prev_f = fr

    return bytes(buf), len(keys), scale, (bx, by, bz)


def _encode_trans8(keys_in: list[tuple[int, list[float]]]) -> tuple[bytes, int, float, tuple[float, float, float]]:
    """Encode 0x8000 delta-accumulated 8-bit translation with zero-drift error diffusion."""
    keys = _ensure_u8_dt_vec(keys_in)
    if not keys:
        return struct.pack(">bbbB", 0, 0, 0, 0), 1, 0.0, (0.0, 0.0, 0.0)
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys

    bx, by, bz = float(keys[0][1][0]), float(keys[0][1][1]), float(keys[0][1][2])
    max_d = 0.0
    for k in range(1, len(keys)):
        for a in range(3):
            d = abs(keys[k][1][a] - keys[k - 1][1][a])
            if d > max_d:
                max_d = d

    if max_d < 1e-7:
        buf = bytearray()
        prev_f = 0
        for k, (fr, _) in enumerate(keys):
            dt = 0 if k == 0 else max(0, fr - prev_f)
            buf.extend(struct.pack(">bbbB", 0, 0, 0, dt))
            prev_f = fr
        return bytes(buf), len(keys), 0.0, (bx, by, bz)

    scale = float(struct.unpack(">f", struct.pack(">f", max_d / 125.0))[0])
    buf = bytearray()
    acc = [bx, by, bz]
    prev_f = 0
    for k, (fr, pos) in enumerate(keys):
        if k == 0:
            buf.extend(struct.pack(">bbbB", 0, 0, 0, 0))
            prev_f = fr
            continue
        dt = max(0, fr - prev_f)
        dx = _clamp_i8(int(round((pos[0] - acc[0]) / scale)))
        dy = _clamp_i8(int(round((pos[1] - acc[1]) / scale)))
        dz = _clamp_i8(int(round((pos[2] - acc[2]) / scale)))
        acc[0] += dx * scale
        acc[1] += dy * scale
        acc[2] += dz * scale
        buf.extend(struct.pack(">bbbB", dx, dy, dz, dt))
        prev_f = fr

    return bytes(buf), len(keys), scale, (bx, by, bz)


def _encode_rot_coarse8(keys_in: list[tuple[int, list[float]]]) -> tuple[bytes, int]:
    keys = _ensure_u8_dt_vec(keys_in)
    if not keys:
        return struct.pack(">bbbB", 0, 0, 0, 0), 1
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys
    buf = bytearray()
    prev_f = 0
    for k, (fr, eul) in enumerate(keys):
        dt = 0 if k == 0 else max(0, fr - prev_f)
        rx = _wrap_i8_angle(eul[0], SCALE_ROT_COARSE)
        ry = _wrap_i8_angle(eul[1], SCALE_ROT_COARSE)
        rz = _wrap_i8_angle(eul[2], SCALE_ROT_COARSE)
        buf.extend(struct.pack(">bbbB", rx, ry, rz, dt))
        prev_f = fr
    return bytes(buf), len(keys)


def _encode_rot_fine5_from_targets(
    keys_in: list[tuple[int, list[float]]],
) -> tuple[bytes, int, bytes, int]:
    """Encode target Euler curves into paired 0x4000 (coarse) + 0x1000 (5-deg fine residual)."""
    keys = _ensure_u8_dt_vec(keys_in)
    if not keys:
        z = struct.pack(">bbbB", 0, 0, 0, 0)
        return z, 1, z, 1
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys

    coarse_buf = bytearray()
    fine_buf = bytearray()
    prev_f = 0
    for k, (fr, eul) in enumerate(keys):
        dt = 0 if k == 0 else max(0, fr - prev_f)
        rx_c = _wrap_i8_angle(eul[0], SCALE_ROT_COARSE)
        ry_c = _wrap_i8_angle(eul[1], SCALE_ROT_COARSE)
        rz_c = _wrap_i8_angle(eul[2], SCALE_ROT_COARSE)
        coarse_buf.extend(struct.pack(">bbbB", rx_c, ry_c, rz_c, dt))

        q_target = euler_zyx_to_quat(eul[0], eul[1], eul[2])
        q_coarse = euler_zyx_to_quat(rx_c * SCALE_ROT_COARSE, ry_c * SCALE_ROT_COARSE, rz_c * SCALE_ROT_COARSE)
        q_delta = quat_mul(quat_conj(q_coarse), q_target)
        if q_delta[3] < 0.0:
            q_delta = (-q_delta[0], -q_delta[1], -q_delta[2], -q_delta[3])
        drx, dry, drz = quat_to_euler_zyx(q_delta)
        fx = _clamp_i8(int(round(drx / SCALE_ROT_FINE_5)))
        fy = _clamp_i8(int(round(dry / SCALE_ROT_FINE_5)))
        fz = _clamp_i8(int(round(drz / SCALE_ROT_FINE_5)))
        fine_buf.extend(struct.pack(">bbbB", fx, fy, fz, dt))
        prev_f = fr

    return bytes(coarse_buf), len(keys), bytes(fine_buf), len(keys)


def _encode_rot_raw_i8(keys_in: list[tuple[int, list[float]]], scale: float) -> tuple[bytes, int]:
    """Encode an explicit residual stream (0x1000 or 0x0010)."""
    keys = _ensure_u8_dt_vec(keys_in)
    if not keys:
        return struct.pack(">bbbB", 0, 0, 0, 0), 1
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys
    buf = bytearray()
    prev_f = 0
    for k, (fr, eul) in enumerate(keys):
        dt = 0 if k == 0 else max(0, fr - prev_f)
        rx = _clamp_i8(int(round(eul[0] / scale)))
        ry = _clamp_i8(int(round(eul[1] / scale)))
        rz = _clamp_i8(int(round(eul[2] / scale)))
        buf.extend(struct.pack(">bbbB", rx, ry, rz, dt))
        prev_f = fr
    return bytes(buf), len(keys)


def _encode_rot_high16(keys_in: list[tuple[int, list[float]]]) -> tuple[bytes, int]:
    keys = sorted(keys_in, key=lambda x: x[0])
    if not keys:
        return struct.pack(">hhhH", 0, 0, 0, 0), 1
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys
    buf = bytearray()
    prev_f = 0
    for k, (fr, eul) in enumerate(keys):
        dt = 0 if k == 0 else max(0, fr - prev_f)
        rx = _wrap_i16_angle(eul[0], SCALE_ROT_HIGH16)
        ry = _wrap_i16_angle(eul[1], SCALE_ROT_HIGH16)
        rz = _wrap_i16_angle(eul[2], SCALE_ROT_HIGH16)
        buf.extend(struct.pack(">hhhH", rx, ry, rz, min(65535, dt)))
        prev_f = fr
    return bytes(buf), len(keys)


def _encode_hinge8(keys_in: list[tuple[int, float]]) -> tuple[bytes, int]:
    vec = _ensure_u8_dt_vec([(fr, [ang]) for fr, ang in keys_in])
    if not vec:
        return struct.pack(">bB", 0, 0), 1
    if vec[0][0] > 0:
        vec = [(0, vec[0][1])] + vec
    buf = bytearray()
    prev_f = 0
    for k, (fr, aval) in enumerate(vec):
        dt = 0 if k == 0 else max(0, fr - prev_f)
        q = _wrap_i8_angle(aval[0], SCALE_ROT_COARSE)
        buf.extend(struct.pack(">bB", q, dt))
        prev_f = fr
    return bytes(buf), len(vec)


def _encode_scale16(keys_in: list[tuple[int, list[float]]]) -> tuple[bytes, int]:
    """Encode 0x0200 scale stream (8B/key: 3*i16 fixed 8.8 + u16 ABSOLUTE frame)."""
    keys = sorted(keys_in, key=lambda x: x[0])
    if not keys:
        return struct.pack(">hhhH", 256, 256, 256, 0), 1
    if keys[0][0] > 0:
        keys = [(0, keys[0][1])] + keys
    buf = bytearray()
    for fr, sc in keys:
        sx = _clamp_i16(int(round(sc[0] * 256.0)))
        sy = _clamp_i16(int(round(sc[1] * 256.0)))
        sz = _clamp_i16(int(round(sc[2] * 256.0)))
        buf.extend(struct.pack(">hhhH", sx, sy, sz, min(65535, max(0, fr))))
    return bytes(buf), len(keys)


def _to_rad(vals: list[float], is_deg: bool) -> list[float]:
    return [math.radians(v) for v in vals] if is_deg else [float(v) for v in vals]


def compile_yanm_from_dict(
    anim_doc: dict[str, Any],
    template_yanm: ParsedYanm | None = None,
) -> bytes:
    """Compile a JSON/dict animation spec into a complete Big-Endian YANM v4 + POF0 (+ YAT2) binary."""
    is_deg = str(anim_doc.get("angle_units", "rad")).lower() in ("deg", "degrees")
    frame_count = int(anim_doc.get("frame_count", 0))
    raw_tracks_spec = list(anim_doc.get("tracks", []))

    # Determine if track 0 timing header is already present
    has_timing_track = False
    if raw_tracks_spec:
        t0 = raw_tracks_spec[0]
        t0_h = int(t0["bone_hash"], 0) if isinstance(t0.get("bone_hash"), str) else t0.get("bone_hash")
        t0_name = t0.get("bone") or t0.get("bone_name", "")
        if t0_h in (0x1E796CF7, yanm_bone_hash("base")) or t0_name in ("base", "<clip_timing>"):
            has_timing_track = True

    # Auto-infer frame_count if omitted
    if frame_count <= 0:
        for t in raw_tracks_spec:
            for kname in ("rotation", "translation", "scale"):
                for kv in t.get(kname, []):
                    frame_count = max(frame_count, int(kv["frame"]))
            if "hinge" in t:
                for kv in t["hinge"].get("keys", []):
                    frame_count = max(frame_count, int(kv["frame"]))
            for cdata in t.get("channels", {}).values():
                if isinstance(cdata, dict):
                    for kv in cdata.get("keys", []):
                        frame_count = max(frame_count, int(kv["frame"]))

    # Prepend synthetic timing Track 0 if missing
    if not has_timing_track:
        if template_yanm is not None and template_yanm.tracks:
            t0_hash = template_yanm.tracks[0].bone_hash
        else:
            t0_hash = yanm_bone_hash("base")
        raw_tracks_spec.insert(
            0,
            {
                "bone_hash": t0_hash,
                "channels": {
                    "rot_coarse8": {
                        "keys": [
                            {"frame": 0, "euler": [0.0, 0.0, 0.0]},
                            {"frame": frame_count, "euler": [0.0, 0.0, 0.0]},
                        ]
                    }
                },
            },
        )

    # Encode each track's channel payloads into intermediate structures
    encoded_tracks: list[tuple[int, int, list[tuple[int, bytes, dict[str, Any]]]]] = []
    # Each item: (flags, bone_hash, [(bit, stream_bytes, meta_dict), ...])

    for tspec in raw_tracks_spec:
        if "bone_hash" in tspec and tspec["bone_hash"] is not None:
            bh = int(tspec["bone_hash"], 0) if isinstance(tspec["bone_hash"], str) else int(tspec["bone_hash"])
        else:
            bname = tspec.get("bone") or tspec.get("bone_name")
            if not bname:
                raise ValueError("Each track must specify 'bone' (or 'bone_name') or 'bone_hash'")
            bh = yanm_bone_hash(bname)

        channels_in: dict[str, Any] = dict(tspec.get("channels", {}))

        # Support high-level Blender/JSON shorthand keys: rotation, translation, scale, hinge!
        if "rotation" in tspec and tspec["rotation"]:
            prec = str(tspec.get("precision", anim_doc.get("default_rotation_precision", "fine"))).lower()
            rkeys = [(int(k["frame"]), _to_rad(k["euler"], is_deg)) for k in tspec["rotation"]]
            if prec == "high16":
                channels_in["rot_high16"] = {"_tuples": rkeys}
            elif prec == "coarse":
                channels_in["rot_coarse8"] = {"_tuples": rkeys}
            else:
                channels_in["_rot_fine_pair"] = {"_tuples": rkeys}

        if "hinge" in tspec and tspec["hinge"]:
            hd = tspec["hinge"]
            axis = int(hd.get("axis", 1))
            hkeys = [
                (int(k["frame"]), math.radians(float(k["angle"])) if is_deg else float(k["angle"]))
                for k in hd["keys"]
            ]
            channels_in["hinge8"] = {"axis": axis, "_tuples": hkeys}

        if "translation" in tspec and tspec["translation"]:
            tkeys = [(int(k["frame"]), [float(v) for v in k["pos"]]) for k in tspec["translation"]]
            tprec = str(tspec.get("translation_precision", "16")).lower()
            if tprec == "8":
                channels_in["trans8"] = {"_tuples": tkeys}
            else:
                channels_in["trans16"] = {"_tuples": tkeys}

        if "scale" in tspec and tspec["scale"]:
            skeys = [(int(k["frame"]), [float(v) for v in k["scale"]]) for k in tspec["scale"]]
            channels_in["scale16"] = {"_tuples": skeys}

        # Build channel payloads in strict EBOOT MSB->LSB order
        fl = 0
        ch_list: list[tuple[int, bytes, dict[str, Any]]] = []

        if "trans8" in channels_in:
            td = channels_in["trans8"]
            tkeys = td["_tuples"] if "_tuples" in td else [(int(k["frame"]), [float(v) for v in k["pos"]]) for k in td["keys"]]
            sbytes, cnt, sc, base_xyz = _encode_trans8(tkeys)
            fl |= 0x8000
            ch_list.append((0x8000, sbytes, {"cnt": cnt, "scale": sc, "base": base_xyz}))

        if "_rot_fine_pair" in channels_in:
            rkeys = channels_in["_rot_fine_pair"]["_tuples"]
            cb, cc, fb, fc = _encode_rot_fine5_from_targets(rkeys)
            fl |= 0x4000 | 0x1000
            ch_list.append((0x4000, cb, {"cnt": cc}))
            ch_list.append((0x1000, fb, {"cnt": fc}))
        else:
            if "rot_coarse8" in channels_in:
                rd = channels_in["rot_coarse8"]
                rkeys = rd["_tuples"] if "_tuples" in rd else [(int(k["frame"]), _to_rad(k["euler"], is_deg)) for k in rd["keys"]]
                sbytes, cnt = _encode_rot_coarse8(rkeys)
                fl |= 0x4000
                ch_list.append((0x4000, sbytes, {"cnt": cnt}))

            if "rot_high16" in channels_in:
                rd = channels_in["rot_high16"]
                rkeys = rd["_tuples"] if "_tuples" in rd else [(int(k["frame"]), _to_rad(k["euler"], is_deg)) for k in rd["keys"]]
                sbytes, cnt = _encode_rot_high16(rkeys)
                fl |= 0x2000
                ch_list.append((0x2000, sbytes, {"cnt": cnt}))

            if "rot_fine5" in channels_in:
                rd = channels_in["rot_fine5"]
                rkeys = rd["_tuples"] if "_tuples" in rd else [(int(k["frame"]), _to_rad(k["euler"], is_deg)) for k in rd["keys"]]
                sbytes, cnt = _encode_rot_raw_i8(rkeys, SCALE_ROT_FINE_5)
                fl |= 0x1000
                ch_list.append((0x1000, sbytes, {"cnt": cnt}))

        if "hinge8" in channels_in:
            hd = channels_in["hinge8"]
            axis = int(hd.get("axis", 1))
            if "_tuples" in hd:
                hkeys = hd["_tuples"]
            else:
                hkeys = [
                    (int(k["frame"]), math.radians(float(k["angle"])) if is_deg else float(k["angle"]))
                    for k in hd["keys"]
                ]
            sbytes, cnt = _encode_hinge8(hkeys)
            fl |= 0x0800
            ch_list.append((0x0800, sbytes, {"cnt": cnt, "axis": axis}))

        if "scale16" in channels_in:
            sd = channels_in["scale16"]
            skeys = sd["_tuples"] if "_tuples" in sd else [(int(k["frame"]), [float(v) for v in k["scale"]]) for k in sd["keys"]]
            sbytes, cnt = _encode_scale16(skeys)
            fl |= 0x0200
            ch_list.append((0x0200, sbytes, {"cnt": cnt}))

        if "trans16" in channels_in:
            td = channels_in["trans16"]
            tkeys = td["_tuples"] if "_tuples" in td else [(int(k["frame"]), [float(v) for v in k["pos"]]) for k in td["keys"]]
            sbytes, cnt, sc, base_xyz = _encode_trans16(tkeys)
            fl |= 0x0100
            ch_list.append((0x0100, sbytes, {"cnt": cnt, "scale": sc, "base": base_xyz}))

        if "rot_fine2" in channels_in:
            rd = channels_in["rot_fine2"]
            rkeys = rd["_tuples"] if "_tuples" in rd else [(int(k["frame"]), _to_rad(k["euler"], is_deg)) for k in rd["keys"]]
            sbytes, cnt = _encode_rot_raw_i8(rkeys, SCALE_ROT_FINE_2)
            fl |= 0x0010
            ch_list.append((0x0010, sbytes, {"cnt": cnt}))

        if "aux_0002" in channels_in:
            ad = channels_in["aux_0002"]
            raw_b = bytes.fromhex(ad["raw_hex"])
            fl |= 0x0002
            ch_list.append(
                (
                    0x0002,
                    raw_b,
                    {
                        "cnt": int(ad["count"]),
                        "inner_pof_rel": list(ad.get("inner_pof_rel", [])),
                        "orig_ptr": int(ad.get("orig_ptr", 0)),
                    },
                )
            )

        if "comp_rot0001" in channels_in:
            cd = channels_in["comp_rot0001"]
            raw_b = bytes.fromhex(cd["raw_hex"])
            fl |= 0x0001
            ch_list.append(
                (0x0001, raw_b, {"hdr_u16": int(cd["hdr_u16"]), "cnt": int(cd["count"])})
            )

        encoded_tracks.append((fl, bh, ch_list))

    # Compute exact descriptor table size (relative to YANM + 8!)
    # Header inside body (rel 0..7): [ver=4, hflags=0, ntracks(u16)], [header_base=8 (u32, in POF0 at 0x04)]
    ntracks = len(encoded_tracks)
    body = bytearray()
    body.extend(struct.pack(">BBHI", 4, 0, ntracks, 8))
    pof_ptrs: list[int] = [0x04]

    # Pre-reserve track descriptor table
    desc_offsets: list[int] = []
    for fl, bh, ch_list in encoded_tracks:
        desc_offsets.append(len(body))
        desc_sz = 8 + sum(24 if bit in (0x8000, 0x0100) else 8 for bit, _, _ in ch_list)
        body.extend(struct.pack(">HHI", fl, desc_sz, bh))
        body.extend(b"\x00" * (desc_sz - 8))

    # Emit keyframe stream payloads (4-byte aligned) and patch descriptor pointers + POF0!
    for ti, (fl, bh, ch_list) in enumerate(encoded_tracks):
        cpos = desc_offsets[ti] + 8
        for bit, sbytes, meta in ch_list:
            while len(body) % 4 != 0:
                body.append(0)
            stream_ptr = len(body)  # Relative to YANM + 8!

            if bit == 0x0002 and meta.get("inner_pof_rel"):
                # Rebase internal pointers inside aux_0002 block relative to new stream_ptr
                raw_m = bytearray(sbytes)
                orig_ptr = meta["orig_ptr"]
                delta_ptr = stream_ptr - orig_ptr
                for rel_p in meta["inner_pof_rel"]:
                    old_v = struct.unpack_from(">I", raw_m, rel_p)[0]
                    struct.pack_into(">I", raw_m, rel_p, old_v + delta_ptr)
                    pof_ptrs.append(stream_ptr + rel_p)
                body.extend(raw_m)
            else:
                body.extend(sbytes)

            if bit in (0x8000, 0x0100):
                bx, by, bz = meta["base"]
                struct.pack_into(">II4f", body, cpos, stream_ptr, meta["cnt"], meta["scale"], bx, by, bz)
                pof_ptrs.append(cpos)
                cpos += 24
            elif bit == 0x0800:
                struct.pack_into(">IHH", body, cpos, stream_ptr, meta["cnt"], meta["axis"])
                pof_ptrs.append(cpos)
                cpos += 8
            elif bit == 0x0001:
                struct.pack_into(">HHI", body, cpos, meta["hdr_u16"], meta["cnt"], stream_ptr)
                pof_ptrs.append(cpos + 4)
                cpos += 8
            else:
                struct.pack_into(">II", body, cpos, stream_ptr, meta["cnt"])
                pof_ptrs.append(cpos)
                cpos += 8

    # 4-byte align YANM body
    while len(body) % 4 != 0:
        body.append(0)

    body_size = len(body)
    yanm_chunk = b"YANM" + struct.pack(">I", body_size) + bytes(body)
    pof0_chunk = encode_pof0(pof_ptrs)

    # Emit optional YAT2 (from JSON or copied/rescaled from template)
    yat2_chunk = b""
    if "yat2" in anim_doc and anim_doc["yat2"] is not None:
        yd = anim_doc["yat2"]
        yblk = Yat2Block(
            version=int(yd.get("version", 1)),
            events=[
                Yat2Event(
                    frame=int(ev["frame"]),
                    commands=[
                        Yat2Command(
                            cmd_id=int(c["cmd_id"]),
                            size=int(c.get("size", 4 + len(bytes.fromhex(c.get("payload_hex", ""))))),
                            cmd_type=int(c["cmd_type"]),
                            payload_hex=str(c.get("payload_hex", "")),
                        )
                        for c in ev["commands"]
                    ],
                )
                for ev in yd.get("events", [])
            ],
        )
        yat2_chunk = encode_yat2(yblk)
    elif template_yanm is not None and template_yanm.yat2 is not None:
        rescaled = rescale_yat2(template_yanm.yat2, template_yanm.frame_count, frame_count)
        yat2_chunk = encode_yat2(rescaled)

    return yanm_chunk + pof0_chunk + yat2_chunk


# ---------------------------------------------------------------------------
# Serialization to JSON (for `inspect --dump-json` & Round-Trip)
# ---------------------------------------------------------------------------


def parsed_yanm_to_dict(y: ParsedYanm) -> dict[str, Any]:
    out: dict[str, Any] = {
        "version": y.version,
        "hdr_flags": y.hdr_flags,
        "frame_count": y.frame_count,
        "fps": y.fps,
        "duration_sec": round(y.frame_count / y.fps, 4),
        "angle_units": "rad",
        "pof0_count": len(y.pof0_offsets),
        "pof0_valid": y.pof0_valid,
        "tracks": [],
    }
    for trk in y.tracks:
        # Strip debug 'raw' arrays from JSON export so re-encoding tests true numeric encoding!
        clean_ch: dict[str, Any] = {}
        for cname, cval in trk.channels.items():
            if isinstance(cval, dict) and "keys" in cval:
                c_copy = {k: v for k, v in cval.items() if k != "keys"}
                c_copy["keys"] = [{k: v for k, v in kv.items() if k != "raw"} for kv in cval["keys"]]
                clean_ch[cname] = c_copy
            else:
                clean_ch[cname] = cval
        out["tracks"].append(
            {
                "index": trk.index,
                "bone_name": trk.bone_name,
                "bone_hash": f"0x{trk.bone_hash:08X}",
                "flags": f"0x{trk.flags:04X}",
                "channel_types": flags_to_str(trk.flags),
                "channels": clean_ch,
            }
        )
    if y.yat2 is not None:
        out["yat2"] = {
            "version": y.yat2.version,
            "events": [
                {
                    "frame": ev.frame,
                    "commands": [
                        {
                            "cmd_id": c.cmd_id,
                            "size": c.size,
                            "cmd_type": c.cmd_type,
                            "payload_hex": c.payload_hex,
                        }
                        for c in ev.commands
                    ],
                }
                for ev in y.yat2.events
            ],
        }
    return out


# ---------------------------------------------------------------------------
# CLI Commands: inspect, build, verify, selftest
# ---------------------------------------------------------------------------


def load_input_clips(path: str) -> tuple[MotContainer | None, list[tuple[str, bytes]]]:
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:4] == b"segs":
        raw = segs_decompress(raw)
    if raw[:4] == b"YANM":
        return None, [(os.path.basename(path), raw)]
    if is_mot_container(raw):
        cont = parse_mot_container(raw)
        return cont, [(f"sub[{s.index}:{s.name}]", s.data) for s in cont.sub_clips]
    raise ValueError(f"{path}: unrecognized animation format (magic={raw[:4]!r})")


def cmd_inspect(args: argparse.Namespace) -> None:
    bone_map = build_bone_hash_map(args.jboy)
    cont, clips = load_input_clips(args.yanm_file)

    if cont is not None:
        print(
            f"=== YukeMotContainer: {args.yanm_file} ===\n"
            f"  anim_id={cont.anim_id!r} tbl_sz=0x{cont.table_size:X} dat_sz=0x{cont.data_size:X} "
            f"dat_off=0x{cont.data_offset:X} sub_clips={len(cont.sub_clips)}"
        )
        for s in cont.sub_clips:
            print(f"    sub[{s.index}] type=0x{s.clip_type:02X} name={s.name!r} off=0x{cont.data_offset+s.rel_offset:X} size=0x{s.byte_size:X} ({s.byte_size}B)")

    indices = list(range(len(clips))) if args.all_subclips else [args.subclip]
    dumped = None
    for idx in indices:
        lbl, clip_bytes = clips[idx]
        y = parse_yanm_clip(clip_bytes, bone_map)
        dur = y.frame_count / y.fps
        print(f"\n=== YANM v{y.version}: {lbl} ===")
        print(
            f"  Header     : body_size=0x{y.body_size:X} hdr_flags=0x{y.hdr_flags:02X} "
            f"tracks={y.track_count} header_base={y.header_base}"
        )
        print(f"  Timing     : frames={y.frame_count} fps={y.fps:.1f} duration={dur:.3f}s")
        print(f"  POF0       : ptrs={len(y.pof0_offsets)} valid={y.pof0_valid}")
        if y.tracks:
            print("  Bone Tracks:")
            for trk in y.tracks:
                ch_summary = []
                for cn, cv in trk.channels.items():
                    if cn in ("rot_coarse8", "rot_high16", "rot_fine5", "rot_fine2"):
                        ch_summary.append(f"{cn}({len(cv['keys'])}k)")
                    elif cn == "hinge8":
                        angs = [math.degrees(k["angle"]) for k in cv["keys"]]
                        ch_summary.append(f"hinge8[ax={cv['axis']}]({len(angs)}k, {min(angs):.1f}..{max(angs):.1f}deg)")
                    elif cn in ("trans16", "trans8"):
                        p0 = cv["keys"][0]["pos"]
                        p1 = cv["keys"][-1]["pos"]
                        ch_summary.append(
                            f"{cn}({len(cv['keys'])}k, ({p0[0]:.1f},{p0[1]:.1f},{p0[2]:.1f})->({p1[0]:.1f},{p1[1]:.1f},{p1[2]:.1f}))"
                        )
                    elif cn == "scale16":
                        ch_summary.append(f"scale16({len(cv['keys'])}k)")
                    else:
                        ch_summary.append(f"{cn}(cnt={cv.get('count', '?')})")
                print(
                    f"    [{trk.index:2d}] fl=0x{trk.flags:04X} ({flags_to_str(trk.flags):<24s}) "
                    f"h=0x{trk.bone_hash:08X} {trk.bone_name:<18s} | {', '.join(ch_summary)}"
                )
        if y.yat2 is not None:
            print(f"  YAT2 Events: version={y.yat2.version} event_frames={len(y.yat2.events)}")
            for ev in y.yat2.events:
                c_str = ", ".join(f"(id=0x{c.cmd_id:04X} sz={c.size} t={c.cmd_type} {c.payload_hex})" for c in ev.commands)
                print(f"    f={ev.frame:4d}: {c_str}")
        else:
            print("  YAT2 Events: none")
        if dumped is None:
            dumped = parsed_yanm_to_dict(y)

    if args.dump_json and dumped is not None:
        with open(args.dump_json, "w", encoding="utf-8") as f:
            json.dump(dumped, f, indent=2)
        print(f"\nDumped decoded animation JSON -> {args.dump_json}")


def cmd_build(args: argparse.Namespace) -> None:
    with open(args.json_anim, "r", encoding="utf-8") as f:
        anim_doc = json.load(f)

    template_cont: MotContainer | None = None
    template_yanm: ParsedYanm | None = None
    tpl_arg = args.template_yanm
    if tpl_arg and tpl_arg.lower() not in ("none", "-"):
        template_cont, clips = load_input_clips(tpl_arg)
        _, clip_bytes = clips[args.subclip]
        template_yanm = parse_yanm_clip(clip_bytes)

    compiled_clip = compile_yanm_from_dict(anim_doc, template_yanm=template_yanm)
    # Self-verify compiled clip immediately before writing!
    verified = parse_yanm_clip(compiled_clip)
    if not verified.pof0_valid:
        raise AssertionError("Compiled YANM failed POF0 self-verification!")

    if args.wrap_container:
        if template_cont is not None:
            subs = [
                (s.clip_type, s.name, compiled_clip if s.index == args.subclip else s.data)
                for s in template_cont.sub_clips
            ]
            out_bytes = build_mot_container(subs, raw_table_prefix=template_cont.raw_table_prefix)
        else:
            out_bytes = build_mot_container([(0xFF, "00000000", compiled_clip)], anim_id=anim_doc.get("anim_id", "custom_anim"))
    else:
        out_bytes = compiled_clip

    os.makedirs(os.path.dirname(os.path.abspath(args.out_yanm)), exist_ok=True)
    with open(args.out_yanm, "wb") as f:
        f.write(out_bytes)

    print(
        json.dumps(
            {
                "out_path": args.out_yanm,
                "byte_size": len(out_bytes),
                "wrapped_container": bool(args.wrap_container),
                "frame_count": verified.frame_count,
                "fps": verified.fps,
                "tracks": verified.track_count,
                "pof0_ptrs": len(verified.pof0_offsets),
                "pof0_valid": verified.pof0_valid,
                "yat2_events": len(verified.yat2.events) if verified.yat2 else 0,
            },
            indent=2,
        )
    )


def cmd_verify(args: argparse.Namespace) -> None:
    _, clips = load_input_clips(args.yanm_file)
    lbl, clip_bytes = clips[args.subclip]
    y = parse_yanm_clip(clip_bytes)
    if not y.pof0_valid:
        raise AssertionError(f"{lbl}: POF0 verification FAILED")
    print(
        json.dumps(
            {
                "clip": lbl,
                "version": y.version,
                "frame_count": y.frame_count,
                "fps": y.fps,
                "tracks": y.track_count,
                "pof0_ptrs": len(y.pof0_offsets),
                "pof0_valid": y.pof0_valid,
                "yat2_events": len(y.yat2.events) if y.yat2 else 0,
            },
            indent=2,
        )
    )


# ---------------------------------------------------------------------------
# Mandatory Round-Trip & Synthetic Custom Animation Self-Test
# ---------------------------------------------------------------------------


def _verify_yanm_roundtrip(label: str, orig_clip: bytes) -> None:
    y1 = parse_yanm_clip(orig_clip)
    assert y1.pof0_valid, f"{label}: original POF0 invalid"
    doc = parsed_yanm_to_dict(y1)
    rebuilt = compile_yanm_from_dict(doc, template_yanm=y1)
    y2 = parse_yanm_clip(rebuilt)

    assert y2.pof0_valid, f"{label}: rebuilt POF0 INVALID!"
    assert y2.version == 4, f"{label}: bad version {y2.version}"
    assert y2.frame_count == y1.frame_count, f"{label}: frame_count {y2.frame_count} != {y1.frame_count}"
    assert y2.track_count == y1.track_count, f"{label}: track_count {y2.track_count} != {y1.track_count}"
    assert [t.bone_hash for t in y2.tracks] == [t.bone_hash for t in y1.tracks], f"{label}: bone hashes mismatch"
    assert [t.flags for t in y2.tracks] == [t.flags for t in y1.tracks], f"{label}: track flags mismatch"

    # Compare rotation & translation curves at every sampled frame!
    sample_step = max(1, y1.frame_count // 60)
    sample_frames = sorted(set(list(range(0, y1.frame_count + 1, sample_step)) + [y1.frame_count]))
    max_rot_err_deg = 0.0
    max_pos_err_cm = 0.0
    for t1, t2 in zip(y1.tracks, y2.tracks):
        for fr in sample_frames:
            q1 = eval_track_rotation_quat(t1, float(fr))
            q2 = eval_track_rotation_quat(t2, float(fr))
            if q1 is not None and q2 is not None:
                err = quat_angle_deg(q1, q2)
                if err > max_rot_err_deg:
                    max_rot_err_deg = err
            p1 = eval_track_translation(t1, float(fr))
            p2 = eval_track_translation(t2, float(fr))
            if p1 is not None and p2 is not None:
                perr = math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2 + (p1[2] - p2[2]) ** 2)
                if perr > max_pos_err_cm:
                    max_pos_err_cm = perr

    assert max_rot_err_deg < 0.05, f"{label}: rotation curve drift {max_rot_err_deg:.4f} deg"
    assert max_pos_err_cm < 0.05, f"{label}: translation curve drift {max_pos_err_cm:.4f} cm"

    # Verify YAT2 integrity
    if y1.yat2 is not None:
        assert y2.yat2 is not None, f"{label}: missing YAT2 after round-trip"
        assert encode_yat2(y2.yat2) == encode_yat2(y1.yat2), f"{label}: YAT2 byte mismatch!"
        yat_str = f"YAT2={len(y2.yat2.events)}ev (exact)"
    else:
        assert y2.yat2 is None
        yat_str = "YAT2=none"

    print(
        f"  [PASS] {label:32s}: frames={y2.frame_count:4d} tracks={y2.track_count:2d} "
        f"POF0={len(y2.pof0_offsets):3d} (valid) max_rot_err={max_rot_err_deg:.4f}deg "
        f"max_pos_err={max_pos_err_cm:.4f}cm {yat_str}"
    )


def run_selftest() -> None:
    base = os.environ.get("WWE_GAMEPLAY_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mods", "_research", "gameplay"))
    print("=== 1. Real Retail YANM v4 Decode -> Re-Encode -> Decode Round-Trip Tests ===")
    for fn, sub_idx, lbl in [
        ("sample_mot_mid0_A410.bin", 0, "BigBoot3 mid0 (00000000)"),
        ("sample_mot_mid1_A410_dec.bin", 0, "BigBoot3 mid1 (00000000)"),
        ("ent100_evz_0000.bin", 0, "Ent100 EVZ0 sub0 (Intro 240f)"),
        ("ent100_evz_0000.bin", 1, "Ent100 EVZ0 sub1 (Stage 1090f)"),
        ("ent100_evz_000C.bin", 0, "Ent100 EVZ0C (Camera/Prop)"),
        ("ch100_006E.yanm", 0, "ch100 0x006E (33 Facial)"),
    ]:
        _, clips = load_input_clips(os.path.join(base, fn))
        _verify_yanm_roundtrip(lbl, clips[sub_idx][1])

    print("\n=== 2. Custom 60 FPS Blender/JSON Animation Build & Accuracy Test ===")
    # Author a synthetic 120-frame (2.0s @ 60 FPS) custom swagger/taunt animation
    # using root motion (Bip 0x5100), 3-DOF Euler (0x5000), and 1-DOF knee/elbow hinges (0x0800),
    # copying & rescaling YAT2 from BigBoot3 mid1 (86f -> 120f)!
    _, bb_clips = load_input_clips(os.path.join(base, "sample_mot_mid1_A410_dec.bin"))
    tpl = parse_yanm_clip(bb_clips[0][1])

    frames = list(range(0, 121, 10))
    custom_anim = {
        "anim_id": "cj_custom_taunt_test",
        "frame_count": 120,
        "fps": 60,
        "angle_units": "deg",
        "tracks": [
            {
                "bone": "Bip",
                "precision": "fine",
                "translation": [
                    {"frame": f, "pos": [15.0 * math.sin(f * math.pi / 60.0), 96.5 + 4.0 * math.cos(f * math.pi / 30.0), -1.5 * f]}
                    for f in frames
                ],
                "rotation": [
                    {"frame": f, "euler": [3.0 * math.sin(f * math.pi / 60.0), 90.0 + 18.0 * math.sin(f * math.pi / 120.0), -2.0]}
                    for f in frames
                ],
            },
            {
                "bone": "Bip Spine1",
                "precision": "fine",
                "rotation": [
                    {"frame": f, "euler": [12.5 * math.sin(f * math.pi / 40.0), -8.3, 4.7 * math.cos(f * math.pi / 60.0)]}
                    for f in frames
                ],
            },
            {
                "bone": "Bip L Forearm",
                "hinge": {
                    "axis": 1,
                    "keys": [{"frame": f, "angle": 45.0 + 35.0 * math.sin(f * math.pi / 60.0)} for f in frames],
                },
            },
            {
                "bone": "Bip R Calf",
                "hinge": {
                    "axis": 1,
                    "keys": [{"frame": f, "angle": 20.0 + 25.0 * math.sin(f * math.pi / 40.0)} for f in frames],
                },
            },
        ],
    }

    compiled = compile_yanm_from_dict(custom_anim, template_yanm=tpl)
    dec = parse_yanm_clip(compiled)
    assert dec.pof0_valid, "Custom compiled YANM POF0 invalid!"
    assert dec.frame_count == 120, f"Expected 120 frames, got {dec.frame_count}"
    assert dec.track_count == 5, f"Expected 5 tracks (timing + 4 bones), got {dec.track_count}"
    assert dec.yat2 is not None and dec.yat2.events[0].frame == 0 and dec.yat2.events[-1].frame in (119, 120)

    # Verify accuracy of Bip root motion (0x5100), Spine1 fine rot (0x5000), and Forearm hinge (0x0800)
    t_bip = dec.tracks[1]
    assert t_bip.bone_name == "Bip" and t_bip.flags == 0x5100
    max_bip_pos_err = 0.0
    max_bip_rot_err = 0.0
    for f in frames:
        exp_p = (15.0 * math.sin(f * math.pi / 60.0), 96.5 + 4.0 * math.cos(f * math.pi / 30.0), -1.5 * f)
        got_p = eval_track_translation(t_bip, float(f))
        assert got_p is not None
        max_bip_pos_err = max(max_bip_pos_err, math.dist(exp_p, got_p))
        exp_q = euler_zyx_to_quat(
            math.radians(3.0 * math.sin(f * math.pi / 60.0)),
            math.radians(90.0 + 18.0 * math.sin(f * math.pi / 120.0)),
            math.radians(-2.0),
        )
        got_q = eval_track_rotation_quat(t_bip, float(f))
        assert got_q is not None
        max_bip_rot_err = max(max_bip_rot_err, quat_angle_deg(exp_q, got_q))

    t_arm = dec.tracks[3]
    assert t_arm.bone_name == "Bip L Forearm" and t_arm.flags == 0x0800
    max_hinge_err = 0.0
    for f in frames:
        exp_a = math.radians(45.0 + 35.0 * math.sin(f * math.pi / 60.0))
        got_q = eval_track_rotation_quat(t_arm, float(f))
        assert got_q is not None
        max_hinge_err = max(max_hinge_err, quat_angle_deg(axis_angle_to_quat(1, exp_a), got_q))

    assert max_bip_pos_err < 0.01, f"Bip pos error {max_bip_pos_err}"
    assert max_bip_rot_err < 0.06, f"Bip rot error {max_bip_rot_err}"
    assert max_hinge_err < 0.75, f"Hinge 8-bit error {max_hinge_err}"

    # Also test container wrapping round-trip!
    wrapped = build_mot_container([(0xFF, "00000000", compiled)], anim_id="cj_custom_taunt_test")
    assert is_mot_container(wrapped)
    c_parsed = parse_mot_container(wrapped)
    y_in_cont = parse_yanm_clip(c_parsed.sub_clips[0].data)
    assert y_in_cont.pof0_valid and y_in_cont.frame_count == 120

    print(
        f"  [PASS] Custom 120f anim: tracks={dec.track_count} POF0={len(dec.pof0_offsets)} (valid) "
        f"Bip_pos_err={max_bip_pos_err:.5f}cm Bip_5100_rot_err={max_bip_rot_err:.4f}deg "
        f"Forearm_0800_hinge_err={max_hinge_err:.3f}deg YAT2={len(dec.yat2.events)}ev (rescaled 86f->120f) "
        f"container={len(wrapped)}B"
    )
    print("\nALL YANM v4 SELF-TESTS PASSED!")


def main() -> None:
    ap = argparse.ArgumentParser(description="WWE 2K14 PS3 YANM v4 + POF0 + YAT2 inspector & compiler")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect YANM v4 file or YukeMotContainer")
    p_ins.add_argument("yanm_file")
    p_ins.add_argument("--subclip", type=int, default=0, help="Sub-clip index for containers (default 0)")
    p_ins.add_argument("--all-subclips", action="store_true", help="Inspect all sub-clips in a container")
    p_ins.add_argument("--jboy", help="Optional JBOY file to load extra bone names")
    p_ins.add_argument("--dump-json", help="Export decoded animation curves + YAT2 to JSON")
    p_ins.add_argument("--verbose", action="store_true")

    p_bld = sub.add_parser("build", help="Compile Blender/JSON animation into PS3 YANM v4 + POF0 (+ YAT2)")
    p_bld.add_argument("json_anim")
    p_bld.add_argument("template_yanm", help="Template YANM/container path or 'none'")
    p_bld.add_argument("out_yanm")
    p_bld.add_argument("--subclip", type=int, default=0, help="Template sub-clip index (default 0)")
    p_bld.add_argument("--wrap-container", action="store_true", help="Wrap output inside YukeMotContainer")

    p_ver = sub.add_parser("verify", help="Verify YANM v4 + POF0 + YAT2 validity")
    p_ver.add_argument("yanm_file")
    p_ver.add_argument("--subclip", type=int, default=0)

    sub.add_parser("selftest", help="Run mandatory round-trip & custom-build verification tests")

    args = ap.parse_args()
    if args.cmd == "inspect":
        cmd_inspect(args)
    elif args.cmd == "build":
        cmd_build(args)
    elif args.cmd == "verify":
        cmd_verify(args)
    elif args.cmd == "selftest":
        run_selftest()


if __name__ == "__main__":
    main()
