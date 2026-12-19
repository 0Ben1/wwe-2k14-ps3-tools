#!/usr/bin/env python3
"""Verified GTA San Andreas RenderWare ANP3 (.IFP) animation parser & catalog generator.

ANP3 binary specification (verified against retail PS2 GTA-San-USA.iso):
- File header (36 bytes, Little-Endian):
    +0x00: char[4]  magic = "ANP3"
    +0x04: u32      body_size (file_size - 8)
    +0x08: char[24] internal_name (null-padded)
    +0x20: u32      num_anims
- Per animation (36-byte header + bone tracks):
    +0x00: char[24] anim_name (null-padded)
    +0x18: u32      num_objects (bone tracks)
    +0x1C: u32      frame_data_size (bytes)
    +0x20: u32      unk_flags (usually 1)
- Per bone object (36-byte header + nframes * stride):
    +0x00: char[24] bone_name (null-padded, e.g. "Bip01 Pelvis", "Bip01 L Thigh")
    +0x18: u32      frame_type:
                      3 = Rotation-only  (10 B/key: 4*i16 quat / 4096.0, i16 time_60hz)
                      4 = Rot + Trans    (16 B/key: 4*i16 quat / 4096.0, i16 time_60hz, 3*i16 pos / 1024.0)
    +0x1C: u32      num_frames
    +0x20: i32      bone_id (RenderWare HAnim bone ID: 0=Root, 1=Pelvis, 2=Spine, 3=Spine1, 4=Neck, 5=Head, ...)

Note on ANP3 time ticks:
  `time_60hz` is stored in integer ticks of 1/60 s (so `duration_sec = max_time / 60.0`;
  keys are typically authored at 30 Hz step `dt = 2` ticks, or 60 Hz step `dt = 1` tick!).
"""

from __future__ import annotations

import glob
import math
import os
import struct
from dataclasses import dataclass, field
from typing import Any

# Canonical GTA SA RenderWare Ped HAnim Bone ID -> Human Name
GTASA_BONE_ID_NAMES: dict[int, str] = {
    0: "Root",
    1: "Pelvis",
    2: "Spine",
    3: "Spine1",
    4: "Neck",
    5: "Head",
    6: "L Brow",
    7: "R Brow",
    8: "Jaw",
    21: "Bip01 R Clavicle",
    22: "Bip01 R UpperArm",
    23: "Bip01 R Forearm",
    24: "Bip01 R Hand",
    25: "Bip01 R Finger",
    26: "Bip01 R Finger01",
    31: "Bip01 L Clavicle",
    32: "Bip01 L UpperArm",
    33: "Bip01 L Forearm",
    34: "Bip01 L Hand",
    35: "Bip01 L Finger",
    36: "Bip01 L Finger01",
    41: "Bip01 L Thigh",
    42: "Bip01 L Calf",
    43: "Bip01 L Foot",
    44: "Bip01 L Toe0",
    51: "Bip01 R Thigh",
    52: "Bip01 R Calf",
    53: "Bip01 R Foot",
    54: "Bip01 R Toe0",
    201: "Belly",
    301: "R Breast",
    302: "L Breast",
}


@dataclass
class Anp3Keyframe:
    time_ticks: int  # 1/60 s ticks
    quat: tuple[float, float, float, float]  # (x, y, z, w) normalized
    pos: tuple[float, float, float] | None = None  # (x, y, z) meters (ftype == 4)


@dataclass
class Anp3BoneTrack:
    bone_name: str
    frame_type: int
    bone_id: int
    keyframes: list[Anp3Keyframe] = field(default_factory=list)


@dataclass
class Anp3Anim:
    name: str
    max_ticks: int
    duration_sec: float
    tracks: list[Anp3BoneTrack]
    bones_by_id: dict[int, Anp3BoneTrack]


@dataclass
class Anp3File:
    internal_name: str
    source_path: str
    anims: dict[str, Anp3Anim]  # lowercase anim name -> Anp3Anim


def _norm_quat(qx: float, qy: float, qz: float, qw: float) -> tuple[float, float, float, float]:
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    if n < 1e-8:
        return (0.0, 0.0, 0.0, 1.0)
    return (qx / n, qy / n, qz / n, qw / n)


