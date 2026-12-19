#!/usr/bin/env python3
"""Author, compile, and biomechanically verify 4 modern online 'thug / troll' 60 FPS emotes
for WWE 2K14 PS3 Fighter Slot 406 (injected into unused mot07.pac slots 0x9091, 0x908A, 0x908B, 0x908F).

Emotes built (all 60 FPS, exact WWE 2K14 stock idle blend-in/out, analytical 2-bone limb IK,
dynamic YAT2 hand/face poses + retail WWE 2K14 taunt gameplay triggers 96/56/98/97/254):
  1. 0x9091  emote_take_the_l   (D-Pad Up)    : "Take the L" Dance (forehead L, side pump, 3 alternating hop-kicks)
  2. 0x908A  emote_griddy       (D-Pad Right) : "The Griddy" (alternating heel-taps, arm swings -> B-eyes goggles)
  3. 0x908B  emote_get_sturdy   (D-Pad Down)  : "Get Sturdy" / NY Drill (crisscross arm swipe, low crouch-pop kicks, shoulder bounce)
  4. 0x908F  emote_thug_flex    (D-Pad Left)  : "Too Small" -> "Shhh" -> "Ice in My Veins" disrespect combo

Outputs inside <ROOT>/mods/fighter_406/anims/:
  - out/<emote>.yanm            (verified PS3 YANM v4 + POF0 + YAT2 binary)
  - preview_json/<emote>.json   (re-parsed directly from the compiled PS3 .yanm binary!)
  - audit_report.json           (full biomechanical & binary verification metrics)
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
ANIMS_OUT_ROOT = os.path.join(ROOT, "mods", "fighter_406", "anims")
OUT_YANM_DIR = os.path.join(ANIMS_OUT_ROOT, "out")
PREVIEW_JSON_DIR = os.path.join(ANIMS_OUT_ROOT, "preview_json")

WWE_SKEL_PATH = os.path.join(ROOT, "mods", "cj_mod", "model", "donor_ch326", "skeleton.json")
MOT07_PAC_PATH = os.path.join(ROOT, "game", "PS3_GAME", "USRDIR", "pac", "mot07.pac")
TEMPLATE_MOT_PATH = os.path.join(ROOT, "mods", "_research", "gameplay", "sample_mot_mid1_A410_dec.bin")

sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "mods", "cj_mod", "anims"))

import decode_wwe_preview
import ifp_to_yanm
import yanm_tool

# ---------------------------------------------------------------------------
# Coordinate & Skeleton Constants (Exact WWE 2K14 109-Bone Male Rig)
# ---------------------------------------------------------------------------
# Blender space: +X = Character Left, -Y = Forward (toward camera), +Z = Up (meters)
# WWE Raw space: +X = Left, +Y = Down, +Z = Back (centimeters)

C_RAW_TO_BL = ifp_to_yanm.C_RAW_TO_BL  # det = +1
SOLE_OFFSET_FROM_ANKLE = ifp_to_yanm.SOLE_OFFSET_FROM_ANKLE  # 0.1007 m
SOLE_OFFSET_FROM_TOE = ifp_to_yanm.SOLE_OFFSET_FROM_TOE      # 0.0204 m

# Target sole height during flat planted stance (matches exact Donor_ch326 & WWE_Ring_Mat_Ref Z = 0.0248 m!)
GROUND_SOLE_Z = 0.0248  # m (ankle Z = 0.1255 m when foot is flat on ring mat Z=0.025 m)
FLAT_ANKLE_Z = GROUND_SOLE_Z + SOLE_OFFSET_FROM_ANKLE  # 0.1255 m

# Neutral upright world orientations in Blender space (+X=Left, -Y=Fwd, +Z=Up)
R_BIP_NEUTRAL_BL = np.array([[0.0, 0.0, 1.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0]], dtype=float)
R_SPINE_NEUTRAL_BL = np.array([[0.0, -1.0, 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]], dtype=float)
R_LEG_NEUTRAL_BL = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, -1.0], [-1.0, 0.0, 0.0]], dtype=float)
R_LCLAV_NEUTRAL_BL = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]], dtype=float)
R_RCLAV_NEUTRAL_BL = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]], dtype=float)

# Exact 20 core bones animated in YANM (matches ifp_to_yanm.RETARGET_BONES!)
CORE_BONES: list[tuple[str, str | None]] = [
    ("Bip", None),
    ("Bip Pelvis", "Bip"),
    ("Bip L Thigh", "Bip Pelvis"),
    ("Bip L Calf", "Bip L Thigh"),
    ("Bip L Foot", "Bip L Calf"),
    ("Bip R Thigh", "Bip Pelvis"),
    ("Bip R Calf", "Bip R Thigh"),
    ("Bip R Foot", "Bip R Calf"),
    ("Bip Spine", "Bip"),
    ("Bip Spine1", "Bip Spine"),
    ("Bip Neck", "Bip Spine1"),
    ("Bip Head", "Bip Neck"),
    ("Bip L Clavicle", "Bip Spine1"),
    ("Bip L UpperArm", "Bip L Clavicle"),
    ("Bip L Forearm", "Bip L UpperArm"),
    ("Bip L Hand", "Bip L Forearm"),
    ("Bip R Clavicle", "Bip Spine1"),
    ("Bip R UpperArm", "Bip R Clavicle"),
    ("Bip R Forearm", "Bip R UpperArm"),
    ("Bip R Hand", "Bip R Forearm"),
]

# Facial landmarks in Bip Head local coordinates (exact from donor_ch326/skeleton.json!)
# Head local axes when upright: +x = Up (+Z), +y = Right (-X), +z = Forward (-Y)
# So world offset from Bip Head = R_head_bl @ [up_m, right_m, fwd_m]
HEAD_LM_FOREHEAD = np.array([0.115, 0.000, 0.092], dtype=float)  # miken brow/forehead center
HEAD_LM_L_EYE = np.array([0.088, -0.041, 0.080], dtype=float)    # l_eye center
HEAD_LM_R_EYE = np.array([0.088, +0.041, 0.080], dtype=float)    # r_eye center
HEAD_LM_LIPS = np.array([0.014, 0.000, 0.075], dtype=float)      # u_kuchi upper lip center


# ---------------------------------------------------------------------------
# Math & Easing Helpers
# ---------------------------------------------------------------------------


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, u: float) -> float:
    return a + u * (b - a)


def smoothstep(u: float) -> float:
    u = clamp(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def smootherstep(u: float) -> float:
    u = clamp(u, 0.0, 1.0)
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def snappy_wave(phase_rad: float, power: float = 0.68) -> float:
    """Beat-accented periodic wave (crisper hold-and-snap than raw sine!)."""
    s = math.sin(phase_rad)
    return math.copysign(abs(s) ** power, s)


def bounce_arc(u: float) -> float:
    """Parabolic gravity hop curve on u in [0, 1], peak 1.0 at u=0.5."""
    u = clamp(u, 0.0, 1.0)
    return 4.0 * u * (1.0 - u)


def pulse_bell(u: float, center: float, width: float) -> float:
    """Smooth C1 bump centered at `center` with half-width `width`."""
    d = abs(u - center) / max(1e-6, width)
    if d >= 1.0:
        return 0.0
    return 0.5 * (1.0 + math.cos(math.pi * d))


def window_blend(t: float, t_in0: float, t_in1: float, t_out0: float, t_out1: float) -> float:
    """Smoothly ramps 0->1 over [t_in0, t_in1], holds 1, ramps 1->0 over [t_out0, t_out1]."""
    if t <= t_in0 or t >= t_out1:
        return 0.0
    if t < t_in1:
        return smootherstep((t - t_in0) / max(1e-6, t_in1 - t_in0))
    if t > t_out0:
        return 1.0 - smootherstep((t - t_out0) / max(1e-6, t_out1 - t_out0))
    return 1.0


def unit(v: np.ndarray, fallback: np.ndarray | None = None) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-8:
        return np.array([0.0, 0.0, 1.0] if fallback is None else fallback, dtype=float)
    return v / n


def rx_mat(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=float)


def ry_mat(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=float)


def rz_mat(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=float)


def pry_mat_deg(pitch_fwd: float = 0.0, roll_left: float = 0.0, yaw_left: float = 0.0) -> np.ndarray:
    """Intuitive Blender world delta rotation:
    pitch_fwd > 0 leans forward (-Y); roll_left > 0 tilts top left (+X); yaw_left > 0 turns left (+X).
    """
    return rz_mat(math.radians(yaw_left)) @ ry_mat(math.radians(roll_left)) @ rx_mat(math.radians(pitch_fwd))


def make_hand_rot_bl(fingers_dir_bl: np.ndarray, palm_normal_bl: np.ndarray) -> np.ndarray:
    """Construct exact WWE 2K14 hand world orientation in Blender space (+x=fingers, +z=palm normal)."""
    x = unit(fingers_dir_bl, np.array([0.0, -1.0, 0.0]))
    z = palm_normal_bl - float(np.dot(palm_normal_bl, x)) * x
    z = unit(z, np.array([0.0, 0.0, -1.0]))
    y = np.cross(z, x)
    return np.column_stack((x, y, z))


def make_foot_rot_bl(yaw_left_deg: float = 0.0, toe_up_deg: float = 0.0, roll_left_deg: float = 0.0) -> np.ndarray:
    """Construct exact WWE 2K14 foot world orientation in Blender space.
    Neutral flat foot: +x = down (0,0,-1), +y = left (+1,0,0), +z = forward (0,-1,0).
    toe_up_deg > 0 lifts toe UP (dorsiflexion, heel down!).
    toe_up_deg < 0 points toe DOWN (plantarflexion!).
    """
    # Apply local pitch (around foot +y = left: negative angle lifts +z forward up toward +Z!)
    R_local = ry_mat(math.radians(-toe_up_deg)) @ rx_mat(math.radians(roll_left_deg))
    return rz_mat(math.radians(yaw_left_deg)) @ R_LEG_NEUTRAL_BL @ R_local


# ---------------------------------------------------------------------------
# Analytical 2-Bone IK Solver (Guaranteed Anatomical Flexion, det = +1)
# ---------------------------------------------------------------------------


def solve_two_bone_ik(
    p_root: np.ndarray,
    p_target: np.ndarray,
    L1: float,
    L2: float,
    pole_dir: np.ndarray,
    min_bend_deg: float = 5.0,
    max_bend_deg: float = 120.0,
) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """Solve exact 2-bone IK in Blender world space for WWE 2K14 limbs (legs & arms).

    Returns:
      R_upper_bl  : 3x3 world rotation for Thigh / UpperArm (+x along bone, +z toward pole)
      bend_rad    : positive hinge angle around local +Y for Calf / Forearm (strictly in [min, max])
      p_mid       : 3D world position of Knee / Elbow
      p_end_eff   : 3D world position of Ankle / Wrist after soft reach clamping
    """
    min_b = math.radians(min_bend_deg)
    max_b = math.radians(max_bend_deg)
    d_max = math.sqrt(L1 * L1 + L2 * L2 + 2.0 * L1 * L2 * math.cos(min_b))
    d_min = math.sqrt(L1 * L1 + L2 * L2 + 2.0 * L1 * L2 * math.cos(max_b))

    v = p_target - p_root
    dist = float(np.linalg.norm(v))
    u_ac = unit(v, np.array([0.0, 0.0, -1.0]))
    d = clamp(dist, d_min, d_max)
    p_end_eff = p_root + d * u_ac

    # Orthogonalize pole direction against root->target vector
    n_pole = pole_dir - float(np.dot(pole_dir, u_ac)) * u_ac
    if float(np.linalg.norm(n_pole)) < 1e-6:
        # Degenerate pole aligned with target: pick stable fallback orthogonal vector
        fb = np.array([0.0, -1.0, 0.0]) if abs(u_ac[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        n_pole = fb - float(np.dot(fb, u_ac)) * u_ac
    n_pole = unit(n_pole)

    cos_alpha = clamp((L1 * L1 + d * d - L2 * L2) / (2.0 * L1 * d), -1.0, 1.0)
    sin_alpha = math.sqrt(max(0.0, 1.0 - cos_alpha * cos_alpha))

    u_ab = cos_alpha * u_ac + sin_alpha * n_pole
    p_mid = p_root + L1 * u_ab
    u_bc = unit(p_end_eff - p_mid)

    bend_rad = math.acos(clamp(float(np.dot(u_ab, u_bc)), -1.0, 1.0))
    bend_rad = clamp(bend_rad, min_b, max_b)

    # +z points toward the bend apex (kneecap for legs, outer elbow tip for arms)
    z_upper = unit(n_pole - float(np.dot(n_pole, u_ab)) * u_ab)
    y_upper = np.cross(z_upper, u_ab)
    R_upper_bl = np.column_stack((u_ab, y_upper, z_upper))
    return R_upper_bl, bend_rad, p_mid, p_end_eff


# ---------------------------------------------------------------------------
# Skeleton Helper & Full-Body Pose Builder
# ---------------------------------------------------------------------------


class WweRigModel:
    """Exact WWE 2K14 109-bone kinematic model with analytical limb IK and stock idle extraction."""

    def __init__(self, skel_path: str = WWE_SKEL_PATH) -> None:
        with open(skel_path, "r", encoding="utf-8") as f:
            self.bones: list[dict[str, Any]] = json.load(f)["bones"]
        self.bidx: dict[str, int] = {b["name"]: b["index"] for b in self.bones}

        # Exact bind positions in Blender meters
        def bpos(nm: str) -> np.ndarray:
            return C_RAW_TO_BL @ np.array(self.bones[self.bidx[nm]]["world_pos_raw"], dtype=float) * 0.01

        self.bind_bip_bl = bpos("Bip")  # (0, 0, 0.9655)
        self.bind_bip_raw_cm = np.array(self.bones[self.bidx["Bip"]]["local_pos_raw"][:3], dtype=float)

        # Exact bone lengths (m)
        self.L_thigh = float(np.linalg.norm(bpos("Bip L Calf") - bpos("Bip L Thigh")))     # 0.4348
        self.L_shin = float(np.linalg.norm(bpos("Bip L Foot") - bpos("Bip L Calf")))       # 0.4348
        self.L_uarm_l = float(np.linalg.norm(bpos("Bip L Forearm") - bpos("Bip L UpperArm")))  # 0.2815
        self.L_farm_l = float(np.linalg.norm(bpos("Bip L Hand") - bpos("Bip L Forearm")))      # 0.2815
        self.L_uarm_r = float(np.linalg.norm(bpos("Bip R Forearm") - bpos("Bip R UpperArm")))  # 0.2820
        self.L_farm_r = float(np.linalg.norm(bpos("Bip R Hand") - bpos("Bip R Forearm")))      # 0.2810

        # Exact local bone offsets in parent local coords (in meters, matches skeleton.json!)
        self.hip_off_l_pelvis = np.array([0.0, -0.1150, 0.0], dtype=float)   # in Bip Pelvis local
        self.hip_off_r_pelvis = np.array([0.0, +0.1150, 0.0], dtype=float)
        self.spine_off_bip = np.array([0.0, -0.1869, 0.0], dtype=float)      # in Bip local
        self.spine1_off_spine = np.array([0.2231, 0.0, 0.0], dtype=float)
        self.neck_off_spine1 = np.array([0.2950, 0.0, 0.0], dtype=float)
        self.head_off_neck = np.array([0.0352 + 0.0534, 0.0001, 0.0273], dtype=float)  # Neck -> Neck_x -> Head
        self.clav_off_spine1 = np.array([0.1764, 0.0, 0.0], dtype=float)
        self.uarm_off_clav = np.array([0.2000, 0.0, 0.0], dtype=float)

    def extract_stock_wwe_idle_pose(self) -> ifp_to_yanm.WweFramePose:
        """Extract exact stock WWE 2K14 standing combat idle pose from mot07.pac (0x908A frame 0),
        grounded cleanly so lowest sneaker/boot sole sits at GROUND_SOLE_Z (+0.012 m).
        """
        _, raw = decode_wwe_preview.extract_pac_mot_clip(MOT07_PAC_PATH, "M003", 0xE, 1, 0x908A, 0)
        y = yanm_tool.parse_yanm_clip(raw)
        doc = yanm_tool.parsed_yanm_to_dict(y)
        decode_wwe_preview.inject_decoded_knees(doc)
        tmap = {t["bone_name"]: t for t in doc["tracks"]}

        local_rots: dict[str, np.ndarray] = {}
        for nm, _ in CORE_BONES:
            q = decode_wwe_preview.eval_json_track_rot(tmap[nm], 0.0)
            assert q is not None, f"Missing stock idle track for {nm}"
            local_rots[nm] = ifp_to_yanm.quat_to_mat(q)

        p0 = decode_wwe_preview.eval_json_track_trans(tmap["Bip"], 0.0)
        assert p0 is not None
        bip_pos = np.array([0.0, float(p0[1]), 0.0], dtype=float)

        # Shift vertically so lowest foot/toe sole sits cleanly at GROUND_SOLE_Z (+0.012 m)
        W = ifp_to_yanm.eval_wwe_fk_raw(self.bones, local_rots, bip_pos)
        min_sole = self.compute_min_sole_z(W)
        dz_bl = GROUND_SOLE_Z - min_sole
        bip_pos[1] -= 100.0 * dz_bl
        return ifp_to_yanm.WweFramePose(local_rots=local_rots, bip_pos_raw_cm=bip_pos)

    def compute_min_sole_z(self, W_raw: list[np.ndarray]) -> float:
        lf_z = float((C_RAW_TO_BL @ W_raw[self.bidx["Bip L Foot"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_ANKLE
        rf_z = float((C_RAW_TO_BL @ W_raw[self.bidx["Bip R Foot"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_ANKLE
        lt_z = float((C_RAW_TO_BL @ W_raw[self.bidx["Bip L Toe0"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_TOE
        rt_z = float((C_RAW_TO_BL @ W_raw[self.bidx["Bip R Toe0"]][:3, 3] * 0.01)[2]) - SOLE_OFFSET_FROM_TOE
        return min(lf_z, rf_z, lt_z, rt_z)

    def build_pose(
        self,
        *,
        bip_pos_bl: np.ndarray,
        pelvis_pry: tuple[float, float, float] = (0.0, 0.0, 0.0),
        spine_pry: tuple[float, float, float] = (0.0, 0.0, 0.0),
        spine1_pry: tuple[float, float, float] = (0.0, 0.0, 0.0),
        neck_pry: tuple[float, float, float] = (0.0, 0.0, 0.0),
        head_pry: tuple[float, float, float] = (0.0, 0.0, 0.0),
        l_ankle_bl: np.ndarray,
        r_ankle_bl: np.ndarray,
        l_knee_pole_bl: np.ndarray,
        r_knee_pole_bl: np.ndarray,
        l_foot_rot_bl: np.ndarray,
        r_foot_rot_bl: np.ndarray,
        l_clav_elev_deg: float = 0.0,
        l_clav_protract_deg: float = 0.0,
        r_clav_elev_deg: float = 0.0,
        r_clav_protract_deg: float = 0.0,
        l_hand_target_bl: np.ndarray | None = None,
        l_hand_head_offset: np.ndarray | None = None,
        l_elbow_pole_bl: np.ndarray | None = None,
        l_hand_rot_bl: np.ndarray | None = None,
        l_hand_rot_in_head: tuple[np.ndarray, np.ndarray] | None = None,
        r_hand_target_bl: np.ndarray | None = None,
        r_hand_head_offset: np.ndarray | None = None,
        r_elbow_pole_bl: np.ndarray | None = None,
        r_hand_rot_bl: np.ndarray | None = None,
        r_hand_rot_in_head: tuple[np.ndarray, np.ndarray] | None = None,
        r_hand_on_l_forearm_t: tuple[float, np.ndarray] | None = None,
        target_min_sole_z: float | None = None,
    ) -> ifp_to_yanm.WweFramePose:
        """Build one anatomically exact WweFramePose using analytical 2-bone IK for legs & arms."""

        # 1. Root & Torso world orientations in Blender space
        #    `Bip` stays upright + carries pelvis yaw/pitch/roll; `Bip Pelvis` stays aligned with Bip!
        R_pel_delta = pry_mat_deg(*pelvis_pry)
        R_bip_bl = R_pel_delta @ R_BIP_NEUTRAL_BL
        R_pelvis_bl = R_pel_delta @ R_SPINE_NEUTRAL_BL

        R_spine_bl = pry_mat_deg(*spine_pry) @ R_pelvis_bl
        R_spine1_bl = pry_mat_deg(*spine1_pry) @ R_spine_bl
        R_neck_bl = pry_mat_deg(*neck_pry) @ R_spine1_bl
        R_head_bl = pry_mat_deg(*head_pry) @ R_neck_bl

        # Compute exact joint world positions along spine chain (in Blender meters!)
        p_bip = np.array(bip_pos_bl, dtype=float)
        p_pelvis = p_bip
        p_l_hip = p_pelvis + R_pelvis_bl @ self.hip_off_l_pelvis
        p_r_hip = p_pelvis + R_pelvis_bl @ self.hip_off_r_pelvis

        p_spine = p_bip + R_bip_bl @ self.spine_off_bip
        p_spine1 = p_spine + R_spine_bl @ self.spine1_off_spine
        p_neck = p_spine1 + R_spine1_bl @ self.neck_off_spine1
        p_head = p_neck + R_neck_bl @ self.head_off_neck
        p_clav_base = p_spine1 + R_spine1_bl @ self.clav_off_spine1

        # 2. Legs Analytical 2-Bone IK (guarantees knee bend strictly in [5..118 deg]!)
        R_l_thigh_bl, l_knee_rad, _, _ = solve_two_bone_ik(
            p_l_hip, l_ankle_bl, self.L_thigh, self.L_shin, l_knee_pole_bl, min_bend_deg=5.0, max_bend_deg=118.0
        )
        R_l_calf_bl = R_l_thigh_bl @ ry_mat(l_knee_rad)

        R_r_thigh_bl, r_knee_rad, _, _ = solve_two_bone_ik(
            p_r_hip, r_ankle_bl, self.L_thigh, self.L_shin, r_knee_pole_bl, min_bend_deg=5.0, max_bend_deg=118.0
        )
        R_r_calf_bl = R_r_thigh_bl @ ry_mat(r_knee_rad)

        # 3. Clavicles (follow Spine1 + elevation/protraction)
        #    Left clavicle: +x=(+1,0,0), +y=(0,0,-1), +z=(0,+1,0) in Spine1 neutral frame
        #    Elevating L shoulder UP (+Z) rotates around +z (+Y back) by +elev (wait: Rz(+a)@[1,0,0]=[c,s,0] -> wait!)
        #    Check in Blender world Delta relative to Spine1:
        #    For L clavicle: Ry(-elev) lifts (+1,0,0) toward +Z! Rz(-protract) moves (+1,0,0) forward (-Y)!
        #    For R clavicle: Ry(+elev) lifts (-1,0,0) toward +Z! Rz(+protract) moves (-1,0,0) forward (-Y)!
        R_sp1_delta = R_spine1_bl @ R_SPINE_NEUTRAL_BL.T
        R_l_clav_bl = (
            R_sp1_delta
            @ rz_mat(math.radians(-l_clav_protract_deg))
            @ ry_mat(math.radians(-l_clav_elev_deg))
            @ R_LCLAV_NEUTRAL_BL
        )
        R_r_clav_bl = (
            R_sp1_delta
            @ rz_mat(math.radians(+r_clav_protract_deg))
            @ ry_mat(math.radians(+r_clav_elev_deg))
            @ R_RCLAV_NEUTRAL_BL
        )

        p_l_shldr = p_clav_base + R_l_clav_bl @ self.uarm_off_clav
        p_r_shldr = p_clav_base + R_r_clav_bl @ self.uarm_off_clav

        # 4. Left Arm Analytical 2-Bone IK
        if l_hand_head_offset is not None:
            p_lh_tgt = p_head + R_head_bl @ l_hand_head_offset
        else:
            assert l_hand_target_bl is not None
            p_lh_tgt = np.array(l_hand_target_bl, dtype=float)

        l_pole = np.array([+0.55, +0.65, -0.50]) if l_elbow_pole_bl is None else np.array(l_elbow_pole_bl, dtype=float)
        R_l_uarm_bl, l_elb_rad, p_l_elb, p_l_hand_eff = solve_two_bone_ik(
            p_l_shldr, p_lh_tgt, self.L_uarm_l, self.L_farm_l, l_pole, min_bend_deg=10.0, max_bend_deg=142.0
        )
        R_l_farm_bl = R_l_uarm_bl @ ry_mat(l_elb_rad)

        if l_hand_rot_in_head is not None:
            f_h, p_h = l_hand_rot_in_head
            R_l_hand_bl = make_hand_rot_bl(R_head_bl @ f_h, R_head_bl @ p_h)
        elif l_hand_rot_bl is not None:
            R_l_hand_bl = l_hand_rot_bl
        else:
            # Natural continuation of forearm with palm facing slightly inward
            f_dir = unit(p_l_hand_eff - p_l_elb)
            R_l_hand_bl = make_hand_rot_bl(f_dir, np.array([-0.8, 0.2, -0.5]))

        # 5. Right Arm Analytical 2-Bone IK (can even target exact point along Left Forearm!)
        if r_hand_on_l_forearm_t is not None:
            frac, world_off = r_hand_on_l_forearm_t
            p_mid_lf = (1.0 - frac) * p_l_elb + frac * p_l_hand_eff
            p_rh_tgt = p_mid_lf + world_off
        elif r_hand_head_offset is not None:
            p_rh_tgt = p_head + R_head_bl @ r_hand_head_offset
        else:
            assert r_hand_target_bl is not None
            p_rh_tgt = np.array(r_hand_target_bl, dtype=float)

        r_pole = np.array([-0.55, +0.65, -0.50]) if r_elbow_pole_bl is None else np.array(r_elbow_pole_bl, dtype=float)
        R_r_uarm_bl, r_elb_rad, p_r_elb, p_r_hand_eff = solve_two_bone_ik(
            p_r_shldr, p_rh_tgt, self.L_uarm_r, self.L_farm_r, r_pole, min_bend_deg=10.0, max_bend_deg=142.0
        )
        R_r_farm_bl = R_r_uarm_bl @ ry_mat(r_elb_rad)

        if r_hand_rot_in_head is not None:
            f_h, p_h = r_hand_rot_in_head
            R_r_hand_bl = make_hand_rot_bl(R_head_bl @ f_h, R_head_bl @ p_h)
        elif r_hand_rot_bl is not None:
            R_r_hand_bl = r_hand_rot_bl
        else:
            f_dir = unit(p_r_hand_eff - p_r_elb)
            R_r_hand_bl = make_hand_rot_bl(f_dir, np.array([+0.8, 0.2, -0.5]))

        # 6. Convert Blender World Rotations -> Exact WWE 2K14 Local Rotations
        world_bl: dict[str, np.ndarray] = {
            "Bip": R_bip_bl,
            "Bip Pelvis": R_pelvis_bl,
            "Bip L Thigh": R_l_thigh_bl,
            "Bip L Calf": R_l_calf_bl,
            "Bip L Foot": l_foot_rot_bl,
            "Bip R Thigh": R_r_thigh_bl,
            "Bip R Calf": R_r_calf_bl,
            "Bip R Foot": r_foot_rot_bl,
            "Bip Spine": R_spine_bl,
            "Bip Spine1": R_spine1_bl,
            "Bip Neck": R_neck_bl,
            "Bip Head": R_head_bl,
            "Bip L Clavicle": R_l_clav_bl,
            "Bip L UpperArm": R_l_uarm_bl,
            "Bip L Forearm": R_l_farm_bl,
            "Bip L Hand": R_l_hand_bl,
            "Bip R Clavicle": R_r_clav_bl,
            "Bip R UpperArm": R_r_uarm_bl,
            "Bip R Forearm": R_r_farm_bl,
            "Bip R Hand": R_r_hand_bl,
        }

        local_rots: dict[str, np.ndarray] = {}
        for nm, par in CORE_BONES:
            if par is None:
                local_rots[nm] = C_RAW_TO_BL.T @ world_bl[nm]
            else:
                local_rots[nm] = world_bl[par].T @ world_bl[nm]

        # Bip translation offset relative to bind_bip_raw_cm
        p_raw_cm = C_RAW_TO_BL.T @ (p_bip * 100.0)
        bip_off_raw = p_raw_cm - self.bind_bip_raw_cm

        # Optional exact floor grounding (keeps lowest ankle/toe sole strictly at target_min_sole_z!)
        if target_min_sole_z is not None:
            W = ifp_to_yanm.eval_wwe_fk_raw(self.bones, local_rots, bip_off_raw)
            cur_sole = self.compute_min_sole_z(W)
            dz_bl = target_min_sole_z - cur_sole
            bip_off_raw[1] -= 100.0 * dz_bl

        return ifp_to_yanm.WweFramePose(local_rots=local_rots, bip_pos_raw_cm=bip_off_raw)

    def wrap_idle_and_ground(
        self,
        core_poses: list[ifp_to_yanm.WweFramePose],
        idle_pose: ifp_to_yanm.WweFramePose,
        blend_in: int = 12,
        blend_out: int = 12,
    ) -> list[ifp_to_yanm.WweFramePose]:
        """Wrap core emote with 12-frame Hermite SLERP blend-in/out from exact WWE 2K14 stock idle,
        and apply a floor-contact safeguard so blend frames NEVER sink below Z = +0.005 m!
        """
        out: list[ifp_to_yanm.WweFramePose] = []
        for k in range(blend_in):
            u = k / float(blend_in)
            out.append(ifp_to_yanm.blend_wwe_poses(idle_pose, core_poses[0], u))
        out.extend(core_poses)
        for k in range(1, blend_out + 1):
            u = k / float(blend_out)
            out.append(ifp_to_yanm.blend_wwe_poses(core_poses[-1], idle_pose, u))

        # Safeguard blend-in & blend-out frames against any SLERP toe-dip below ring mat
        safe_out: list[ifp_to_yanm.WweFramePose] = []
        for fi, pose in enumerate(out):
            W = ifp_to_yanm.eval_wwe_fk_raw(self.bones, pose.local_rots, pose.bip_pos_raw_cm)
            ms = self.compute_min_sole_z(W)
            if ms < GROUND_SOLE_Z - 0.004:
                fixed_pos = pose.bip_pos_raw_cm.copy()
                fixed_pos[1] -= 100.0 * (GROUND_SOLE_Z - 0.004 - ms)
                safe_out.append(ifp_to_yanm.WweFramePose(local_rots=pose.local_rots, bip_pos_raw_cm=fixed_pos))
            else:
                safe_out.append(pose)
        return safe_out


# ===========================================================================
# EMOTE 1 (0x9089): "TAKE THE L" DANCE (D-Pad Up)
# ===========================================================================


def generate_emote_take_the_l(rig: WweRigModel, idle: ifp_to_yanm.WweFramePose) -> tuple[list[ifp_to_yanm.WweFramePose], list[tuple[int, int, int, int]]]:
    """Iconic 'Take the L' Dance:
    - Right hand raised cleanly to center forehead forming an 'L' (index straight up, thumb out, elbow flared)
    - Left arm bent pumping out to the side on every beat
    - 3 full upbeat alternating hop + outward heel-kick cycles (6 beats @ 25f/beat = 150f core, 174f total = 2.90s)
    - Real parabolic hop elevation (0.08..0.10 m), weight shift over landing leg, smug tilted head bob!
    """
    beat_f = 25
    n_beats = 6  # 3 full L-R cycles: Kick-R, Kick-L, Kick-R, Kick-L, Kick-R, Kick-L
    n_core = beat_f * n_beats + 1  # 151 frames (0..150)
    poses: list[ifp_to_yanm.WweFramePose] = []

    # Forehead target in Head local [up, right, fwd]:
    # Head local axes: +x = UP, +y = RIGHT (-X), +z = FORWARD (-Y)!
    # Placing wrist at [up=+0.095, right=+0.052, fwd=+0.152] puts the hand cleanly ABOVE the eyebrows
    # (entire face & eyes 100% unobstructed!) with the upright index finger + thumb forming a crisp 'L' above the brow!
    l_forehead_wrist = np.array([0.096, +0.050, 0.152], dtype=float)
    # In Head local axes (+x=UP, +y=RIGHT, +z=FWD):
    # Index fingers (+x_hand) = UP (+x_head), tilted slightly inward for crisp silhouette
    # Palm normal (+z_hand)   = FORWARD (+z_head) facing camera!
    r_hand_in_head = (np.array([0.98, -0.16, 0.04]), np.array([0.0, 0.14, 0.99]))

    for f in range(n_core):
        beat_idx = min(n_beats - 1, f // beat_f)
        u = (f - beat_idx * beat_f) / float(beat_f)  # 0..1 within current beat
        # Even beat (0,2,4): land on LEFT foot, kick RIGHT leg out!
        # Odd beat  (1,3,5): land on RIGHT foot, kick LEFT leg out!
        sign = 1.0 if (beat_idx % 2 == 0) else -1.0  # +1 = stance L / kick R; -1 = stance R / kick L

        # Smooth transition envelope between alternating sides across the hop peak (u in 0.0..0.42)
        # At u=0.0..0.38: airborne hop & leg swap; at u=0.45..0.85: crisp heel-kick & landing bounce; u=0.85..1.0: preload crouch
        hop_env = bounce_arc((u - 0.04) / 0.38) if (0.04 <= u <= 0.42) else 0.0
        kick_env = window_blend(u, 0.18, 0.44, 0.72, 0.98)
        crouch_dip = pulse_bell(u, 0.48, 0.22) * 0.055 + pulse_bell(u, 0.96, 0.16) * 0.045

        # Smooth side-switch factor s_lat (-1..+1): transitions during airborne hop!
        prev_sign = -sign if beat_idx > 0 else 0.0
        s_lat = lerp(prev_sign, sign, smootherstep(clamp(u / 0.44, 0.0, 1.0)))

        # Hop height: genuine parabolic airborne lift (~0.090 m peak lift above mat -> sole_z ~0.115 m!)
        hop_h = 0.090 * hop_env
        bip_x = 0.085 * s_lat
        bip_y = -0.025 + 0.020 * math.sin(2.0 * math.pi * u)
        bip_z = 0.905 - crouch_dip + hop_h

        # Foot positions (Blender meters)
        # Stance foot plants directly beneath shifted COM (+0.140 * sign)
        # Kicking foot whips LONG & CRISP OUTWARD-FORWARD with straightish knee (~16..24 deg) & heel out, toe UP (+38 deg)!
        if sign > 0:
            # Stance = Left, Kick = Right
            l_ank = np.array([+0.140, +0.020, FLAT_ANKLE_Z + hop_h], dtype=float)
            l_foot = make_foot_rot_bl(yaw_left_deg=+10.0, toe_up_deg=-10.0 * hop_env)
            l_kpole = np.array([+0.25, -0.95, 0.0])

            r_kick_x = lerp(-0.18, -0.56, kick_env)
            r_kick_y = lerp(+0.02, -0.44, kick_env)
            r_kick_z = FLAT_ANKLE_Z + hop_h + 0.165 * kick_env
            r_ank = np.array([r_kick_x, r_kick_y, r_kick_z], dtype=float)
            r_foot = make_foot_rot_bl(yaw_left_deg=-28.0 * kick_env, toe_up_deg=+38.0 * kick_env - 8.0 * hop_env)
            r_kpole = np.array([-0.55, -0.80, 0.25])
        else:
            # Stance = Right, Kick = Left
            r_ank = np.array([-0.140, +0.020, FLAT_ANKLE_Z + hop_h], dtype=float)
            r_foot = make_foot_rot_bl(yaw_left_deg=-10.0, toe_up_deg=-10.0 * hop_env)
            r_kpole = np.array([-0.25, -0.95, 0.0])

            l_kick_x = lerp(+0.18, +0.56, kick_env)
            l_kick_y = lerp(+0.02, -0.44, kick_env)
            l_kick_z = FLAT_ANKLE_Z + hop_h + 0.165 * kick_env
            l_ank = np.array([l_kick_x, l_kick_y, l_kick_z], dtype=float)
            l_foot = make_foot_rot_bl(yaw_left_deg=+28.0 * kick_env, toe_up_deg=+38.0 * kick_env - 8.0 * hop_env)
            l_kpole = np.array([+0.55, -0.80, 0.25])

        # Pelvis, Torso & Smug Head Bob (tilts cheekily with every hop-kick!)
        pelvis_pry = (
            -3.0 + 4.0 * hop_env,
            -9.5 * s_lat * (0.4 + 0.6 * kick_env),
            -11.0 * s_lat * kick_env,
        )
        spine_pry = (
            -5.0 + 3.0 * crouch_dip * 12.0,
            +5.5 * s_lat,
            +6.0 * s_lat * kick_env,
        )
        spine1_pry = (
            -4.0 + 3.5 * math.sin(2.0 * math.pi * u),
            +4.0 * s_lat,
            +7.0 * s_lat * kick_env,
        )
        neck_pry = (2.0, -3.0 * s_lat, -3.0 * s_lat)
        head_pry = (
            4.0 + 7.5 * math.sin(2.0 * math.pi * u - 0.5),   # Smug bouncy nod
            -13.5 * s_lat,                                    # Cheeky head cock left/right!
            -6.0 * s_lat,                                     # Eyes locked on opponent!
        )

        # Left Arm: Iconic rhythmic outward side-pump (counter-balances each hop-kick!)
        # Pumps crisp & wide out to the left on every beat for huge classic Take the L silhouette!
        pump_up = 0.5 + 0.5 * s_lat
        beat_bounce = math.sin(2.0 * math.pi * u - 0.4)
        l_hand_tgt = np.array([
            bip_x + 0.48 + 0.13 * pump_up + 0.03 * beat_bounce,
            bip_y - 0.16 - 0.05 * pump_up,
            bip_z + 0.28 + 0.17 * pump_up + 0.05 * beat_bounce,
        ], dtype=float)
        l_elb_pole = np.array([+0.86, +0.28, -0.42])
        l_hand_rot = make_hand_rot_bl(
            np.array([+0.48, -0.45, +0.74]),
            np.array([-0.55, -0.75, -0.25]),
        )

        # Right Arm: Forehead 'L' cleanly above brow with elbow flared wide-up-right (face 100% visible!)
        r_head_off = l_forehead_wrist + np.array([0.012 * beat_bounce, 0.0, 0.008 * hop_env])
        r_elb_pole = np.array([-0.96, +0.06, +0.18])  # Flared wide right & slightly lifted so forearm clears eyes!

        pose = rig.build_pose(
            bip_pos_bl=np.array([bip_x, bip_y, bip_z]),
            pelvis_pry=pelvis_pry,
            spine_pry=spine_pry,
            spine1_pry=spine1_pry,
            neck_pry=neck_pry,
            head_pry=head_pry,
            l_ankle_bl=l_ank,
            r_ankle_bl=r_ank,
            l_knee_pole_bl=l_kpole,
            r_knee_pole_bl=r_kpole,
            l_foot_rot_bl=l_foot,
            r_foot_rot_bl=r_foot,
            l_clav_elev_deg=10.0 + 8.0 * pump_up,
            l_clav_protract_deg=4.0,
            r_clav_elev_deg=24.0,
            r_clav_protract_deg=12.0,
            l_hand_target_bl=l_hand_tgt,
            l_elbow_pole_bl=l_elb_pole,
            l_hand_rot_bl=l_hand_rot,
            r_hand_head_offset=r_head_off,
            r_elbow_pole_bl=r_elb_pole,
            r_hand_rot_in_head=r_hand_in_head,
            target_min_sole_z=GROUND_SOLE_Z + hop_h,
        )
        poses.append(pose)

    full = rig.wrap_idle_and_ground(poses, idle, blend_in=12, blend_out=12)
    n_tot = len(full) - 1
    # YAT2 hand & face events: (frame, layer, pose_id, blend_frames)
    # layer 0=Face (1010 hype/grin, 1012 neutral), layer 1=L Hand (3 fist), layer 2=R Hand (12 index-up L-sign!)
    yat2_poses = [
        (0, 0, 1012, 6), (0, 1, 10, 6), (0, 2, 10, 6),
        (6, 0, 1010, 8), (6, 1, 3, 6), (6, 2, 12, 6),
        (n_tot - 13, 0, 1012, 10), (n_tot - 13, 1, 10, 10), (n_tot - 13, 2, 10, 10),
    ]
    return full, yat2_poses


# ===========================================================================
# EMOTE 2 (0x908A): "THE GRIDDY" (D-Pad Right)
# ===========================================================================


def generate_emote_griddy(rig: WweRigModel, idle: ifp_to_yanm.WweFramePose) -> tuple[list[ifp_to_yanm.WweFramePose], list[tuple[int, int, int, int]]]:
    """Iconic 'The Griddy' Dance:
    - 6 rhythmic alternating heel-tap beats (26f/beat = 156f core, 180f total = 3.00s @ 60 FPS)
    - Beats 0..1: Forward-leaning swag groove + crisp alternating heel-taps + rhythmic double-arm swings back-and-forth!
    - Beats 2..5: Signature arms snap UP to 'B-Eyes / Goggles' circles around both eyes (YAT2 pose 25!)
                  with a slick throw-down & snap-back-up on Beat 4, elbows flared wide, head nodding on every tap!
    """
    beat_f = 26
    n_beats = 6
    n_core = beat_f * n_beats + 1  # 157 frames (0..156)
    poses: list[ifp_to_yanm.WweFramePose] = []

    # B-Eyes wrist targets in Head local [up, right, fwd]:
    # Eyes are at [up=0.088, right=+/-0.041, fwd=0.080].
    # Place wrists wide (+/-0.135 m) & slightly lower (+0.048 m) so TWO DISTINCT 'O' goggle circles
    # clearly frame Left & Right eyes with a clean open gap over the nose bridge and zero face clipping!
    l_beye_wrist = np.array([0.048, -0.135, 0.168], dtype=float)  # character Left (-y_head)
    r_beye_wrist = np.array([0.048, +0.135, 0.168], dtype=float)  # character Right (+y_head)
    # Hand orientations for B-Eyes goggles:
    # Fingers (+x) angle up & slightly inward framing each eye socket; palms (+z) face forward-inward!
    l_beye_rot_h = (np.array([0.92, +0.36, -0.10]), np.array([-0.08, +0.28, +0.95]))
    r_beye_rot_h = (np.array([0.92, -0.36, -0.10]), np.array([-0.08, -0.28, +0.95]))

    for f in range(n_core):
        beat_idx = min(n_beats - 1, f // beat_f)
        u = (f - beat_idx * beat_f) / float(beat_f)
        t_beats = f / float(beat_f)  # continuous beat clock 0..6

        # Alternating heel-tap side: even beat = Right heel taps forward; odd beat = Left heel taps forward!
        sign = 1.0 if (beat_idx % 2 == 0) else -1.0  # +1 = R heel forward / L stance; -1 = L heel forward / R stance
        prev_sign = -sign if beat_idx > 0 else 0.0
        s_lat = lerp(prev_sign, sign, smootherstep(clamp(u / 0.42, 0.0, 1.0)))

        # Crisp Griddy bounce: mini skip-hop during switch (u in 0..0.34), sharp heel-tap plant at u=0.45..0.85!
        skip_env = bounce_arc(u / 0.34) if u <= 0.34 else 0.0
        tap_env = window_blend(u, 0.15, 0.42, 0.78, 0.98)
        double_dip = pulse_bell(u, 0.48, 0.18) * 0.042 + pulse_bell(u, 0.80, 0.16) * 0.028

        skip_h = 0.036 * skip_env
        bip_x = 0.055 * s_lat
        bip_y = -0.020 + 0.032 * math.sin(2.0 * math.pi * u)
        bip_z = 0.855 - double_dip + skip_h

        # Footwork: iconic Griddy alternating heel-taps (heel down, toe pitched sharply UP +40 deg!)
        if sign > 0:
            # Left foot grounded slightly back; Right heel taps far forward with straighter leg & toe cocked UP!
            l_ank = np.array([+0.155, +0.085, FLAT_ANKLE_Z + skip_h], dtype=float)
            l_foot = make_foot_rot_bl(yaw_left_deg=+8.0, toe_up_deg=-6.0 * skip_env)
            l_kpole = np.array([+0.20, -0.95, 0.0])

            r_ank = np.array([
                lerp(-0.16, -0.21, tap_env),
                lerp(+0.06, -0.40, tap_env),
                FLAT_ANKLE_Z + skip_h + 0.018 * tap_env,
            ], dtype=float)
            r_foot = make_foot_rot_bl(yaw_left_deg=-20.0 * tap_env, toe_up_deg=+40.0 * tap_env)
            r_kpole = np.array([-0.28, -0.95, 0.05])
        else:
            r_ank = np.array([-0.155, +0.085, FLAT_ANKLE_Z + skip_h], dtype=float)
            r_foot = make_foot_rot_bl(yaw_left_deg=-8.0, toe_up_deg=-6.0 * skip_env)
            r_kpole = np.array([-0.20, -0.95, 0.0])

            l_ank = np.array([
                lerp(+0.16, +0.21, tap_env),
                lerp(+0.06, -0.40, tap_env),
                FLAT_ANKLE_Z + skip_h + 0.018 * tap_env,
            ], dtype=float)
            l_foot = make_foot_rot_bl(yaw_left_deg=+20.0 * tap_env, toe_up_deg=+40.0 * tap_env)
            l_kpole = np.array([+0.28, -0.95, 0.05])

        # Forward-leaning Griddy swag posture + rhythmic head nod!
        pelvis_pry = (6.0 + 4.0 * double_dip * 15.0, -5.0 * s_lat, -9.0 * s_lat * tap_env)
        spine_pry = (11.0 + 4.0 * math.sin(2.0 * math.pi * u), +3.5 * s_lat, +6.0 * s_lat * tap_env)
        spine1_pry = (8.0 + 5.0 * pulse_bell(u, 0.50, 0.25), +3.0 * s_lat, +5.0 * s_lat * tap_env)
        neck_pry = (-7.0, -2.0 * s_lat, -2.0 * s_lat)
        head_pry = (
            -5.0 + 11.0 * pulse_bell(u, 0.52, 0.28),  # Crisp rhythmic head nod on every heel tap!
            -6.5 * s_lat,
            -4.0 * s_lat,
        )

        # Arms choreography:
        #   t_beats 0.0..1.85: BIG unmistakable Griddy double-arm forward/back pendulum swings!
        #                      Forward swing reaches clearly in front of chest; backswing kicks elbows high behind hips!
        #   t_beats 1.85..5.95: Snap UP to iconic "B-Eyes / Goggles" around both eyes,
        #                       with one dramatic wide "throw the B's down & back up" flash on Beat 4!
        swing_s = snappy_wave(2.0 * math.pi * t_beats - 0.5, power=0.65)  # -1 (back) .. +1 (forward)
        l_swing_pos = np.array([
            bip_x + 0.34 + 0.10 * abs(swing_s),
            bip_y - 0.08 - 0.36 * swing_s,
            bip_z + 0.10 + 0.18 * abs(swing_s) + 0.12 * max(0.0, swing_s),
        ], dtype=float)
        r_swing_pos = np.array([
            bip_x - 0.34 - 0.10 * abs(swing_s),
            bip_y - 0.08 - 0.36 * swing_s,
            bip_z + 0.10 + 0.18 * abs(swing_s) + 0.12 * max(0.0, swing_s),
        ], dtype=float)
        l_swing_rot = make_hand_rot_bl(
            np.array([+0.20, -0.85 * swing_s - 0.25, -0.35 + 0.55 * swing_s]),
            np.array([-0.85, 0.0, -0.35]),
        )
        r_swing_rot = make_hand_rot_bl(
            np.array([-0.20, -0.85 * swing_s - 0.25, -0.35 + 0.55 * swing_s]),
            np.array([+0.85, 0.0, -0.35]),
        )

        # B-eyes blend factor (0 = swinging, 1 = goggles locked on eyes!)
        beye_main = window_blend(t_beats, 1.72, 2.15, 5.75, 6.05)
        throw_dip = pulse_bell(t_beats, 4.18, 0.42)  # Big flashy "throw the B's wide-down & snap back" on Beat 4!
        beye_w = clamp(beye_main * (1.0 - 0.92 * throw_dip), 0.0, 1.0)

        # Compute head world transform quickly so we can smoothly blend swing -> B-eyes in world space!
        R_pel_d = pry_mat_deg(*pelvis_pry)
        R_bip_bl = R_pel_d @ R_BIP_NEUTRAL_BL
        R_pel_bl = R_pel_d @ R_SPINE_NEUTRAL_BL
        R_sp_bl = pry_mat_deg(*spine_pry) @ R_pel_bl
        R_sp1_bl = pry_mat_deg(*spine1_pry) @ R_sp_bl
        R_nk_bl = pry_mat_deg(*neck_pry) @ R_sp1_bl
        R_hd_bl = pry_mat_deg(*head_pry) @ R_nk_bl
        p_bip = np.array([bip_x, bip_y, bip_z])
        p_hd = (
            p_bip
            + R_bip_bl @ rig.spine_off_bip
            + R_sp_bl @ rig.spine1_off_spine
            + R_sp1_bl @ rig.neck_off_spine1
            + R_nk_bl @ rig.head_off_neck
        )

        # Target B-eyes world position + micro groove bounce
        eye_bob = np.array([0.010 * math.sin(2.0 * math.pi * u), 0.0, 0.008 * tap_env])
        p_l_beye = p_hd + R_hd_bl @ (l_beye_wrist + eye_bob)
        p_r_beye = p_hd + R_hd_bl @ (r_beye_wrist + eye_bob)

        # Throw-down flash target (arms swept DRAMATICALLY wide & low-outward, palms open!)
        p_l_flash = np.array([bip_x + 0.54, bip_y - 0.30, bip_z + 0.14])
        p_r_flash = np.array([bip_x - 0.54, bip_y - 0.30, bip_z + 0.14])

        # Blend positions cleanly!
        if t_beats < 3.5:
            p_lh_final = (1.0 - beye_w) * l_swing_pos + beye_w * p_l_beye
            p_rh_final = (1.0 - beye_w) * r_swing_pos + beye_w * p_r_beye
        else:
            p_lh_final = (1.0 - beye_w) * p_l_flash + beye_w * p_l_beye
            p_rh_final = (1.0 - beye_w) * p_r_flash + beye_w * p_r_beye

        R_l_beye_bl = make_hand_rot_bl(R_hd_bl @ l_beye_rot_h[0], R_hd_bl @ l_beye_rot_h[1])
        R_r_beye_bl = make_hand_rot_bl(R_hd_bl @ r_beye_rot_h[0], R_hd_bl @ r_beye_rot_h[1])
        R_lh_final = ifp_to_yanm.slerp_mat(l_swing_rot, R_l_beye_bl, beye_w)
        R_rh_final = ifp_to_yanm.slerp_mat(r_swing_rot, R_r_beye_bl, beye_w)

        # Elbow poles flare WIDE outward when hitting B-Eyes (classic Griddy wings!)
        l_elb_pole = unit(np.array([lerp(0.35, 0.95, beye_w), lerp(0.85, 0.05, beye_w), lerp(-0.40, -0.25, beye_w)]))
        r_elb_pole = unit(np.array([lerp(-0.35, -0.95, beye_w), lerp(0.85, 0.05, beye_w), lerp(-0.40, -0.25, beye_w)]))

        pose = rig.build_pose(
            bip_pos_bl=p_bip,
            pelvis_pry=pelvis_pry,
            spine_pry=spine_pry,
            spine1_pry=spine1_pry,
            neck_pry=neck_pry,
            head_pry=head_pry,
            l_ankle_bl=l_ank,
            r_ankle_bl=r_ank,
            l_knee_pole_bl=l_kpole,
            r_knee_pole_bl=r_kpole,
            l_foot_rot_bl=l_foot,
            r_foot_rot_bl=r_foot,
            l_clav_elev_deg=lerp(4.0, 18.0, beye_w),
            l_clav_protract_deg=lerp(6.0, 14.0, beye_w),
            r_clav_elev_deg=lerp(4.0, 18.0, beye_w),
            r_clav_protract_deg=lerp(6.0, 14.0, beye_w),
            l_hand_target_bl=p_lh_final,
            l_elbow_pole_bl=l_elb_pole,
            l_hand_rot_bl=R_lh_final,
            r_hand_target_bl=p_rh_final,
            r_elbow_pole_bl=r_elb_pole,
            r_hand_rot_bl=R_rh_final,
            target_min_sole_z=GROUND_SOLE_Z + skip_h,
        )
        poses.append(pose)

    full = rig.wrap_idle_and_ground(poses, idle, blend_in=12, blend_out=12)
    n_tot = len(full) - 1
    # YAT2 timeline: open swinging hands (100) -> curled B-Eyes 'O' goggles (25) -> flash open (100) -> B-Eyes (25) -> idle (10)
    f_beye = 12 + int(round(1.85 * beat_f))
    f_flash = 12 + int(round(3.95 * beat_f))
    f_beye2 = 12 + int(round(4.42 * beat_f))
    yat2_poses = [
        (0, 0, 1012, 6), (0, 1, 10, 6), (0, 2, 10, 6),
        (10, 0, 1010, 8), (10, 1, 100, 6), (10, 2, 100, 6),
        (f_beye, 1, 25, 6), (f_beye, 2, 25, 6),
        (f_flash, 1, 100, 5), (f_flash, 2, 100, 5),
        (f_beye2, 1, 25, 5), (f_beye2, 2, 25, 5),
        (n_tot - 13, 0, 1012, 10), (n_tot - 13, 1, 10, 10), (n_tot - 13, 2, 10, 10),
    ]
    return full, yat2_poses


# ===========================================================================
# EMOTE 3 (0x908B): "GET STURDY" / NY DRILL DANCE (D-Pad Down)
# ===========================================================================


def generate_emote_get_sturdy(rig: WweRigModel, idle: ifp_to_yanm.WweFramePose) -> tuple[list[ifp_to_yanm.WweFramePose], list[tuple[int, int, int, int]]]:
    """Iconic 'Get Sturdy' / NY Drill Dance (180f = 3.00s @ 60 FPS):
    - Beats 0..1 (frames 12..64): Snappy wide-stance hip/knee drill bounce + crisscross arm swipe/twirl + shoulder pops!
    - Beats 2..4 (frames 64..142): Low crouch-pop (deep athletic squat knee ~95..106 deg!) with alternating sharp
                                   heel-toe kicks (Right kick -> Left kick -> Right kick) & opposite power arm swipes!
    - Beat 5 (frames 142..168): Explosive stand-up double shoulder pop & cocky drill stance snap!
    """
    beat_f = 26
    n_beats = 6
    n_core = beat_f * n_beats + 1  # 157 frames (0..156)
    poses: list[ifp_to_yanm.WweFramePose] = []

    for f in range(n_core):
        beat_idx = min(n_beats - 1, f // beat_f)
        u = (f - beat_idx * beat_f) / float(beat_f)
        t_beats = f / float(beat_f)

        # Phase weights:
        #   Phase 0 (beats 0..2): Standing drill bounce + crisscross arm swipe
        #   Phase 1 (beats 2..5): Low crouch-pop alternating sharp kicks!
        #   Phase 2 (beats 5..6): Explosive pop-up shoulder bounce finish!
        crouch_phase = window_blend(t_beats, 1.72, 2.15, 4.78, 5.15)
        finish_phase = window_blend(t_beats, 4.85, 5.15, 5.85, 6.10)

        # Beat-synced bounce & shoulder groove
        sign = 1.0 if (beat_idx % 2 == 0) else -1.0
        prev_sign = -sign if beat_idx > 0 else 0.0
        s_lat = lerp(prev_sign, sign, smootherstep(clamp(u / 0.38, 0.0, 1.0)))

        bounce_dip = pulse_bell(u, 0.35, 0.30)
        hop_pop = bounce_arc(u / 0.30) if (u <= 0.30 and 2 <= beat_idx <= 4) else 0.0
        kick_env = window_blend(u, 0.16, 0.42, 0.76, 0.96) if (2 <= beat_idx <= 4) else 0.0

        hop_h = 0.042 * hop_pop

        # Pelvis height: bouncy 0.85m standing -> drops to LOW athletic 0.695m crouch-pop -> pops up 0.90m!
        base_z = lerp(0.850 - 0.065 * bounce_dip, 0.695 - 0.025 * kick_env + 0.075 * hop_pop, crouch_phase)
        if finish_phase > 0.0:
            base_z = lerp(base_z, 0.900 - 0.045 * pulse_bell(u, 0.45, 0.25), finish_phase)

        bip_x = lerp(0.060 * s_lat, 0.095 * s_lat, crouch_phase) * (1.0 - 0.5 * finish_phase)
        bip_y = lerp(-0.02, +0.05, crouch_phase)
        bip_z = base_z

        # Feet:
        if crouch_phase < 0.01:
            # Wide-stance drill heel-toe swivel bounce!
            l_ank = np.array([+0.235, -0.04 + 0.05 * s_lat, FLAT_ANKLE_Z], dtype=float)
            r_ank = np.array([-0.235, -0.04 - 0.05 * s_lat, FLAT_ANKLE_Z], dtype=float)
            l_foot = make_foot_rot_bl(yaw_left_deg=+22.0 + 10.0 * s_lat, toe_up_deg=8.0 * max(0.0, s_lat))
            r_foot = make_foot_rot_bl(yaw_left_deg=-22.0 + 10.0 * s_lat, toe_up_deg=8.0 * max(0.0, -s_lat))
            l_kpole = np.array([+0.38, -0.92, 0.0])
            r_kpole = np.array([-0.38, -0.92, 0.0])
        elif finish_phase > 0.5:
            # Explosive sturdy finish stance
            l_ank = np.array([+0.220, -0.06, FLAT_ANKLE_Z], dtype=float)
            r_ank = np.array([-0.220, +0.05, FLAT_ANKLE_Z], dtype=float)
            l_foot = make_foot_rot_bl(yaw_left_deg=+16.0)
            r_foot = make_foot_rot_bl(yaw_left_deg=-16.0)
            l_kpole = np.array([+0.30, -0.95, 0.0])
            r_kpole = np.array([-0.30, -0.95, 0.0])
        else:
            # LOW CROUCH-POP WITH ALTERNATING SHARP HEEL-TOE KICKS!
            # sign=+1 (beats 2, 4): plant LEFT foot deep, snap RIGHT leg sharply forward-right!
            # sign=-1 (beat 3):     plant RIGHT foot deep, snap LEFT leg sharply forward-left!
            k_eff = kick_env * crouch_phase
            if sign > 0:
                l_ank = np.array([+0.165, +0.06, FLAT_ANKLE_Z + hop_h], dtype=float)
                l_foot = make_foot_rot_bl(yaw_left_deg=+20.0)
                l_kpole = np.array([+0.45, -0.88, 0.08])

                r_ank = np.array([
                    lerp(-0.18, -0.44, k_eff),
                    lerp(+0.02, -0.60, k_eff),
                    FLAT_ANKLE_Z + hop_h + 0.135 * k_eff,
                ], dtype=float)
                r_foot = make_foot_rot_bl(yaw_left_deg=-26.0 * k_eff, toe_up_deg=+36.0 * k_eff)
                r_kpole = np.array([-0.35, -0.90, 0.22])
            else:
                r_ank = np.array([-0.165, +0.06, FLAT_ANKLE_Z + hop_h], dtype=float)
                r_foot = make_foot_rot_bl(yaw_left_deg=-20.0)
                r_kpole = np.array([-0.45, -0.88, 0.08])

                l_ank = np.array([
                    lerp(+0.18, +0.44, k_eff),
                    lerp(+0.02, -0.60, k_eff),
                    FLAT_ANKLE_Z + hop_h + 0.135 * k_eff,
                ], dtype=float)
                l_foot = make_foot_rot_bl(yaw_left_deg=+26.0 * k_eff, toe_up_deg=+36.0 * k_eff)
                l_kpole = np.array([+0.35, -0.90, 0.22])

        # Torso & Shoulder Bounce
        sh_pop = snappy_wave(2.0 * math.pi * t_beats, power=0.65)
        pelvis_pry = (
            lerp(5.0, 14.0, crouch_phase),
            -6.0 * s_lat,
            -14.0 * s_lat * (0.4 + 0.6 * kick_env),
        )
        spine_pry = (
            lerp(8.0, 13.0, crouch_phase) - 8.0 * finish_phase,
            +5.0 * sh_pop,
            +10.0 * s_lat * (0.4 + 0.6 * kick_env),
        )
        spine1_pry = (
            lerp(6.0, 8.0, crouch_phase) - 6.0 * finish_phase,
            +7.0 * sh_pop,
            +11.0 * s_lat * (0.4 + 0.6 * kick_env),
        )
        neck_pry = (-6.0 - 6.0 * crouch_phase, -4.0 * sh_pop, -5.0 * s_lat)
        head_pry = (
            -5.0 - 7.0 * crouch_phase + 9.0 * pulse_bell(u, 0.45, 0.24),
            -8.0 * s_lat,
            -8.0 * s_lat,
        )

        # Arms Choreography:
        #   Beats 0..1: Beat 0 (t_beats ~0.45) = crisp CRISSCROSS X in front of chest (10cm Z + 10cm Y clearance!);
        #               Beat 1 (t_beats ~1.30) = BIG WIDE OPEN DRILL WHIP (arms flung wide out, chest open)!
        #   Beats 2..4: Low crouch-pop power whip — opposite arm slashes cleanly across chest while other pulls back-wide!
        #   Beat 5:     Explosive symmetrical stand-up shoulder pop & tight hype fists!
        if t_beats < 1.95:
            # 0.0..0.9 -> crossed X (cross_u=1); 1.0..1.8 -> wide open whip (cross_u=0)!
            cross_u = window_blend(t_beats, 0.05, 0.38, 0.72, 1.08)
            l_hand_tgt = np.array([
                bip_x + lerp(+0.56, -0.15, cross_u),
                bip_y - lerp(0.20, 0.38, cross_u),          # Left arm forward (-0.38) & higher (+0.42) -> ZERO CLIP!
                bip_z + lerp(0.38, 0.42, cross_u),
            ], dtype=float)
            r_hand_tgt = np.array([
                bip_x + lerp(-0.56, +0.15, cross_u),
                bip_y - lerp(0.20, 0.28, cross_u),          # Right arm 10 cm back (-0.28) & 12 cm lower (+0.30)!
                bip_z + lerp(0.38, 0.30, cross_u),
            ], dtype=float)
            l_elb_pole = np.array([+0.86, +0.30, -0.40])
            r_elb_pole = np.array([-0.86, +0.30, -0.40])
            l_hand_rot = make_hand_rot_bl(np.array([lerp(+0.70, -0.70, cross_u), -0.60, 0.20]), np.array([0.0, -0.35, -0.92]))
            r_hand_rot = make_hand_rot_bl(np.array([lerp(-0.70, +0.70, cross_u), -0.60, 0.20]), np.array([0.0, -0.35, -0.92]))
        elif t_beats < 4.95:
            # Low crouch-pop dynamic NY drill arm whips synced cleanly with each kick!
            # When Right leg kicks (+1): Left arm slashes cleanly across front-chest, Right arm pulls back-out wide!
            # When Left leg kicks (-1):  Right arm slashes cleanly across front-chest, Left arm pulls back-out wide!
            w_lr = 0.5 + 0.5 * s_lat * kick_env  # 1.0 on R kick, 0.0 on L kick
            l_hand_tgt = np.array([
                bip_x + lerp(+0.48, -0.16, w_lr),
                bip_y + lerp(+0.06, -0.40, w_lr),
                bip_z + lerp(0.32, 0.30, w_lr),
            ], dtype=float)
            r_hand_tgt = np.array([
                bip_x + lerp(-0.16, -0.48, w_lr),
                bip_y + lerp(-0.40, +0.06, w_lr),
                bip_z + lerp(0.30, 0.32, w_lr),
            ], dtype=float)
            l_elb_pole = np.array([+0.88, +0.35, -0.25])
            r_elb_pole = np.array([-0.88, +0.35, -0.25])
            l_hand_rot = make_hand_rot_bl(np.array([lerp(+0.4, -0.6, w_lr), -0.75, -0.15]), np.array([-0.3, -0.3, -0.90]))
            r_hand_rot = make_hand_rot_bl(np.array([lerp(+0.6, -0.4, w_lr), -0.75, -0.15]), np.array([+0.3, -0.3, -0.90]))
        else:
            # Beat 5: Explosive symmetrical stand-up double shoulder pop & tight hype fists!
            pop_z = 0.07 * pulse_bell(u, 0.45, 0.28)
            l_hand_tgt = np.array([bip_x + 0.34, bip_y - 0.28, bip_z + 0.42 + pop_z], dtype=float)
            r_hand_tgt = np.array([bip_x - 0.34, bip_y - 0.28, bip_z + 0.42 + pop_z], dtype=float)
            l_elb_pole = np.array([+0.90, +0.32, -0.30])
            r_elb_pole = np.array([-0.90, +0.32, -0.30])
            l_hand_rot = make_hand_rot_bl(np.array([-0.20, -0.55, +0.80]), np.array([-0.80, +0.40, -0.20]))
            r_hand_rot = make_hand_rot_bl(np.array([+0.20, -0.55, +0.80]), np.array([+0.80, +0.40, -0.20]))

        pose = rig.build_pose(
            bip_pos_bl=np.array([bip_x, bip_y, bip_z]),
            pelvis_pry=pelvis_pry,
            spine_pry=spine_pry,
            spine1_pry=spine1_pry,
            neck_pry=neck_pry,
            head_pry=head_pry,
            l_ankle_bl=l_ank,
            r_ankle_bl=r_ank,
            l_knee_pole_bl=l_kpole,
            r_knee_pole_bl=r_kpole,
            l_foot_rot_bl=l_foot,
            r_foot_rot_bl=r_foot,
            l_clav_elev_deg=10.0 + 11.0 * max(0.0, sh_pop) + 8.0 * finish_phase,
            l_clav_protract_deg=10.0,
            r_clav_elev_deg=10.0 + 11.0 * max(0.0, -sh_pop) + 8.0 * finish_phase,
            r_clav_protract_deg=10.0,
            l_hand_target_bl=l_hand_tgt,
            l_elbow_pole_bl=l_elb_pole,
            l_hand_rot_bl=l_hand_rot,
            r_hand_target_bl=r_hand_tgt,
            r_elbow_pole_bl=r_elb_pole,
            r_hand_rot_bl=r_hand_rot,
            target_min_sole_z=GROUND_SOLE_Z + hop_h,
        )
        poses.append(pose)

    full = rig.wrap_idle_and_ground(poses, idle, blend_in=12, blend_out=12)
    n_tot = len(full) - 1
    f_crouch = 12 + int(round(2.0 * beat_f))
    f_fin = 12 + int(round(4.95 * beat_f))
    yat2_poses = [
        (0, 0, 1012, 6), (0, 1, 10, 6), (0, 2, 10, 6),
        (10, 0, 1010, 8), (10, 1, 100, 6), (10, 2, 100, 6),   # Open palm crisscross brush!
        (f_crouch, 0, 1011, 8), (f_crouch, 1, 3, 6), (f_crouch, 2, 100, 6),  # Drill power whip!
        (f_fin, 0, 1010, 6), (f_fin, 1, 3, 5), (f_fin, 2, 3, 5),             # Tight fists stand-up pop!
        (n_tot - 13, 0, 1012, 10), (n_tot - 13, 1, 10, 10), (n_tot - 13, 2, 10, 10),
    ]
    return full, yat2_poses


# ===========================================================================
# EMOTE 4 (0x908F): "TOO SMALL" + "SHHH" + "ICE IN MY VEINS" (D-Pad Left)
# ===========================================================================


def generate_emote_thug_flex(rig: WweRigModel, idle: ifp_to_yanm.WweFramePose) -> tuple[list[ifp_to_yanm.WweFramePose], list[tuple[int, int, int, int]]]:
    """Iconic Modern Disrespect / Thug Swagger Emote (168f = 2.80s @ 60 FPS):
    - Act 1 (core 0..24):   Arrogant step-back chest-pop (broad stance, chin high, fists flared)
    - Act 2 (core 24..82):  'TOO SMALL' — right flat palm (YAT2 pose 0) lowered near knee height with 2 crisp
                            disrespectful downward pats + mocking side-to-side head shake, left fist on hip!
    - Act 3A (core 82..114): Cold 'SHHH' — right index finger (YAT2 pose 12) raised cleanly in front of lips!
    - Act 3B (core 114..144): 'ICE IN MY VEINS' — left forearm held out across chest (flexed fist), right index
                              finger taps sharply twice onto left inner forearm with icy swagger!
    """
    n_core = 145  # 0..144 (2.40s core + 12f blend-in + 12f blend-out = 168f = 2.80s!)
    poses: list[ifp_to_yanm.WweFramePose] = []

    # Shhh wrist target in Head local [up, right, fwd]:
    # Lips are at [up=0.014, right=0, fwd=0.075].
    # Place wrist cleanly BELOW chin [up=-0.145, right=+0.020, fwd=+0.172] with index finger pointing STRAIGHT UP
    # and palm angled 40 deg inward-left so the crisp vertical index finger sits cleanly in front of the lips
    # without the palm/wrist blocking the mouth or clipping the chin!
    shhh_wrist_h = np.array([-0.145, +0.020, +0.172], dtype=float)
    # In Head local (+x=UP, +y=RIGHT, +z=FWD):
    # Index (+x_hand) = UP [1, 0, 0]; Palm normal (+z_hand) = inward-left-back [0, -0.60, -0.80]
    shhh_rot_h = (np.array([0.99, -0.05, -0.04]), np.array([0.0, -0.60, -0.80]))

    for f in range(n_core):
        # Smooth phase weights for our 4 sequential story beats!
        w_pop = window_blend(f, -5, 6, 20, 32)
        w_small = window_blend(f, 20, 34, 74, 86)
        w_shhh = window_blend(f, 76, 88, 108, 120)
        w_ice = window_blend(f, 110, 122, 146, 156)

        # Normalize overlapping weights softly for seamless spline-like blending
        w_sum = max(1e-6, w_pop + w_small + w_shhh + w_ice)
        wp, ws, wh, wi = w_pop / w_sum, w_small / w_sum, w_shhh / w_sum, w_ice / w_sum

        # --- Pelvis & Footwork ---
        # Step slightly back on chest pop -> athletic dominant lean on Too Small -> tall cold stance on Shhh/Ice!
        bip_x = -0.04 * wp - 0.05 * ws + 0.02 * wh + 0.03 * wi
        bip_y = +0.06 * wp - 0.03 * ws + 0.00 * wh - 0.02 * wi
        bip_z = 0.895 * wp + 0.815 * ws + 0.900 * wh + 0.892 * wi

        l_ank = np.array([
            0.22 * wp + 0.24 * ws + 0.19 * wh + 0.20 * wi,
            -0.12 * wp - 0.18 * ws - 0.12 * wh - 0.14 * wi,
            FLAT_ANKLE_Z,
        ], dtype=float)
        r_ank = np.array([
            -0.23 * wp - 0.24 * ws - 0.20 * wh - 0.21 * wi,
            +0.10 * wp + 0.08 * ws + 0.08 * wh + 0.09 * wi,
            FLAT_ANKLE_Z,
        ], dtype=float)
        l_foot = make_foot_rot_bl(yaw_left_deg=+15.0)
        r_foot = make_foot_rot_bl(yaw_left_deg=-18.0)
        l_kpole = np.array([+0.25, -0.96, 0.0])
        r_kpole = np.array([-0.25, -0.96, 0.0])

        # --- Spine, Torso & Head Expression ---
        # Mocking head shake during Too Small (frames 34..76)
        shake_u = clamp((f - 34.0) / 42.0, 0.0, 1.0)
        mock_shake_yaw = 24.0 * math.sin(3.0 * math.pi * shake_u) * window_blend(f, 32, 38, 70, 78)
        # Ice-in-my-veins cold double-tap beat (frames 122..144)
        ice_tap = pulse_bell(f, 128.0, 4.5) + pulse_bell(f, 138.0, 4.5)
        # Too-Small double downward hand pat (frames 38..74)
        small_pat = pulse_bell(f, 46.0, 6.0) + pulse_bell(f, 64.0, 6.0)

        pelvis_pry = (
            -4.0 * wp + 8.0 * ws - 2.0 * wh + 2.0 * wi,
            +4.0 * wp - 6.0 * ws + 2.0 * wh + 3.0 * wi,
            -8.0 * wp - 10.0 * ws - 6.0 * wh - 12.0 * wi,
        )
        spine_pry = (
            -8.0 * wp + 14.0 * ws - 3.0 * wh + 3.0 * wi,
            -3.0 * wp - 5.0 * ws + 1.0 * wh - 3.0 * wi,
            +6.0 * wp - 8.0 * ws + 4.0 * wh + 8.0 * wi,
        )
        spine1_pry = (
            -7.0 * wp + 10.0 * ws - 2.0 * wh + 4.0 * wi,
            -2.0 * wp - 4.0 * ws + 2.0 * wh - 3.0 * wi,
            +5.0 * wp - 6.0 * ws + 4.0 * wh + 10.0 * wi,
        )
        neck_pry = (
            -4.0 * wp - 6.0 * ws + 1.0 * wh + 2.0 * wi,
            0.0,
            0.0,
        )
        head_pry = (
            -8.0 * wp + 10.0 * ws - 4.0 * wh + 4.0 * wi + 3.0 * ice_tap,
            +4.0 * wp + 7.0 * ws - 5.0 * wh + 8.0 * wi,
            mock_shake_yaw - 4.0 * wp - 6.0 * wi,
        )

        # Compute Head world frame for exact Shhh positioning
        R_pel_d = pry_mat_deg(*pelvis_pry)
        R_bip_bl = R_pel_d @ R_BIP_NEUTRAL_BL
        R_pel_bl = R_pel_d @ R_SPINE_NEUTRAL_BL
        R_sp_bl = pry_mat_deg(*spine_pry) @ R_pel_bl
        R_sp1_bl = pry_mat_deg(*spine1_pry) @ R_sp_bl
        R_nk_bl = pry_mat_deg(*neck_pry) @ R_sp1_bl
        R_hd_bl = pry_mat_deg(*head_pry) @ R_nk_bl
        p_bip = np.array([bip_x, bip_y, bip_z])
        p_hd = (
            p_bip
            + R_bip_bl @ rig.spine_off_bip
            + R_sp_bl @ rig.spine1_off_spine
            + R_sp1_bl @ rig.neck_off_spine1
            + R_nk_bl @ rig.head_off_neck
        )

        # --- Left Arm across the 4 Acts ---
        # Pop:   flared wide back-out chest flex!
        # Small: cocky fist planted cleanly on left hip waistband (zero clip)!
        # Shhh:  relaxed swagger down-left at hip!
        # Ice:   extended BOLDLY FORWARD-OUT across chest so inner forearm bar is 100% readable in silhouette!
        lh_pop = np.array([bip_x + 0.50, bip_y - 0.14, bip_z + 0.30])
        lh_small = np.array([bip_x + 0.32, bip_y - 0.04, bip_z + 0.08])
        lh_shhh = np.array([bip_x + 0.34, bip_y - 0.10, bip_z + 0.04])
        lh_ice = np.array([bip_x - 0.08, bip_y - 0.46, bip_z + 0.30])
        p_lh = wp * lh_pop + ws * lh_small + wh * lh_shhh + wi * lh_ice

        l_pole = unit(
            wp * np.array([0.85, 0.50, -0.15])
            + ws * np.array([0.95, 0.25, -0.20])
            + wh * np.array([0.65, 0.55, -0.50])
            + wi * np.array([0.86, 0.08, -0.50])
        )
        R_lh_pop = make_hand_rot_bl(np.array([0.2, -0.8, 0.5]), np.array([-0.7, -0.5, 0.2]))
        R_lh_small = make_hand_rot_bl(np.array([-0.6, -0.2, -0.75]), np.array([-0.8, 0.1, 0.5]))
        R_lh_ice = make_hand_rot_bl(np.array([-0.88, -0.45, 0.15]), np.array([0.05, -0.20, 0.98]))  # Inner wrist UP!
        R_lh = ifp_to_yanm.slerp_mat(
            ifp_to_yanm.slerp_mat(R_lh_pop, R_lh_small, clamp(ws + wh, 0.0, 1.0)),
            R_lh_ice,
            wi,
        )

        # --- Right Arm across the 4 Acts ---
        # Pop:   flared wide chest flex!
        # Small: FLAT PALM DOWN clearly extended OUT FRONT-RIGHT at knee height (zero thigh blend-in!)
        # Shhh:  INDEX FINGER UP cleanly in front of lips (elbow out-down-right)!
        # Ice:   INDEX FINGER pointing STRAIGHT DOWN from ABOVE onto Left inner forearm midpoint (huge clean silhouette!)
        rh_pop = np.array([bip_x - 0.50, bip_y - 0.14, bip_z + 0.30])
        rh_small = np.array([bip_x - 0.35, bip_y - 0.48, 0.65 - 0.090 * small_pat])
        rh_shhh = p_hd + R_hd_bl @ shhh_wrist_h

        # Ice-in-my-veins: Right wrist hovers CLEARLY ABOVE left inner forearm midpoint (x=+0.08),
        # with index finger pointing straight DOWN at the forearm vein!
        rh_ice = np.array([
            bip_x + 0.06,
            bip_y - 0.44,
            bip_z + 0.54 - 0.065 * ice_tap,
        ])
        p_rh = wp * rh_pop + ws * rh_small + wh * rh_shhh + wi * rh_ice

        r_pole = unit(
            wp * np.array([-0.85, 0.50, -0.15])
            + ws * np.array([-0.85, 0.45, 0.35])     # Elbow clearly out right behind flat downward palm!
            + wh * np.array([-0.72, 0.20, -0.66])    # Elbow naturally down-right for crisp Shhh profile!
            + wi * np.array([-0.90, 0.12, 0.42])     # Elbow lifted high-right so downward finger point is unmistakable!
        )

        R_rh_pop = make_hand_rot_bl(np.array([-0.2, -0.8, 0.5]), np.array([0.7, -0.5, 0.2]))
        # Too Small: fingers forward (-Y), PALM FLAT DOWN (0, 0, -1)!
        R_rh_small = make_hand_rot_bl(np.array([0.08, -0.99, -0.05]), np.array([0.0, 0.05, -0.99]))
        R_rh_shhh = make_hand_rot_bl(R_hd_bl @ shhh_rot_h[0], R_hd_bl @ shhh_rot_h[1])
        # Ice in my veins: index finger pointing STRAIGHT DOWN onto left inner forearm vein!
        R_rh_ice = make_hand_rot_bl(np.array([0.20, -0.10, -0.97]), np.array([-0.15, -0.98, +0.10]))

        # Smooth multi-phase hand orientation blend
        if f < 74:
            R_rh = ifp_to_yanm.slerp_mat(R_rh_pop, R_rh_small, smoothstep(clamp((f - 20.0) / 14.0, 0.0, 1.0)))
        elif f < 108:
            R_rh = ifp_to_yanm.slerp_mat(R_rh_small, R_rh_shhh, smoothstep(clamp((f - 74.0) / 14.0, 0.0, 1.0)))
        else:
            R_rh = ifp_to_yanm.slerp_mat(R_rh_shhh, R_rh_ice, smoothstep(clamp((f - 108.0) / 14.0, 0.0, 1.0)))

        pose = rig.build_pose(
            bip_pos_bl=p_bip,
            pelvis_pry=pelvis_pry,
            spine_pry=spine_pry,
            spine1_pry=spine1_pry,
            neck_pry=neck_pry,
            head_pry=head_pry,
            l_ankle_bl=l_ank,
            r_ankle_bl=r_ank,
            l_knee_pole_bl=l_kpole,
            r_knee_pole_bl=r_kpole,
            l_foot_rot_bl=l_foot,
            r_foot_rot_bl=r_foot,
            l_clav_elev_deg=12.0 * wp + 4.0 * ws + 4.0 * wh + 10.0 * wi,
            l_clav_protract_deg=-8.0 * wp + 4.0 * ws + 4.0 * wh + 16.0 * wi,
            r_clav_elev_deg=12.0 * wp - 6.0 * ws + 16.0 * wh + 10.0 * wi,
            r_clav_protract_deg=-8.0 * wp + 14.0 * ws + 12.0 * wh + 16.0 * wi,
            l_hand_target_bl=p_lh,
            l_elbow_pole_bl=l_pole,
            l_hand_rot_bl=R_lh,
            r_hand_target_bl=p_rh,
            r_elbow_pole_bl=r_pole,
            r_hand_rot_bl=R_rh,
            target_min_sole_z=GROUND_SOLE_Z,
        )
        poses.append(pose)

    full = rig.wrap_idle_and_ground(poses, idle, blend_in=12, blend_out=12)
    n_tot = len(full) - 1
    # YAT2 timeline:
    #   Act 1 (f=8):   Chest pop -> fists (3) + hype face (1010)
    #   Act 2 (f=32):  Too Small -> R Hand FLAT OPEN PALM (0)!, L Hand fist (3), smug face (1010)
    #   Act 3A (f=86): Shhh -> R Hand INDEX POINT (12)!, L Hand relaxed (1), stone-cold face (1012)
    #   Act 3B (f=122): Ice in my veins -> L Hand FLEXED FIST (3), R Hand INDEX POINT (12), cold face (1011)
    yat2_poses = [
        (0, 0, 1012, 6), (0, 1, 10, 6), (0, 2, 10, 6),
        (8, 0, 1010, 6), (8, 1, 3, 6), (8, 2, 3, 6),
        (32, 0, 1010, 6), (32, 1, 3, 6), (32, 2, 0, 6),
        (86, 0, 1012, 8), (86, 1, 1, 6), (86, 2, 12, 6),
        (122, 0, 1011, 6), (122, 1, 3, 6), (122, 2, 12, 5),
        (n_tot - 13, 0, 1012, 10), (n_tot - 13, 1, 10, 10), (n_tot - 13, 2, 10, 10),
    ]
    return full, yat2_poses


# ---------------------------------------------------------------------------
# YANM v4 Spec Builder (with Dynamic YAT2 Hand/Face + Retail Taunt Triggers)
# ---------------------------------------------------------------------------


def build_taunt_yat2(n_frames: int, pose_events: list[tuple[int, int, int, int]]) -> dict[str, Any]:
    """Build complete retail-compliant WWE 2K14 taunt YAT2 block combining:
      - Dynamic FaceHandMotionThread pose commands (cmd_id=0, size=12, type=3)
      - Exact retail taunt gameplay triggers:
          frame 0   : cmd 96  (blend-in start)
          ~78% frame: cmd 56  (momentum gain + crowd reaction pop)
          ~85% frame: cmd 98  (movement cancel window open)
          ~92% frame: cmd 97  (blend-out start)
          fc - 1    : cmd 254 (0xFE clip terminator)
    """
    by_frame: dict[int, list[dict[str, Any]]] = {}

    f_pop = max(10, int(round(n_frames * 0.78)))
    f_cancel = max(f_pop + 2, int(round(n_frames * 0.85)))
    f_out = max(f_cancel + 2, int(round(n_frames * 0.92)))
    f_end = max(f_out + 1, n_frames - 1)

    by_frame.setdefault(0, []).append({"cmd_id": 96, "size": 8, "cmd_type": 1, "payload_hex": "0a000000"})
    for fr, layer, pid, bl in pose_events:
        fr_c = max(0, min(n_frames - 1, int(fr)))
        by_frame.setdefault(fr_c, []).append(ifp_to_yanm._yat2_pose_cmd(layer, pid, bl))

    by_frame.setdefault(f_pop, []).append({"cmd_id": 56, "size": 8, "cmd_type": 1, "payload_hex": "01000000"})
    by_frame.setdefault(f_cancel, []).append({"cmd_id": 98, "size": 4, "cmd_type": 0, "payload_hex": ""})
    by_frame.setdefault(f_out, []).append({"cmd_id": 97, "size": 4, "cmd_type": 0, "payload_hex": ""})
    by_frame.setdefault(f_end, []).append({"cmd_id": 254, "size": 4, "cmd_type": 0, "payload_hex": ""})

    return {
        "version": 1,
        "events": [{"frame": fr, "commands": by_frame[fr]} for fr in sorted(by_frame.keys())],
    }


def poses_to_yanm_spec(
    anim_id: str,
    poses: list[ifp_to_yanm.WweFramePose],
    pose_events: list[tuple[int, int, int, int]],
) -> dict[str, Any]:
    n_frames = len(poses) - 1
    tracks: list[dict[str, Any]] = []

    for wname, _ in CORE_BONES:
        rot_keys: list[dict[str, Any]] = []
        prev_e: tuple[float, float, float] | None = None
        for fi, pose in enumerate(poses):
            e = ifp_to_yanm.mat_to_euler_zyx_continuous(pose.local_rots[wname], prev_e)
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
        "yat2": build_taunt_yat2(n_frames, pose_events),
    }


def main() -> None:
    os.makedirs(OUT_YANM_DIR, exist_ok=True)
    os.makedirs(PREVIEW_JSON_DIR, exist_ok=True)

    print("Initializing WWE 2K14 109-bone kinematic rig & extracting exact stock standing idle pose...")
    rig = WweRigModel(WWE_SKEL_PATH)
    stock_idle = rig.extract_stock_wwe_idle_pose()

    _, tpl_clips = yanm_tool.load_input_clips(TEMPLATE_MOT_PATH)
    tpl_yanm = yanm_tool.parse_yanm_clip(tpl_clips[0][1])

    emote_jobs = [
        (0x9091, "emote_take_the_l", "D-Pad Up: Take the L Dance", generate_emote_take_the_l),
        (0x908A, "emote_griddy", "D-Pad Right: The Griddy", generate_emote_griddy),
        (0x908B, "emote_get_sturdy", "D-Pad Down: Get Sturdy (NY Drill)", generate_emote_get_sturdy),
        (0x908F, "emote_thug_flex", "D-Pad Left: Too Small + Shhh + Ice in My Veins", generate_emote_thug_flex),
    ]

    report: list[dict[str, Any]] = []
    print("\nCompiling & biomechanically verifying 4 modern 60 FPS PS3 YANM v4 emotes:")
    for slot_id, clip_name, desc, gen_fn in emote_jobs:
        poses, yat2_events = gen_fn(rig, stock_idle)
        spec = poses_to_yanm_spec(clip_name, poses, yat2_events)
        compiled_bytes = yanm_tool.compile_yanm_from_dict(spec, template_yanm=tpl_yanm)

        yanm_out = os.path.join(OUT_YANM_DIR, f"{clip_name}.yanm")
        with open(yanm_out, "wb") as f:
            f.write(compiled_bytes)

        # Re-parse compiled PS3 binary and export preview JSON directly from binary!
        parsed = yanm_tool.parse_yanm_clip(compiled_bytes)
        assert parsed.pof0_valid, f"{clip_name}: POF0 invalid!"
        # Verify all 5 retail taunt gameplay triggers exist in YAT2
        yat_ids = {c.cmd_id for ev in (parsed.yat2.events if parsed.yat2 else []) for c in ev.commands}
        for req_id in (0, 96, 56, 98, 97, 254):
            assert req_id in yat_ids, f"{clip_name}: missing required YAT2 cmd_id {req_id}!"

        jdoc = yanm_tool.parsed_yanm_to_dict(parsed)
        jdoc["anim_id"] = clip_name
        jdoc["slot_hex"] = f"0x{slot_id:04X}"
        jdoc["description"] = desc
        json_out = os.path.join(PREVIEW_JSON_DIR, f"{clip_name}.json")
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(jdoc, f, indent=2)

        stats = ifp_to_yanm.verify_compiled_yanm_biomechanics(
            clip_name, yanm_out, rig.bones, rig.bidx, poses
        )
        # Stricter task-level assertions:
        assert stats["max_rot_err_deg"] < 0.5, f"{clip_name}: rotErr {stats['max_rot_err_deg']} >= 0.5"
        assert stats["knee_l_deg"][0] >= 0.0 and stats["knee_l_deg"][1] <= 125.0, f"{clip_name}: L knee {stats['knee_l_deg']}"
        assert stats["knee_r_deg"][0] >= 0.0 and stats["knee_r_deg"][1] <= 125.0, f"{clip_name}: R knee {stats['knee_r_deg']}"
        assert stats["sole_z_m"][0] >= -0.01, f"{clip_name}: soleZ sank below -0.01m ({stats['sole_z_m']})"
        if clip_name == "emote_take_the_l":
            hop_lift = stats["sole_z_m"][1] - stats["sole_z_m"][0]
            assert 0.05 <= hop_lift <= 0.14 and 0.05 <= stats["sole_z_m"][1] <= 0.14, (
                f"Take the L hop height {stats['sole_z_m']} (lift={hop_lift:.4f}) not in 0.05..0.14m"
            )

        stats["slot_hex"] = f"0x{slot_id:04X}"
        stats["description"] = desc
        stats["yat2_cmd_ids"] = sorted(yat_ids)
        report.append(stats)

        print(
            f"  [PASS] 0x{slot_id:04X} {clip_name:18s} | {stats['frames']:3d}f ({stats['duration_sec']:4.2f}s) | "
            f"{stats['bytes']:6d}B POF0={stats['pof0_ptrs']:2d} | rotErr={stats['max_rot_err_deg']:.4f}deg | "
            f"Lknee={stats['knee_l_deg']} Rknee={stats['knee_r_deg']} | soleZ={stats['sole_z_m']}"
        )

    report_path = os.path.join(ANIMS_OUT_ROOT, "audit_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"\nALL 4 MODERN EMOTES COMPILED & BIOMECHANICALLY VERIFIED -> {report_path}")


if __name__ == "__main__":
    main()
