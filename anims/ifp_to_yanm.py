#!/usr/bin/env python3
"""Retarget authentic GTA San Andreas ANP3 (.IFP) animations to WWE 2K14 PS3 60 FPS YANM v4.

Produces BOTH:
  - Compiled & verified PS3 YANM v4 binaries: mods/cj_mod/anims/out/gtasa_*.yanm
  - Blender-playable preview JSONs:           mods/cj_mod/anims/preview_json/gtasa_*.json
    (dumped directly from the compiled & re-parsed PS3 YANM v4 binary so Blender previews
    match PS3 hardware quantization bit-for-bit!)

Coordinate Systems (all basis transforms are proper SO(3) rotations with det = +1):
  - GTA SA World : +X = Right, +Y = Forward, +Z = Up (meters)
  - Blender Space: +X = Left,  -Y = Forward, +Z = Up (meters)
  - WWE 2K14 Raw : +X = Left,  +Y = Down,    +Z = Back (centimeters)
  - M_SA_TO_BL   = diag(-1, -1, +1)            (Rz(180 deg), det = +1)
  - C_RAW_TO_BL  = [[1,0,0],[0,0,1],[0,-1,0]]  (Rx(-90 deg), det = +1)
  - M_SA_TO_RAW  = C_RAW_TO_BL.T @ M_SA_TO_BL  (det = +1)
"""

from __future__ import annotations

import json
import math
import os
import struct
import sys
from dataclasses import dataclass
from typing import Any

import numpy as np

ROOT = os.environ.get("WWE_2K14_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ANIMS_DIR = os.environ.get("WWE_ANIMS_DIR", os.path.dirname(os.path.abspath(__file__)))
IFP_DIR = os.path.join(ANIMS_DIR, "gtasa_ifp")
OUT_YANM_DIR = os.path.join(ANIMS_DIR, "out")
PREVIEW_JSON_DIR = os.path.join(ANIMS_DIR, "preview_json")

LEGS_DFF_PATH = os.environ.get("GTASA_LEGS_DFF", os.path.join(ROOT, "assets", "legs.dff"))
WWE_SKEL_PATH = os.environ.get("WWE_SKEL_PATH", os.path.join(ROOT, "mods", "cj_mod", "model", "donor_ch326", "skeleton.json"))
TEMPLATE_MOT_PATH = os.environ.get("WWE_TEMPLATE_MOT", os.path.join(ROOT, "mods", "_research", "gameplay", "sample_mot_mid1_A410_dec.bin"))

sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ANIMS_DIR)

import ifp_parser
import yanm_tool

# ---------------------------------------------------------------------------
# Proper SO(3) Basis Transforms & Canonical T-Pose Orientations
# ---------------------------------------------------------------------------

C_RAW_TO_BL = np.array(
    [
        [1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0],
        [0.0, -1.0, 0.0],
    ],
    dtype=float,
)

M_SA_TO_BL = np.array(
    [
        [-1.0, 0.0, 0.0],
        [0.0, -1.0, 0.0],
        [0.0, 0.0, 1.0],
    ],
    dtype=float,
)

M_SA_TO_RAW = C_RAW_TO_BL.T @ M_SA_TO_BL  # det = +1

# Canonical upright T-pose world orientations in GTA SA (+X=Right, +Y=Fwd, +Z=Up)
_SA_SPINE = np.array([[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]], dtype=float)
_SA_LEG = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]], dtype=float)
_SA_RARM = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]], dtype=float)
_SA_RHAND = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]], dtype=float)
_SA_LARM = np.array([[-1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]], dtype=float)
_SA_LHAND = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, -1.0, 0.0]], dtype=float)

R_TPOSE_SA: dict[int, np.ndarray] = {
    1: _SA_SPINE,
    2: _SA_SPINE,
    3: _SA_SPINE,
    4: _SA_SPINE,
    5: _SA_SPINE,
    41: _SA_LEG,
    42: _SA_LEG,
    43: _SA_LEG,
    51: _SA_LEG,
    52: _SA_LEG,
    53: _SA_LEG,
    21: _SA_RARM,
    22: _SA_RARM,
    23: _SA_RARM,
    24: _SA_RHAND,
    31: _SA_LARM,
    32: _SA_LARM,
    33: _SA_LARM,
    34: _SA_LHAND,
}

# Canonical upright T-pose world orientations in Blender space (+X=Left, -Y=Fwd, +Z=Up)
# Undo WWE 2K14's built-in A-pose offsets (15 deg leg splay, 15 deg arm droop, 20 deg elbow bend)
_WWE_BIP_BL = np.array([[0.0, 0.0, 1.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0]], dtype=float)
_WWE_SPINE_BL = np.array([[0.0, -1.0, 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]], dtype=float)
_WWE_LEG_BL = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, -1.0], [-1.0, 0.0, 0.0]], dtype=float)
_WWE_LARM_BL = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]], dtype=float)
_WWE_LHAND_BL = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]], dtype=float)
_WWE_RARM_BL = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]], dtype=float)
_WWE_RHAND_BL = np.array([[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]], dtype=float)

WWE_TPOSE_RAW: dict[str, np.ndarray] = {
    "Bip": C_RAW_TO_BL.T @ _WWE_BIP_BL,
    "Bip Pelvis": C_RAW_TO_BL.T @ _WWE_SPINE_BL,
    "Bip Spine": C_RAW_TO_BL.T @ _WWE_SPINE_BL,
    "Bip Spine1": C_RAW_TO_BL.T @ _WWE_SPINE_BL,
    "Bip Neck": C_RAW_TO_BL.T @ _WWE_SPINE_BL,
    "Bip Head": C_RAW_TO_BL.T @ _WWE_SPINE_BL,
    "Bip L Thigh": C_RAW_TO_BL.T @ _WWE_LEG_BL,
    "Bip L Calf": C_RAW_TO_BL.T @ _WWE_LEG_BL,
    "Bip L Foot": C_RAW_TO_BL.T @ _WWE_LEG_BL,
    "Bip R Thigh": C_RAW_TO_BL.T @ _WWE_LEG_BL,
    "Bip R Calf": C_RAW_TO_BL.T @ _WWE_LEG_BL,
    "Bip R Foot": C_RAW_TO_BL.T @ _WWE_LEG_BL,
    "Bip L Clavicle": C_RAW_TO_BL.T @ _WWE_LARM_BL,
    "Bip L UpperArm": C_RAW_TO_BL.T @ _WWE_LARM_BL,
    "Bip L Forearm": C_RAW_TO_BL.T @ _WWE_LARM_BL,
    "Bip L Hand": C_RAW_TO_BL.T @ _WWE_LHAND_BL,
    "Bip R Clavicle": C_RAW_TO_BL.T @ _WWE_RARM_BL,
    "Bip R UpperArm": C_RAW_TO_BL.T @ _WWE_RARM_BL,
    "Bip R Forearm": C_RAW_TO_BL.T @ _WWE_RARM_BL,
    "Bip R Hand": C_RAW_TO_BL.T @ _WWE_RHAND_BL,
}