def parse_anp3_bytes(buf: bytes, source_path: str = "<memory>") -> Anp3File:
    if len(buf) < 36:
        raise ValueError(f"{source_path}: truncated ANP3 header ({len(buf)}B)")
    magic, _body_sz = struct.unpack_from("<4sI", buf, 0)
    if magic != b"ANP3":
        raise ValueError(f"{source_path}: expected ANP3, got {magic!r}")
    internal_name = buf[8:32].split(b"\x00", 1)[0].decode("latin1")
    num_anims = struct.unpack_from("<I", buf, 32)[0]

    pos = 36
    anims: dict[str, Anp3Anim] = {}
    for _ in range(num_anims):
        aname = buf[pos : pos + 24].split(b"\x00", 1)[0].decode("latin1")
        num_objs, _frame_data_sz, _unk = struct.unpack_from("<III", buf, pos + 24)
        pos += 36
        tracks: list[Anp3BoneTrack] = []
        by_id: dict[int, Anp3BoneTrack] = {}
        max_ticks = 0

        for _ in range(num_objs):
            bname = buf[pos : pos + 24].split(b"\x00", 1)[0].decode("latin1")
            ftype, nframes, bid = struct.unpack_from("<IIi", buf, pos + 24)
            pos += 36
            if ftype == 3:
                stride = 10
            elif ftype == 4:
                stride = 16
            else:
                raise ValueError(f"{source_path}:{aname}:{bname}: unsupported ANP3 ftype={ftype}")

            kfs: list[Anp3Keyframe] = []
            for k in range(nframes):
                if ftype == 4:
                    qx, qy, qz, qw, t, tx, ty, tz = struct.unpack_from("<8h", buf, pos + k * stride)
                    q = _norm_quat(qx / 4096.0, qy / 4096.0, qz / 4096.0, qw / 4096.0)
                    p = (tx / 1024.0, ty / 1024.0, tz / 1024.0)
                    kfs.append(Anp3Keyframe(t, q, p))
                else:
                    qx, qy, qz, qw, t = struct.unpack_from("<5h", buf, pos + k * stride)
                    q = _norm_quat(qx / 4096.0, qy / 4096.0, qz / 4096.0, qw / 4096.0)
                    kfs.append(Anp3Keyframe(t, q, None))
                if t > max_ticks:
                    max_ticks = t

            pos += nframes * stride
            trk = Anp3BoneTrack(bname, ftype, bid, kfs)
            tracks.append(trk)
            by_id[bid] = trk

        anims[aname.lower()] = Anp3Anim(
            name=aname,
            max_ticks=max(1, max_ticks),
            duration_sec=max(1, max_ticks) / 60.0,
            tracks=tracks,
            bones_by_id=by_id,
        )

    return Anp3File(internal_name=internal_name, source_path=source_path, anims=anims)


def parse_anp3_file(path: str) -> Anp3File:
    with open(path, "rb") as f:
        return parse_anp3_bytes(f.read(), source_path=path)


def dump_catalog(ifp_dir: str, out_txt: str) -> None:
    paths = sorted(glob.glob(os.path.join(ifp_dir, "*.ifp")))
    lines: list[str] = []
    total_anims = 0
    lines.append("# Authentic GTA San Andreas (.IFP / ANP3) Animation Catalog")
    lines.append(f"# Source directory: {ifp_dir}")
    lines.append(f"# Total IFP banks: {len(paths)}")
    lines.append("")

    for p in paths:
        ifp = parse_anp3_file(p)
        total_anims += len(ifp.anims)
        lines.append("=" * 96)
        lines.append(
            f"BANK: {os.path.basename(p)} (internal={ifp.internal_name!r}, "
            f"anims={len(ifp.anims)}, size={os.path.getsize(p):,} B)"
        )
        lines.append("=" * 96)
        for aname_low in sorted(ifp.anims.keys()):
            a = ifp.anims[aname_low]
            key_counts = [len(t.keyframes) for t in a.tracks]
            max_k = max(key_counts) if key_counts else 0
            trans_bones = [f"{t.bone_name}({t.bone_id})" for t in a.tracks if t.frame_type == 4]
            rot_ids = sorted(t.bone_id for t in a.tracks)
            has_legs = all(b in a.bones_by_id for b in (41, 42, 51, 52))
            has_arms = all(b in a.bones_by_id for b in (22, 23, 32, 33))
            lines.append(
                f"  {a.name:<24s} | dur={a.duration_sec:5.2f}s ({a.max_ticks:4d} ticks @60Hz, max_keys={max_k:3d}) | "
                f"bones={len(a.tracks):2d} [legs={'Y' if has_legs else 'N'} arms={'Y' if has_arms else 'N'}] | "
                f"trans={','.join(trans_bones) if trans_bones else 'none'} | ids={rot_ids}"
            )
        lines.append("")

    lines.insert(3, f"# Total animations parsed: {total_anims}")
    os.makedirs(os.path.dirname(os.path.abspath(out_txt)), exist_ok=True)
    with open(out_txt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote catalog ({len(paths)} IFPs, {total_anims} animations) -> {out_txt}")


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    default_dir = os.path.join(here, "gtasa_ifp")
    default_out = os.path.join(here, "gtasa_ifp_catalog.txt")
    dump_catalog(default_dir, default_out)
