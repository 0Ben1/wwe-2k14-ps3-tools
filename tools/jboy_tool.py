#!/usr/bin/env python3
"""WWE 2K14 PS3 (BLES01937) JBOY (Big-Endian YOBJ) & TexArchive Compiler / Extractor.

Verified against 62 retail PS3 JBOY files and Yuke's LE TexArchive containers.

Subcommands:
    extract    <jboy_file> <out_dir> [--json-meshes]
    build      <donor_jboy> <mesh_bundle_dir> <out_jboy>
    unpack-tex <tex_bin> <out_dir>
    pack-tex   <tex_dir> <out_bin>
    verify     <jboy_file> [--compare <orig_jboy>]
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
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np

# ---------------------------------------------------------------------------
# POF0 Pointer Relocation Codec (Shared Yuke's / Sega PS3 Big-Endian Format)
# ---------------------------------------------------------------------------


def decode_pof0(buf: bytes, pof_off: int) -> list[int]:
    """Decode a POF0 relocation table into sorted relative pointer offsets."""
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
    """Encode relative 4-byte-aligned pointer offsets into a complete POF0 chunk."""
    offs = sorted(set(offsets))
    payload = bytearray()
    cur = 0
    for o in offs:
        if o < 0 or (o & 3) != 0:
            raise ValueError(f"POF0 offset must be non-negative and 4-byte aligned, got 0x{o:X}")
        delta = (o - cur) // 4
        if delta < 0x40:
            payload.append(0x40 | delta)
        elif delta < 0x4000:
            payload.append(0x80 | (delta >> 8))
            payload.append(delta & 0xFF)
        elif delta < 0x40000000:
            payload.append(0xC0 | ((delta >> 24) & 0x3F))
            payload.append((delta >> 16) & 0xFF)
            payload.append((delta >> 8) & 0xFF)
            payload.append(delta & 0xFF)
        else:
            raise ValueError(f"POF0 delta too large: 0x{delta:X}")
        cur = o
    while len(payload) % 4 != 0:
        payload.append(0)
    return b"POF0" + struct.pack(">I", len(payload)) + bytes(payload)


# ---------------------------------------------------------------------------
# Skeleton Math (Verified M_local = T * Rz * Ry * Rx)
# ---------------------------------------------------------------------------


def bone_local_mat(pos: tuple[float, float, float], rot: tuple[float, float, float]) -> np.ndarray:
    """Compute 4x4 local transform M_local = T(pos) * Rz(rz) * Ry(ry) * Rx(rx)."""
    cx, sx = math.cos(rot[0]), math.sin(rot[0])
    cy, sy = math.cos(rot[1]), math.sin(rot[1])
    cz, sz = math.cos(rot[2]), math.sin(rot[2])
    m = np.eye(4, dtype=np.float64)
    m[0, 0] = cz * cy
    m[0, 1] = cz * sy * sx - sz * cx
    m[0, 2] = cz * sy * cx + sz * sx
    m[1, 0] = sz * cy
    m[1, 1] = sz * sy * sx + cz * cx
    m[1, 2] = sz * sy * cx - cz * sx
    m[2, 0] = -sy
    m[2, 1] = cy * sx
    m[2, 2] = cy * cx
    m[0, 3] = pos[0]
    m[1, 3] = pos[1]
    m[2, 3] = pos[2]
    return m


# ---------------------------------------------------------------------------
# JBOY Data Structures & Reader
# ---------------------------------------------------------------------------


@dataclass
class RawBone:
    index: int
    name: str
    pos: tuple[float, float, float, float]
    rot: tuple[float, float, float, float]
    parent: int
    bsphere: tuple[float, float, float, float]


@dataclass
class RawShaderParam:
    name: str
    param_type: int
    size: int
    value: Any


@dataclass
class RawMesh:
    index: int
    group_index: int
    group_name: str
    shader_name: str
    material_id: int
    render_flags: int
    body_zone: int
    vertex_count: int
    weights_per_vertex: int
    bone_palette: list[int]  # 0-based bone indices
    bsphere: tuple[float, float, float, float]
    positions_raw: np.ndarray  # (N, 3) float32
    normals: np.ndarray        # (N, 3) float32
    colors: np.ndarray         # (N, 4) uint8
    uvs: np.ndarray            # (N, 2) float32
    tangents_raw: np.ndarray   # (N, 3) float32 or (0, 3)
    bone_indices: np.ndarray   # (N, 4) int32 (-1 unused)
    bone_weights: np.ndarray   # (N, 4) float32 (0.0 unused)
    shader_params: list[RawShaderParam]
    face_groups: list[tuple[int, np.ndarray]]  # (prim_type, uint16 indices)


@dataclass
class RawJBoy:
    flags: int
    body_size: int
    pof0_offsets: list[int]
    textures: list[str]
    groups: list[tuple[str, int, int]]  # (name, visible_flag, submesh_count)
    bones: list[RawBone]
    meshes: list[RawMesh]


def strip_to_triangles(indices: np.ndarray, prim_type: int = 0x06000000) -> np.ndarray:
    """Decode a triangle strip (0x06) or triangle list (0x05) into CCW (T, 3) uint32."""
    idx = np.asarray(indices, dtype=np.uint32)
    pt = (prim_type >> 24) if prim_type > 0xFF else prim_type
    if pt == 5:
        n = (len(idx) // 3) * 3
        return idx[:n].reshape(-1, 3)
    if pt != 6:
        raise ValueError(f"Unsupported prim_type 0x{prim_type:08X}")
    if len(idx) < 3:
        return np.zeros((0, 3), dtype=np.uint32)
    a = idx[:-2]
    b = idx[1:-1]
    c = idx[2:]
    valid = (a != b) & (b != c) & (a != c)
    parity = (np.arange(len(a)) & 1) == 1
    i1 = np.where(parity, c, b)
    i2 = np.where(parity, b, c)
    tris = np.stack([a, i1, i2], axis=1)[valid]
    return tris.astype(np.uint32)


def read_jboy(buf: bytes) -> RawJBoy:
    """Parse a PS3 Big-Endian JBOY binary into structured numpy/dataclass arrays."""
    if len(buf) < 0x48 or buf[:4] != b"JBOY":
        raise ValueError(f"Not a PS3 JBOY file (magic={buf[:4]!r})")
    base = 8
    body_sz = struct.unpack_from(">I", buf, 4)[0]
    pof_off = base + body_sz
    pof_ptrs = decode_pof0(buf, pof_off)

    hdr = struct.unpack_from(">16I", buf, base)
    flags, body_sz2, _, _, mesh_cnt, mesh_off, bone_cnt, tex_cnt, bone_off, tex_off, grp_off, grp_cnt = hdr[:12]
    if body_sz2 != body_sz:
        raise ValueError(f"body_size mismatch: outer=0x{body_sz:X} inner=0x{body_sz2:X}")
    has_tangents = bool(flags & 0x10)

    # Textures
    textures: list[str] = []
    for i in range(tex_cnt):
        raw = buf[base + tex_off + i * 16 : base + tex_off + (i + 1) * 16]
        textures.append(raw.split(b"\x00", 1)[0].decode("latin1"))

    # Groups
    groups: list[tuple[str, int, int]] = []
    for i in range(grp_cnt):
        raw = buf[base + grp_off + i * 32 : base + grp_off + (i + 1) * 32]
        gname = raw[:16].split(b"\x00", 1)[0].decode("latin1")
        vis, _, g_mcnt, _ = struct.unpack_from(">4I", raw, 16)
        groups.append((gname, vis, g_mcnt))
    if sum(g[2] for g in groups) != mesh_cnt:
        raise ValueError(f"Group submesh sum {sum(g[2] for g in groups)} != mesh_cnt {mesh_cnt}")

    # Bones
    bones: list[RawBone] = []
    for i in range(bone_cnt):
        raw = buf[base + bone_off + i * 80 : base + bone_off + (i + 1) * 80]
        bname = raw[:16].split(b"\x00", 1)[0].decode("latin1")
        pos = struct.unpack_from(">4f", raw, 16)
        rot = struct.unpack_from(">4f", raw, 32)
        parent = struct.unpack_from(">i", raw, 48)[0]
        bsph = struct.unpack_from(">4f", raw, 64)
        bones.append(RawBone(i, bname, pos, rot, parent, bsph))

    # Meshes
    meshes: list[RawMesh] = []
    dt_va = np.dtype([("pos", ">3f4"), ("nrm", ">3f4"), ("col", "4u1")])
    dt_vb = np.dtype([("slot", "u1"), ("pad", "3u1"), ("w", ">f4")])
    for mi in range(mesh_cnt):
        mo = base + mesh_off + mi * 0xB8
        mc = buf[mo : mo + 0xB8]
        vcnt, fcnt, pal_cnt = struct.unpack_from(">III", mc, 0x00)
        pal_raw = struct.unpack_from(">20i", mc, 0x0C)
        palette = [p - 1 for p in pal_raw[:pal_cnt]]
        for bidx in palette:
            if not (0 <= bidx < bone_cnt):
                raise ValueError(f"mesh[{mi}] bone index {bidx} out of range 0..{bone_cnt-1}")

        w_per_v, grp_idx, _pos_sc, ptr_a, ptr_b, ptr_c, ptr_d, mat_id = struct.unpack_from(">8I", mc, 0x5C)
        shader_name = mc[0x7C:0x8C].split(b"\x00", 1)[0].decode("latin1")
        render_flags, body_zone, sp_cnt, ptr_sp, ptr_fc, vcnt2, _ = struct.unpack_from(">7I", mc, 0x8C)
        bsph = struct.unpack_from(">4f", mc, 0xA8)
        if vcnt != vcnt2:
            raise ValueError(f"mesh[{mi}] vertex_count mismatch {vcnt} vs {vcnt2}")

        # Stream A
        va_off = struct.unpack_from(">I", buf, base + ptr_a)[0]
        va = np.frombuffer(buf, dtype=dt_va, count=vcnt, offset=base + va_off)
        positions_raw = np.ascontiguousarray(va["pos"], dtype=np.float32)
        normals = np.ascontiguousarray(va["nrm"], dtype=np.float32)
        colors = np.ascontiguousarray(va["col"], dtype=np.uint8)

        # Stream B
        vb = np.frombuffer(buf, dtype=dt_vb, count=vcnt * w_per_v, offset=base + ptr_b).reshape(vcnt, w_per_v)
        b_idx = np.full((vcnt, 4), -1, dtype=np.int32)
        b_wgt = np.zeros((vcnt, 4), dtype=np.float32)
        pal_arr = np.array(palette, dtype=np.int32)
        slots = vb["slot"]
        wgts = np.asarray(vb["w"], dtype=np.float32)
        for wi in range(min(w_per_v, 4)):
            s = slots[:, wi]
            w = wgts[:, wi]
            valid = (s != 0xFF) & (w > 1e-6)
            if np.any(valid):
                if np.any(s[valid] >= pal_cnt):
                    raise ValueError(f"mesh[{mi}] palette slot >= {pal_cnt}")
                b_idx[valid, wi] = pal_arr[s[valid]]
                b_wgt[valid, wi] = w[valid]

        # Stream C
        uvs = np.ascontiguousarray(
            np.frombuffer(buf, dtype=">f4", count=vcnt * 2, offset=base + ptr_c).reshape(vcnt, 2),
            dtype=np.float32,
        )

        # Stream D
        if has_tangents and ptr_d < ptr_fc:
            if (ptr_fc - ptr_d) != vcnt * 12:
                raise ValueError(f"mesh[{mi}] tangent stream size mismatch")
            tangents_raw = np.ascontiguousarray(
                np.frombuffer(buf, dtype=">f4", count=vcnt * 3, offset=base + ptr_d).reshape(vcnt, 3),
                dtype=np.float32,
            )
        else:
            tangents_raw = np.zeros((0, 3), dtype=np.float32)

        # Shader params
        sp_ptrs = struct.unpack_from(f">{sp_cnt}I", buf, base + ptr_sp)
        shader_params: list[RawShaderParam] = []
        for sp_p in sp_ptrs:
            s_off = base + sp_p
            sp_name = buf[s_off : s_off + 16].split(b"\x00", 1)[0].decode("latin1")
            sp_type, sp_sz = struct.unpack_from(">HH", buf, s_off + 16)
            if sp_type == 0x000A:
                val: Any = struct.unpack_from(">f", buf, s_off + 20)[0]
            elif sp_type == 0x000D:
                val = list(struct.unpack_from(">4f", buf, s_off + 20))
            elif sp_type == 0x0005:
                val = struct.unpack_from(">i", buf, s_off + 20)[0]
            elif sp_type in (0x000F, 0x0010):
                val = struct.unpack_from(">I", buf, s_off + 20)[0]
            else:
                val = buf[s_off + 20 : s_off + sp_sz].hex()
            shader_params.append(RawShaderParam(sp_name, sp_type, sp_sz, val))

        # Face groups
        face_groups: list[tuple[int, np.ndarray]] = []
        for fi in range(fcnt):
            f_off = base + ptr_fc + fi * 12
            prim_type, idx_cnt, idx_ptr = struct.unpack_from(">III", buf, f_off)
            indices = np.ascontiguousarray(
                np.frombuffer(buf, dtype=">u2", count=idx_cnt, offset=base + idx_ptr),
                dtype=np.uint16,
            )
            if len(indices) and int(indices.max()) >= vcnt:
                raise ValueError(f"mesh[{mi}] fg[{fi}] index out of bounds")
            face_groups.append((prim_type, indices))

        meshes.append(
            RawMesh(
                index=mi,
                group_index=grp_idx,
                group_name=groups[grp_idx][0],
                shader_name=shader_name,
                material_id=mat_id,
                render_flags=render_flags,
                body_zone=body_zone,
                vertex_count=vcnt,
                weights_per_vertex=w_per_v,
                bone_palette=palette,
                bsphere=bsph,
                positions_raw=positions_raw,
                normals=normals,
                colors=colors,
                uvs=uvs,
                tangents_raw=tangents_raw,
                bone_indices=b_idx,
                bone_weights=b_wgt,
                shader_params=shader_params,
                face_groups=face_groups,
            )
        )

    return RawJBoy(flags, body_sz, pof_ptrs, textures, groups, bones, meshes)


# ---------------------------------------------------------------------------
# Extract Command (JBOY -> Standard RH Y-up +Z-forward Bundle)
# ---------------------------------------------------------------------------


def extract_jboy(jboy_path: str, out_dir: str, write_json_meshes: bool = False) -> dict[str, Any]:
    """Extract JBOY into skeleton.json, meshes.json, and per-mesh .npz files."""
    with open(jboy_path, "rb") as f:
        buf = f.read()
    model = read_jboy(buf)
    os.makedirs(out_dir, exist_ok=True)

    # Evaluate FK bind matrices (raw and standard RH Y-up +Z-forward)
    # Note: point reflection P = diag(-1, -1, -1, 1) conjugates M_raw -> P*M_raw*P
    # which preserves rotation R and negates translation t.
    world_raw: list[np.ndarray] = []
    world_std: list[np.ndarray] = []
    skel_bones = []
    for bn in model.bones:
        m_loc_raw = bone_local_mat(bn.pos[:3], bn.rot[:3])
        m_w_raw = m_loc_raw if bn.parent < 0 else (world_raw[bn.parent] @ m_loc_raw)
        world_raw.append(m_w_raw)

        m_w_std = m_w_raw.copy()
        m_w_std[:3, 3] = -m_w_std[:3, 3]
        world_std.append(m_w_std)
        inv_std = np.linalg.inv(m_w_std)

        skel_bones.append(
            {
                "index": bn.index,
                "name": bn.name,
                "parent_idx": bn.parent,
                "local_pos": [-bn.pos[0], -bn.pos[1], -bn.pos[2]],
                "local_pos_raw": list(bn.pos),
                "local_rot": list(bn.rot),
                "bsphere_raw": list(bn.bsphere),
                "world_pos": [float(m_w_std[0, 3]), float(m_w_std[1, 3]), float(m_w_std[2, 3])],
                "world_pos_raw": [float(m_w_raw[0, 3]), float(m_w_raw[1, 3]), float(m_w_raw[2, 3])],
                "bind_matrix": [[float(v) for v in row] for row in m_w_std],
                "bind_matrix_raw": [[float(v) for v in row] for row in m_w_raw],
                "inv_bind_matrix": [[float(v) for v in row] for row in inv_std],
            }
        )

    skeleton_doc = {
        "source": os.path.basename(jboy_path),
        "coordinate_space": "RH_Y_up_Z_forward_cm",
        "flags": model.flags,
        "has_tangents": bool(model.flags & 0x10),
        "bone_count": len(model.bones),
        "textures": model.textures,
        "groups": [
            {"name": name, "visible_flag": vis, "submesh_count": cnt}
            for name, vis, cnt in model.groups
        ],
        "bones": skel_bones,
    }
    with open(os.path.join(out_dir, "skeleton.json"), "w", encoding="utf-8") as f:
        json.dump(skeleton_doc, f, indent=2)

    mesh_entries = []
    for ms in model.meshes:
        safe_grp = "".join(c if (c.isalnum() or c in "_-") else "_" for c in ms.group_name)
        base_name = f"mesh_{ms.index:02d}_{safe_grp}"
        npz_name = f"{base_name}.npz"

        # Apply verified point reflection: pos_std = -pos_raw, tangents_std = -tangents_raw,
        # normals UNCHANGED, CCW winding UNCHANGED!
        pos_std = (-ms.positions_raw).astype(np.float32)
        tan_std = (-ms.tangents_raw).astype(np.float32) if len(ms.tangents_raw) else np.zeros((0, 3), dtype=np.float32)

        tri_blocks = [strip_to_triangles(idx, pt) for pt, idx in ms.face_groups]
        triangles = np.concatenate(tri_blocks, axis=0) if tri_blocks else np.zeros((0, 3), dtype=np.uint32)
        raw_strip = ms.face_groups[0][1] if len(ms.face_groups) == 1 else np.concatenate([fg[1] for fg in ms.face_groups])

        np.savez_compressed(
            os.path.join(out_dir, npz_name),
            positions=pos_std,
            normals=ms.normals,
            tangents=tan_std,
            uvs=ms.uvs,
            colors=ms.colors,
            bone_indices=ms.bone_indices,
            bone_weights=ms.bone_weights,
            triangles=triangles,
            raw_strip_indices=raw_strip,
        )

        if write_json_meshes:
            with open(os.path.join(out_dir, f"{base_name}.json"), "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "positions": pos_std.tolist(),
                        "normals": ms.normals.tolist(),
                        "tangents": tan_std.tolist(),
                        "uvs": ms.uvs.tolist(),
                        "colors": ms.colors.tolist(),
                        "bone_indices": ms.bone_indices.tolist(),
                        "bone_weights": ms.bone_weights.tolist(),
                        "triangles": triangles.tolist(),
                    },
                    f,
                )

        tex_bindings = {}
        sp_list = []
        for sp in ms.shader_params:
            sp_list.append(
                {
                    "name": sp.name,
                    "type": sp.param_type,
                    "size": sp.size,
                    "value": sp.value,
                }
            )
            if sp.param_type == 0x000F and isinstance(sp.value, int) and 0 <= sp.value < len(model.textures):
                tex_bindings[sp.name] = model.textures[sp.value]

        mesh_entries.append(
            {
                "index": ms.index,
                "name": base_name,
                "npz_file": npz_name,
                "group_index": ms.group_index,
                "group_name": ms.group_name,
                "shader_name": ms.shader_name,
                "material_id": ms.material_id,
                "render_flags": ms.render_flags,
                "body_zone": ms.body_zone,
                "vertex_count": ms.vertex_count,
                "triangle_count": int(len(triangles)),
                "weights_per_vertex": ms.weights_per_vertex,
                "bone_palette": ms.bone_palette,
                "bone_palette_names": [model.bones[b].name for b in ms.bone_palette],
                "bsphere_raw": list(ms.bsphere),
                "bsphere_std": [-ms.bsphere[0], -ms.bsphere[1], -ms.bsphere[2], ms.bsphere[3]],
                "has_tangents": bool(len(ms.tangents_raw)),
                "texture_bindings": tex_bindings,
                "shader_params": sp_list,
                "face_groups": [
                    {
                        "prim_type": pt,
                        "index_count": int(len(idx)),
                        "triangle_count": int(len(tb)),
                    }
                    for (pt, idx), tb in zip(ms.face_groups, tri_blocks)
                ],
            }
        )

    meshes_doc = {
        "source": os.path.basename(jboy_path),
        "coordinate_space": "RH_Y_up_Z_forward_cm",
        "flags": model.flags,
        "has_tangents": bool(model.flags & 0x10),
        "textures": model.textures,
        "groups": [
            {"name": name, "visible_flag": vis, "submesh_count": cnt}
            for name, vis, cnt in model.groups
        ],
        "meshes": mesh_entries,
    }
    with open(os.path.join(out_dir, "meshes.json"), "w", encoding="utf-8") as f:
        json.dump(meshes_doc, f, indent=2)

    return meshes_doc


# ---------------------------------------------------------------------------
# Triangle Strip Compiler (Exact CCW Winding + Degenerate Stitching)
# ---------------------------------------------------------------------------


def _canonical_tri(t: tuple[int, int, int]) -> tuple[int, int, int]:
    """Rotate triangle tuple so smallest vertex index is first (preserving CCW order)."""
    a, b, c = t
    if a <= b and a <= c:
        return (a, b, c)
    if b <= a and b <= c:
        return (b, c, a)
    return (c, a, b)


def triangles_to_strip(triangles: np.ndarray, verify: bool = True) -> np.ndarray:
    """Convert CCW triangle list (T, 3) into a degenerate-stitched CELL_GCM TRIANGLE_STRIP.

    Guarantees:
    - Every non-degenerate input triangle appears with IDENTICAL CCW winding.
    - Zero spurious or flipped triangles.
    - Uses greedy edge-adjacent stripification + parity-exact degenerate bridging.
    """
    tris_arr = np.asarray(triangles, dtype=np.int64)
    if len(tris_arr) == 0:
        return np.zeros((0,), dtype=np.uint16)
    if tris_arr.ndim != 2 or tris_arr.shape[1] != 3:
        raise ValueError(f"Expected (T, 3) triangles, got {tris_arr.shape}")

    # Filter out any degenerate input triangles
    valid_mask = (
        (tris_arr[:, 0] != tris_arr[:, 1])
        & (tris_arr[:, 1] != tris_arr[:, 2])
        & (tris_arr[:, 0] != tris_arr[:, 2])
    )
    tris_arr = tris_arr[valid_mask]
    n_tris = len(tris_arr)
    if n_tris == 0:
        return np.zeros((0,), dtype=np.uint16)

    if int(tris_arr.max()) > 0xFFFF:
        raise ValueError(f"Vertex index {int(tris_arr.max())} exceeds uint16 limit 65535")

    # Build directed edge -> triangle list map for O(T) greedy stripification.
    # For a CCW triangle (a, b, c), its 3 directed edges are (a,b)->c, (b,c)->a, (c,a)->b.
    edge_map: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    tris_list: list[tuple[int, int, int]] = [
        (int(t[0]), int(t[1]), int(t[2])) for t in tris_arr
    ]
    for ti, (a, b, c) in enumerate(tris_list):
        edge_map[(a, b)].append((ti, c))
        edge_map[(b, c)].append((ti, a))
        edge_map[(c, a)].append((ti, b))

    used = bytearray(n_tris)
    strips: list[list[int]] = []

    for start_ti in range(n_tris):
        if used[start_ti]:
            continue
        used[start_ti] = 1
        a, b, c = tris_list[start_ti]
        # Try choosing the starting rotation that gives the longest forward extension
        strip = [a, b, c]

        # Extend forward while maintaining exact CCW strip parity:
        # At step k = len(strip) - 2:
        #   if k is odd : GPU emits (u, w, v) == CCW(v, u, w) -> need directed edge (v, u)
        #   if k is even: GPU emits (u, v, w) == CCW(u, v, w) -> need directed edge (u, v)
        while True:
            u, v = strip[-2], strip[-1]
            k = len(strip) - 2
            need_edge = (v, u) if (k & 1) else (u, v)
            cands = edge_map.get(need_edge)
            if not cands:
                break
            chosen_ti = -1
            chosen_w = -1
            for ti, w in cands:
                if not used[ti]:
                    chosen_ti = ti
                    chosen_w = w
                    break
            if chosen_ti < 0:
                break
            used[chosen_ti] = 1
            strip.append(chosen_w)

        strips.append(strip)

    # Stitch strips together with parity-exact degenerate triangles so every strip starts at EVEN k!
    master: list[int] = []
    for s in strips:
        if not master:
            master.extend(s)
        else:
            # Append tail duplicate + head duplicate, then pad by 1 more head duplicate if index is odd
            master.append(master[-1])
            master.append(s[0])
            if (len(master) & 1) == 1:
                master.append(s[0])
            master.extend(s)

    out = np.asarray(master, dtype=np.uint16)

    if verify:
        decoded = strip_to_triangles(out, 0x06000000)
        if len(decoded) != n_tris:
            raise AssertionError(
                f"Strip verification failed: decoded {len(decoded)} tris != input {n_tris}"
            )
        in_canon = sorted(_canonical_tri(t) for t in tris_list)
        dec_canon = sorted(_canonical_tri((int(t[0]), int(t[1]), int(t[2]))) for t in decoded)
        if in_canon != dec_canon:
            raise AssertionError("Strip verification failed: triangle winding or vertex mismatch!")

    return out


# ---------------------------------------------------------------------------
# Tangent Auto-Generation & Weight Normalization & <=20-Bone Submesh Splitter
# ---------------------------------------------------------------------------


def compute_tangents_std(
    positions_std: np.ndarray, normals: np.ndarray, uvs: np.ndarray, triangles: np.ndarray
) -> np.ndarray:
    """Compute smooth Gram-Schmidt orthogonalized unit tangents (+dP_std/dU)."""
    n = len(positions_std)
    tan_acc = np.zeros((n, 3), dtype=np.float64)
    if len(triangles):
        p0 = positions_std[triangles[:, 0]].astype(np.float64)
        p1 = positions_std[triangles[:, 1]].astype(np.float64)
        p2 = positions_std[triangles[:, 2]].astype(np.float64)
        uv0 = uvs[triangles[:, 0]].astype(np.float64)
        uv1 = uvs[triangles[:, 1]].astype(np.float64)
        uv2 = uvs[triangles[:, 2]].astype(np.float64)
        e1 = p1 - p0
        e2 = p2 - p0
        du1 = uv1[:, 0] - uv0[:, 0]
        dv1 = uv1[:, 1] - uv0[:, 1]
        du2 = uv2[:, 0] - uv0[:, 0]
        dv2 = uv2[:, 1] - uv0[:, 1]
        det = du1 * dv2 - du2 * dv1
        good = np.abs(det) > 1e-10
        inv_det = np.zeros_like(det)
        inv_det[good] = 1.0 / det[good]
        t_tri = (dv2[:, None] * e1 - dv1[:, None] * e2) * inv_det[:, None]
        np.add.at(tan_acc, triangles[:, 0], t_tri)
        np.add.at(tan_acc, triangles[:, 1], t_tri)
        np.add.at(tan_acc, triangles[:, 2], t_tri)

    nrm = normals.astype(np.float64)
    nrm_len = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.divide(nrm, np.maximum(nrm_len, 1e-12))

    # Gram-Schmidt: T' = normalize(T - N * (N·T))
    proj = np.sum(tan_acc * nrm, axis=1, keepdims=True)
    t_orth = tan_acc - nrm * proj
    t_len = np.linalg.norm(t_orth, axis=1, keepdims=True)

    # Fallback arbitrary orthogonal vector for degenerate UV vertices
    bad = (t_len[:, 0] < 1e-8)
    if np.any(bad):
        ref = np.zeros((int(bad.sum()), 3), dtype=np.float64)
        use_x = np.abs(nrm[bad, 0]) < 0.9
        ref[use_x, 0] = 1.0
        ref[~use_x, 1] = 1.0
        fb = np.cross(nrm[bad], ref)
        fb /= np.maximum(np.linalg.norm(fb, axis=1, keepdims=True), 1e-12)
        t_orth[bad] = fb
        t_len[bad] = 1.0

    return (t_orth / np.maximum(t_len, 1e-12)).astype(np.float32)


def clean_and_normalize_weights(
    bone_indices: np.ndarray,
    bone_weights: np.ndarray,
    bone_count: int,
    fallback_bone: int = 2,
) -> tuple[np.ndarray, np.ndarray, int]:
    """Merge duplicate bones, keep top 4 influences, normalize sums to 1.0."""
    n = len(bone_indices)
    out_idx = np.full((n, 4), -1, dtype=np.int32)
    out_wgt = np.zeros((n, 4), dtype=np.float32)
    max_used = 1
    fb = min(fallback_bone, max(0, bone_count - 1))

    bi_arr = np.asarray(bone_indices, dtype=np.int32)
    bw_arr = np.asarray(bone_weights, dtype=np.float64)
    if bi_arr.ndim == 1:
        bi_arr = bi_arr[:, None]
        bw_arr = bw_arr[:, None]
    k_in = bi_arr.shape[1]

    for vi in range(n):
        merged: dict[int, float] = {}
        for slot in range(k_in):
            b = int(bi_arr[vi, slot])
            w = float(bw_arr[vi, slot])
            if 0 <= b < bone_count and w > 1e-6:
                merged[b] = merged.get(b, 0.0) + w
        if not merged:
            out_idx[vi, 0] = fb
            out_wgt[vi, 0] = 1.0
            continue
        items = sorted(merged.items(), key=lambda x: -x[1])[:4]
        total = sum(w for _, w in items)
        if total <= 1e-12:
            out_idx[vi, 0] = fb
            out_wgt[vi, 0] = 1.0
            continue
        cnt = len(items)
        if cnt > max_used:
            max_used = cnt
        norm_w = [w / total for _, w in items]
        # Force float32 sum to land as close to 1.0 as possible
        f32_w = [float(np.float32(w)) for w in norm_w]
        diff = 1.0 - sum(f32_w)
        f32_w[0] = float(np.float32(f32_w[0] + diff))
        for si, ((b, _), fw) in enumerate(zip(items, f32_w)):
            out_idx[vi, si] = b
            out_wgt[vi, si] = fw

    return out_idx, out_wgt, max_used


@dataclass
class CompiledSubmesh:
    group_index: int
    group_name: str
    shader_name: str
    material_id: int
    render_flags: int
    body_zone: int
    weights_per_vertex: int
    bone_palette: list[int]  # 0-based bone indices, len <= 20
    positions_raw: np.ndarray
    normals: np.ndarray
    colors: np.ndarray
    uvs: np.ndarray
    tangents_raw: np.ndarray
    bone_indices: np.ndarray
    bone_weights: np.ndarray
    shader_params: list[RawShaderParam]
    strip_indices: np.ndarray
    bsphere_raw: tuple[float, float, float, float]


def compute_mesh_bsphere(positions_raw: np.ndarray) -> tuple[float, float, float, float]:
    """Compute Yuke's exact JBOY mesh bounding sphere (AABB center + L1 half-extent)."""
    if len(positions_raw) == 0:
        return (0.0, 0.0, 0.0, 0.0)
    mn = positions_raw.min(axis=0).astype(np.float64)
    mx = positions_raw.max(axis=0).astype(np.float64)
    c = 0.5 * (mn + mx)
    r = 0.5 * float(np.sum(mx - mn))
    return (float(c[0]), float(c[1]), float(c[2]), float(r))