# Ordered list of core WWE 2K14 bones retargeted from GTA SA
RETARGET_BONES: list[tuple[str, int, str | None]] = [
    # (wwe_bone_name, gtasa_bone_id, logical_wwe_parent_in_retarget_set)
    ("Bip", 1, None),
    ("Bip Pelvis", 1, "Bip"),
    ("Bip L Thigh", 41, "Bip Pelvis"),
    ("Bip L Calf", 42, "Bip L Thigh"),
    ("Bip L Foot", 43, "Bip L Calf"),
    ("Bip R Thigh", 51, "Bip Pelvis"),
    ("Bip R Calf", 52, "Bip R Thigh"),
    ("Bip R Foot", 53, "Bip R Calf"),
    ("Bip Spine", 2, "Bip"),
    ("Bip Spine1", 3, "Bip Spine"),
    ("Bip Neck", 4, "Bip Spine1"),
    ("Bip Head", 5, "Bip Neck"),
    ("Bip L Clavicle", 31, "Bip Spine1"),
    ("Bip L UpperArm", 32, "Bip L Clavicle"),
    ("Bip L Forearm", 33, "Bip L UpperArm"),
    ("Bip L Hand", 34, "Bip L Forearm"),
    ("Bip R Clavicle", 21, "Bip Spine1"),
    ("Bip R UpperArm", 22, "Bip R Clavicle"),
    ("Bip R Forearm", 23, "Bip R UpperArm"),
    ("Bip R Hand", 24, "Bip R Forearm"),
]

# Standing reference constants (verified on legs.dff + donor_ch326 + cj_wwe2k14_rigged.blend)
SA_FOOT_GROUND_Z = -0.894  # Standing ankle Z in GTA SA IDLE_stance (m)
SA_LEG_LENGTH = 0.934  # Pelvis-to-ankle length in GTA SA (m)
WWE_LEG_LENGTH = 0.8696  # Hip-to-ankle length in WWE 2K14 (0.4348 + 0.4348 m)
WWE_ANKLE_GROUND_Z = 0.1255  # Rest ankle Z in Blender (m) -> CJ sneaker sole at Z = 0.025 m!
SOLE_OFFSET_FROM_ANKLE = 0.1007  # 0.1255 - 0.0248 m (verified on CJ_feet mesh)
SOLE_OFFSET_FROM_TOE = 0.0204  # 0.0452 - 0.0248 m (verified on CJ_feet mesh)
TARGET_SOLE_GROUND_Z = 0.0248  # Rest CJ_feet sneaker sole Z in Blender (m)


# ---------------------------------------------------------------------------
# 3D Math Helpers
# ---------------------------------------------------------------------------


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(u: float) -> float:
    u = clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def quat_norm(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    n = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    if n < 1e-9:
        return (0.0, 0.0, 0.0, 1.0)
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def quat_slerp(
    q0: tuple[float, float, float, float],
    q1: tuple[float, float, float, float],
    u: float,
) -> tuple[float, float, float, float]:
    x0, y0, z0, w0 = quat_norm(q0)
    x1, y1, z1, w1 = quat_norm(q1)
    dot = x0 * x1 + y0 * y1 + z0 * z1 + w0 * w1
    if dot < 0.0:
        x1, y1, z1, w1 = -x1, -y1, -z1, -w1
        dot = -dot
    if dot > 0.9995:
        return quat_norm(
            (x0 + u * (x1 - x0), y0 + u * (y1 - y0), z0 + u * (z1 - z0), w0 + u * (w1 - w0))
        )
    theta = math.acos(clamp(dot, -1.0, 1.0))
    sin_t = math.sin(theta)
    s0 = math.sin((1.0 - u) * theta) / sin_t
    s1 = math.sin(u * theta) / sin_t
    return quat_norm(
        (s0 * x0 + s1 * x1, s0 * y0 + s1 * y1, s0 * z0 + s1 * z1, s0 * w0 + s1 * w1)
    )


def quat_to_mat(q: tuple[float, float, float, float]) -> np.ndarray:
    x, y, z, w = quat_norm(q)
    return np.array(
        [
            [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
            [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
            [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
        ],
        dtype=float,
    )


def mat_to_quat(R: np.ndarray) -> tuple[float, float, float, float]:
    tr = float(R[0, 0] + R[1, 1] + R[2, 2])
    if tr > 0.0:
        s = 2.0 * math.sqrt(tr + 1.0)
        w = 0.25 * s
        x = (R[2, 1] - R[1, 2]) / s
        y = (R[0, 2] - R[2, 0]) / s
        z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = 2.0 * math.sqrt(max(1e-12, 1.0 + R[0, 0] - R[1, 1] - R[2, 2]))
        w = (R[2, 1] - R[1, 2]) / s
        x = 0.25 * s
        y = (R[0, 1] + R[1, 0]) / s
        z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = 2.0 * math.sqrt(max(1e-12, 1.0 + R[1, 1] - R[0, 0] - R[2, 2]))
        w = (R[0, 2] - R[2, 0]) / s
        x = (R[0, 1] + R[1, 0]) / s
        y = 0.25 * s
        z = (R[1, 2] + R[2, 1]) / s
    else:
        s = 2.0 * math.sqrt(max(1e-12, 1.0 + R[2, 2] - R[0, 0] - R[1, 1]))
        w = (R[1, 0] - R[0, 1]) / s
        x = (R[0, 2] + R[2, 0]) / s
        y = (R[1, 2] + R[2, 1]) / s
        z = 0.25 * s
    return quat_norm((float(x), float(y), float(z), float(w)))


def slerp_mat(R0: np.ndarray, R1: np.ndarray, u: float) -> np.ndarray:
    return quat_to_mat(quat_slerp(mat_to_quat(R0), mat_to_quat(R1), u))


def euler_zyx_to_mat(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=float)
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=float)
    Rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=float)
    return Rz @ Ry @ Rx


def _wrap_near(a: float, ref: float) -> float:
    while a - ref > math.pi:
        a -= 2.0 * math.pi
    while a - ref < -math.pi:
        a += 2.0 * math.pi
    return a


def mat_to_euler_zyx_continuous(
    R: np.ndarray, prev: tuple[float, float, float] | None = None
) -> tuple[float, float, float]:
    """Exact inverse of Rz(rz) @ Ry(ry) @ Rx(rx) picking the continuous branch nearest `prev`."""
    ref = prev if prev is not None else (0.0, 0.0, 0.0)
    sy = clamp(float(-R[2, 0]), -1.0, 1.0)
    ry1 = math.asin(sy)
    if abs(math.cos(ry1)) > 1e-5:
        rx1 = math.atan2(float(R[2, 1]), float(R[2, 2]))
        rz1 = math.atan2(float(R[1, 0]), float(R[0, 0]))
        rx2 = rx1 + math.pi
        ry2 = math.pi - ry1
        rz2 = rz1 + math.pi
        c1 = (_wrap_near(rx1, ref[0]), _wrap_near(ry1, ref[1]), _wrap_near(rz1, ref[2]))
        c2 = (_wrap_near(rx2, ref[0]), _wrap_near(ry2, ref[1]), _wrap_near(rz2, ref[2]))
        d1 = (c1[0] - ref[0]) ** 2 + (c1[1] - ref[1]) ** 2 + (c1[2] - ref[2]) ** 2
        d2 = (c2[0] - ref[0]) ** 2 + (c2[1] - ref[1]) ** 2 + (c2[2] - ref[2]) ** 2
        return c1 if d1 <= d2 else c2
    rx = math.atan2(float(-R[1, 2]), float(R[1, 1]))
    return (_wrap_near(rx, ref[0]), _wrap_near(ry1, ref[1]), _wrap_near(0.0, ref[2]))


# ---------------------------------------------------------------------------
# GTA SA Skeleton Loader & Continuous 60Hz FK Evaluator
# ---------------------------------------------------------------------------


def parse_dff_skeleton(dff_path: str) -> list[dict[str, Any]]:
    with open(dff_path, "rb") as f:
        dff = f.read()
    skel: list[dict[str, Any]] = []
    p = 12
    while p + 12 <= len(dff):
        st, ss, _ = struct.unpack_from("<III", dff, p)
        if st == 0x000E:  # FrameList
            _, cs, _ = struct.unpack_from("<III", dff, p + 12)
            nf = struct.unpack_from("<I", dff, p + 24)[0]
            fr_raw = [struct.unpack_from("<12fii", dff, p + 28 + i * 56) for i in range(nf)]
            ep = p + 24 + cs
            for fi in range(nf):
                _, es, _ = struct.unpack_from("<III", dff, ep)
                bid = -1
                sp = ep + 12
                while sp + 12 <= ep + 12 + es:
                    xt, xs, _ = struct.unpack_from("<III", dff, sp)
                    if xt == 0x011E:
                        bid = struct.unpack_from("<III", dff, sp + 12)[1]
                    sp += 12 + xs
                ep += 12 + es
                m = fr_raw[fi]
                lpos = np.array([m[9], m[10], m[11]], dtype=float)
                lrot = np.array(
                    [[m[0], m[3], m[6]], [m[1], m[4], m[7]], [m[2], m[5], m[8]]], dtype=float
                )
                skel.append({"fi": fi, "parent": m[12], "bid": bid, "pos": lpos, "rot": lrot})
            break
        p += 12 + ss
    if not skel:
        raise ValueError(f"Failed to parse FrameList from {dff_path}")
    return skel


def sample_anp3_track(
    trk: ifp_parser.Anp3BoneTrack | None, t: float
) -> tuple[tuple[float, float, float, float] | None, tuple[float, float, float] | None]:
    if trk is None or not trk.keyframes:
        return None, None
    kfs = trk.keyframes
    if len(kfs) == 1 or t <= kfs[0].time_ticks:
        return kfs[0].quat, kfs[0].pos
    if t >= kfs[-1].time_ticks:
        return kfs[-1].quat, kfs[-1].pos
    for i in range(1, len(kfs)):
        k0, k1 = kfs[i - 1], kfs[i]
        if t <= k1.time_ticks:
            dt = max(1e-6, float(k1.time_ticks - k0.time_ticks))
            u = (t - k0.time_ticks) / dt
            q = quat_slerp(k0.quat, k1.quat, u)
            if k0.pos is not None and k1.pos is not None:
                p = (
                    k0.pos[0] + u * (k1.pos[0] - k0.pos[0]),
                    k0.pos[1] + u * (k1.pos[1] - k0.pos[1]),
                    k0.pos[2] + u * (k1.pos[2] - k0.pos[2]),
                )
            else:
                p = k0.pos
            return q, p
    return kfs[-1].quat, kfs[-1].pos


def eval_sa_fk(
    sa_skel: list[dict[str, Any]],
    anim: ifp_parser.Anp3Anim,
    t: float,
    fallback_anim: ifp_parser.Anp3Anim | None = None,
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    nf = len(sa_skel)
    W_R: list[np.ndarray] = [np.eye(3)] * nf
    W_P: list[np.ndarray] = [np.zeros(3)] * nf
    for node in sa_skel:
        fi = node["fi"]
        par = node["parent"]
        bid = node["bid"]
        lpos = node["pos"].copy()
        lrot = node["rot"]

        trk = anim.bones_by_id.get(bid)
        if trk is None and fallback_anim is not None:
            trk = fallback_anim.bones_by_id.get(bid)
        if trk is not None:
            q, p_val = sample_anp3_track(trk, t)
            if q is not None:
                lrot = quat_to_mat(q)
            if p_val is not None:
                # In GTA SA RenderWare ANP3: Root (bid=0) pos adds to [0,0,0];
                # child bone ftype==4 pos (e.g. bd_clap) stores absolute local bone offset!
                if bid == 0:
                    lpos = lpos + np.array(p_val, dtype=float)
                else:
                    lpos = np.array(p_val, dtype=float)

        if par < 0:
            W_R[fi] = lrot
            W_P[fi] = lpos
        else:
            W_R[fi] = W_R[par] @ lrot
            W_P[fi] = W_P[par] + W_R[par] @ lpos
    return W_R, W_P


# ---------------------------------------------------------------------------
# Pose Representation & Retargeting Engine
# ---------------------------------------------------------------------------


@dataclass
class WweFramePose:
    local_rots: dict[str, np.ndarray]  # bone_name -> 3x3 local rotation in WWE raw space
    bip_pos_raw_cm: np.ndarray  # (x, y, z) additive offset to Bip.local_pos_raw in cm


def retarget_single_sa_pose(
    sa_skel: list[dict[str, Any]],
    sa_bid_to_fi: dict[int, int],
    wwe_bones: list[dict[str, Any]],
    wwe_bidx: dict[str, int],
    anim: ifp_parser.Anp3Anim,
    t: float,
    fallback_anim: ifp_parser.Anp3Anim | None,
    origin_pelvis_sa: np.ndarray,
    root_xy_scale: float = 1.0,
    clavicle_damp: float = 0.60,
) -> WweFramePose:
    """Retarget one continuous-time GTA SA pose into exact WWE 2K14 raw local transforms."""
    W_R_sa, W_P_sa = eval_sa_fk(sa_skel, anim, t, fallback_anim)

    # 1. Compute desired WWE 2K14 world orientations in RAW space via proper SO(3) delta transfer
    W_wwe: dict[str, np.ndarray] = {}
    for wname, sbid, _ in RETARGET_BONES:
        R_sa = W_R_sa[sa_bid_to_fi[sbid]]
        R_delta_sa = R_sa @ R_TPOSE_SA[sbid].T
        R_delta_raw = M_SA_TO_RAW @ R_delta_sa @ M_SA_TO_RAW.T
        W_wwe[wname] = R_delta_raw @ WWE_TPOSE_RAW[wname]

    # 2. Extract exact local rotations in WWE hierarchy
    local_rots: dict[str, np.ndarray] = {}
    eff_world: dict[str, np.ndarray] = {}

    for wname, _sbid, par_name in RETARGET_BONES:
        if par_name is None:
            R_loc = W_wwe[wname]
            eff_world[wname] = R_loc
        elif wname in ("Bip L Clavicle", "Bip R Clavicle"):
            # Gently damp clavicle relative to WWE's bind clavicle so broad shoulders never pinch,
            # while UpperArm absorbs the exact residual so world arm/hand orientation is 100% preserved!
            R_full_loc = eff_world[par_name].T @ W_wwe[wname]
            b_bind = wwe_bones[wwe_bidx[wname]]
            R_bind_loc = euler_zyx_to_mat(*b_bind["local_rot"][:3])
            R_delta_clav = R_bind_loc.T @ R_full_loc
            R_loc = R_bind_loc @ slerp_mat(np.eye(3), R_delta_clav, clavicle_damp)
            eff_world[wname] = eff_world[par_name] @ R_loc
        else:
            R_loc = eff_world[par_name].T @ W_wwe[wname]
            eff_world[wname] = eff_world[par_name] @ R_loc
        local_rots[wname] = R_loc

    # 3. Compute exact horizontal root shift (in WWE raw cm) from GTA SA Pelvis displacement
    pel_sa = W_P_sa[sa_bid_to_fi[1]]
    dp_sa = pel_sa - origin_pelvis_sa
    scale_cm = (WWE_LEG_LENGTH / SA_LEG_LENGTH) * 100.0 * root_xy_scale
    dp_raw_cm = M_SA_TO_RAW @ np.array([dp_sa[0] * scale_cm, dp_sa[1] * scale_cm, 0.0], dtype=float)

    # 4. Evaluate WWE 2K14 FK with tentative horizontal Bip translation to lock lowest sneaker point
    #    (both heel/ankle AND toe tips!) cleanly onto the ring floor Z = 0.025 m!
    W_fk = eval_wwe_fk_raw(wwe_bones, local_rots, dp_raw_cm)
    lf_z = float((C_RAW_TO_BL @ W_fk[wwe_bidx["Bip L Foot"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_ANKLE
    rf_z = float((C_RAW_TO_BL @ W_fk[wwe_bidx["Bip R Foot"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_ANKLE
    lt_z = float((C_RAW_TO_BL @ W_fk[wwe_bidx["Bip L Toe0"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_TOE
    rt_z = float((C_RAW_TO_BL @ W_fk[wwe_bidx["Bip R Toe0"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_TOE
    min_sole_z_bl = min(lf_z, rf_z, lt_z, rt_z)

    # Preserve genuine foot elevation above GTA SA ground (e.g. hops/bounces) while grounding planted feet
    sa_lf_z = float(W_P_sa[sa_bid_to_fi[43]][2])
    sa_rf_z = float(W_P_sa[sa_bid_to_fi[53]][2])
    sa_min_foot_lift = max(0.0, min(sa_lf_z, sa_rf_z) - SA_FOOT_GROUND_Z)
    target_sole_z_bl = TARGET_SOLE_GROUND_Z + sa_min_foot_lift * (WWE_LEG_LENGTH / SA_LEG_LENGTH)

    dz_bl = target_sole_z_bl - min_sole_z_bl
    # In WWE raw space: z_bl = -0.01 * y_raw => dy_raw = -100.0 * dz_bl
    bip_pos_raw_cm = np.array([dp_raw_cm[0], -100.0 * dz_bl, dp_raw_cm[2]], dtype=float)
    return WweFramePose(local_rots=local_rots, bip_pos_raw_cm=bip_pos_raw_cm)


def eval_wwe_fk_raw(
    wwe_bones: list[dict[str, Any]],
    local_rots: dict[str, np.ndarray],
    bip_pos_raw_cm: np.ndarray,
) -> list[np.ndarray]:
    """Compute exact WWE 2K14 4x4 raw world matrices for all 109 bones."""
    W: list[np.ndarray] = [np.eye(4)] * len(wwe_bones)
    for b in wwe_bones:
        i = b["index"]
        par = b["parent_idx"]
        nm = b["name"]
        lpos = np.array(b["local_pos_raw"][:3], dtype=float)
        if nm == "Bip":
            lpos = lpos + bip_pos_raw_cm
        lrot = local_rots.get(nm)
        if lrot is None:
            lrot = euler_zyx_to_mat(*b["local_rot"][:3])
        M = np.eye(4, dtype=float)
        M[:3, :3] = lrot
        M[:3, 3] = lpos
        W[i] = M if par < 0 else (W[par] @ M)
    return W


def blend_wwe_poses(p0: WweFramePose, p1: WweFramePose, u: float) -> WweFramePose:
    u = smoothstep(u)
    rots = {nm: slerp_mat(p0.local_rots[nm], p1.local_rots[nm], u) for nm in p0.local_rots}
    pos = (1.0 - u) * p0.bip_pos_raw_cm + u * p1.bip_pos_raw_cm
    return WweFramePose(local_rots=rots, bip_pos_raw_cm=pos)


def sample_clip_poses(
    sa_skel: list[dict[str, Any]],
    sa_bid_to_fi: dict[int, int],
    wwe_bones: list[dict[str, Any]],
    wwe_bidx: dict[str, int],
    anim: ifp_parser.Anp3Anim,
    fallback_anim: ifp_parser.Anp3Anim | None,
    n_frames: int,
    root_xy_scale: float = 1.0,
    loop_cycles: int = 1,
) -> list[WweFramePose]:
    """Sample `n_frames` (at 60 FPS) from `anim`, optionally repeating seamlessly across `loop_cycles`."""
    # Reference pelvis at t=0
    _, W_P0 = eval_sa_fk(sa_skel, anim, 0.0, fallback_anim)
    origin_pel = W_P0[sa_bid_to_fi[1]].copy()

    # For multi-cycle walks, accumulate cycle-end displacement seamlessly
    _, W_Pend = eval_sa_fk(sa_skel, anim, float(anim.max_ticks), fallback_anim)
    cycle_dp_sa = W_Pend[sa_bid_to_fi[1]] - origin_pel
    scale_cm = (WWE_LEG_LENGTH / SA_LEG_LENGTH) * 100.0 * root_xy_scale
    cycle_dp_raw = M_SA_TO_RAW @ np.array(
        [cycle_dp_sa[0] * scale_cm, cycle_dp_sa[1] * scale_cm, 0.0], dtype=float
    )

    poses: list[WweFramePose] = []
    frames_per_cycle = n_frames // max(1, loop_cycles)
    for cyc in range(loop_cycles):
        is_last_cyc = cyc == loop_cycles - 1
        cnt = (n_frames - cyc * frames_per_cycle) if is_last_cyc else frames_per_cycle
        denom = float(cnt - 1) if (is_last_cyc and loop_cycles == 1) else float(cnt)
        for fi in range(cnt):
            frac = fi / max(1.0, denom)
            t = frac * float(anim.max_ticks)
            pose = retarget_single_sa_pose(
                sa_skel,
                sa_bid_to_fi,
                wwe_bones,
                wwe_bidx,
                anim,
                t,
                fallback_anim,
                origin_pel,
                root_xy_scale=root_xy_scale,
            )
            if cyc > 0:
                pose = WweFramePose(
                    local_rots=pose.local_rots,
                    bip_pos_raw_cm=pose.bip_pos_raw_cm + cyc * cycle_dp_raw,
                )
            poses.append(pose)
    return poses


def wrap_with_idle_blends(
    poses: list[WweFramePose],
    idle_pose: WweFramePose,
    blend_in: int = 12,
    blend_out: int = 12,
    keep_end_offset: bool = False,
) -> list[WweFramePose]:
    """Add smooth 12-frame Hermite blend-in from idle and 12-frame blend-out back to idle."""
    out: list[WweFramePose] = []
    start_idle = WweFramePose(
        local_rots=idle_pose.local_rots,
        bip_pos_raw_cm=np.array(
            [poses[0].bip_pos_raw_cm[0], idle_pose.bip_pos_raw_cm[1], poses[0].bip_pos_raw_cm[2]],
            dtype=float,
        ),
    )
    end_idle = WweFramePose(
        local_rots=idle_pose.local_rots,
        bip_pos_raw_cm=np.array(
            [
                poses[-1].bip_pos_raw_cm[0] if keep_end_offset else poses[0].bip_pos_raw_cm[0],
                idle_pose.bip_pos_raw_cm[1],
                poses[-1].bip_pos_raw_cm[2] if keep_end_offset else poses[0].bip_pos_raw_cm[2],
            ],
            dtype=float,
        ),
    )
    for k in range(blend_in):
        u = k / float(max(1, blend_in))
        out.append(blend_wwe_poses(start_idle, poses[0], u))
    out.extend(poses)
    for k in range(1, blend_out + 1):
        u = k / float(max(1, blend_out))
        out.append(blend_wwe_poses(poses[-1], end_idle, u))
    return out


def stitch_pose_sequences(
    seqs: list[list[WweFramePose]], overlap: int = 8
) -> list[WweFramePose]:
    """Stitch multiple combat clips cleanly with continuous horizontal root accumulation & SLERP crossfades."""
    if not seqs:
        return []
    combined = list(seqs[0])
    for nxt in seqs[1:]:
        # Offset next clip horizontally so its start matches combined[-overlap] horizontally
        anchor_idx = max(0, len(combined) - overlap)
        dx = combined[anchor_idx].bip_pos_raw_cm[0] - nxt[0].bip_pos_raw_cm[0]
        dz = combined[anchor_idx].bip_pos_raw_cm[2] - nxt[0].bip_pos_raw_cm[2]
        shifted = [
            WweFramePose(
                local_rots=p.local_rots,
                bip_pos_raw_cm=np.array(
                    [p.bip_pos_raw_cm[0] + dx, p.bip_pos_raw_cm[1], p.bip_pos_raw_cm[2] + dz],
                    dtype=float,
                ),
            )
            for p in nxt
        ]
        ov = min(overlap, len(combined), len(shifted))
        head = combined[:-ov]
        for k in range(ov):
            u = (k + 1) / float(ov + 1)
            head.append(blend_wwe_poses(combined[len(combined) - ov + k], shifted[k], u))
        head.extend(shifted[ov:])
        combined = head
    return combined


# ---------------------------------------------------------------------------
# Compile Pose Sequence -> PS3 YANM v4 Binary & Preview JSON + Verification
# ---------------------------------------------------------------------------


def _yat2_pose_cmd(layer: int, pose_id: int, blend_frames: int) -> dict[str, Any]:
    """Build one WWE 2K14 YAT2 cmd_id=0 FaceHandMotionThread pose command (12 bytes)."""
    return {
        "cmd_id": 0,
        "size": 12,
        "cmd_type": 3,
        "payload_hex": struct.pack("<BHBI", layer, pose_id, max(1, min(255, blend_frames)), 0).hex(),
    }


def build_context_yat2(anim_id: str, n_frames: int) -> dict[str, Any]:
    """Generate authentic WWE 2K14 YAT2 cmd_id=0 hand & face state timelines per animation.

    Verified retail WWE 2K14 pose IDs (from mot07.pac + evtmot.pac CUTR/FULL[4]):
      - layer 0 (Face): 1012 = neutral, 1010 = hype/shout, 1011 = fierce combat
      - layer 1 (Left Hand) / layer 2 (Right Hand):
          1 = natural relaxed curl, 3 = TIGHT CLOSED FIST, 10 = combat stance semi-closed,
          12 = index point / street sign, 25 = firm grip, 100 = wide open palm (clap/balance)
    """
    raw_evs: list[tuple[int, list[dict[str, Any]]]] = []
    f_end_blend = max(1, n_frames - 14)

    if anim_id == "gtasa_boxing_combo":
        # Combat guard -> TIGHT CLOSED FISTS for all 3 punches (Jab + Straight + Hook) -> combat guard
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 6), _yat2_pose_cmd(1, 10, 6), _yat2_pose_cmd(2, 10, 6)]),
            (5, [_yat2_pose_cmd(0, 1011, 6), _yat2_pose_cmd(1, 3, 5), _yat2_pose_cmd(2, 3, 5)]),
            (f_end_blend, [_yat2_pose_cmd(0, 1012, 10), _yat2_pose_cmd(1, 10, 10), _yat2_pose_cmd(2, 10, 10)]),
        ]
    elif anim_id == "gtasa_hype_taunt":
        # Relaxed guard -> CLOSED FIST crowd hype pumps -> relaxed guard
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 6), _yat2_pose_cmd(1, 10, 6), _yat2_pose_cmd(2, 10, 6)]),
            (10, [_yat2_pose_cmd(0, 1010, 8), _yat2_pose_cmd(1, 3, 6), _yat2_pose_cmd(2, 3, 6)]),
            (f_end_blend, [_yat2_pose_cmd(0, 1012, 10), _yat2_pose_cmd(1, 10, 10), _yat2_pose_cmd(2, 10, 10)]),
        ]
    elif anim_id == "gtasa_gang_sign":
        # Relaxed guard -> Street sign / pointing gesture (pose 12) -> relaxed guard
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 6), _yat2_pose_cmd(1, 10, 6), _yat2_pose_cmd(2, 10, 6)]),
            (12, [_yat2_pose_cmd(0, 1010, 8), _yat2_pose_cmd(1, 12, 7), _yat2_pose_cmd(2, 12, 7)]),
            (f_end_blend, [_yat2_pose_cmd(0, 1012, 10), _yat2_pose_cmd(1, 10, 10), _yat2_pose_cmd(2, 10, 10)]),
        ]
    elif anim_id == "gtasa_respect_clap":
        # Relaxed guard -> Wide open clapping palms (pose 100) -> relaxed guard
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 6), _yat2_pose_cmd(1, 10, 6), _yat2_pose_cmd(2, 10, 6)]),
            (12, [_yat2_pose_cmd(1, 100, 7), _yat2_pose_cmd(2, 100, 7)]),
            (f_end_blend, [_yat2_pose_cmd(1, 10, 10), _yat2_pose_cmd(2, 10, 10)]),
        ]
    elif anim_id == "gtasa_swagger_walk":
        # Natural street-swagger semi-curled hands throughout walk cycle (never stiff open palms)
        q1 = max(1, n_frames // 4)
        q2 = max(2, n_frames // 2)
        q3 = max(3, (3 * n_frames) // 4)
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 8), _yat2_pose_cmd(1, 10, 8), _yat2_pose_cmd(2, 10, 8)]),
            (q1, [_yat2_pose_cmd(1, 1, 12), _yat2_pose_cmd(2, 10, 12)]),
            (q2, [_yat2_pose_cmd(1, 10, 12), _yat2_pose_cmd(2, 1, 12)]),
            (q3, [_yat2_pose_cmd(1, 10, 12), _yat2_pose_cmd(2, 10, 12)]),
        ]
    elif anim_id == "gtasa_club_dance":
        # Rhythmic groovy dance: relaxed open bounce -> fist beat pump -> groovy bounce -> guard
        t1 = max(1, min(14, n_frames - 30))
        t2 = max(t1 + 1, n_frames // 3)
        t3 = max(t2 + 1, (2 * n_frames) // 3)
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 6), _yat2_pose_cmd(1, 10, 6), _yat2_pose_cmd(2, 10, 6)]),
            (t1, [_yat2_pose_cmd(1, 1, 8), _yat2_pose_cmd(2, 1, 8)]),
            (t2, [_yat2_pose_cmd(0, 1010, 8), _yat2_pose_cmd(1, 3, 7), _yat2_pose_cmd(2, 3, 7)]),
            (t3, [_yat2_pose_cmd(1, 1, 8), _yat2_pose_cmd(2, 1, 8)]),
            (f_end_blend, [_yat2_pose_cmd(0, 1012, 10), _yat2_pose_cmd(1, 10, 10), _yat2_pose_cmd(2, 10, 10)]),
        ]
    else:
        raw_evs = [
            (0, [_yat2_pose_cmd(0, 1012, 6), _yat2_pose_cmd(1, 10, 6), _yat2_pose_cmd(2, 10, 6)]),
        ]

    # Always include end-of-clip frame marker matching retail YAT2 convention
    by_frame: dict[int, list[dict[str, Any]]] = {}
    for fr, cmds in raw_evs:
        fr_c = max(0, min(n_frames, int(fr)))
        by_frame.setdefault(fr_c, []).extend(cmds)
    by_frame.setdefault(n_frames, []).append({"cmd_id": 0, "size": 4, "cmd_type": 0, "payload_hex": ""})
    return {
        "version": 1,
        "events": [{"frame": fr, "commands": by_frame[fr]} for fr in sorted(by_frame.keys())],
    }