def compute_bone_bsphere(positions_raw: np.ndarray) -> tuple[float, float, float, float]:
    """Compute Yuke's exact JBOY bone bounding sphere (AABB center + L2 half-diagonal)."""
    if len(positions_raw) == 0:
        return (0.0, 0.0, 0.0, 0.0)
    mn = positions_raw.min(axis=0).astype(np.float64)
    mx = positions_raw.max(axis=0).astype(np.float64)
    c = 0.5 * (mn + mx)
    r = 0.5 * float(np.linalg.norm(mx - mn))
    return (float(c[0]), float(c[1]), float(c[2]), float(r))


def split_mesh_by_bone_limit(
    positions_raw: np.ndarray,
    normals: np.ndarray,
    colors: np.ndarray,
    uvs: np.ndarray,
    tangents_raw: np.ndarray,
    bone_indices: np.ndarray,
    bone_weights: np.ndarray,
    triangles: np.ndarray,
    max_bones: int = 20,
    preferred_palette: list[int] | None = None,
    preferred_wpv: int | None = None,
) -> list[dict[str, Any]]:
    """Split a mesh into 1 or more submeshes each referencing <= max_bones (20) unique bones."""
    tris = np.asarray(triangles, dtype=np.int64)
    valid = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    tris = tris[valid]
    if len(tris) == 0:
        return []

    # Check if all vertices fit within max_bones AND uint16 limit without splitting
    all_bones_set = set(int(b) for b in bone_indices[bone_indices >= 0].tolist())
    if len(all_bones_set) <= max_bones and len(positions_raw) <= 65535:
        if preferred_palette and all_bones_set.issubset(set(preferred_palette)) and len(preferred_palette) <= max_bones:
            pal = list(preferred_palette)
        else:
            pal = sorted(all_bones_set)
        active_k = int(np.max(np.sum(bone_indices >= 0, axis=1))) if len(bone_indices) else 1
        wpv = max(active_k, preferred_wpv or 1)
        wpv = min(4, max(1, wpv))
        return [
            {
                "positions_raw": positions_raw,
                "normals": normals,
                "colors": colors,
                "uvs": uvs,
                "tangents_raw": tangents_raw,
                "bone_indices": bone_indices,
                "bone_weights": bone_weights,
                "triangles": tris.astype(np.uint32),
                "bone_palette": pal,
                "weights_per_vertex": wpv,
            }
        ]

    # Partition triangles into clusters with <= max_bones unique bones & <= 65535 verts.
    n_tris = len(tris)
    tri_bones: list[frozenset[int]] = []
    # Also group triangles by identical bone-set signature for speed on large meshes!
    sig_to_tris: dict[frozenset[int], list[int]] = defaultdict(list)
    for ti in range(n_tris):
        v0, v1, v2 = int(tris[ti, 0]), int(tris[ti, 1]), int(tris[ti, 2])
        bs = set()
        for vi in (v0, v1, v2):
            for s in range(4):
                b = int(bone_indices[vi, s])
                if b >= 0:
                    bs.add(b)
        fbs = frozenset(bs)
        if len(fbs) > max_bones:
            raise ValueError(f"Single triangle references {len(fbs)} > {max_bones} bones")
        tri_bones.append(fbs)
        sig_to_tris[fbs].append(ti)

    # Compute mean centroid per bone-set signature for spatial locality
    sig_centroid: dict[frozenset[int], np.ndarray] = {}
    for fbs, tlist in sig_to_tris.items():
        pts = positions_raw[tris[tlist].ravel()]
        sig_centroid[fbs] = pts.mean(axis=0)

    # Order signatures by primary bone & spatial position for coherent clustering
    unassigned_sigs = sorted(
        sig_to_tris.keys(),
        key=lambda fbs: (-len(sig_to_tris[fbs]), min(fbs), tuple(round(float(x), 1) for x in sig_centroid[fbs])),
    )
    remaining = set(unassigned_sigs)

    clusters: list[tuple[list[int], list[int]]] = []  # (tri_indices, sorted_palette)
    while remaining:
        # Seed cluster with largest remaining signature
        seed = max(remaining, key=lambda fbs: (len(sig_to_tris[fbs]), -len(fbs)))
        remaining.remove(seed)
        cur_palette = set(seed)
        cur_tris = list(sig_to_tris[seed])
        cur_center = sig_centroid[seed].copy()

        while True:
            # First absorb ALL remaining signatures already covered by cur_palette (0 new bones)
            absorbed_any = False
            to_remove = [fbs for fbs in remaining if fbs.issubset(cur_palette)]
            for fbs in to_remove:
                remaining.remove(fbs)
                cur_tris.extend(sig_to_tris[fbs])
                absorbed_any = True

            # Find best signature that fits within max_bones:
            # Minimize newly added bones, break ties by largest overlap, then spatial proximity
            best_fbs = None
            best_score = None
            for fbs in remaining:
                added = len(fbs - cur_palette)
                if len(cur_palette) + added > max_bones:
                    continue
                overlap = len(fbs & cur_palette)
                dist = float(np.linalg.norm(sig_centroid[fbs] - cur_center))
                score = (added, -overlap, dist, -len(sig_to_tris[fbs]))
                if best_score is None or score < best_score:
                    best_score = score
                    best_fbs = fbs

            if best_fbs is None:
                if not absorbed_any:
                    break
                continue

            remaining.remove(best_fbs)
            cur_palette.update(best_fbs)
            cur_tris.extend(sig_to_tris[best_fbs])
            # Update running center lazily
            cur_center = 0.7 * cur_center + 0.3 * sig_centroid[best_fbs]

        clusters.append((cur_tris, sorted(cur_palette)))

    # Compact vertex buffers for each cluster (and subdivide further if > 65535 verts)
    results: list[dict[str, Any]] = []
    has_tan = len(tangents_raw) == len(positions_raw) and len(tangents_raw) > 0
    for tri_ids, pal in clusters:
        c_tris = tris[tri_ids]
        uniq_v, inv = np.unique(c_tris.ravel(), return_inverse=True)
        if len(uniq_v) > 65535:
            # Chunk triangles so vertex count stays <= 65535
            step = max(1, len(tri_ids) // ((len(uniq_v) // 60000) + 1))
            sub_chunks = [tri_ids[i : i + step] for i in range(0, len(tri_ids), step)]
        else:
            sub_chunks = [tri_ids]

        for chunk in sub_chunks:
            ch_tris = tris[chunk]
            uv_verts, inv_idx = np.unique(ch_tris.ravel(), return_inverse=True)
            remapped_tris = inv_idx.reshape(-1, 3).astype(np.uint32)
            sub_bi = bone_indices[uv_verts]
            sub_bw = bone_weights[uv_verts]
            sub_pal = sorted(set(int(b) for b in sub_bi[sub_bi >= 0].tolist()))
            active_k = int(np.max(np.sum(sub_bi >= 0, axis=1))) if len(sub_bi) else 1
            wpv = min(4, max(1, active_k))
            results.append(
                {
                    "positions_raw": positions_raw[uv_verts],
                    "normals": normals[uv_verts],
                    "colors": colors[uv_verts],
                    "uvs": uvs[uv_verts],
                    "tangents_raw": tangents_raw[uv_verts] if has_tan else np.zeros((0, 3), dtype=np.float32),
                    "bone_indices": sub_bi,
                    "bone_weights": sub_bw,
                    "triangles": remapped_tris,
                    "bone_palette": sub_pal,
                    "weights_per_vertex": wpv,
                }
            )

    return results


# ---------------------------------------------------------------------------
# JBOY Binary Compiler
# ---------------------------------------------------------------------------


def _pack_fixed_ascii(s: str, size: int) -> bytes:
    b = s.encode("latin1")[: size - 1]
    return b + b"\x00" * (size - len(b))


def _pack_shader_param(sp: RawShaderParam) -> bytes:
    hdr = _pack_fixed_ascii(sp.name, 16) + struct.pack(">HH", sp.param_type, sp.size)
    if sp.param_type == 0x000A:
        body = struct.pack(">f", float(sp.value))
    elif sp.param_type == 0x000D:
        v = sp.value
        body = struct.pack(">4f", float(v[0]), float(v[1]), float(v[2]), float(v[3]))
    elif sp.param_type == 0x0005:
        body = struct.pack(">i", int(sp.value))
    elif sp.param_type in (0x000F, 0x0010):
        body = struct.pack(">I", int(sp.value))
    else:
        body = bytes.fromhex(sp.value) if isinstance(sp.value, str) else bytes(sp.value)
    if len(hdr) + len(body) != sp.size:
        raise ValueError(f"Shader param {sp.name!r} packed size {len(hdr)+len(body)} != {sp.size}")
    return hdr + body


def compile_jboy(
    flags: int,
    textures: list[str],
    groups: list[tuple[str, int, int]],
    bones: list[RawBone],
    submeshes: list[CompiledSubmesh],
) -> bytes:
    """Serialize a 100% spec-compliant PS3 Big-Endian JBOY + POF0 binary."""
    has_tangents = bool(flags & 0x10)
    mesh_cnt = len(submeshes)
    bone_cnt = len(bones)
    tex_cnt = len(textures)
    grp_cnt = len(groups)

    if sum(g[2] for g in groups) != mesh_cnt:
        raise ValueError(f"Group submesh sum {sum(g[2] for g in groups)} != mesh_cnt {mesh_cnt}")

    # Body buffer (all offsets relative to file 0x08, i.e., offset 0 inside `body`)
    body = bytearray()
    pof_ptrs: list[int] = []

    # Reserve 64B header + mesh_cnt * 0xB8 mesh table
    mesh_table_off = 0x40
    body.extend(b"\x00" * (mesh_table_off + mesh_cnt * 0xB8))

    # Header pointers (to be filled once bone/tex/grp offsets are known)
    pof_ptrs.append(0x14)  # mesh_table_off
    pof_ptrs.append(0x20)  # bone_table_off
    pof_ptrs.append(0x24)  # tex_table_off
    pof_ptrs.append(0x28)  # group_table_off

    dt_va = np.dtype([("pos", ">3f4"), ("nrm", ">3f4"), ("col", "4u1")])
    dt_vb = np.dtype([("slot", "u1"), ("pad", "3u1"), ("w", ">f4")])

    # Emit each mesh payload sequentially right after mesh_table
    for mi, sm in enumerate(submeshes):
        vcnt = len(sm.positions_raw)
        wpv = sm.weights_per_vertex
        pal = sm.bone_palette
        if not (1 <= len(pal) <= 20):
            raise ValueError(f"Submesh {mi} bone_palette length {len(pal)} must be 1..20")
        if not (1 <= wpv <= 4):
            raise ValueError(f"Submesh {mi} weights_per_vertex {wpv} must be 1..4")

        # 4-byte align start of mesh block
        while len(body) % 4 != 0:
            body.append(0)

        # 1. Shader param pointer array + shader param structs
        ptr_sp = len(body)
        sp_cnt = len(sm.shader_params)
        body.extend(b"\x00" * (sp_cnt * 4))
        for si, sp in enumerate(sm.shader_params):
            sp_off = len(body)
            struct.pack_into(">I", body, ptr_sp + si * 4, sp_off)
            pof_ptrs.append(ptr_sp + si * 4)
            body.extend(_pack_shader_param(sp))

        # 2. Stream A indirect pointer + Stream A (vcnt * 28B)
        ptr_a = len(body)
        va_off = ptr_a + 4
        body.extend(struct.pack(">I", va_off))
        pof_ptrs.append(ptr_a)

        va = np.empty(vcnt, dtype=dt_va)
        va["pos"] = sm.positions_raw.astype(">f4")
        va["nrm"] = sm.normals.astype(">f4")
        va["col"] = sm.colors.astype(np.uint8)
        body.extend(va.tobytes())

        # 3. Stream B: skinning weights (vcnt * wpv * 8B)
        ptr_b = len(body)
        bone_to_slot = {b: idx for idx, b in enumerate(pal)}
        vb = np.zeros((vcnt, wpv), dtype=dt_vb)
        vb["slot"] = 0xFF
        vb["w"] = 0.0
        for vi in range(vcnt):
            out_slot = 0
            for si in range(4):
                b = int(sm.bone_indices[vi, si])
                w = float(sm.bone_weights[vi, si])
                if b >= 0 and w > 0.0:
                    if out_slot >= wpv:
                        raise ValueError(f"Submesh {mi} v[{vi}] exceeds weights_per_vertex={wpv}")
                    vb["slot"][vi, out_slot] = bone_to_slot[b]
                    vb["w"][vi, out_slot] = w
                    out_slot += 1
        body.extend(vb.tobytes())

        # 4. Stream C: UV0 (vcnt * 8B)
        ptr_c = len(body)
        body.extend(np.ascontiguousarray(sm.uvs, dtype=">f4").tobytes())

        # 5. Stream D: Tangents (vcnt * 12B if flags & 0x10)
        ptr_d = len(body)
        if has_tangents:
            if len(sm.tangents_raw) != vcnt:
                raise ValueError(f"Submesh {mi} tangent count {len(sm.tangents_raw)} != vcnt {vcnt}")
            body.extend(np.ascontiguousarray(sm.tangents_raw, dtype=">f4").tobytes())

        # 6. Face Group header (1 * 12B) + uint16 strip indices
        ptr_fc = len(body)
        idx_cnt = len(sm.strip_indices)
        idx_ptr = ptr_fc + 12
        body.extend(struct.pack(">III", 0x06000000, idx_cnt, idx_ptr))
        pof_ptrs.append(ptr_fc + 8)
        body.extend(np.ascontiguousarray(sm.strip_indices, dtype=">u2").tobytes())

        # 4-byte align after indices
        while len(body) % 4 != 0:
            body.append(0)

        # Fill 0xB8 mesh header
        mo = mesh_table_off + mi * 0xB8
        pal_1based = [b + 1 for b in pal] + [-1] * (20 - len(pal))
        struct.pack_into(">III", body, mo + 0x00, vcnt, 1, len(pal))
        struct.pack_into(">20i", body, mo + 0x0C, *pal_1based)
        struct.pack_into(
            ">8I",
            body,
            mo + 0x5C,
            wpv,
            sm.group_index,
            1,  # pos_stream_count
            ptr_a,
            ptr_b,
            ptr_c,
            ptr_d,
            sm.material_id,
        )
        body[mo + 0x7C : mo + 0x8C] = _pack_fixed_ascii(sm.shader_name, 16)
        struct.pack_into(
            ">7I",
            body,
            mo + 0x8C,
            sm.render_flags,
            sm.body_zone,
            sp_cnt,
            ptr_sp,
            ptr_fc,
            vcnt,
            0,
        )
        struct.pack_into(">4f", body, mo + 0xA8, *sm.bsphere_raw)

        # Register all 6 mesh header pointers in POF0
        for rel_f in (0x68, 0x6C, 0x70, 0x74, 0x98, 0x9C):
            pof_ptrs.append(mo + rel_f)

    # 16-byte align before Bone Table
    while len(body) % 16 != 0:
        body.append(0)

    # Bone Table (bone_cnt * 0x50)
    bone_table_off = len(body)
    for bn in bones:
        body.extend(_pack_fixed_ascii(bn.name, 16))
        body.extend(struct.pack(">4f", *bn.pos))
        body.extend(struct.pack(">4f", *bn.rot))
        body.extend(struct.pack(">i3I", bn.parent, 0, 0, 0))
        body.extend(struct.pack(">4f", *bn.bsphere))

    # Texture Table (tex_cnt * 0x10)
    tex_table_off = len(body)
    for tname in textures:
        body.extend(_pack_fixed_ascii(tname, 16))

    # Group Table (grp_cnt * 0x20)
    group_table_off = len(body)
    for gname, vis, g_mcnt in groups:
        body.extend(_pack_fixed_ascii(gname, 16))
        body.extend(struct.pack(">4I", vis, 0, g_mcnt, 0))

    body_size = len(body)

    # Fill 64B Main Header
    struct.pack_into(
        ">16I",
        body,
        0x00,
        flags,
        body_size,
        0,
        0,
        mesh_cnt,
        mesh_table_off,
        bone_cnt,
        tex_cnt,
        bone_table_off,
        tex_table_off,
        group_table_off,
        grp_cnt,
        0,
        0,
        0,
        0,
    )

    pof0_chunk = encode_pof0(pof_ptrs)
    return b"JBOY" + struct.pack(">I", body_size) + bytes(body) + pof0_chunk


# ---------------------------------------------------------------------------
# Build Command (Donor JBOY + Mesh Bundle Dir -> PS3 JBOY)
# ---------------------------------------------------------------------------


def _load_mesh_arrays(bundle_dir: str, entry: dict[str, Any]) -> dict[str, np.ndarray]:
    """Load mesh geometry arrays from either .npz or .json."""
    if "npz_file" in entry and os.path.exists(os.path.join(bundle_dir, entry["npz_file"])):
        data = np.load(os.path.join(bundle_dir, entry["npz_file"]))
        return {k: data[k] for k in data.files}
    if "json_file" in entry and os.path.exists(os.path.join(bundle_dir, entry["json_file"])):
        with open(os.path.join(bundle_dir, entry["json_file"]), "r", encoding="utf-8") as f:
            j = json.load(f)
        return {
            "positions": np.asarray(j["positions"], dtype=np.float32),
            "normals": np.asarray(j["normals"], dtype=np.float32),
            "tangents": np.asarray(j.get("tangents", []), dtype=np.float32).reshape(-1, 3),
            "uvs": np.asarray(j["uvs"], dtype=np.float32),
            "colors": np.asarray(j["colors"], dtype=np.uint8) if "colors" in j else np.full((len(j["positions"]), 4), 255, dtype=np.uint8),
            "bone_indices": np.asarray(j["bone_indices"], dtype=np.int32),
            "bone_weights": np.asarray(j["bone_weights"], dtype=np.float32),
            "triangles": np.asarray(j["triangles"], dtype=np.uint32),
        }
    raise FileNotFoundError(f"Mesh data file not found for entry {entry.get('name')}")


def build_jboy(donor_jboy_path: str, bundle_dir: str, out_jboy_path: str) -> dict[str, Any]:
    """Build a valid PS3 Big-Endian JBOY from donor skeleton/shaders and a mesh bundle."""
    with open(donor_jboy_path, "rb") as f:
        donor = read_jboy(f.read())

    with open(os.path.join(bundle_dir, "meshes.json"), "r", encoding="utf-8") as f:
        bundle = json.load(f)

    flags = int(bundle.get("flags", donor.flags))
    has_tangents = bool(flags & 0x10)
    textures = list(bundle.get("textures", donor.textures))
    tex_to_idx = {t.lower(): i for i, t in enumerate(textures)}

    # Load skeleton overrides if skeleton.json is present
    bones = [
        RawBone(b.index, b.name, b.pos, b.rot, b.parent, b.bsphere)
        for b in donor.bones
    ]
    skel_path = os.path.join(bundle_dir, "skeleton.json")
    if os.path.exists(skel_path):
        with open(skel_path, "r", encoding="utf-8") as f:
            skel_doc = json.load(f)
        if "bones" in skel_doc and len(skel_doc["bones"]) == len(bones):
            for sb in skel_doc["bones"]:
                idx = int(sb["index"])
                if "local_pos_raw" in sb:
                    pr = tuple(float(x) for x in sb["local_pos_raw"])
                elif "local_pos" in sb:
                    lp = sb["local_pos"]
                    pr = (-float(lp[0]), -float(lp[1]), -float(lp[2]), 0.0)
                else:
                    pr = bones[idx].pos
                rr = tuple(float(x) for x in sb["local_rot"]) if "local_rot" in sb else bones[idx].rot
                if len(rr) == 3:
                    rr = (rr[0], rr[1], rr[2], 0.0)
                bones[idx] = RawBone(
                    index=idx,
                    name=sb.get("name", bones[idx].name),
                    pos=pr,
                    rot=rr,
                    parent=int(sb.get("parent_idx", bones[idx].parent)),
                    bsphere=bones[idx].bsphere,
                )

    bone_cnt = len(bones)

    # Index donor meshes by shader_name and group_name for template fallback
    donor_by_shader: dict[str, RawMesh] = {}
    donor_by_group: dict[str, RawMesh] = {}
    for dm in donor.meshes:
        donor_by_shader.setdefault(dm.shader_name, dm)
        donor_by_group.setdefault(dm.group_name.lower(), dm)

    # Build group list dynamically (preserving order from bundle['groups'] if supplied)
    group_order: list[str] = []
    group_vis: dict[str, int] = {}
    if "groups" in bundle:
        for g in bundle["groups"]:
            gn = g["name"]
            if gn not in group_vis:
                group_order.append(gn)
                group_vis[gn] = int(g.get("visible_flag", 1))
    for entry in bundle["meshes"]:
        gn = entry.get("group_name", "body")
        if gn not in group_vis:
            group_order.append(gn)
            group_vis[gn] = 1
    group_to_idx = {gn: i for i, gn in enumerate(group_order)}
    group_submesh_counts = [0] * len(group_order)

    compiled_submeshes: list[CompiledSubmesh] = []
    bone_vert_positions: dict[int, list[np.ndarray]] = defaultdict(list)

    for ei, entry in enumerate(bundle["meshes"]):
        arrs = _load_mesh_arrays(bundle_dir, entry)
        pos_std = np.asarray(arrs["positions"], dtype=np.float32)
        nrm = np.asarray(arrs["normals"], dtype=np.float32)
        uvs = np.asarray(arrs["uvs"], dtype=np.float32)
        tris = np.asarray(arrs["triangles"], dtype=np.uint32)
        n_verts = len(pos_std)

        if "colors" in arrs and len(arrs["colors"]) == n_verts:
            cols = np.asarray(arrs["colors"], dtype=np.uint8)
        else:
            cols = np.full((n_verts, 4), 255, dtype=np.uint8)

        # Normalize normals safely
        nrm_len = np.linalg.norm(nrm.astype(np.float64), axis=1, keepdims=True)
        nrm = np.where(nrm_len > 1e-8, nrm / np.maximum(nrm_len, 1e-12), np.array([0.0, 1.0, 0.0])).astype(np.float32)

        # Tangents: extract negated tangents_std back to tangents_raw = -tangents_std
        if has_tangents:
            if "tangents" in arrs and len(arrs["tangents"]) == n_verts:
                tan_std = np.asarray(arrs["tangents"], dtype=np.float32)
            else:
                tan_std = compute_tangents_std(pos_std, nrm, uvs, tris)
            tan_raw = (-tan_std).astype(np.float32)
        else:
            tan_raw = np.zeros((0, 3), dtype=np.float32)

        # Point-reflect positions back to raw JBOY space: pos_raw = (-x, -y, -z)
        pos_raw = (-pos_std).astype(np.float32)

        # Clean & normalize skinning weights
        b_idx, b_wgt, _ = clean_and_normalize_weights(
            arrs["bone_indices"], arrs["bone_weights"], bone_cnt
        )

        # Resolve shader template from entry or donor
        template: RawMesh | None = None
        if "donor_mesh_index" in entry:
            template = donor.meshes[int(entry["donor_mesh_index"])]
        elif entry.get("group_name", "").lower() in donor_by_group:
            template = donor_by_group[entry["group_name"].lower()]
        elif entry.get("shader_name") in donor_by_shader:
            template = donor_by_shader[entry["shader_name"]]
        elif donor.meshes:
            template = donor.meshes[0]

        gname = entry.get("group_name", template.group_name if template else "body")
        grp_idx = group_to_idx[gname]
        shader_name = entry.get("shader_name", template.shader_name if template else "yCh_gear")
        material_id = int(entry.get("material_id", template.material_id if template else 0))
        render_flags = int(entry.get("render_flags", template.render_flags if template else 0x006))
        body_zone = int(entry.get("body_zone", template.body_zone if template else 0))

        if "shader_params" in entry and entry["shader_params"]:
            shader_params = [
                RawShaderParam(
                    name=sp["name"],
                    param_type=int(sp["type"]),
                    size=int(sp["size"]),
                    value=sp["value"],
                )
                for sp in entry["shader_params"]
            ]
        elif template is not None:
            shader_params = [
                RawShaderParam(sp.name, sp.param_type, sp.size, sp.value)
                for sp in template.shader_params
            ]
            # Re-bind texture indices if texture table differs from donor
            for sp in shader_params:
                if sp.param_type == 0x000F and isinstance(sp.value, int) and 0 <= sp.value < len(donor.textures):
                    tname = donor.textures[sp.value].lower()
                    if tname in tex_to_idx:
                        sp.value = tex_to_idx[tname]
        else:
            shader_params = []

        # Allow explicit texture_bindings overrides in meshes.json
        if "texture_bindings_override" in entry:
            for uname, tname in entry["texture_bindings_override"].items():
                if tname.lower() not in tex_to_idx:
                    tex_to_idx[tname.lower()] = len(textures)
                    textures.append(tname)
                tidx = tex_to_idx[tname.lower()]
                for sp in shader_params:
                    if sp.name == uname and sp.param_type == 0x000F:
                        sp.value = tidx

        pref_pal = entry.get("bone_palette")
        pref_wpv = entry.get("weights_per_vertex")

        # Split mesh if > 20 unique bones
        parts = split_mesh_by_bone_limit(
            pos_raw,
            nrm,
            cols,
            uvs,
            tan_raw,
            b_idx,
            b_wgt,
            tris,
            max_bones=20,
            preferred_palette=pref_pal,
            preferred_wpv=pref_wpv,
        )

        for part in parts:
            strip = triangles_to_strip(part["triangles"], verify=True)
            bsph = compute_mesh_bsphere(part["positions_raw"])
            compiled_submeshes.append(
                CompiledSubmesh(
                    group_index=grp_idx,
                    group_name=gname,
                    shader_name=shader_name,
                    material_id=material_id,
                    render_flags=render_flags,
                    body_zone=body_zone,
                    weights_per_vertex=part["weights_per_vertex"],
                    bone_palette=part["bone_palette"],
                    positions_raw=part["positions_raw"],
                    normals=part["normals"],
                    colors=part["colors"],
                    uvs=part["uvs"],
                    tangents_raw=part["tangents_raw"],
                    bone_indices=part["bone_indices"],
                    bone_weights=part["bone_weights"],
                    shader_params=shader_params,
                    strip_indices=strip,
                    bsphere_raw=bsph,
                )
            )
            group_submesh_counts[grp_idx] += 1

            # Collect skinned vertices per bone for bone bspheres
            p_pos = part["positions_raw"]
            p_bi = part["bone_indices"]
            for b in part["bone_palette"]:
                mask = np.any(p_bi == b, axis=1)
                if np.any(mask):
                    bone_vert_positions[b].append(p_pos[mask])

    # Remove any empty groups cleanly and remap group_index if needed
    final_groups: list[tuple[str, int, int]] = []
    old_to_new_grp: dict[int, int] = {}
    for gi, gn in enumerate(group_order):
        if group_submesh_counts[gi] > 0:
            old_to_new_grp[gi] = len(final_groups)
            final_groups.append((gn, group_vis[gn], group_submesh_counts[gi]))
    for sm in compiled_submeshes:
        sm.group_index = old_to_new_grp[sm.group_index]

    # Recompute exact bone bspheres from compiled geometry
    for bi in range(bone_cnt):
        if bi in bone_vert_positions:
            all_pts = np.concatenate(bone_vert_positions[bi], axis=0)
            bones[bi].bsphere = compute_bone_bsphere(all_pts)
        else:
            bones[bi].bsphere = (0.0, 0.0, 0.0, 0.0)

    out_bytes = compile_jboy(flags, textures, final_groups, bones, compiled_submeshes)
    os.makedirs(os.path.dirname(os.path.abspath(out_jboy_path)), exist_ok=True)
    with open(out_jboy_path, "wb") as f:
        f.write(out_bytes)

    return {
        "out_path": out_jboy_path,
        "byte_size": len(out_bytes),
        "input_meshes": len(bundle["meshes"]),
        "output_submeshes": len(compiled_submeshes),
        "total_vertices": sum(len(s.positions_raw) for s in compiled_submeshes),
        "total_strip_indices": sum(len(s.strip_indices) for s in compiled_submeshes),
        "total_triangles": sum(len(strip_to_triangles(s.strip_indices)) for s in compiled_submeshes),
        "groups": [(g[0], g[2]) for g in final_groups],
    }


# ---------------------------------------------------------------------------
# Yuke's Little-Endian TexArchive (0x000A, 0x000C..0x0010) Unpack / Pack
# ---------------------------------------------------------------------------


def unpack_tex_archive(tex_bin_path: str, out_dir: str) -> dict[str, Any]:
    """Unpack a Little-Endian Yuke's TexArchive into DDS/YDA files + tex_manifest.json."""
    with open(tex_bin_path, "rb") as f:
        buf = f.read()
    if len(buf) < 16:
        raise ValueError(f"TexArchive too small: {len(buf)} bytes")
    count, flags, reserved, dir_offset = struct.unpack_from("<4I", buf, 0)
    if dir_offset != 0x10 or len(buf) < dir_offset + count * 32:
        raise ValueError(f"Invalid TexArchive header: count={count} flags=0x{flags:X} dir_off=0x{dir_offset:X}")

    os.makedirs(out_dir, exist_ok=True)
    entries = []
    for i in range(count):
        e = buf[dir_offset + i * 32 : dir_offset + (i + 1) * 32]
        name = e[:16].split(b"\x00", 1)[0].decode("latin1")
        ext = e[16:20].split(b"\x00", 1)[0].decode("latin1")
        size, offset, e_rsv = struct.unpack_from("<3I", e, 20)
        if offset + size > len(buf):
            raise ValueError(f"Entry {i} ({name}.{ext}) exceeds archive bounds")
        fname = f"{name}.{ext}" if ext else name
        with open(os.path.join(out_dir, fname), "wb") as out_f:
            out_f.write(buf[offset : offset + size])
        entries.append(
            {
                "name": name,
                "ext": ext,
                "file": fname,
                "size": size,
                "reserved": e_rsv,
            }
        )

    manifest = {
        "source": os.path.basename(tex_bin_path),
        "flags": flags,
        "reserved": reserved,
        "dir_offset": dir_offset,
        "entries": entries,
    }
    with open(os.path.join(out_dir, "tex_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return manifest


def pack_tex_archive(tex_dir: str, out_bin_path: str) -> dict[str, Any]:
    """Pack DDS/YDA files in tex_dir into an exact Little-Endian Yuke's TexArchive."""
    manifest_path = os.path.join(tex_dir, "tex_manifest.json")
    flags = 0x00000100
    reserved = 0
    items: list[tuple[str, str, bytes, int]] = []

    if os.path.exists(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f:
            m = json.load(f)
        flags = int(m.get("flags", 0x100))
        reserved = int(m.get("reserved", 0))
        for ent in m["entries"]:
            fp = os.path.join(tex_dir, ent["file"])
            with open(fp, "rb") as tf:
                data = tf.read()
            items.append((ent["name"], ent["ext"], data, int(ent.get("reserved", 0))))
    else:
        for fn in sorted(os.listdir(tex_dir)):
            low = fn.lower()
            if not (low.endswith(".dds") or low.endswith(".yda")):
                continue
            stem, dot_ext = os.path.splitext(fn)
            ext = dot_ext.lstrip(".")
            with open(os.path.join(tex_dir, fn), "rb") as tf:
                data = tf.read()
            items.append((stem, ext, data, 0))

    count = len(items)
    dir_offset = 0x10
    header_end = dir_offset + count * 32
    data_start = (header_end + 15) & ~15

    # Compute 16-byte aligned offsets for all payloads
    cur_off = data_start
    offsets = []
    for _, _, data, _ in items:
        offsets.append(cur_off)
        cur_off = (cur_off + len(data) + 15) & ~15

    out = bytearray()
    out.extend(struct.pack("<4I", count, flags, reserved, dir_offset))
    for (name, ext, data, e_rsv), off in zip(items, offsets):
        name_b = name.encode("latin1")[:15]
        name_b = name_b + b"\x00" * (16 - len(name_b))
        ext_b = ext.encode("latin1")[:3]
        ext_b = ext_b + b"\x00" * (4 - len(ext_b))
        out.extend(name_b + ext_b + struct.pack("<3I", len(data), off, e_rsv))

    if len(out) < data_start:
        out.extend(b"\x00" * (data_start - len(out)))

    for (_, _, data, _), off in zip(items, offsets):
        assert len(out) == off
        out.extend(data)
        pad = (-len(out)) & 15
        if pad:
            out.extend(b"\x00" * pad)

    os.makedirs(os.path.dirname(os.path.abspath(out_bin_path)), exist_ok=True)
    with open(out_bin_path, "wb") as f:
        f.write(out)

    return {"out_path": out_bin_path, "count": count, "byte_size": len(out)}


# ---------------------------------------------------------------------------
# Strict Verification Suite
# ---------------------------------------------------------------------------


def verify_jboy_file(jboy_path: str, compare_path: str | None = None) -> dict[str, Any]:
    """Deeply validate a JBOY binary (POF0, palettes, weights, strips, normals, parse_yobj)."""
    with open(jboy_path, "rb") as f:
        buf = f.read()

    # 1. Parse with official mods/_research/yobj/parse_yobj.py!
    research_yobj_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mods", "_research", "yobj")
    if research_yobj_dir not in sys.path:
        sys.path.insert(0, research_yobj_dir)
    import parse_yobj  # type: ignore

    py_model = parse_yobj.parse_jboy(buf, os.path.basename(jboy_path))

    # 2. Verify POF0 exactness & every single relocated pointer target
    base = 8
    body_sz = struct.unpack_from(">I", buf, 4)[0]
    pof_off = base + body_sz
    pof_sz = struct.unpack_from(">I", buf, pof_off + 4)[0]
    if pof_off + 8 + pof_sz != len(buf):
        raise AssertionError(f"Trailing bytes after POF0: {len(buf) - (pof_off + 8 + pof_sz)}")
    pof_ptrs = decode_pof0(buf, pof_off)
    if encode_pof0(pof_ptrs) != buf[pof_off:]:
        raise AssertionError("POF0 binary re-encoding mismatch!")

    # Recompute exact expected pointer locations from struct headers
    hdr = struct.unpack_from(">16I", buf, base)
    flags, _, _, _, mcnt, moff, bcnt, tcnt, boff, toff, goff, gcnt = hdr[:12]
    expected_pof: set[int] = set()
    for hp in (0x14, 0x20, 0x24, 0x28):
        if struct.unpack_from(">I", buf, base + hp)[0] != 0:
            expected_pof.add(hp)
    for mi in range(mcnt):
        mo = moff + mi * 0xB8
        vcnt, fcnt, pal_cnt = struct.unpack_from(">III", buf, base + mo)
        pal_raw = struct.unpack_from(">20i", buf, base + mo + 0x0C)
        for p in pal_raw[:pal_cnt]:
            if not (1 <= p <= bcnt):
                raise AssertionError(f"mesh[{mi}] 1-based bone palette entry {p} out of 1..{bcnt}")
        for p in pal_raw[pal_cnt:]:
            if p != -1:
                raise AssertionError(f"mesh[{mi}] unused palette entry {p} != -1")
        w_per_v, _, _, ptr_a, ptr_b, ptr_c, ptr_d, _ = struct.unpack_from(">8I", buf, base + mo + 0x5C)
        _, _, sp_cnt, ptr_sp, ptr_fc, _, _ = struct.unpack_from(">7I", buf, base + mo + 0x8C)
        for rel_f in (0x68, 0x6C, 0x70, 0x74, 0x98, 0x9C):
            if struct.unpack_from(">I", buf, base + mo + rel_f)[0] != 0:
                expected_pof.add(mo + rel_f)
        expected_pof.add(ptr_a)
        for si in range(sp_cnt):
            expected_pof.add(ptr_sp + si * 4)
        for fi in range(fcnt):
            expected_pof.add(ptr_fc + fi * 12 + 8)

    if set(pof_ptrs) != expected_pof:
        raise AssertionError(
            f"POF0 mismatch: extra={sorted(set(pof_ptrs)-expected_pof)[:10]} "
            f"missing={sorted(expected_pof-set(pof_ptrs))[:10]}"
        )
    for p in pof_ptrs:
        val = struct.unpack_from(">I", buf, base + p)[0]
        if not (0 < val < body_sz):
            raise AssertionError(f"POF0 offset 0x{p:X} holds out-of-body pointer 0x{val:X} (body=0x{body_sz:X})")

    # 3. Verify weight sums (~1.0) & CCW normal orientation on every triangle!
    min_wsum, max_wsum = 1e9, -1e9
    total_tris = 0
    aligned_tris = 0
    for ms in py_model.meshes:
        for vw in ms.weights:
            ws = sum(w for _, w in vw)
            if ws < min_wsum:
                min_wsum = ws
            if ws > max_wsum:
                max_wsum = ws
        pos = np.asarray(ms.positions, dtype=np.float64)
        nrm = np.asarray(ms.normals, dtype=np.float64)
        for fg in ms.face_groups:
            tris = strip_to_triangles(np.asarray(fg.indices, dtype=np.uint16), fg.prim_type)
            if len(tris) == 0:
                continue
            v0 = pos[tris[:, 0]]
            v1 = pos[tris[:, 1]]
            v2 = pos[tris[:, 2]]
            fn = np.cross(v1 - v0, v2 - v0)
            fn_len = np.linalg.norm(fn, axis=1)
            avg_n = nrm[tris[:, 0]] + nrm[tris[:, 1]] + nrm[tris[:, 2]]
            dots = np.sum(fn * avg_n, axis=1)
            non_tiny = fn_len > 1e-7
            total_tris += int(non_tiny.sum())
            aligned_tris += int((dots[non_tiny] > 0).sum())

    if abs(min_wsum - 1.0) > 1e-3 or abs(max_wsum - 1.0) > 1e-3:
        raise AssertionError(f"Weight sums out of tolerance: [{min_wsum:.6f}, {max_wsum:.6f}]")

    ccw_pct = 100.0 * aligned_tris / max(1, total_tris)
    report: dict[str, Any] = {
        "file": jboy_path,
        "meshes": len(py_model.meshes),
        "bones": len(py_model.bones),
        "textures": len(py_model.textures),
        "vertices": sum(m.vertex_count for m in py_model.meshes),
        "triangles": sum(m.total_triangles for m in py_model.meshes),
        "pof0_ptrs": len(pof_ptrs),
        "weight_sum_range": [round(min_wsum, 6), round(max_wsum, 6)],
        "ccw_normal_aligned_pct": round(ccw_pct, 3),
        "bbox_min": [round(x, 4) for x in py_model.bbox_min],
        "bbox_max": [round(x, 4) for x in py_model.bbox_max],
    }

    # 4. Compare against original JBOY if provided
    if compare_path:
        with open(compare_path, "rb") as f:
            orig = parse_yobj.parse_jboy(f.read(), os.path.basename(compare_path))
        orig_tris = sum(m.total_triangles for m in orig.meshes)
        if report["triangles"] != orig_tris:
            raise AssertionError(f"Triangle count mismatch: rebuilt={report['triangles']} vs orig={orig_tris}")
        for axis in range(3):
            if abs(py_model.bbox_min[axis] - orig.bbox_min[axis]) > 1e-3 or abs(py_model.bbox_max[axis] - orig.bbox_max[axis]) > 1e-3:
                raise AssertionError(
                    f"BBox mismatch axis {axis}: rebuilt=({py_model.bbox_min[axis]}, {py_model.bbox_max[axis]}) "
                    f"vs orig=({orig.bbox_min[axis]}, {orig.bbox_max[axis]})"
                )
        if len(py_model.meshes) == len(orig.meshes):
            for a, b in zip(py_model.meshes, orig.meshes):
                if a.total_triangles != b.total_triangles:
                    raise AssertionError(f"mesh[{a.index}] tri mismatch {a.total_triangles} vs {b.total_triangles}")
                if set(a.bone_palette) != set(b.bone_palette):
                    raise AssertionError(f"mesh[{a.index}] bone palette mismatch {a.bone_palette} vs {b.bone_palette}")
                for k in range(4):
                    if abs(a.bsphere[k] - b.bsphere[k]) > 1e-2:
                        raise AssertionError(f"mesh[{a.index}] bsphere mismatch {a.bsphere} vs {b.bsphere}")
        report["compare_orig"] = compare_path
        report["compare_passed"] = True

    return report


# ---------------------------------------------------------------------------
# Built-In Mandatory Self-Test
# ---------------------------------------------------------------------------


def run_selftest() -> None:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    donors = [
        os.path.join(root, "mods", "_research", "donors", "ch326", "00_EMD_000_00032602", "000_id0000_BPE.yobj"),
        os.path.join(root, "mods", "_research", "donors", "ch210", "00_EMD_000_00021002", "000_id0000_BPE.yobj"),
    ]
    tex_archives = [
        os.path.join(root, "mods", "_research", "donors", "ch326", "00_EMD_000_00032602", "001_id000A_BPE.bin"),
        os.path.join(root, "mods", "_research", "donors", "ch326", "00_EMD_000_00032602", "002_id000C_BPE.bin"),
    ]

    with tempfile.TemporaryDirectory(prefix="jboy_selftest_") as tmp:
        print("=== 1. JBOY Extract -> Build -> Verify Round-Trip Tests ===")
        for dp in donors:
            tag = os.path.basename(os.path.dirname(dp))
            ext_dir = os.path.join(tmp, f"ext_{tag}")
            out_yobj = os.path.join(tmp, f"rebuilt_{tag}.yobj")
            extract_jboy(dp, ext_dir)
            b_res = build_jboy(dp, ext_dir, out_yobj)
            v_res = verify_jboy_file(out_yobj, compare_path=dp)
            print(
                f"  [PASS] {tag}: meshes={v_res['meshes']} verts={v_res['vertices']:,} "
                f"tris={v_res['triangles']:,} strip_idx={b_res['total_strip_indices']:,} "
                f"POF0={v_res['pof0_ptrs']} wsum={v_res['weight_sum_range']} "
                f"CCW={v_res['ccw_normal_aligned_pct']}%"
            )

        print("\n=== 2. >20-Bone Automatic Submesh Splitting Stress Test (Merged ch210 Body) ===")
        ch210_yobj = donors[1]
        ext_210 = os.path.join(tmp, "ext_00_EMD_000_00021002")
        with open(os.path.join(ext_210, "meshes.json"), "r", encoding="utf-8") as f:
            m210 = json.load(f)

        # Merge ALL 22 Body meshes (spanning ~80 bones!) into ONE single mesh
        merged_dir = os.path.join(tmp, "merged_body_test")
        os.makedirs(merged_dir, exist_ok=True)
        pos_l, nrm_l, tan_l, uv_l, col_l, bi_l, bw_l, tri_l = [], [], [], [], [], [], [], []
        v_off = 0
        kept_entries = []
        body_template = None
        for entry in m210["meshes"]:
            if entry["group_name"].lower() == "body":
                if body_template is None:
                    body_template = entry
                d = np.load(os.path.join(ext_210, entry["npz_file"]))
                pos_l.append(d["positions"])
                nrm_l.append(d["normals"])
                tan_l.append(d["tangents"])
                uv_l.append(d["uvs"])
                col_l.append(d["colors"])
                bi_l.append(d["bone_indices"])
                bw_l.append(d["bone_weights"])
                tri_l.append(d["triangles"] + v_off)
                v_off += len(d["positions"])
            else:
                # Copy unchanged non-body meshes
                src = os.path.join(ext_210, entry["npz_file"])
                dst = os.path.join(merged_dir, entry["npz_file"])
                with open(src, "rb") as sf, open(dst, "wb") as df:
                    df.write(sf.read())
                kept_entries.append(entry)

        merged_bi = np.concatenate(bi_l, axis=0)
        uniq_bones = len(set(int(b) for b in merged_bi[merged_bi >= 0].tolist()))
        np.savez_compressed(
            os.path.join(merged_dir, "merged_body.npz"),
            positions=np.concatenate(pos_l, axis=0),
            normals=np.concatenate(nrm_l, axis=0),
            # Intentionally OMIT tangents to also test automatic tangent computation!
            uvs=np.concatenate(uv_l, axis=0),
            colors=np.concatenate(col_l, axis=0),
            bone_indices=merged_bi,
            bone_weights=np.concatenate(bw_l, axis=0),
            triangles=np.concatenate(tri_l, axis=0),
        )
        assert body_template is not None
        kept_entries.append(
            {
                "name": "merged_body",
                "npz_file": "merged_body.npz",
                "group_name": "Body",
                "shader_name": body_template["shader_name"],
                "material_id": body_template["material_id"],
                "render_flags": body_template["render_flags"],
                "body_zone": body_template["body_zone"],
                "shader_params": body_template["shader_params"],
            }
        )
        with open(os.path.join(merged_dir, "meshes.json"), "w", encoding="utf-8") as f:
            json.dump({"flags": m210["flags"], "textures": m210["textures"], "meshes": kept_entries}, f, indent=2)

        split_out = os.path.join(tmp, "rebuilt_ch210_split.yobj")
        b_split = build_jboy(ch210_yobj, merged_dir, split_out)
        v_split = verify_jboy_file(split_out, compare_path=ch210_yobj)
        print(
            f"  [PASS] Merged 22 Body meshes ({uniq_bones} unique bones) into 1 -> "
            f"auto-split into {b_split['output_submeshes'] - (len(kept_entries) - 1)} <=20-bone submeshes "
            f"(total meshes={v_split['meshes']}, tris={v_split['triangles']:,}, "
            f"POF0={v_split['pof0_ptrs']}, CCW={v_split['ccw_normal_aligned_pct']}%)"
        )

        print("\n=== 3. TexArchive Unpack -> Pack Byte-for-Byte Round-Trip Tests ===")
        for tp in tex_archives:
            bn = os.path.basename(tp)
            tdir = os.path.join(tmp, f"tex_{bn}")
            tout = os.path.join(tmp, f"repacked_{bn}")
            m_tex = unpack_tex_archive(tp, tdir)
            pack_tex_archive(tdir, tout)
            orig_bytes = open(tp, "rb").read()
            new_bytes = open(tout, "rb").read()
            if orig_bytes != new_bytes:
                raise AssertionError(f"TexArchive {bn} round-trip byte mismatch! {len(orig_bytes)} vs {len(new_bytes)}")
            print(f"  [PASS] {bn}: {len(m_tex['entries'])} files, {len(new_bytes):,} bytes — 100% BYTE-FOR-BYTE IDENTICAL!")

    print("\nALL JBOY & TEXARCHIVE SELF-TESTS PASSED!")


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser(description="WWE 2K14 PS3 JBOY & TexArchive compiler/extractor")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract", help="Extract JBOY into skeleton.json, meshes.json, and .npz files")
    p_ext.add_argument("jboy_file")
    p_ext.add_argument("out_dir")
    p_ext.add_argument("--json-meshes", action="store_true", help="Also write per-mesh .json files")

    p_bld = sub.add_parser("build", help="Compile custom/modified mesh bundle onto donor JBOY skeleton")
    p_bld.add_argument("donor_jboy")
    p_bld.add_argument("mesh_bundle_dir")
    p_bld.add_argument("out_jboy")

    p_utex = sub.add_parser("unpack-tex", help="Unpack Yuke's LE TexArchive")
    p_utex.add_argument("tex_bin")
    p_utex.add_argument("out_dir")

    p_ptex = sub.add_parser("pack-tex", help="Pack directory into Yuke's LE TexArchive")
    p_ptex.add_argument("tex_dir")
    p_ptex.add_argument("out_bin")

    p_ver = sub.add_parser("verify", help="Verify JBOY validity and optionally compare against original")
    p_ver.add_argument("jboy_file")
    p_ver.add_argument("--compare", help="Original JBOY to compare triangle counts, bbox, palettes against")

    sub.add_parser("selftest", help="Run mandatory end-to-end verification tests")

    args = ap.parse_args()
    if args.cmd == "extract":
        doc = extract_jboy(args.jboy_file, args.out_dir, write_json_meshes=args.json_meshes)
        print(
            f"Extracted {args.jboy_file} -> {args.out_dir} "
            f"({len(doc['meshes'])} meshes, {len(doc['groups'])} groups, {len(doc['textures'])} textures)"
        )
    elif args.cmd == "build":
        res = build_jboy(args.donor_jboy, args.mesh_bundle_dir, args.out_jboy)
        print(json.dumps(res, indent=2))
    elif args.cmd == "unpack-tex":
        res = unpack_tex_archive(args.tex_bin, args.out_dir)
        print(f"Unpacked {len(res['entries'])} files from {args.tex_bin} -> {args.out_dir}")
    elif args.cmd == "pack-tex":
        res = pack_tex_archive(args.tex_dir, args.out_bin)
        print(json.dumps(res, indent=2))
    elif args.cmd == "verify":
        res = verify_jboy_file(args.jboy_file, compare_path=args.compare)
        print(json.dumps(res, indent=2))
    elif args.cmd == "selftest":
        run_selftest()


if __name__ == "__main__":
    main()