def poses_to_yanm_spec(anim_id: str, poses: list[WweFramePose]) -> dict[str, Any]:
    """Convert dense 60 FPS WweFramePose list into a yanm_tool.compile_yanm_from_dict() spec."""
    n_frames = len(poses) - 1
    tracks: list[dict[str, Any]] = []

    for wname, _, _ in RETARGET_BONES:
        rot_keys: list[dict[str, Any]] = []
        prev_e: tuple[float, float, float] | None = None
        for fi, pose in enumerate(poses):
            e = mat_to_euler_zyx_continuous(pose.local_rots[wname], prev_e)
            prev_e = e
            rot_keys.append({"frame": fi, "euler": [round(e[0], 6), round(e[1], 6), round(e[2], 6)]})

        tspec: dict[str, Any] = {
            "bone": wname,
            "precision": "fine",  # 0x5000 (rot_coarse8 + rot_fine5) -> < 0.05 deg accuracy!
            "rotation": rot_keys,
        }
        if wname == "Bip":
            tspec["translation_precision"] = "16"  # 0x0100 (trans16) -> 0x5100 total!
            tspec["translation"] = [
                {
                    "frame": fi,
                    "pos": [
                        round(float(pose.bip_pos_raw_cm[0]), 4),
                        round(float(pose.bip_pos_raw_cm[1]), 4),
                        round(float(pose.bip_pos_raw_cm[2]), 4),
                    ],
                }
                for fi, pose in enumerate(poses)
            ]
        tracks.append(tspec)

    # Keep neutral bind-pose hinge (-90 deg) on L/R Toe0 matching retail WWE 2K14
    for toe_name in ("Bip L Toe0", "Bip R Toe0"):
        tracks.append(
            {
                "bone": toe_name,
                "hinge": {
                    "axis": 1,
                    "keys": [
                        {"frame": 0, "angle": -math.pi * 0.5},
                        {"frame": n_frames, "angle": -math.pi * 0.5},
                    ],
                },
            }
        )

    return {
        "anim_id": anim_id,
        "frame_count": n_frames,
        "fps": 60.0,
        "angle_units": "rad",
        "tracks": tracks,
        "yat2": build_context_yat2(anim_id, n_frames),
    }


def verify_compiled_yanm_biomechanics(
    label: str,
    yanm_path: str,
    wwe_bones: list[dict[str, Any]],
    wwe_bidx: dict[str, int],
    orig_poses: list[WweFramePose],
) -> dict[str, Any]:
    """Full PS3 binary + biomechanical verification of a compiled YANM v4 clip."""
    with open(yanm_path, "rb") as f:
        raw = f.read()
    parsed = yanm_tool.parse_yanm_clip(raw)
    assert parsed.pof0_valid, f"{label}: POF0 verification FAILED!"
    assert parsed.version == 4, f"{label}: bad version {parsed.version}"
    assert parsed.frame_count == len(orig_poses) - 1, f"{label}: frame_count mismatch"

    tmap = {t.bone_name: t for t in parsed.tracks}
    max_rot_err = 0.0
    max_pos_err = 0.0
    knee_l_degs: list[float] = []
    knee_r_degs: list[float] = []
    elb_l_degs: list[float] = []
    elb_r_degs: list[float] = []
    sole_zs: list[float] = []

    # Bind limb lengths for attachment invariance check
    bind_pos = {
        b["name"]: np.array(b["world_pos_raw"], dtype=float) for b in wwe_bones
    }
    bind_thigh_l = float(np.linalg.norm(bind_pos["Bip L Calf"] - bind_pos["Bip L Thigh"]))
    bind_shin_l = float(np.linalg.norm(bind_pos["Bip L Foot"] - bind_pos["Bip L Calf"]))
    bind_uarm_l = float(np.linalg.norm(bind_pos["Bip L Forearm"] - bind_pos["Bip L UpperArm"]))
    bind_farm_l = float(np.linalg.norm(bind_pos["Bip L Hand"] - bind_pos["Bip L Forearm"]))
    max_len_err_cm = 0.0

    for fi in range(parsed.frame_count + 1):
        # Evaluate compiled YANM binary tracks
        dec_rots: dict[str, np.ndarray] = {}
        for wname, _, _ in RETARGET_BONES:
            q_dec = yanm_tool.eval_track_rotation_quat(tmap[wname], float(fi))
            assert q_dec is not None and all(math.isfinite(x) for x in q_dec)
            q_orig = mat_to_quat(orig_poses[fi].local_rots[wname])
            err = yanm_tool.quat_angle_deg(q_dec, q_orig)
            if err > max_rot_err:
                max_rot_err = err
            dec_rots[wname] = quat_to_mat(q_dec)

        p_dec = yanm_tool.eval_track_translation(tmap["Bip"], float(fi))
        assert p_dec is not None and all(math.isfinite(x) for x in p_dec)
        p_orig = orig_poses[fi].bip_pos_raw_cm
        perr = float(np.linalg.norm(np.array(p_dec) - p_orig))
        if perr > max_pos_err:
            max_pos_err = perr

        # Check anatomical knee & elbow flexion angles (around local +Y)
        for nm, arr in [
            ("Bip L Calf", knee_l_degs),
            ("Bip R Calf", knee_r_degs),
            ("Bip L Forearm", elb_l_degs),
            ("Bip R Forearm", elb_r_degs),
        ]:
            R = dec_rots[nm]
            ang = math.degrees(math.atan2(float(R[0, 2]), float(R[0, 0])))
            arr.append(ang)

        # Evaluate full WWE FK to check limb lengths and sole Z height
        W = eval_wwe_fk_raw(wwe_bones, dec_rots, np.array(p_dec, dtype=float))
        for a, b, exp_len in [
            ("Bip L Thigh", "Bip L Calf", bind_thigh_l),
            ("Bip L Calf", "Bip L Foot", bind_shin_l),
            ("Bip L UpperArm", "Bip L Forearm", bind_uarm_l),
            ("Bip L Forearm", "Bip L Hand", bind_farm_l),
        ]:
            cur_len = float(np.linalg.norm(W[wwe_bidx[b]][:3, 3] - W[wwe_bidx[a]][:3, 3]))
            max_len_err_cm = max(max_len_err_cm, abs(cur_len - exp_len))

        lf_z = float((C_RAW_TO_BL @ W[wwe_bidx["Bip L Foot"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_ANKLE
        rf_z = float((C_RAW_TO_BL @ W[wwe_bidx["Bip R Foot"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_ANKLE
        lt_z = float((C_RAW_TO_BL @ W[wwe_bidx["Bip L Toe0"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_TOE
        rt_z = float((C_RAW_TO_BL @ W[wwe_bidx["Bip R Toe0"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_TOE
        sole_zs.append(min(lf_z, rf_z, lt_z, rt_z))

    # Hard assertions!
    assert max_rot_err < 0.15, f"{label}: YANM quantization rot error {max_rot_err:.3f} deg"
    assert max_pos_err < 0.05, f"{label}: YANM quantization pos error {max_pos_err:.4f} cm"
    assert max_len_err_cm < 1e-3, f"{label}: limb detachment error {max_len_err_cm:.4f} cm"
    assert min(knee_l_degs) >= -5.0 and max(knee_l_degs) <= 145.0, f"{label}: L knee range {min(knee_l_degs):.1f}..{max(knee_l_degs):.1f}"
    assert min(knee_r_degs) >= -5.0 and max(knee_r_degs) <= 145.0, f"{label}: R knee range {min(knee_r_degs):.1f}..{max(knee_r_degs):.1f}"
    assert min(sole_zs) >= -0.02 and max(sole_zs) <= 0.25, f"{label}: sole Z out of bounds {min(sole_zs):.3f}..{max(sole_zs):.3f}"

    return {
        "name": label,
        "frames": parsed.frame_count,
        "duration_sec": round(parsed.frame_count / 60.0, 2),
        "tracks": parsed.track_count,
        "bytes": len(raw),
        "pof0_ptrs": len(parsed.pof0_offsets),
        "pof0_valid": parsed.pof0_valid,
        "max_rot_err_deg": round(max_rot_err, 4),
        "max_pos_err_cm": round(max_pos_err, 4),
        "knee_l_deg": [round(min(knee_l_degs), 1), round(max(knee_l_degs), 1)],
        "knee_r_deg": [round(min(knee_r_degs), 1), round(max(knee_r_degs), 1)],
        "elbow_l_deg": [round(min(elb_l_degs), 1), round(max(elb_l_degs), 1)],
        "elbow_r_deg": [round(min(elb_r_degs), 1), round(max(elb_r_degs), 1)],
        "sole_z_m": [round(min(sole_zs), 4), round(max(sole_zs), 4)],
    }


def main() -> None:
    os.makedirs(OUT_YANM_DIR, exist_ok=True)
    os.makedirs(PREVIEW_JSON_DIR, exist_ok=True)

    print("Loading GTA SA skeleton (legs.dff) & WWE 2K14 skeleton (donor_ch326/skeleton.json)...")
    sa_skel = parse_dff_skeleton(LEGS_DFF_PATH)
    sa_bid_to_fi = {n["bid"]: n["fi"] for n in sa_skel if n["bid"] >= 0}
    with open(WWE_SKEL_PATH, "r", encoding="utf-8") as f:
        wwe_skel_doc = json.load(f)
    wwe_bones = wwe_skel_doc["bones"]
    wwe_bidx = {b["name"]: b["index"] for b in wwe_bones}

    # Template YANM for valid YAT2 timeline rescaling
    _, tpl_clips = yanm_tool.load_input_clips(TEMPLATE_MOT_PATH)
    tpl_yanm = yanm_tool.parse_yanm_clip(tpl_clips[0][1])

    # Load required authentic GTA SA IFP banks
    banks = {
        nm: ifp_parser.parse_anp3_file(os.path.join(IFP_DIR, f"{nm}.ifp"))
        for nm in ("ped", "ghands", "dancing", "riot", "fight_b")
    }
    idle_anim = banks["ped"].anims["idle_stance"]
    _, idle_p0 = eval_sa_fk(sa_skel, idle_anim, 0.0, None)
    idle_pose = retarget_single_sa_pose(
        sa_skel,
        sa_bid_to_fi,
        wwe_bones,
        wwe_bidx,
        idle_anim,
        0.0,
        None,
        idle_p0[sa_bid_to_fi[1]].copy(),
        root_xy_scale=0.0,
    )

    # Build our 6 iconic CJ animations!
    print("\nRetargeting 6 iconic GTA San Andreas CJ animations -> 60 FPS PS3 YANM v4:")

    # 1. Grove Street Gang Sign / Salute (ghands.ifp -> gsign2 over IDLE_stance lower body)
    p_gsign = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["ghands"].anims["gsign2"], idle_anim,
        n_frames=banks["ghands"].anims["gsign2"].max_ticks + 1,
        root_xy_scale=0.0,
    )
    p_gsign = wrap_with_idle_blends(p_gsign, idle_pose, blend_in=12, blend_out=12)

    # 2. CJ San Andreas Club Dance (dancing.ifp -> DAN_Loop_A)
    p_dance = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["dancing"].anims["dan_loop_a"], idle_anim,
        n_frames=banks["dancing"].anims["dan_loop_a"].max_ticks + 1,
        root_xy_scale=0.35,
    )
    p_dance = wrap_with_idle_blends(p_dance, idle_pose, blend_in=12, blend_out=12)

    # 3. CJ Street Hype / Crowd Pump Taunt (riot.ifp -> RIOT_CHANT)
    p_hype = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["riot"].anims["riot_chant"], idle_anim,
        n_frames=banks["riot"].anims["riot_chant"].max_ticks + 1,
        root_xy_scale=0.35,
    )
    p_hype = wrap_with_idle_blends(p_hype, idle_pose, blend_in=12, blend_out=12)

    # 4. CJ Grove Street Swagger Walk (ped.ifp -> WALK_gang1, 2 full stride cycles @ 60 FPS!)
    p_walk = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["ped"].anims["walk_gang1"], idle_anim,
        n_frames=banks["ped"].anims["walk_gang1"].max_ticks * 2,
        root_xy_scale=1.0,
        loop_cycles=2,
    )

    # 5. CJ Ganton Gym Boxing 3-Hit Combo (fight_b.ifp -> FightB_1 + FightB_2 + FightB_3)
    fb1 = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["fight_b"].anims["fightb_1"], idle_anim,
        n_frames=banks["fight_b"].anims["fightb_1"].max_ticks + 1,
        root_xy_scale=0.60,
    )
    fb2 = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["fight_b"].anims["fightb_2"], idle_anim,
        n_frames=banks["fight_b"].anims["fightb_2"].max_ticks + 1,
        root_xy_scale=0.60,
    )
    fb3 = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["fight_b"].anims["fightb_3"], idle_anim,
        n_frames=banks["fight_b"].anims["fightb_3"].max_ticks + 1,
        root_xy_scale=0.55,
    )
    p_combo = stitch_pose_sequences([fb1, fb2, fb3], overlap=8)
    p_combo = wrap_with_idle_blends(p_combo, idle_pose, blend_in=12, blend_out=12, keep_end_offset=True)

    # 6. CJ San Andreas Respect / Celebrate Clap (dancing.ifp -> bd_clap)
    p_clap = sample_clip_poses(
        sa_skel, sa_bid_to_fi, wwe_bones, wwe_bidx,
        banks["dancing"].anims["bd_clap"], idle_anim,
        n_frames=banks["dancing"].anims["bd_clap"].max_ticks + 1,
        root_xy_scale=0.35,
    )
    p_clap = wrap_with_idle_blends(p_clap, idle_pose, blend_in=12, blend_out=12)

    jobs: list[tuple[str, str, list[WweFramePose]]] = [
        ("gtasa_gang_sign", "ghands.ifp:gsign2 + IDLE_stance", p_gsign),
        ("gtasa_club_dance", "dancing.ifp:DAN_Loop_A", p_dance),
        ("gtasa_hype_taunt", "riot.ifp:RIOT_CHANT", p_hype),
        ("gtasa_swagger_walk", "ped.ifp:WALK_gang1 (2 cycles)", p_walk),
        ("gtasa_boxing_combo", "fight_b.ifp:FightB_1+2+3", p_combo),
        ("gtasa_respect_clap", "dancing.ifp:bd_clap", p_clap),
    ]

    summary: list[dict[str, Any]] = []
    for clip_name, src_desc, poses in jobs:
        spec = poses_to_yanm_spec(clip_name, poses)
        compiled_bytes = yanm_tool.compile_yanm_from_dict(spec, template_yanm=tpl_yanm)
        yanm_out = os.path.join(OUT_YANM_DIR, f"{clip_name}.yanm")
        with open(yanm_out, "wb") as f:
            f.write(compiled_bytes)

        # Re-parse compiled binary and export preview JSON directly from PS3 binary!
        parsed = yanm_tool.parse_yanm_clip(compiled_bytes)
        jdoc = yanm_tool.parsed_yanm_to_dict(parsed)
        jdoc["anim_id"] = clip_name
        jdoc["source_gtasa"] = src_desc
        json_out = os.path.join(PREVIEW_JSON_DIR, f"{clip_name}.json")
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(jdoc, f, indent=2)

        stats = verify_compiled_yanm_biomechanics(clip_name, yanm_out, wwe_bones, wwe_bidx, poses)
        stats["source"] = src_desc
        summary.append(stats)
        print(
            f"  [PASS] {clip_name:20s} ({src_desc:32s}) | {stats['frames']:3d}f ({stats['duration_sec']:4.2f}s) | "
            f"{stats['bytes']:6d}B POF0={stats['pof0_ptrs']:2d} | "
            f"rotErr={stats['max_rot_err_deg']:.3f}deg | "
            f"Lknee={stats['knee_l_deg']} Rknee={stats['knee_r_deg']} | "
            f"soleZ={stats['sole_z_m']}"
        )

    print(f"\nALL 6 GTA SA -> PS3 YANM v4 CLIPS COMPILED & BIOMECHANICALLY VERIFIED!")


if __name__ == "__main__":
    main()
