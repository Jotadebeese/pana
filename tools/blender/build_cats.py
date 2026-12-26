"""
Pana Hero 3D Cats Generator — Photorealistic Domestic Shorthair (*Stray*-Inspired)
Target: Blender 5.3.1 (headless) -> glTF 2.0 (.glb) for flutter_scene

Builds 4 lifelike adult domestic shorthair cats (Tabby, Calico, Tuxedo, Russian Blue):
  - True 1:5 realistic head-to-body anatomy (length ~0.56m, withers ~0.285m, crown ~0.382m)
  - Graceful athletic digitigrade limbs with smooth thigh-to-hock S-curve & compact 4-toe paws on Z=0
  - Soft triangular domestic shorthair skull, overlapping almond eyelid rims, deep recessed eyes
    with 512x512 fibrous iris + sharp vertical slit pupil + crystal-clear wet cornea dome (roughness 0.02)
  - Synced 3D flow-aligned PBR fur maps (bit-exact float_buffer): 1024x1024 Agouti Ticked BaseColor,
    512x512 Tangent-Space Combed Fur Normal Map (strength 0.44), 512x512 Fur/Nose/Pad Roughness Map
  - 29-bone digitigrade feline skeleton + 14 smooth seamless 30fps NLA animations
  - Strict optimization budget: < 9,500 triangles, < 1.3 MB per .glb, 3 materials (Fur, Eye, Cornea)

Run:
  C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_cats.py
"""

import json
import math
import os
import struct
import sys
import tempfile
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
ROOT_DIR = r"C:\Users\juanb\Desktop\feline-atlas"
MODELS_DIR = os.path.join(ROOT_DIR, "mobile", "assets", "models")
PREVIEWS_DIR = os.path.join(ROOT_DIR, "tools", "blender", "previews")

FPS = 30
ALBEDO_SIZE = 1024
DETAIL_TEX_SIZE = 512   # Tangent Normal Map & Roughness Map
EYE_TEX_SIZE = 512      # High-detail fibrous iris + sharp vertical slit pupil

# Exact 14 required animation clips: (name, cycle_frames)
ANIMATION_SPECS = [
    ("Idle", 60),
    ("Walk", 30),
    ("Run", 20),
    ("Sit", 60),
    ("Sleep", 60),
    ("Eat", 36),
    ("Drink", 36),
    ("Play", 36),
    ("Scratch", 36),
    ("Stretch", 48),
    ("Dig", 32),
    ("Pee", 48),
    ("Poop", 54),
    ("Bury", 36),
]

COAT_SPECS = {
    "tabby": {
        "filename": "cat_tabby.glb",
        "label": "Stray Ginger Tabby",
        # Glowing Stray amber-gold fibrous iris
        "eye_inner": (0.92, 0.48, 0.06),
        "eye_mid": (0.86, 0.60, 0.12),
        "eye_outer": (0.48, 0.36, 0.08),
        "eye_limbal": (0.04, 0.03, 0.02),
        "nose_rgb": (0.64, 0.29, 0.24),
        "pad_rgb": (0.12, 0.08, 0.08),
        "whisker_rgb": (0.80, 0.76, 0.70),
    },
    "calico": {
        "filename": "cat_calico.glb",
        "label": "Japanese Mike-neko Calico",
        # Rich hazel-green fibrous iris
        "eye_inner": (0.78, 0.54, 0.14),
        "eye_mid": (0.42, 0.56, 0.20),
        "eye_outer": (0.18, 0.32, 0.14),
        "eye_limbal": (0.04, 0.06, 0.03),
        "nose_rgb": (0.78, 0.46, 0.44),
        "pad_rgb": (0.30, 0.19, 0.19),
        "whisker_rgb": (0.84, 0.82, 0.78),
    },
    "tuxedo": {
        "filename": "cat_tuxedo.glb",
        "label": "Charcoal-Black Tuxedo",
        # Luminous emerald fibrous iris
        "eye_inner": (0.64, 0.76, 0.18),
        "eye_mid": (0.14, 0.62, 0.30),
        "eye_outer": (0.05, 0.34, 0.20),
        "eye_limbal": (0.02, 0.06, 0.04),
        "nose_rgb": (0.50, 0.34, 0.36),
        "pad_rgb": (0.10, 0.09, 0.10),
        "whisker_rgb": (0.84, 0.83, 0.81),
    },
    "blue": {
        "filename": "cat_blue.glb",
        "label": "Russian Blue Shorthair",
        # Rich copper-amber fibrous iris
        "eye_inner": (0.78, 0.28, 0.04),
        "eye_mid": (0.84, 0.44, 0.08),
        "eye_outer": (0.48, 0.24, 0.05),
        "eye_limbal": (0.06, 0.03, 0.02),
        "nose_rgb": (0.22, 0.23, 0.27),
        "pad_rgb": (0.18, 0.17, 0.20),
        "whisker_rgb": (0.74, 0.76, 0.80),
    },
}

# ---------------------------------------------------------------------------
# Exact Realistic Domestic Shorthair Landmarks
# Blender Z-up, Cat facing -Y, +X = Anatomical Left, all 4 paws flush on Z = 0.000
# Body length: Y = -0.294 (nose) to +0.264 (rump) -> ~0.56m; withers ~0.285m; crown ~0.382m
# ---------------------------------------------------------------------------
HEAD_CENTER = Vector((0.0, -0.228, 0.340))
# Deep-set orbital eyeballs seated cleanly inside skull so gentle almond eyelids frame them with zero gap!
EYE_POS_L = Vector((0.0216, -0.2605, 0.343))
EYE_POS_R = Vector((-0.0216, -0.2605, 0.343))
EYE_RADIUS = 0.0120
NOSE_POS = Vector((0.0, -0.292, 0.325))

# Natural domestic shorthair triangular ears (compact proportional height ~5.7cm, set gracefully on crown!)
EAR_BASE_L = Vector((0.028, -0.214, 0.368))
EAR_TIP_L = Vector((0.048, -0.220, 0.425))
EAR_BASE_R = Vector((-0.028, -0.214, 0.368))
EAR_TIP_R = Vector((-0.048, -0.220, 0.425))

# Slender naturally tapered whip-like tail (~0.34m arc length, graceful Stray neutral curve)
TAIL_CTRL = [
    (Vector((0.0, 0.242, 0.254)), 0.0230),
    (Vector((0.0, 0.296, 0.242)), 0.0195),
    (Vector((0.0, 0.356, 0.236)), 0.0170),
    (Vector((0.0, 0.418, 0.246)), 0.0150),
    (Vector((0.0, 0.476, 0.274)), 0.0132),
    (Vector((0.0, 0.524, 0.314)), 0.0114),
    (Vector((0.0, 0.554, 0.354)), 0.0096),
]

# Reserved corner UV patch for opaque whiskers inside the Fur PBR texture (0 extra draw calls!)
WHISKER_UV_MIN = (0.962, 0.006)
WHISKER_UV_MAX = (0.994, 0.038)
WHISKER_UV_CTR = (0.978, 0.022)


# ---------------------------------------------------------------------------
# Scene & Math Helpers
# ---------------------------------------------------------------------------
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = 60


def srgb_tuple_to_linear(rgb):
    return tuple(
        float(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        for v in rgb
    )


def deg(a):
    return math.radians(a)


def smoothstep_py(e0, e1, val):
    t = max(0.0, min(1.0, (val - e0) / (e1 - e0 + 1e-8)))
    return t * t * (3.0 - 2.0 * t)


def catmull_rom_vec(pts, samples_per_seg=6):
    n = len(pts)
    if n < 2:
        return list(pts)
    ext = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(n - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        steps = samples_per_seg if i < n - 2 else samples_per_seg + 1
        for k in range(steps):
            t = k / float(samples_per_seg)
            t2 = t * t
            t3 = t2 * t
            v = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(v)
    return out


def catmull_rom_scalar(vals, samples_per_seg=6):
    n = len(vals)
    ext = [2 * vals[0] - vals[1]] + list(vals) + [2 * vals[-1] - vals[-2]]
    out = []
    for i in range(n - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        steps = samples_per_seg if i < n - 2 else samples_per_seg + 1
        for k in range(steps):
            t = k / float(samples_per_seg)
            t2 = t * t
            t3 = t2 * t
            v = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(max(1e-4, v))
    return out


def create_mesh_object(name, bm):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_ellipsoid_to_bm(bm, center, radii, rot_euler=(0.0, 0.0, 0.0), segs=22, rings=14, deform_fn=None):
    mat = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0))
    )
    if deform_fn is None:
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0, matrix=mat)
    else:
        res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
        for v in res["verts"]:
            v.co = mat @ deform_fn(v.co.copy())


def add_lofted_tube_to_bm(bm, stations, segs=22, cap_start=True, cap_end=True, profile_fn=None):
    n = len(stations)
    rings = []
    tangents = []
    for i in range(n):
        if i == 0:
            t = stations[1][0] - stations[0][0]
        elif i == n - 1:
            t = stations[-1][0] - stations[-2][0]
        else:
            t = stations[i + 1][0] - stations[i - 1][0]
        if t.length < 1e-6:
            t = Vector((0, 1, 0))
        tangents.append(t.normalized())

    for i, (ctr, rx, r_perp) in enumerate(stations):
        t = tangents[i]
        t_frac = i / float(max(1, n - 1))
        ref_x = Vector((1.0, 0.0, 0.0))
        if abs(t.dot(ref_x)) > 0.92:
            ref_x = Vector((0.0, 1.0, 0.0))
        up = ref_x.cross(t).normalized()
        side = t.cross(up).normalized()
        if side.x < 0:
            side = -side
            up = -up
        if abs(t.z) < 0.7 and up.z < 0:
            up = -up
            side = -side

        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            ca, sa = math.cos(ang), math.sin(ang)
            rx_eff, rp_eff = rx, r_perp
            if profile_fn is not None:
                rx_eff, rp_eff = profile_fn(t_frac, ang, rx, r_perp)
            pt = ctr + side * (ca * rx_eff) + up * (sa * rp_eff)
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))

    if cap_start:
        c0, rx0, rp0 = stations[0]
        t0 = tangents[0]
        r_cap = 0.5 * (rx0 + rp0)
        mid_ring = [bm.verts.new(c0 + (v.co - c0) * 0.70 - t0 * (r_cap * 0.50)) for v in rings[0]]
        tip = bm.verts.new(c0 - t0 * (r_cap * 0.88))
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[0][kn], rings[0][k], mid_ring[k], mid_ring[kn]))
            bm.faces.new((mid_ring[kn], mid_ring[k], tip))

    if cap_end:
        ce, rxe, rpe = stations[-1]
        te = tangents[-1]
        r_cap = 0.5 * (rxe + rpe)
        mid_ring = [bm.verts.new(ce + (v.co - ce) * 0.70 + te * (r_cap * 0.50)) for v in rings[-1]]
        tip = bm.verts.new(ce + te * (r_cap * 0.88))
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[-1][k], rings[-1][kn], mid_ring[kn], mid_ring[k]))
            bm.faces.new((mid_ring[k], mid_ring[kn], tip))


# ---------------------------------------------------------------------------
# 1. Sculpted Realistic Domestic Shorthair Body (*Stray* Proportions)
# ---------------------------------------------------------------------------
def make_realistic_ear_mesh(side_sign):
    """
    Proportional triangular domestic shorthair ear (pinna): wide sturdy base, smooth
    curved helix edges, gently rounded-pointed tip, solid thickness so concha carve stays sleek!
    """
    bm = bmesh.new()
    base = Vector((EAR_BASE_L.x * side_sign, EAR_BASE_L.y, EAR_BASE_L.z))
    tip = Vector((EAR_TIP_L.x * side_sign, EAR_TIP_L.y, EAR_TIP_L.z))
    ear_axis = (tip - base).normalized()
    length = (tip - base).length

    # Faces forward & ~24 deg outward like an alert real domestic shorthair
    fwd_v = Vector((0.34 * side_sign, -0.93, -0.10)).normalized()
    out_v = ear_axis.cross(fwd_v).normalized()
    if out_v.x * side_sign < 0:
        out_v = -out_v
    fwd_v = out_v.cross(ear_axis).normalized()
    if fwd_v.y > 0:
        fwd_v = -fwd_v

    segs = 20
    # Smooth sturdy cross-section (thick enough that QuadriFlow renders razor-smooth ear rims!)
    levels = [
        (0.00, 0.0290, 0.0155, 0.0000),
        (0.20, 0.0265, 0.0135, 0.0020),
        (0.42, 0.0220, 0.0110, 0.0032),
        (0.65, 0.0158, 0.0086, 0.0028),
        (0.84, 0.0095, 0.0066, 0.0014),
        (0.95, 0.0052, 0.0048, 0.0003),
    ]
    rings = []
    for frac, w, d, bow in levels:
        ctr = base + ear_axis * (frac * length) - fwd_v * bow
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            ca, sa = math.cos(ang), math.sin(ang)
            w_eff = w * (1.08 if ca > 0 else 0.94)
            d_eff = d * (0.72 if sa > 0 else 1.24)
            pt = ctr + out_v * (ca * w_eff) + fwd_v * (sa * d_eff)
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(len(rings) - 1):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][kn], rings[i + 1][kn], rings[i + 1][k]))

    b_ctr = bm.verts.new(base - ear_axis * 0.012)
    t_ctr = bm.verts.new(tip + ear_axis * 0.0035)
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((rings[0][kn], rings[0][k], b_ctr))
        bm.faces.new((rings[-1][k], rings[-1][kn], t_ctr))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_object(f"_tmp_ear_{'L' if side_sign > 0 else 'R'}", bm)


def make_compact_feline_paw(bm, ankle_xy, is_front, side_sign):
    """Neat compact domestic feline paw resting 100% flush on Z = 0.000 with 4 subtle toes."""
    cx, cy = ankle_xy
    paw_y = cy - (0.018 if is_front else 0.019)
    pw = 0.0185 if is_front else 0.0180
    pl = 0.0255 if is_front else 0.0270
    ph = 0.0145 if is_front else 0.0145

    add_ellipsoid_to_bm(bm, (cx, paw_y + 0.005, 0.0145), (pw, pl, ph), segs=18, rings=12)

    toe_specs = [
        (-0.0120 * side_sign, -0.014, 0.0110, 0.0076),
        (-0.0044 * side_sign, -0.020, 0.0110, 0.0082),
        ( 0.0044 * side_sign, -0.020, 0.0110, 0.0082),
        ( 0.0120 * side_sign, -0.013, 0.0108, 0.0074),
    ]
    for dx, dy, tz, tr in toe_specs:
        add_ellipsoid_to_bm(
            bm,
            (cx + dx, paw_y + dy, tz),
            (tr * 0.92, tr * 1.26, tr * 0.94),
            segs=12,
            rings=8,
        )


def build_overlapping_almond_eyelids(bm):
    """
    Sculpts gentle, alert, wide-open domestic feline almond eyelids framing the deep-set
    eyes cleanly (like Stray: soft curious almond curve, ZERO angry furrowed brow ridge!).
    """
    for s in (1.0, -1.0):
        eye_c = Vector((EYE_POS_L.x * s, EYE_POS_L.y, EYE_POS_L.z))
        # Soft skull-conforming eye angle (~20 deg outward yaw)
        yaw = -0.34 * s
        rot = Euler((0.03, 0.0, yaw), "XYZ").to_matrix()

        # Subtle smooth upper & lower eyelid margins hugging the front almond contour with zero gaps!
        for is_upper in (True, False):
            steps = 14
            stations = []
            for i in range(steps + 1):
                t = i / float(steps)  # 0 = inner tear duct (medial), 1 = outer corner (lateral)
                u = (t - 0.5) * 2.0   # -1 .. +1
                lx = s * u * 0.0132
                # Soulful calm feline almond slant (bright & alert like Stray, neither scowling nor startled!)
                slant_z = 0.0016 * u
                arch = math.sin(math.pi * t)
                if is_upper:
                    lz = slant_z + 0.0094 * (arch ** 0.78)
                    ly = -0.0096 - 0.0014 * arch
                    rad = 0.0031 + 0.0007 * arch
                else:
                    lz = slant_z - 0.0080 * (arch ** 0.80)
                    ly = -0.0096 - 0.0012 * arch
                    rad = 0.0030 + 0.0006 * arch
                p_world = eye_c + (rot @ Vector((lx, ly, lz)))
                stations.append((p_world, rad, rad * 0.92))
            add_lofted_tube_to_bm(bm, stations, segs=12, cap_start=True, cap_end=True)


def build_sculpted_body():
    """
    Constructs a lifelike *Stray*-inspired domestic shorthair cat body:
      - Exact 1:5 realistic head-to-body ratio (~0.56m body, ~0.285m withers, ~0.382m crown)
      - Sleek deep ribcage, soft forechest (NO pigeon breast!), sculpted scapulae, athletic waist tuck
      - Smooth continuous muscular thigh -> stifle -> refined hock -> slender metatarsus (ZERO Z-kink!)
      - Fuller, softer domestic shorthair skull with plush cheeks, compact short muzzle, sculpted nose,
        deep-set overlapping almond eyelids & proportional triangular ears
      - All 4 compact paws 100% flush on Z = 0.000
    """
    t0 = time.time()
    bm = bmesh.new()

    # --- 1. Sleek Athletic Feline Torso ---
    torso_ctrl = [
        Vector((0.0, -0.158, 0.214)),  # Sleek forechest sternum (smooth, NOT protruding pigeon breast!)
        Vector((0.0, -0.118, 0.218)),  # Shoulders / withers (top ~0.288)
        Vector((0.0, -0.045, 0.218)),  # Deep laterally-sleek ribcage
        Vector((0.0,  0.036, 0.220)),  # Mid-ribcage to lumbar transition
        Vector((0.0,  0.118, 0.228)),  # Subtle athletic feline waist tuck
        Vector((0.0,  0.190, 0.232)),  # Muscular pelvis / hips (top ~0.295)
        Vector((0.0,  0.248, 0.232)),  # Smooth rounded feline rump
    ]
    torso_rx = [0.046, 0.060, 0.065, 0.063, 0.059, 0.063, 0.046]
    torso_rz = [0.050, 0.068, 0.072, 0.068, 0.062, 0.064, 0.048]

    t_pts = catmull_rom_vec(torso_ctrl, 6)
    t_rx = catmull_rom_scalar(torso_rx, 6)
    t_rz = catmull_rom_scalar(torso_rz, 6)

    def feline_torso_profile(t_frac, ang, rx, rz):
        sa = math.sin(ang)
        ca = abs(math.cos(ang))
        if sa > 0:
            rz_out = rz * (1.0 + 0.04 * math.sin(t_frac * math.pi))
            rx_out = rx * (0.95 + 0.05 * ca)
        else:
            # Gentle realistic feline belly tuck (soft, not gaunt!)
            tuck = 1.0 - 0.08 * math.exp(-((t_frac - 0.72) / 0.18) ** 2)
            rz_out = rz * tuck
            rx_out = rx * (0.88 + 0.12 * ca)
        return rx_out, rz_out

    add_lofted_tube_to_bm(
        bm,
        list(zip(t_pts, t_rx, t_rz)),
        segs=28,
        cap_start=True,
        cap_end=True,
        profile_fn=feline_torso_profile,
    )

    # Subtle dorsal shoulder blades (scapulae) blending cleanly into upper back
    for s in (1.0, -1.0):
        add_ellipsoid_to_bm(
            bm,
            (0.038 * s, -0.122, 0.248),
            (0.025, 0.044, 0.040),
            rot_euler=(deg(-20), deg(-12 * s), deg(6 * s)),
        )

    # --- 2. Compact Graceful Plush Neck (Proportional Domestic Shorthair — NOT Swan/Weasel Neck!) ---
    neck_ctrl = [
        Vector((0.0, -0.128, 0.240)),  # Withers / chest base
        Vector((0.0, -0.162, 0.268)),  # Mid neck (sleek arched nape + soft furred throat)
        Vector((0.0, -0.194, 0.302)),  # Upper neck
        Vector((0.0, -0.214, 0.326)),  # Occiput / throat junction
    ]
    neck_rx = [0.050, 0.044, 0.041, 0.042]
    neck_rz = [0.054, 0.047, 0.043, 0.043]
    add_lofted_tube_to_bm(
        bm,
        list(zip(catmull_rom_vec(neck_ctrl, 5), catmull_rom_scalar(neck_rx, 5), catmull_rom_scalar(neck_rz, 5))),
        segs=22,
    )
    # Soft furred front throat/chest ruff + smooth dorsal nape bridge connecting shoulders to neck seamlessly!
    add_ellipsoid_to_bm(bm, (0.0, -0.172, 0.242), (0.042, 0.036, 0.046), rot_euler=(deg(24), 0.0, 0.0))
    add_ellipsoid_to_bm(bm, (0.0, -0.162, 0.284), (0.036, 0.036, 0.028), rot_euler=(deg(36), 0.0, 0.0))

    # --- 3. Soft Sculpted Triangular Domestic Shorthair Skull (*Stray* Proportions!) ---
    def feline_cranium_deform(p: Vector) -> Vector:
        x, y, z = p.x, p.y, p.z
        # Soft heart/triangle feline head: plush fullness across cheek ruffs, gently tapered toward muzzle!
        muzzle_taper = 1.0 - 0.18 * max(0.0, -y)
        cheek_full = 1.0 + 0.14 * math.exp(-((z + 0.22) / 0.45) ** 2) * math.exp(-((y + 0.08) / 0.60) ** 2)
        x *= muzzle_taper * cheek_full
        # Gently rounded domestic shorthair dome (slightly flattened across forehead plane)
        if z > 0.40:
            z = 0.40 + (z - 0.40) * 0.88
        if y < -0.35 and z > 0.0:
            z -= 0.08 * ((-y - 0.35) ** 1.35)
        return Vector((x, y, z))

    # Main skull cranium (fuller plush width ~0.104m across cheeks, crown Z ~0.383m!)
    add_ellipsoid_to_bm(
        bm,
        HEAD_CENTER,
        (0.049, 0.049, 0.042),
        rot_euler=(deg(-6), 0.0, 0.0),
        segs=28,
        rings=20,
        deform_fn=feline_cranium_deform,
    )

    # Soft Domestic Shorthair Cheek Ruffs + Gentle Rounded Forehead (ZERO angry caveman brow ledge!)
    add_ellipsoid_to_bm(bm, (0.0, -0.244, 0.362), (0.038, 0.036, 0.028), rot_euler=(deg(-16), 0.0, 0.0))
    for s in (1.0, -1.0):
        # Plush soft cheek ruff (smooth warm domestic shorthair cheek contour!)
        add_ellipsoid_to_bm(
            bm,
            (0.034 * s, -0.240, 0.324),
            (0.024, 0.030, 0.023),
            rot_euler=(deg(6), deg(-6 * s), deg(-14 * s)),
        )
        # Soft smooth orbital cheek cushion right beneath lower eyelid (prevents any eye poke-through!)
        add_ellipsoid_to_bm(
            bm,
            (0.023 * s, -0.264, 0.327),
            (0.016, 0.015, 0.011),
            rot_euler=(deg(0), 0.0, deg(-18 * s)),
        )

    # Short Compact Realistic Feline Muzzle Bridge (projects ~2.5cm past eyes, NOT a fox snout!)
    muzzle_ctrl = [
        Vector((0.0, -0.258, 0.350)),  # Nasal bridge stop between eyes
        Vector((0.0, -0.274, 0.339)),  # Mid nasal bridge
        Vector((0.0, -0.287, 0.328)),  # Nasal tip behind nose leather
    ]
    muzzle_rx = [0.0175, 0.0160, 0.0135]
    muzzle_rz = [0.0155, 0.0142, 0.0118]
    add_lofted_tube_to_bm(
        bm,
        list(zip(catmull_rom_vec(muzzle_ctrl, 4), catmull_rom_scalar(muzzle_rx, 4), catmull_rom_scalar(muzzle_rz, 4))),
        segs=18,
    )

    # Compact Rounded Realistic Whisker Pads (subtle feline muzzle fullness!)
    for s in (1.0, -1.0):
        add_ellipsoid_to_bm(
            bm,
            (0.0135 * s, -0.278, 0.317),
            (0.0155, 0.0170, 0.0130),
            rot_euler=(deg(-6), 0.0, deg(-16 * s)),
            segs=16,
            rings=12,
        )

    # Crisp Sculpted Inverted-Triangle Feline Nose Leather!
    def nose_deform(p: Vector) -> Vector:
        x, y, z = p.x, p.y, p.z
        x *= 1.0 + 0.32 * z
        if y < -0.1 and z < 0.15:
            for ns in (-1.0, 1.0):
                d2 = ((x - ns * 0.44) / 0.28) ** 2 + ((z + 0.22) / 0.28) ** 2
                if d2 < 1.0:
                    y += 0.24 * (1.0 - d2)
        return Vector((x, y, z))

    add_ellipsoid_to_bm(
        bm,
        NOSE_POS + Vector((0.0, 0.001, 0.0)),
        (0.0090, 0.0072, 0.0064),
        rot_euler=(deg(-8), 0.0, 0.0),
        segs=16,
        rings=12,
        deform_fn=nose_deform,
    )

    # Clean tapered lower jaw & neat chin tucked gently behind upper lip
    add_ellipsoid_to_bm(bm, (0.0, -0.264, 0.305), (0.021, 0.026, 0.014), rot_euler=(deg(6), 0.0, 0.0))
    add_ellipsoid_to_bm(bm, (0.0, -0.280, 0.304), (0.014, 0.014, 0.009))

    # --- 4. True Digitigrade Domestic Shorthair Legs (Smooth Muscular Thigh -> Refined Hock -> Plush Paws!) ---
    for s in (1.0, -1.0):
        # FRONT LEG: Shoulder -> Elbow -> Sleek Furred Forearm -> Wrist -> Compact Paw
        add_ellipsoid_to_bm(
            bm,
            (0.043 * s, -0.130, 0.200),
            (0.027, 0.036, 0.046),
            rot_euler=(deg(-16), 0.0, 0.0),
        )
        fl_ctrl = [
            Vector((0.043 * s, -0.136, 0.208)),  # Shoulder
            Vector((0.042 * s, -0.114, 0.150)),  # Soft natural feline elbow
            Vector((0.040 * s, -0.124, 0.098)),  # Furred forearm
            Vector((0.039 * s, -0.134, 0.042)),  # Slender wrist
            Vector((0.039 * s, -0.145, 0.018)),  # Metacarpus into paw
        ]
        fl_rx = [0.027, 0.023, 0.0195, 0.0160, 0.0165]
        fl_rz = [0.030, 0.025, 0.0210, 0.0170, 0.0170]
        add_lofted_tube_to_bm(
            bm,
            list(zip(catmull_rom_vec(fl_ctrl, 5), catmull_rom_scalar(fl_rx, 5), catmull_rom_scalar(fl_rz, 5))),
            segs=18,
        )
        make_compact_feline_paw(bm, (0.039 * s, -0.138), is_front=True, side_sign=s)

        # HIND LEG: Smooth Continuous Athletic S-Curve (NO Grasshopper Z-Kink, NO Hollow Thigh Notch!)
        # Broad rounded muscular thigh seamlessly filling hip-to-knee!
        add_ellipsoid_to_bm(
            bm,
            (0.045 * s, 0.178, 0.200),
            (0.034, 0.056, 0.062),
            rot_euler=(deg(16), deg(3 * s), 0.0),
        )
        # Smooth natural feline flank-to-knee skin fold (eliminates awkward hollow notch!)
        add_ellipsoid_to_bm(
            bm,
            (0.040 * s, 0.148, 0.172),
            (0.026, 0.038, 0.034),
            rot_euler=(deg(14), 0.0, 0.0),
        )
        bl_ctrl = [
            Vector((0.046 * s, 0.184, 0.218)),  # Hip joint
            Vector((0.045 * s, 0.156, 0.152)),  # Natural forward Stifle (Knee — smooth 2.8cm offset!)
            Vector((0.044 * s, 0.186, 0.120)),  # Muscular calf / Achilles curve
            Vector((0.043 * s, 0.212, 0.088)),  # Refined realistic feline HOCK!
            Vector((0.042 * s, 0.200, 0.044)),  # Slender gently angled Metatarsus
            Vector((0.042 * s, 0.190, 0.018)),  # Ankle arch into compact hind paw
        ]
        bl_rx = [0.033, 0.027, 0.021, 0.0170, 0.0155, 0.0160]
        bl_rz = [0.040, 0.032, 0.025, 0.0195, 0.0168, 0.0168]
        add_lofted_tube_to_bm(
            bm,
            list(zip(catmull_rom_vec(bl_ctrl, 5), catmull_rom_scalar(bl_rx, 5), catmull_rom_scalar(bl_rz, 5))),
            segs=18,
        )
        make_compact_feline_paw(bm, (0.042 * s, 0.192), is_front=False, side_sign=s)

    # --- 5. Slender Naturally Tapered Whip-Like Tail (~0.34m) ---
    tail_pts = catmull_rom_vec([p for p, _ in TAIL_CTRL], 5)
    tail_r = catmull_rom_scalar([r for _, r in TAIL_CTRL], 5)
    add_lofted_tube_to_bm(bm, [(p, r, r) for p, r in zip(tail_pts, tail_r)], segs=18)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    body_obj = create_mesh_object("CatBody", bm)

    # Join smooth triangular domestic shorthair ears before voxel fusion
    ear_l = make_realistic_ear_mesh(1.0)
    ear_r = make_realistic_ear_mesh(-1.0)
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    ear_l.select_set(True)
    ear_r.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.join()

    # High-res Voxel Fuse (2.3mm voxels)
    rem = body_obj.modifiers.new("FuseVoxel", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = 0.0023
    rem.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier="FuseVoxel")

    sm0 = body_obj.modifiers.new("PreSmooth", "SMOOTH")
    sm0.factor = 0.48
    sm0.iterations = 4
    bpy.ops.object.modifier_apply(modifier="PreSmooth")

    # --- 6. Carve Deep Recessed Eye Sockets + Gentle Concave Inner Ear Concha + Subtle Philtrum ---
    cut_bm = bmesh.new()
    for s in (1.0, -1.0):
        # Clean almond eye socket recess seated inside orbital rim (zero eyelid flap clipping iris!)
        add_ellipsoid_to_bm(
            cut_bm,
            (EYE_POS_L.x * s, EYE_POS_L.y - 0.0052, EYE_POS_L.z),
            (EYE_RADIUS * 1.12, EYE_RADIUS * 1.22, EYE_RADIUS * 0.94),
            rot_euler=(deg(2), 0.0, deg(-20 * s)),
            segs=22,
            rings=14,
        )
        # Gentle shallow concave inner ear scoop
        ear_mid = EAR_BASE_L * 0.45 + EAR_TIP_L * 0.55
        add_ellipsoid_to_bm(
            cut_bm,
            (ear_mid.x * s + 0.0015 * s, ear_mid.y - 0.0110, ear_mid.z - 0.002),
            (0.0112, 0.0085, 0.0215),
            rot_euler=(deg(-8), deg(-19 * s), deg(-22 * s)),
            segs=18,
            rings=12,
        )
    # Ultra-subtle feline philtrum cleft right beneath nose leather (no wide cartoon mouth trench!)
    add_ellipsoid_to_bm(cut_bm, (0.0, -0.292, 0.316), (0.0014, 0.0030, 0.0055), segs=10, rings=8)

    bmesh.ops.recalc_face_normals(cut_bm, faces=cut_bm.faces)
    cut_obj = create_mesh_object("_tmp_cutters", cut_bm)

    bool_mod = body_obj.modifiers.new("CarveCavities", "BOOLEAN")
    bool_mod.operation = "DIFFERENCE"
    bool_mod.solver = "EXACT"
    bool_mod.object = cut_obj
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.modifier_apply(modifier="CarveCavities")
    bpy.data.objects.remove(cut_obj, do_unlink=True)

    # Union-fuse sculpted OVERLAPPING almond eyelid rims framing the recessed sockets!
    lid_bm = bmesh.new()
    build_overlapping_almond_eyelids(lid_bm)
    bmesh.ops.recalc_face_normals(lid_bm, faces=lid_bm.faces)
    lid_obj = create_mesh_object("_tmp_lids", lid_bm)

    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    lid_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.join()

    # Flatten paw contact soles cleanly against Z = 0.000
    bm_flat = bmesh.new()
    bm_flat.from_mesh(body_obj.data)
    min_z_raw = min(v.co.z for v in bm_flat.verts)
    for v in bm_flat.verts:
        v.co.z -= min_z_raw
        if v.co.z < 0.0030:
            v.co.z *= 0.12
    bm_flat.to_mesh(body_obj.data)
    bm_flat.free()

    # Final Voxel Unify & soft organic polish
    rem2 = body_obj.modifiers.new("FinalVoxel", "REMESH")
    rem2.mode = "VOXEL"
    rem2.voxel_size = 0.0022
    rem2.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier="FinalVoxel")

    sm1 = body_obj.modifiers.new("OrganicSmooth", "SMOOTH")
    sm1.factor = 0.45
    sm1.iterations = 3
    bpy.ops.object.modifier_apply(modifier="OrganicSmooth")

    # Pure uniform symmetric quad retopology (4,250 quads -> ~8,500 body+detail tris, silky smooth & < 9,500!)
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.quadriflow_remesh(
        use_mesh_symmetry=True,
        use_preserve_sharp=False,
        use_preserve_boundary=False,
        smooth_normals=True,
        mode="FACES",
        target_faces=4250,
        seed=108,
    )

    sm2 = body_obj.modifiers.new("FinalPolish", "SMOOTH")
    sm2.factor = 0.30
    sm2.iterations = 2
    bpy.ops.object.modifier_apply(modifier="FinalPolish")

    # Gentle localized Laplacian vertex smooth around outer eye corners & upper cheek transition
    # (eliminates any subtle polygonal under-eye/cheek pinch while keeping nose & eyelids crisp!)
    bm_chk = bmesh.new()
    bm_chk.from_mesh(body_obj.data)
    cheek_verts = [
        v for v in bm_chk.verts
        if v.co.y < -0.226 and 0.308 < v.co.z < 0.368 and abs(v.co.x) > 0.013
    ]
    if cheek_verts:
        for _ in range(3):
            bmesh.ops.smooth_vert(
                bm_chk, verts=cheek_verts, factor=0.45,
                use_axis_x=True, use_axis_y=True, use_axis_z=True,
            )
    bmesh.ops.recalc_face_normals(bm_chk, faces=bm_chk.faces)
    bm_chk.to_mesh(body_obj.data)
    bm_chk.free()

    # Exact Z = 0.000 floor grounding
    min_z = min(v.co.z for v in body_obj.data.vertices)
    for v in body_obj.data.vertices:
        v.co.z -= min_z
        if v.co.z < 0.0010:
            v.co.z = 0.0
    body_obj.data.update()

    for poly in body_obj.data.polygons:
        poly.use_smooth = True

    # Smart UV unwrap + reserve [0.962..0.994, 0.006..0.038] for whiskers!
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.015, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    uv_data = body_obj.data.uv_layers[0].data
    for loop_uv in uv_data:
        loop_uv.uv.x = 0.006 + loop_uv.uv.x * 0.946
        loop_uv.uv.y = 0.006 + loop_uv.uv.y * 0.988

    print(f"[Sculpt] Built realistic domestic shorthair body ({len(body_obj.data.polygons)} quads) in {time.time()-t0:.2f}s")
    return body_obj


# ---------------------------------------------------------------------------
# 2. Deep Recessed Almond Eyes + Crystal-Clear Wet Cornea Dome + Delicate Whiskers
# ---------------------------------------------------------------------------
def build_eyes_and_cornea():
    """
    Two-layer *Stray* feline eye system seated cleanly behind the overlapping almond eyelids:
      1. CatEyes: Deep fibrous iris with wide 60-deg UV fill so ONLY lush iris + vertical slit
         pupil fills the almond eyelid aperture (ZERO exposed sclera!).
      2. CatCornea: Thin outer convex wet cornea dome (+0.5mm proud of iris, black diffuse +
         roughness 0.02 -> ZERO milky fog, razor-sharp wet specular light reflection!).
    """
    bm_eye = bmesh.new()
    uv_eye = bm_eye.loops.layers.uv.new("UVMap")

    bm_cor = bmesh.new()
    uv_cor = bm_cor.loops.layers.uv.new("UVMap")

    for s in (1.0, -1.0):
        center = Vector((EYE_POS_L.x * s, EYE_POS_L.y, EYE_POS_L.z))
        # Subtle outward orientation (~10 deg) so forward gaze is alert, focused, and natural!
        yaw = -0.17 * s
        rot = Euler((0.02, 0.0, yaw), "XYZ").to_matrix()
        inv_rot = rot.inverted()

        # Anterior-only recessed iris dome (trims back hemisphere so ZERO vertices can ever poke through lower cheek!)
        res_e = bmesh.ops.create_uvsphere(bm_eye, u_segments=18, v_segments=12, radius=1.0)
        del_e = []
        keep_e = []
        for v in res_e["verts"]:
            if v.co.y > 0.08:
                del_e.append(v)
            else:
                p = v.co.copy()
                # Taper rear rim slightly inward so the hidden edge stays 100% safely inside the orbital cavity!
                rim_taper = 1.0 - 0.16 * smoothstep_py(-0.20, 0.08, p.y)
                lx = p.x * EYE_RADIUS * rim_taper
                ly = p.y * EYE_RADIUS * 0.88
                lz = p.z * EYE_RADIUS * 0.94 * rim_taper
                if ly < -EYE_RADIUS * 0.56:
                    excess = -ly - EYE_RADIUS * 0.56
                    ly = -(EYE_RADIUS * 0.56 + excess * 0.40)
                v.co = center + (rot @ Vector((lx, ly, lz)))
                keep_e.append(v)
        if del_e:
            bmesh.ops.delete(bm_eye, geom=del_e, context="VERTS")

        max_cone = math.radians(56.0)
        for v in keep_e:
            if not v.is_valid:
                continue
            local = inv_rot @ (v.co - center)
            d = Vector((local.x / EYE_RADIUS, local.y / (EYE_RADIUS * 0.88), local.z / (EYE_RADIUS * 0.94))).normalized()
            ang_x = math.atan2(d.x, max(0.08, -d.y))
            ang_z = math.atan2(d.z, max(0.08, math.hypot(d.x, -d.y)))
            u = 0.5 + 0.47 * (ang_x / max_cone)
            vv = 0.5 + 0.47 * (ang_z / max_cone)
            for loop in v.link_loops:
                loop[uv_eye].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, vv)))

        # Thin outer wet convex cornea dome sitting tightly (+0.45mm) over anterior iris (strictly trimmed front cap!)
        c_rad = EYE_RADIUS * 1.035
        res_c = bmesh.ops.create_uvsphere(bm_cor, u_segments=16, v_segments=10, radius=1.0)
        del_verts = []
        for v in res_c["verts"]:
            if v.co.y > -0.18:
                del_verts.append(v)
            else:
                p = v.co.copy()
                rim_taper = 1.0 - 0.14 * smoothstep_py(-0.42, -0.18, p.y)
                bulge = 1.0 + 0.12 * max(0.0, -p.y - 0.35)
                p = Vector((p.x * c_rad * rim_taper, p.y * c_rad * 0.94 * bulge, p.z * c_rad * 0.94 * rim_taper))
                v.co = center + (rot @ p)
        if del_verts:
            bmesh.ops.delete(bm_cor, geom=del_verts, context="VERTS")

    for f in bm_cor.faces:
        for l in f.loops:
            l[uv_cor].uv = (0.5, 0.5)

    bmesh.ops.recalc_face_normals(bm_eye, faces=bm_eye.faces)
    bmesh.ops.recalc_face_normals(bm_cor, faces=bm_cor.faces)

    eye_obj = create_mesh_object("CatEyes", bm_eye)
    cor_obj = create_mesh_object("CatCornea", bm_cor)
    for o in (eye_obj, cor_obj):
        for p in o.data.polygons:
            p.use_smooth = True
    return eye_obj, cor_obj


def build_realistic_whiskers():
    """Delicate fine tapering muzzle & subtle brow vibrissae sharing the Fur PBR material."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    muzzle_specs = [
        ((0.016, -0.285, 0.320), 0.060, 0.020,  0.003, 0.00044),
        ((0.018, -0.281, 0.318), 0.068, 0.024, -0.004, 0.00046),
        ((0.015, -0.283, 0.314), 0.062, 0.020, -0.009, 0.00042),
        ((0.017, -0.279, 0.312), 0.052, 0.018, -0.013, 0.00038),
    ]
    brow_specs = [
        # Subtle graceful brow whiskers hugging brow curvature (NO stiff radio antennas!)
        ((0.020, -0.268, 0.359), 0.026, 0.014,  0.012, 0.00034),
        ((0.025, -0.264, 0.358), 0.022, 0.015,  0.008, 0.00030),
    ]

    def add_whisker(base_pt, side_s, length, y_sweep, z_curve, r0):
        steps = 4
        stations = []
        for i in range(steps + 1):
            t = i / float(steps)
            x = base_pt.x + side_s * length * t
            y = base_pt.y - 0.002 * math.sin(math.pi * t) + y_sweep * (t ** 1.75)
            z = base_pt.z + z_curve * (t ** 1.1) - 0.007 * (t ** 2.1)
            r = r0 * (1.0 - 0.76 * t)
            stations.append((Vector((x, y, z)), r, r))
        add_lofted_tube_to_bm(bm, stations, segs=3, cap_start=False, cap_end=True)

    for s in (1.0, -1.0):
        for (bx, by, bz), length, y_sw, z_cv, r0 in muzzle_specs:
            add_whisker(Vector((bx * s, by, bz)), s, length, y_sw, z_cv, r0)
        for (bx, by, bz), length, y_sw, z_cv, r0 in brow_specs:
            add_whisker(Vector((bx * s, by, bz)), s, length, y_sw, z_cv, r0)

    for f in bm.faces:
        for l in f.loops:
            l[uv_layer].uv = WHISKER_UV_CTR
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = create_mesh_object("CatWhiskers", bm)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


# ---------------------------------------------------------------------------
# 3. 3D-to-UV Tangent Basis Rasterizer & Photorealistic PBR Fur Synthesis
# ---------------------------------------------------------------------------
def rasterize_mesh_to_uv_maps(body_obj, size=ALBEDO_SIZE):
    t0 = time.time()
    mesh = body_obj.data
    mesh.calc_loop_triangles()
    uv_data = mesh.uv_layers[0].data

    verts = np.array([v.co[:] for v in mesh.vertices], dtype=np.float32)
    v_nrms = np.array([v.normal[:] for v in mesh.vertices], dtype=np.float32)

    pos_map = np.zeros((size, size, 3), dtype=np.float32)
    nrm_map = np.zeros((size, size, 3), dtype=np.float32)
    tan_map = np.zeros((size, size, 3), dtype=np.float32)
    bitan_map = np.zeros((size, size, 3), dtype=np.float32)
    mask = np.zeros((size, size), dtype=bool)

    for tri in mesh.loop_triangles:
        vi0, vi1, vi2 = tri.vertices
        li0, li1, li2 = tri.loops
        u0, v0 = uv_data[li0].uv
        u1, v1 = uv_data[li1].uv
        u2, v2 = uv_data[li2].uv

        x0, y0 = u0 * (size - 1), v0 * (size - 1)
        x1, y1 = u1 * (size - 1), v1 * (size - 1)
        x2, y2 = u2 * (size - 1), v2 * (size - 1)

        min_x = max(0, int(math.floor(min(x0, x1, x2))))
        max_x = min(size - 1, int(math.ceil(max(x0, x1, x2))))
        min_y = max(0, int(math.floor(min(y0, y1, y2))))
        max_y = min(size - 1, int(math.ceil(max(y0, y1, y2))))
        if min_x > max_x or min_y > max_y:
            continue

        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-8:
            continue
        inv_denom = 1.0 / denom

        p0, p1, p2 = verts[vi0], verts[vi1], verts[vi2]
        dp1, dp2 = p1 - p0, p2 - p0
        du1, dv1 = u1 - u0, v1 - v0
        du2, dv2 = u2 - u0, v2 - v0
        uv_det = du1 * dv2 - du2 * dv1
        if abs(uv_det) > 1e-10:
            inv_uv = 1.0 / uv_det
            tri_t = (dp1 * dv2 - dp2 * dv1) * inv_uv
            tri_b = (dp2 * du1 - dp1 * du2) * inv_uv
        else:
            tri_t = np.array([1.0, 0.0, 0.0], dtype=np.float32)
            tri_b = np.array([0.0, 1.0, 0.0], dtype=np.float32)

        xs = np.arange(min_x, max_x + 1, dtype=np.float32)[None, :]
        ys = np.arange(min_y, max_y + 1, dtype=np.float32)[:, None]

        w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) * inv_denom
        w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) * inv_denom
        w2 = 1.0 - w0 - w1

        inside = (w0 >= -1e-3) & (w1 >= -1e-3) & (w2 >= -1e-3)
        if not np.any(inside):
            continue

        iy, ix = np.where(inside)
        pw0 = w0[iy, ix][:, None]
        pw1 = w1[iy, ix][:, None]
        pw2 = w2[iy, ix][:, None]

        py = iy + min_y
        px = ix + min_x
        pos_map[py, px] = pw0 * p0 + pw1 * p1 + pw2 * p2
        n = pw0 * v_nrms[vi0] + pw1 * v_nrms[vi1] + pw2 * v_nrms[vi2]
        n = n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-8)
        nrm_map[py, px] = n

        t_proj = tri_t[None, :] - np.sum(tri_t[None, :] * n, axis=1, keepdims=True) * n
        t_len = np.linalg.norm(t_proj, axis=1, keepdims=True)
        t_unit = np.where(t_len > 1e-7, t_proj / np.maximum(t_len, 1e-7), np.array([1.0, 0.0, 0.0], dtype=np.float32))
        b_cross = np.cross(n, t_unit)
        sign = np.where(np.sum(b_cross * tri_b[None, :], axis=1, keepdims=True) >= 0.0, 1.0, -1.0)
        b_unit = b_cross * sign

        tan_map[py, px] = t_unit
        bitan_map[py, px] = b_unit
        mask[py, px] = True

    # 8-pass UV gutter dilation
    cur_mask = mask.copy()
    for _ in range(8):
        if np.all(cur_mask):
            break
        acc_p = np.zeros_like(pos_map)
        acc_n = np.zeros_like(nrm_map)
        acc_t = np.zeros_like(tan_map)
        acc_b = np.zeros_like(bitan_map)
        cnt = np.zeros((size, size), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sm = np.roll(cur_mask, shift=(dy, dx), axis=(0, 1))
            if dy == 1:
                sm[0, :] = False
            elif dy == -1:
                sm[-1, :] = False
            if dx == 1:
                sm[:, 0] = False
            elif dx == -1:
                sm[:, -1] = False
            valid = sm & (~cur_mask)
            if np.any(valid):
                acc_p[valid] += np.roll(pos_map, shift=(dy, dx), axis=(0, 1))[valid]
                acc_n[valid] += np.roll(nrm_map, shift=(dy, dx), axis=(0, 1))[valid]
                acc_t[valid] += np.roll(tan_map, shift=(dy, dx), axis=(0, 1))[valid]
                acc_b[valid] += np.roll(bitan_map, shift=(dy, dx), axis=(0, 1))[valid]
                cnt[valid] += 1.0
        fill = cnt > 0
        inv_c = 1.0 / np.maximum(cnt[fill, None], 1.0)
        pos_map[fill] = acc_p[fill] * inv_c
        nrm_map[fill] = acc_n[fill] * inv_c
        tan_map[fill] = acc_t[fill] * inv_c
        bitan_map[fill] = acc_b[fill] * inv_c
        cur_mask |= fill

    nrm_map /= np.linalg.norm(nrm_map, axis=2, keepdims=True) + 1e-8
    tan_map /= np.linalg.norm(tan_map, axis=2, keepdims=True) + 1e-8
    bitan_map /= np.linalg.norm(bitan_map, axis=2, keepdims=True) + 1e-8

    print(f"[UV Bake] Rasterized {len(mesh.loop_triangles)} tris (Pos+Nrm+Tan+Bitan) into {size}x{size} in {time.time()-t0:.2f}s")
    return pos_map, nrm_map, tan_map, bitan_map, cur_mask


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hash_noise_3d(x, y, z, seed=0):
    """Fast deterministic unsigned-32-bit 3D trilinear value noise in [-1, 1]."""
    fl_x = np.floor(x)
    fl_y = np.floor(y)
    fl_z = np.floor(z)
    ix = fl_x.astype(np.int32).astype(np.uint32)
    iy = fl_y.astype(np.int32).astype(np.uint32)
    iz = fl_z.astype(np.int32).astype(np.uint32)

    fx = (x - fl_x).astype(np.float32)
    fy = (y - fl_y).astype(np.float32)
    fz = (z - fl_z).astype(np.float32)

    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)

    s_u32 = np.uint32((seed * 1274126177) & 0xFFFFFFFF)
    c1 = np.uint32(374761393)
    c2 = np.uint32(668265263)
    c3 = np.uint32(2147483647)
    c4 = np.uint32(1274126177)
    sh13 = np.uint32(13)
    sh16 = np.uint32(16)
    mask31 = np.uint32(0x7FFFFFFF)
    one = np.uint32(1)

    with np.errstate(over="ignore"):
        def h(a, b, c):
            n = a * c1 + b * c2 + c * c3 + s_u32
            n = (n ^ (n >> sh13)) * c4
            n = n ^ (n >> sh16)
            return ((n & mask31).astype(np.float32) * (2.0 / 2147483647.0)) - 1.0

        c000 = h(ix, iy, iz)
        c100 = h(ix + one, iy, iz)
        c010 = h(ix, iy + one, iz)
        c110 = h(ix + one, iy + one, iz)
        c001 = h(ix, iy, iz + one)
        c101 = h(ix + one, iy, iz + one)
        c011 = h(ix, iy + one, iz + one)
        c111 = h(ix + one, iy + one, iz + one)

    c00 = c000 + ux * (c100 - c000)
    c10 = c010 + ux * (c110 - c010)
    c01 = c001 + ux * (c101 - c001)
    c11 = c011 + ux * (c111 - c011)

    v0 = c00 + uy * (c10 - c00)
    v1 = c01 + uy * (c11 - c01)
    return v0 + uz * (v1 - v0)


def compute_anatomical_fur_flow(pos_map, nrm_map):
    x = pos_map[:, :, 0]
    y = pos_map[:, :, 1]
    z = pos_map[:, :, 2]

    # Torso flow: smoothly back (+Y) and gently down along flanks (-Z)
    fx = np.sign(x) * 0.14 * smoothstep(0.015, 0.055, np.abs(x))
    fy = np.ones_like(x, dtype=np.float32) * 0.94
    fz = -0.30 * smoothstep(0.16, 0.25, z) * smoothstep(0.01, 0.05, np.abs(x)) - 0.10

    # Head & face flow: radiates cleanly backward & down-cheeks from nose tip!
    is_head = smoothstep(0.275, 0.312, z) * smoothstep(-0.165, -0.205, y)
    dx_n = x
    dy_n = y - (NOSE_POS.y - 0.004)
    dz_n = (z - NOSE_POS.z) * 0.72 - 0.018 * smoothstep(0.018, 0.045, np.abs(x))
    dn_len = np.sqrt(dx_n * dx_n + dy_n * dy_n + dz_n * dz_n) + 1e-6
    fx = fx * (1.0 - is_head) + (dx_n / dn_len) * is_head
    fy = fy * (1.0 - is_head) + (dy_n / dn_len) * is_head
    fz = fz * (1.0 - is_head) + (dz_n / dn_len) * is_head

    # Ears: flow upward along ear axis
    is_ear = smoothstep(0.368, 0.386, z) * smoothstep(0.016, 0.028, np.abs(x))
    fx = fx * (1.0 - is_ear) + (np.sign(x) * 0.32) * is_ear
    fy = fy * (1.0 - is_ear) + (-0.12) * is_ear
    fz = fz * (1.0 - is_ear) + 0.94 * is_ear

    # Legs: flow downward (-Z) toward paws
    is_leg = smoothstep(0.175, 0.135, z) * smoothstep(0.245, 0.215, y)
    is_paw = smoothstep(0.036, 0.016, z)
    fx = fx * (1.0 - is_leg)
    fy = fy * (1.0 - is_leg) + (-0.72 * is_paw + 0.06 * (1.0 - is_paw)) * is_leg
    fz = fz * (1.0 - is_leg) + (-0.68 * is_paw - 0.99 * (1.0 - is_paw)) * is_leg

    # Tail: follow tail S-curve toward tip
    is_tail = smoothstep(0.236, 0.268, y)
    tz = -0.10 + 0.72 * smoothstep(0.34, 0.52, y)
    ty = np.sqrt(np.clip(1.0 - tz * tz, 0.05, 1.0))
    fx = fx * (1.0 - is_tail)
    fy = fy * (1.0 - is_tail) + ty * is_tail
    fz = fz * (1.0 - is_tail) + tz * is_tail

    flow = np.stack([fx, fy, fz], axis=-1)
    dot_fn = np.sum(flow * nrm_map, axis=-1, keepdims=True)
    flow_surf = flow - dot_fn * nrm_map
    flen = np.linalg.norm(flow_surf, axis=-1, keepdims=True)
    fallback = np.stack([-nrm_map[:, :, 2], np.zeros_like(x), nrm_map[:, :, 0]], axis=-1)
    flow_surf = np.where(flen > 1e-4, flow_surf / np.maximum(flen, 1e-4), fallback)
    flow_surf /= np.linalg.norm(flow_surf, axis=-1, keepdims=True) + 1e-8
    return flow_surf


def synthesize_directional_fur_fields(pos_map, flow_surf):
    """
    Ultra-fine 9-tap 3D Line Integral Convolution (LIC) along exact anatomical feline fur flow!
    Produces silky velvety shorthair strands (NO coarse white dashes, ZERO UV seams!).
    """
    t0 = time.time()
    p = pos_map
    f = flow_surf

    is_face = smoothstep(-0.235, -0.275, p[:, :, 1]) * smoothstep(0.295, 0.325, p[:, :, 2])
    step_len = 0.0022 * (1.0 - 0.45 * is_face)

    taps = (-4.0, -3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0)
    weights = (0.04, 0.08, 0.12, 0.17, 0.18, 0.17, 0.12, 0.08, 0.04)

    acc_fine = np.zeros(p.shape[:2], dtype=np.float32)
    acc_clump = np.zeros(p.shape[:2], dtype=np.float32)

    for k, w in zip(taps, weights):
        pk = p + f * (k * step_len)[..., None]
        # Ultra-fine silky shorthair strands (~1.1mm spacing!)
        acc_fine += w * hash_noise_3d(pk[:, :, 0] * 580.0, pk[:, :, 1] * 580.0, pk[:, :, 2] * 580.0, seed=11)
        # Soft velvety shorthair locks (~2.8mm clumps!)
        acc_clump += w * hash_noise_3d(pk[:, :, 0] * 250.0, pk[:, :, 1] * 250.0, pk[:, :, 2] * 250.0, seed=29)

    strand_fine = np.clip(acc_fine * 2.55, -1.0, 1.0)
    strand_clump = np.clip(acc_clump * 2.15, -1.0, 1.0)

    # Subtle agouti hair-tip ticking along flow
    p_tip = p + f * 0.0040
    agouti_tick = np.clip(
        0.50 * hash_noise_3d(p_tip[:, :, 0] * 420.0, p_tip[:, :, 1] * 420.0, p_tip[:, :, 2] * 420.0, seed=47)
        + 0.50 * strand_fine,
        -1.0,
        1.0,
    )
    macro_org = (
        0.65 * hash_noise_3d(p[:, :, 0] * 26.0, p[:, :, 1] * 26.0, p[:, :, 2] * 26.0, seed=71)
        + 0.35 * hash_noise_3d(p[:, :, 0] * 58.0, p[:, :, 1] * 58.0, p[:, :, 2] * 58.0, seed=93)
    )

    print(f"[Fur LIC] Synthesized silky 9-tap combed fur fields ({p.shape[0]}x{p.shape[1]}) in {time.time()-t0:.2f}s")
    return strand_fine, strand_clump, agouti_tick, macro_org


def compute_shared_anatomical_masks(pos_map, nrm_map, strand_fine):
    x = pos_map[:, :, 0]
    y = pos_map[:, :, 1]
    z = pos_map[:, :, 2]
    ny = nrm_map[:, :, 1]
    nz = nrm_map[:, :, 2]
    ax = np.abs(x)

    # 1. Crisp Sculpted Nose Leather mask (inverted triangle right on nose bridge tip!)
    dn_x = x / (0.0096 + 0.0036 * smoothstep(NOSE_POS.z - 0.004, NOSE_POS.z + 0.005, z))
    dn_y = (y - (NOSE_POS.y + 0.003)) / 0.0100
    dn_z = (z - (NOSE_POS.z + 0.0004)) / 0.0072
    d_nose = np.sqrt(dn_x * dn_x + dn_y * dn_y + dn_z * dn_z)
    nose_mask = smoothstep(1.06, 0.76, d_nose) * smoothstep(-0.280, -0.288, y)

    nostril_l = np.exp(-(((ax - 0.0038) / 0.0018) ** 2 + ((z - (NOSE_POS.z - 0.0012)) / 0.0015) ** 2))
    nostril_mask = nostril_l * nose_mask * smoothstep(-0.286, -0.292, y)

    # 2. Dark Paw Pads on underside of all 4 paws
    paw_pad_mask = smoothstep(0.0075, 0.0022, z) * smoothstep(-0.25, -0.72, nz)

    # 3. Concave Inner Ear skin + delicate pale inner ear hair tufts
    ear_mid = EAR_BASE_L * 0.45 + EAR_TIP_L * 0.55
    d_ear_h = np.sqrt(
        ((ax - ear_mid.x) / 0.0165) ** 2
        + ((y - (ear_mid.y - 0.003)) / 0.0170) ** 2
        + ((z - ear_mid.z) / 0.0285) ** 2
    )
    inner_ear = smoothstep(1.05, 0.52, d_ear_h) * smoothstep(-0.15, -0.58, ny) * smoothstep(0.368, 0.382, z)
    ear_tufts = inner_ear * smoothstep(0.415, 0.376, z) * smoothstep(-0.05, 0.55, strand_fine) * 0.65

    # 4. Subtle, thin natural feline eyelid margin (~35% thinner & softer -> warm calm gaze, never heavy eyeliner!)
    d_eye_l = np.sqrt((x - EYE_POS_L.x) ** 2 + (y - EYE_POS_L.y) ** 2 + (z - EYE_POS_L.z) ** 2)
    d_eye_r = np.sqrt((x - EYE_POS_R.x) ** 2 + (y - EYE_POS_R.y) ** 2 + (z - EYE_POS_R.z) ** 2)
    d_eye = np.minimum(d_eye_l, d_eye_r)
    eyelid_rim = smoothstep(EYE_RADIUS * 1.18, EYE_RADIUS * 1.04, d_eye) * smoothstep(-0.258, -0.268, y)

    # 5. Subtle Realistic Philtrum & Delicate Upper Lip Seam (understated feline mouth, NO grey cartoon smile!)
    philtrum = np.exp(-((ax / 0.0010) ** 2)) * smoothstep(0.320, 0.317, z) * smoothstep(0.310, 0.313, z)
    lip_z = 0.311 + 0.004 * ((ax / 0.015) ** 1.8)
    lip_seam = np.exp(-(((z - lip_z) / 0.0009) ** 2)) * smoothstep(0.016, 0.010, ax)
    mouth_mask = np.clip(philtrum * 0.72 + lip_seam * 0.65, 0.0, 1.0) * smoothstep(-0.274, -0.285, y) * (1.0 - nose_mask)

    # 6. Tail mask & progress t in [0..1]
    is_tail = smoothstep(0.236, 0.266, y) * smoothstep(0.195, 0.222, z)
    tail_t = np.clip(((y - 0.242) * 0.88 + np.maximum(0.0, z - 0.236) * 0.45) / 0.325, 0.0, 1.0)

    # 7. Soft Natural Anatomical Ambient Occlusion
    ao = np.ones_like(x, dtype=np.float32)
    ao -= 0.18 * smoothstep(0.05, -0.80, nz) * smoothstep(0.06, 0.16, z)   # Underbelly shadow
    ao -= 0.15 * inner_ear * smoothstep(0.90, 0.28, d_ear_h)               # Ear cavity depth
    ao -= 0.16 * smoothstep(EYE_RADIUS * 1.50, EYE_RADIUS * 1.16, d_eye)   # Deep almond eye socket crease!
    ao -= 0.10 * smoothstep(0.016, 0.002, z)                               # Floor contact occlusion on paws
    ao -= 0.10 * np.exp(-(((z - 0.286) / 0.024) ** 2)) * smoothstep(-0.17, -0.23, y) * smoothstep(0.05, -0.45, nz)

    return {
        "nose": nose_mask,
        "nostril": nostril_mask,
        "paw_pad": paw_pad_mask,
        "inner_ear": inner_ear,
        "ear_tufts": ear_tufts,
        "eyelid_rim": eyelid_rim,
        "mouth": mouth_mask,
        "is_tail": is_tail,
        "tail_t": tail_t,
        "ao": np.clip(ao, 0.50, 1.0),
    }


def build_shared_normal_and_roughness_maps(pos_map, nrm_map, tan_map, bitan_map, flow_surf, masks):
    """
    Bit-exact 512x512 Tangent-Space Combed Fur Normal Map (OpenGL +Y up) & Roughness Map:
      - Matte velvety fur: 0.78 - 0.92
      - Damp nose leather: 0.26
      - Dark paw pads: 0.35
    """
    t0 = time.time()
    step = ALBEDO_SIZE // DETAIL_TEX_SIZE
    p = pos_map[::step, ::step]
    t_vec = tan_map[::step, ::step]
    b_vec = bitan_map[::step, ::step]
    f = flow_surf[::step, ::step]

    nose_m = masks["nose"][::step, ::step]
    pad_m = masks["paw_pad"][::step, ::step]
    ear_m = masks["inner_ear"][::step, ::step]
    tuft_m = masks["ear_tufts"][::step, ::step]

    is_face = smoothstep(-0.235, -0.275, p[:, :, 1]) * smoothstep(0.295, 0.325, p[:, :, 2])
    step_len = 0.0020 * (1.0 - 0.45 * is_face)

    def eval_fur_height(pts):
        taps = (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0)
        ws = (0.07, 0.13, 0.19, 0.22, 0.19, 0.13, 0.07)
        h_f = np.zeros(pts.shape[:2], dtype=np.float32)
        h_c = np.zeros(pts.shape[:2], dtype=np.float32)
        for k, w in zip(taps, ws):
            pk = pts + f * (k * step_len)[..., None]
            h_f += w * hash_noise_3d(pk[:, :, 0] * 460.0, pk[:, :, 1] * 460.0, pk[:, :, 2] * 460.0, seed=11)
            h_c += w * hash_noise_3d(pk[:, :, 0] * 220.0, pk[:, :, 1] * 220.0, pk[:, :, 2] * 220.0, seed=29)
        return 0.55 * h_f + 0.45 * h_c

    eps = 0.0010
    h0 = eval_fur_height(p)
    h_tp = eval_fur_height(p + t_vec * eps)
    h_tm = eval_fur_height(p - t_vec * eps)
    h_bp = eval_fur_height(p + b_vec * eps)
    h_bm = eval_fur_height(p - b_vec * eps)

    slope_scale = 0.88
    dx = ((h_tp - h_tm) / (2.0 * eps)) * (0.0016 * slope_scale)
    dy = ((h_bp - h_bm) / (2.0 * eps)) * (0.0016 * slope_scale)

    nose_pebble = hash_noise_3d(p[:, :, 0] * 920.0, p[:, :, 1] * 920.0, p[:, :, 2] * 920.0, seed=131)
    fur_weight = np.clip(1.0 - nose_m * 0.92 - pad_m * 0.85 - (ear_m - tuft_m) * 0.65, 0.08, 1.0)
    dx = dx * fur_weight + nose_pebble * 0.07 * nose_m
    dy = dy * fur_weight + nose_pebble * 0.07 * nose_m

    nx = -np.clip(dx, -0.75, 0.75)
    ny = -np.clip(dy, -0.75, 0.75)
    nz = np.ones_like(nx, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nrm_rgb = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=-1)

    H, W = DETAIL_TEX_SIZE, DETAIL_TEX_SIZE
    u0, u1 = int(WHISKER_UV_MIN[0] * W) - 2, min(W, int(WHISKER_UV_MAX[0] * W) + 2)
    v0, v1 = max(0, int(WHISKER_UV_MIN[1] * H) - 2), int(WHISKER_UV_MAX[1] * H) + 2
    # Quantize tangent normal gently to 1/36 steps (visually smooth at 0.48 strength -> ~200KB lossless PNG!)
    nrm_rgb = np.round(np.clip(nrm_rgb, 0.0, 1.0) * 36.0) / 36.0
    nrm_rgb[v0:v1, u0:u1] = (0.5, 0.5, 1.0)

    # Matte velvety fur: 0.82..0.94 (pure standard glTF PBR matte finish!); damp nose: 0.26; dark paw pads: 0.35
    fur_rough = np.clip(0.885 - 0.060 * np.clip(h0 * 2.2, -1.0, 1.0), 0.82, 0.94)
    rough = fur_rough
    rough = rough * (1.0 - ear_m * 0.72) + 0.68 * (ear_m * 0.72)
    rough = rough * (1.0 - tuft_m) + 0.88 * tuft_m
    rough = rough * (1.0 - pad_m) + 0.35 * pad_m
    rough = rough * (1.0 - nose_m) + 0.26 * nose_m
    rough[v0:v1, u0:u1] = 0.45

    rough_q = np.round(np.clip(rough, 0.05, 0.98) * 40.0) / 40.0
    rough_rgb = np.stack([np.ones_like(rough_q), rough_q, np.zeros_like(rough_q)], axis=-1)

    print(f"[PBR Maps] Built bit-exact 512x512 Tangent Normal + Roughness maps in {time.time()-t0:.2f}s")
    return np.clip(nrm_rgb, 0.0, 1.0), np.clip(rough_rgb, 0.0, 1.0)


def organic_blob_field(x, y, z, blobs, strand_fine):
    wx = 0.015 * hash_noise_3d(x * 18.0, y * 18.0, z * 18.0, seed=51)
    wy = 0.015 * hash_noise_3d(x * 18.0, y * 18.0, z * 18.0, seed=67)
    wz = 0.013 * hash_noise_3d(x * 18.0, y * 18.0, z * 18.0, seed=83)
    xp, yp, zp = x + wx, y + wy, z + wz
    field = np.zeros_like(x, dtype=np.float32)
    for cx, cy, cz, rx, ry, rz in blobs:
        d2 = ((xp - cx) / rx) ** 2 + ((yp - cy) / ry) ** 2 + ((zp - cz) / rz) ** 2
        field = np.maximum(field, np.exp(-d2 * 1.25))
    return field + 0.085 * strand_fine


def paint_coat_albedo(variant, pos_map, nrm_map, fur_fields, masks):
    """
    Rich, deep, photorealistic *Stray*-calibrated 1024x1024 Agouti Ticked BaseColor maps (bit-exact sRGB!).
    """
    t0 = time.time()
    spec = COAT_SPECS[variant]
    x = pos_map[:, :, 0]
    y = pos_map[:, :, 1]
    z = pos_map[:, :, 2]
    nz = nrm_map[:, :, 2]
    ax = np.abs(x)

    strand_fine, strand_clump, agouti_tick, macro_org = fur_fields
    nose_m = masks["nose"]
    nostril_m = masks["nostril"]
    pad_m = masks["paw_pad"]
    inner_ear = masks["inner_ear"]
    ear_tufts = masks["ear_tufts"]
    eyelid_rim = masks["eyelid_rim"]
    mouth_m = masks["mouth"]
    is_tail = masks["is_tail"]
    tail_t = masks["tail_t"]
    ao = masks["ao"]

    feath = 0.007 * strand_fine + 0.004 * strand_clump
    chest_ruff = (
        smoothstep(-0.105, -0.165, y + feath)
        * smoothstep(0.280, 0.215, z + feath)
        * smoothstep(0.115, 0.165, z)
        * smoothstep(0.056, 0.022, ax + feath)
    )
    belly_zone = (
        smoothstep(0.185, 0.145, z + feath)
        * smoothstep(0.050, 0.018, ax + feath)
        * smoothstep(0.21, 0.14, y)
        * smoothstep(-0.18, -0.12, y)
        * smoothstep(0.10, -0.55, nz)
    )
    chin_muzzle = (
        smoothstep(0.329, 0.310, z + feath * 0.5)
        * smoothstep(-0.235, -0.270, y)
        * smoothstep(0.036, 0.015, ax + feath * 0.4)
    )
    paw_tips = smoothstep(0.042, 0.018, z + feath * 0.8)

    if variant == "tabby":
        # Iconic *Stray* rich warm burnt-ginger & copper-russet mackerel tabby (~12% richer warmth for ACES!)
        undercoat = np.array([0.82, 0.41, 0.13], dtype=np.float32)     # Rich warm golden-ginger undercoat
        mid_ginger = np.array([0.68, 0.25, 0.055], dtype=np.float32)   # Saturated Stray ginger-copper!
        deep_russet = np.array([0.32, 0.092, 0.018], dtype=np.float32) # Deep mahogany-russet dorsal & stripes
        cream_fur = np.array([0.89, 0.79, 0.64], dtype=np.float32)     # Warm sun-kissed cream chin/chest/belly
        ear_skin = np.array([0.74, 0.46, 0.38], dtype=np.float32)

        dorsal = smoothstep(0.175, 0.310, z) * smoothstep(0.068, 0.012, ax)
        base = undercoat * (1.0 - 0.62 * dorsal[..., None]) + mid_ginger * (0.62 * dorsal[..., None])
        tick_w = smoothstep(-0.55, 0.72, agouti_tick)
        col = base * (1.0 - 0.42 * tick_w[..., None]) + mid_ginger * (0.42 * tick_w[..., None])
        col = col * (1.0 + 0.095 * strand_fine[..., None] - 0.065 * strand_clump[..., None])

        # Soft pale cream eye spectacles + chin/muzzle/chest/belly/paws
        d_eye_l = np.sqrt((x - EYE_POS_L.x) ** 2 + (y - EYE_POS_L.y) ** 2 + (z - EYE_POS_L.z) ** 2)
        d_eye_r = np.sqrt((x - EYE_POS_R.x) ** 2 + (y - EYE_POS_R.y) ** 2 + (z - EYE_POS_R.z) ** 2)
        eye_spec = smoothstep(0.022, 0.014, np.minimum(d_eye_l, d_eye_r)) * smoothstep(-0.250, -0.266, y) * 0.52
        cream_mask = np.clip(
            chin_muzzle * 0.90 + chest_ruff * 0.80 + belly_zone * 0.85 + paw_tips * 0.62 + eye_spec,
            0.0,
            0.94,
        )
        cream_tex = cream_fur * (1.0 + 0.055 * strand_fine[..., None] - 0.04 * strand_clump[..., None])
        col = col * (1.0 - cream_mask[..., None]) + cream_tex * cream_mask[..., None]

        # Organic Broken Mackerel Tabby Markings (Domain-Warped & Hair-Feathered!)
        warp = 0.016 * macro_org + 0.005 * strand_clump

        # 1. Forehead "M" & Crown Pencil Lines
        fh_zone = (
            smoothstep(-0.215, -0.246, y)
            * smoothstep(0.348, 0.358, z)
            * smoothstep(0.390, 0.376, z)
            * smoothstep(0.036, 0.024, ax)
        )
        m_ctr = np.exp(-(((ax + warp * 0.14) / 0.0032) ** 2))
        prong_x = 0.0135 + 0.008 * np.clip((z - 0.354) / 0.026, 0.0, 1.0)
        m_out = np.exp(-(((ax - prong_x + warp * 0.14) / 0.0036) ** 2))
        diag_z = 0.366 - 0.42 * np.abs(ax - 0.007)
        m_diag = np.exp(-(((z - diag_z) / 0.0034) ** 2)) * smoothstep(0.018, 0.012, ax)
        crown_zone = smoothstep(-0.262, -0.232, y) * smoothstep(-0.135, -0.168, y) * smoothstep(0.298, 0.345, z) * smoothstep(0.032, 0.018, ax)
        crown_lines = smoothstep(0.28, 0.82, np.cos((ax + warp * 0.22) * 420.0)) * crown_zone * 0.68
        forehead_m = np.clip(np.maximum.reduce([m_ctr, m_out, m_diag * 0.78]) * fh_zone + crown_lines, 0.0, 1.0)

        # 2. Cheek Mascara Lines sweeping back across warm cheeks
        chk_zone = (
            smoothstep(0.022, 0.034, ax)
            * smoothstep(-0.205, -0.228, y)
            * smoothstep(-0.278, -0.258, y)
            * smoothstep(0.310, 0.322, z)
            * smoothstep(0.352, 0.342, z)
        )
        cs1 = np.exp(-(((z - (0.338 + 0.12 * (y + 0.260) + warp * 0.2)) / 0.0030) ** 2))
        cs2 = np.exp(-(((z - (0.326 + 0.09 * (y + 0.260) + warp * 0.2)) / 0.0030) ** 2))
        cheek_marks = np.clip(cs1 + cs2, 0.0, 1.0) * chk_zone * 0.84

        # 3. Dorsal Eel-Stripe + Organic Broken Mackerel Flank Ribs
        torso_z = smoothstep(-0.155, -0.110, y) * smoothstep(0.255, 0.220, y) * (1.0 - is_tail)
        eel_stripe = np.exp(-(((ax + warp * 0.3) / 0.018) ** 2)) * smoothstep(0.242, 0.276, z) * torso_z
        rib_phase = (y + 0.16 * np.sin(z * 16.0) - 0.18 * ax + warp) * 76.0
        rib_break = smoothstep(-0.45, 0.45, hash_noise_3d(x * 38.0, y * 24.0, z * 34.0, seed=105))
        rib_stripes = smoothstep(0.16, 0.76, np.sin(rib_phase) + 0.22 * strand_fine) * (0.45 + 0.55 * rib_break) * torso_z * smoothstep(0.145, 0.202, z)

        # 4. Forearm & Hind-Leg Tabby Bracelets
        leg_zone = smoothstep(0.185, 0.150, z) * smoothstep(0.032, 0.058, z) * smoothstep(0.022, 0.036, ax)
        leg_bars = smoothstep(0.20, 0.80, np.sin((z + warp * 0.4) * 145.0 + y * 14.0) + 0.20 * strand_fine) * leg_zone * 0.62

        # 5. Subtle Feathered Ringed Whip Tail + Dark Russet Tip
        tail_rings = smoothstep(0.10, 0.74, np.sin((tail_t + 0.03 * strand_clump) * math.pi * 15.0)) * is_tail * 0.85
        tail_tip = smoothstep(0.84, 0.96, tail_t) * is_tail * 0.90

        stripe_mask = np.clip(
            forehead_m * 0.88 + cheek_marks + eel_stripe * 0.76 + rib_stripes * 0.74 + leg_bars + tail_rings + tail_tip,
            0.0,
            1.0,
        ) * smoothstep(-0.65, 0.35, strand_fine + 0.58) * (1.0 - cream_mask * 0.88) * (1.0 - inner_ear)

        russet_tex = deep_russet * (1.0 + 0.14 * strand_fine[..., None] + 0.08 * agouti_tick[..., None])
        col = col * (1.0 - stripe_mask[..., None]) + russet_tex * stripe_mask[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_skin * inner_ear[..., None]
        col = col * (1.0 - ear_tufts[..., None]) + cream_fur * ear_tufts[..., None]

    elif variant == "calico":
        # Realistic Japanese Mike-neko Calico: warm creamy ivory + feathered fiery russet & deep espresso-black!
        ivory_hi = np.array([0.88, 0.84, 0.77], dtype=np.float32)
        ivory_lo = np.array([0.77, 0.72, 0.65], dtype=np.float32)
        russet_mid = np.array([0.66, 0.27, 0.08], dtype=np.float32)
        russet_dark = np.array([0.38, 0.13, 0.03], dtype=np.float32)
        espresso_lo = np.array([0.032, 0.026, 0.024], dtype=np.float32)
        espresso_hi = np.array([0.082, 0.064, 0.056], dtype=np.float32)
        ear_skin = np.array([0.76, 0.54, 0.50], dtype=np.float32)

        iv_w = smoothstep(-0.65, 0.75, agouti_tick)
        col = ivory_lo * (1.0 - iv_w[..., None]) + ivory_hi * iv_w[..., None]
        col = col * (1.0 + 0.055 * strand_fine[..., None] - 0.04 * strand_clump[..., None])

        ginger_blobs = [
            (-0.038, -0.220, 0.388, 0.048, 0.052, 0.060),  # Right ear & right temple/brow
            ( 0.042, -0.145, 0.236, 0.045, 0.048, 0.048),  # Left front shoulder russet splash!
            (-0.052, -0.015, 0.256, 0.072, 0.095, 0.076),  # Right mid-flank saddle
            ( 0.048,  0.168, 0.234, 0.058, 0.072, 0.066),  # Left haunch/thigh
            ( 0.000,  0.395, 0.250, 0.048, 0.078, 0.055),  # Mid-tail russet patch
        ]
        espresso_blobs = [
            ( 0.040, -0.224, 0.392, 0.048, 0.052, 0.060),  # Left ear & left temple/brow
            ( 0.052, -0.090, 0.250, 0.065, 0.082, 0.068),  # Left shoulder/flank saddle
            (-0.048,  0.178, 0.240, 0.064, 0.078, 0.070),  # Right rump/hip
            ( 0.000,  0.275, 0.252, 0.044, 0.058, 0.048),  # Tail base charcoal
            ( 0.000,  0.520, 0.325, 0.052, 0.075, 0.065),  # Tail tip charcoal
        ]

        g_field = organic_blob_field(x, y, z, ginger_blobs, strand_fine)
        e_field = organic_blob_field(x, y, z, espresso_blobs, strand_fine)

        keep_white = np.clip(
            smoothstep(0.018, 0.006, ax + feath * 0.4) * smoothstep(-0.230, -0.265, y) * smoothstep(0.376, 0.348, z)
            + chin_muzzle
            + chest_ruff * 0.92
            + belly_zone
            + paw_tips,
            0.0,
            1.0,
        )

        g_mask = smoothstep(0.34, 0.58, g_field) * (1.0 - keep_white) * (1.0 - inner_ear)
        e_mask = smoothstep(0.36, 0.60, e_field) * (1.0 - keep_white) * (1.0 - inner_ear)
        g_mask = g_mask * (1.0 - e_mask * 0.88)

        g_rib = smoothstep(0.15, 0.80, np.sin((y * 74.0 + z * 40.0 + 0.015 * macro_org)) + 0.22 * strand_fine) * 0.50
        g_col = russet_mid * (1.0 - g_rib[..., None]) + russet_dark * g_rib[..., None]
        g_col = g_col * (1.0 + 0.11 * strand_fine[..., None] + 0.06 * agouti_tick[..., None])

        e_w = smoothstep(-0.55, 0.70, agouti_tick)
        e_col = espresso_lo * (1.0 - e_w[..., None]) + espresso_hi * e_w[..., None]
        e_col = e_col * (1.0 + 0.12 * strand_fine[..., None])

        col = col * (1.0 - g_mask[..., None]) + g_col * g_mask[..., None]
        col = col * (1.0 - e_mask[..., None]) + e_col * e_mask[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_skin * inner_ear[..., None]
        col = col * (1.0 - ear_tufts[..., None]) + ivory_hi * ear_tufts[..., None]

    elif variant == "tuxedo":
        # TRUE sleek obsidian-charcoal black with subtle dark-slate strand sheen (NEVER washed-out grey!)
        charcoal_deep = np.array([0.022, 0.024, 0.030], dtype=np.float32)
        charcoal_sheen = np.array([0.068, 0.072, 0.086], dtype=np.float32)
        white_hi = np.array([0.90, 0.88, 0.84], dtype=np.float32)
        white_lo = np.array([0.80, 0.78, 0.74], dtype=np.float32)
        ear_skin = np.array([0.42, 0.32, 0.34], dtype=np.float32)

        sheen = np.clip(
            0.35 * smoothstep(-0.1, 0.85, nz)
            + 0.45 * smoothstep(-0.4, 0.78, strand_fine)
            + 0.20 * smoothstep(-0.4, 0.65, agouti_tick),
            0.0,
            1.0,
        )
        col = charcoal_deep * (1.0 - sheen[..., None]) + charcoal_sheen * sheen[..., None]
        col = col * (1.0 + 0.12 * strand_fine[..., None] - 0.06 * strand_clump[..., None])

        blaze_w = 0.005 + 0.028 * smoothstep(0.346, 0.312, z)
        tux_blaze = (
            smoothstep(blaze_w + 0.005, blaze_w - 0.004, ax + feath * 0.55)
            * smoothstep(0.350, 0.332, z + feath * 0.4)
            * smoothstep(-0.232, -0.264, y)
        )
        bib_w = 0.036 * smoothstep(0.135, 0.225, z) + 0.014
        tux_bib = (
            smoothstep(-0.105, -0.150, y + feath)
            * smoothstep(0.280, 0.240, z + feath)
            * smoothstep(0.125, 0.155, z)
            * smoothstep(bib_w + 0.007, bib_w - 0.006, ax + feath)
        )
        tux_socks = smoothstep(0.052, 0.034, z + feath * 0.9)
        tux_tail_tip = smoothstep(0.84, 0.92, tail_t + 0.03 * strand_fine) * is_tail

        white_mask = np.clip(
            np.maximum.reduce([tux_blaze, chin_muzzle, tux_bib, belly_zone * 0.88, tux_socks, tux_tail_tip]),
            0.0,
            1.0,
        ) * (1.0 - inner_ear)

        w_tick = smoothstep(-0.6, 0.7, agouti_tick)
        w_tex = white_lo * (1.0 - w_tick[..., None]) + white_hi * w_tick[..., None]
        w_tex = w_tex * (1.0 + 0.05 * strand_fine[..., None])

        col = col * (1.0 - white_mask[..., None]) + w_tex * white_mask[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_skin * inner_ear[..., None]
        col = col * (1.0 - ear_tufts[..., None]) + np.array([0.66, 0.66, 0.68], dtype=np.float32) * ear_tufts[..., None]

    else:  # "blue" — Plush Russian / British Blue Silver-Grey Shorthair
        # Rich cool steel blue-grey coat with silky delicate silver-tipped guard hairs!
        slate_deep = np.array([0.135, 0.172, 0.228], dtype=np.float32)
        blue_mid = np.array([0.215, 0.258, 0.328], dtype=np.float32)
        silver_tip = np.array([0.40, 0.45, 0.52], dtype=np.float32)
        dove_chin = np.array([0.46, 0.49, 0.54], dtype=np.float32)
        ear_skin = np.array([0.38, 0.33, 0.37], dtype=np.float32)

        dorsal = smoothstep(0.17, 0.31, z) * smoothstep(0.065, 0.01, ax)
        ear_dark = smoothstep(0.398, 0.426, z)
        base = blue_mid * (1.0 - 0.48 * dorsal[..., None]) + slate_deep * (0.48 * dorsal[..., None])
        base = base * (1.0 - 0.38 * ear_dark[..., None]) + slate_deep * (0.38 * ear_dark[..., None])

        # Delicate fine silver-tipped guard hair bloom (smooth & velvety, zero coarse spots!)
        silver_w = smoothstep(0.10, 0.85, agouti_tick) * 0.28 + smoothstep(0.15, 0.85, strand_fine) * 0.14
        col = base * (1.0 - silver_w[..., None]) + silver_tip * silver_w[..., None]
        col = col * (1.0 + 0.055 * strand_fine[..., None] - 0.035 * strand_clump[..., None])

        soft_silver = np.clip(chin_muzzle * 0.55 + chest_ruff * 0.28 + belly_zone * 0.40, 0.0, 0.65)
        col = col * (1.0 - soft_silver[..., None]) + dove_chin * soft_silver[..., None]

        ghost_rings = smoothstep(0.18, 0.78, np.sin((tail_t + 0.03 * strand_clump) * math.pi * 13.0)) * is_tail * 0.34
        col = col * (1.0 - ghost_rings[..., None]) + slate_deep * ghost_rings[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_skin * inner_ear[..., None]
        col = col * (1.0 - ear_tufts[..., None]) + dove_chin * ear_tufts[..., None]

    # Shared Photorealistic Skin Details: Nose Leather, Eyelid Rim, Mouth Seam, Paw Pads, AO
    col = col * (1.0 + 0.032 * macro_org[..., None]) * ao[..., None]

    rim_col = np.array([0.08, 0.06, 0.055], dtype=np.float32)
    col = col * (1.0 - eyelid_rim[..., None] * 0.56) + rim_col * (eyelid_rim[..., None] * 0.56)

    lip_col = np.array([0.10, 0.07, 0.06], dtype=np.float32)
    col = col * (1.0 - mouth_m[..., None] * 0.80) + lip_col * (mouth_m[..., None] * 0.80)

    nose_col = np.array(spec["nose_rgb"], dtype=np.float32)
    nose_var = 0.94 + 0.08 * hash_noise_3d(x * 750.0, y * 750.0, z * 750.0, seed=149)
    col = col * (1.0 - nose_m[..., None]) + (nose_col * nose_var[..., None]) * nose_m[..., None]
    col = col * (1.0 - nostril_m[..., None] * 0.90) + (nose_col * 0.18) * (nostril_m[..., None] * 0.90)

    pad_col = np.array(spec["pad_rgb"], dtype=np.float32)
    col = col * (1.0 - pad_m[..., None]) + pad_col * pad_m[..., None]

    # Whisker UV corner patch
    H, W = ALBEDO_SIZE, ALBEDO_SIZE
    u0, u1 = int(WHISKER_UV_MIN[0] * W) - 4, min(W, int(WHISKER_UV_MAX[0] * W) + 4)
    v0, v1 = max(0, int(WHISKER_UV_MIN[1] * H) - 4), int(WHISKER_UV_MAX[1] * H) + 4
    col[v0:v1, u0:u1] = np.array(spec["whisker_rgb"], dtype=np.float32)

    print(f"[Coat Paint] Painted bit-exact 1024x1024 Agouti '{variant}' albedo in {time.time()-t0:.2f}s")
    return np.clip(col, 0.0, 1.0)


def paint_realistic_eye_texture(spec, size=EYE_TEX_SIZE):
    """
    Photorealistic 512x512 fibrous feline eye texture:
      - Rich luminous radial stroma fibers, trabeculae, crypts & warm inner collarette ring
      - Crisp dark limbal border
      - Razor-sharp vertical elliptical feline slit pupil (pointed tips!)
      - Soft natural upper-eyelid ambient shadow (wet cornea dome provides real specular glints!)
    """
    ys = np.linspace(-1.0, 1.0, size, dtype=np.float32)[:, None]
    xs = np.linspace(-1.0, 1.0, size, dtype=np.float32)[None, :]
    r = np.sqrt(xs * xs + ys * ys)
    ang = np.arctan2(ys, xs)

    sclera = np.array([0.05, 0.045, 0.04], dtype=np.float32)
    col = np.broadcast_to(sclera, (size, size, 3)).copy()

    iris_r = 0.94
    iris_mask = smoothstep(iris_r + 0.02, iris_r - 0.02, r)

    t_r = np.clip(r / iris_r, 0.0, 1.0)
    c_in = np.array(spec["eye_inner"], dtype=np.float32)
    c_mid = np.array(spec["eye_mid"], dtype=np.float32)
    c_out = np.array(spec["eye_outer"], dtype=np.float32)
    c_limb = np.array(spec["eye_limbal"], dtype=np.float32)

    wave = 0.05 * np.sin(ang * 13.0) + 0.03 * np.cos(ang * 23.0 + 1.1)
    tr_w = np.clip(t_r + wave, 0.0, 1.0)
    iris_col = np.where(
        tr_w[..., None] < 0.44,
        c_in * (1.0 - tr_w[..., None] / 0.44) + c_mid * (tr_w[..., None] / 0.44),
        c_mid * (1.0 - (tr_w[..., None] - 0.44) / 0.56) + c_out * ((tr_w[..., None] - 0.44) / 0.56),
    )

    ca, sa = np.cos(ang), np.sin(ang)
    fib1 = hash_noise_3d(ca * 20.0 + xs * 3.0, sa * 20.0 + ys * 3.0, r * 4.5, seed=201)
    fib2 = hash_noise_3d(ca * 46.0 + xs * 5.0, sa * 46.0 + ys * 5.0, r * 9.0, seed=219)
    fib3 = np.sin(ang * 64.0 + fib1 * 2.2) * 0.5 + 0.5
    crypts = smoothstep(-0.35, 0.55, fib1 * 0.65 + fib2 * 0.35)
    fiber_mod = 0.74 + 0.36 * crypts + 0.14 * fib3
    iris_col = iris_col * fiber_mod[..., None]

    flecks = smoothstep(0.45, 0.82, fib2) * smoothstep(0.18, 0.42, t_r) * smoothstep(0.84, 0.55, t_r)
    iris_col = np.clip(iris_col + 0.22 * flecks[..., None] * c_in, 0.0, 1.0)

    limbal = smoothstep(0.78, 0.96, t_r + 0.025 * fib1)
    iris_col = iris_col * (1.0 - limbal[..., None] * 0.92) + c_limb * (limbal[..., None] * 0.92)

    top_occ = smoothstep(0.30, 0.86, ys)
    iris_col = iris_col * (1.0 - 0.36 * top_occ[..., None])

    col = col * (1.0 - iris_mask[..., None]) + iris_col * iris_mask[..., None]

    # Sharp Vertical Elliptical Feline Slit Pupil (natural alert lighting dilation!)
    py_norm = np.clip(np.abs(ys) / 0.56, 0.0, 1.2)
    slit_half_w = 0.195 * np.sqrt(np.clip(1.0 - py_norm ** 1.65, 0.0, 1.0)) + 0.004
    pupil_edge = np.abs(xs) / np.maximum(slit_half_w, 1e-4)
    pupil_mask = smoothstep(1.06, 0.88, pupil_edge) * smoothstep(0.59, 0.53, np.abs(ys))

    pupil_col = np.array([0.008, 0.008, 0.010], dtype=np.float32)
    col = col * (1.0 - pupil_mask[..., None]) + pupil_col * pupil_mask[..., None]

    # Subtle internal corneal caustic bounce in lower iris
    refract_glow = np.exp(-(((xs - 0.14) / 0.30) ** 2 + ((ys + 0.24) / 0.24) ** 2)) * (1.0 - pupil_mask) * iris_mask
    col = np.clip(col + 0.14 * refract_glow[..., None] * (c_mid * 1.15 + 0.10), 0.0, 1.0)
    return np.clip(col, 0.0, 1.0)


def numpy_to_packed_image(name, rgb_data, colorspace="sRGB", as_jpeg=False, jpeg_quality=90):
    """
    Packs an HxWx3 float32 NumPy image with 100% BIT-EXACT encoding using float_buffer=True!
    (Workaround for Blender 5.3.1 float_buffer=False gamma bug where 0.5 saved as byte 64!)
    """
    h, w, _ = rgb_data.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb_data, 0.0, 1.0)

    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False, float_buffer=True)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(rgba.ravel())

    scene_is = bpy.context.scene.render.image_settings
    old_fmt, old_q, old_comp = scene_is.file_format, scene_is.quality, scene_is.compression
    old_mode, old_depth = scene_is.color_mode, scene_is.color_depth
    scene_is.color_mode = "RGB"
    scene_is.color_depth = "8"

    if as_jpeg:
        tmp_path = os.path.join(tempfile.gettempdir(), f"{name}.jpg")
        scene_is.file_format = "JPEG"
        scene_is.quality = jpeg_quality
        img.filepath_raw = tmp_path
        img.file_format = "JPEG"
        img.save()
    else:
        tmp_path = os.path.join(tempfile.gettempdir(), f"{name}.png")
        scene_is.file_format = "PNG"
        scene_is.compression = 100
        img.filepath_raw = tmp_path
        img.file_format = "PNG"
        img.save()

    scene_is.file_format, scene_is.quality, scene_is.compression = old_fmt, old_q, old_comp
    scene_is.color_mode, scene_is.color_depth = old_mode, old_depth
    bpy.data.images.remove(img)
    img = bpy.data.images.load(tmp_path)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    try:
        os.remove(tmp_path)
    except OSError:
        pass
    return img


def make_fur_pbr_material(name, albedo_img, normal_img, rough_img):
    """
    Pure clean standard glTF 2.0 pbrMetallicRoughness Fur material:
      - ZERO KHR_materials_sheen (prevents chalky white halo & heavy sheen shader in flutter_scene!)
      - ZERO KHR_materials_specular / custom IOR overrides (relies cleanly on 0.82-0.94 Roughness map!)
    """
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Metallic"].default_value = 0.0
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.0

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = albedo_img
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_rgh = nt.nodes.new("ShaderNodeTexImage")
    t_rgh.image = rough_img
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_rgh.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = normal_img
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.space = "TANGENT"
    nrm_node.inputs["Strength"].default_value = 0.48
    nt.links.new(t_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_eye_material(name, eye_img):
    """Clean standard glTF 2.0 pbrMetallicRoughness inner fibrous iris material."""
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.0

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = eye_img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_cornea_material(name):
    """
    Pure clean standard glTF 2.0 wet glossy cornea dome (roughness: 0.02, alpha: 0.04,
    black diffuse -> zero milky haze, crisp mirror specular highlight, ZERO sheen/specular extensions!).
    """
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.02
    bsdf.inputs["Alpha"].default_value = 0.04
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.0

    mat.blend_method = "BLEND"
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = True
    return mat


def create_all_variant_materials(pos_map, nrm_map, tan_map, bitan_map):
    flow_surf = compute_anatomical_fur_flow(pos_map, nrm_map)
    fur_fields = synthesize_directional_fur_fields(pos_map, flow_surf)
    masks = compute_shared_anatomical_masks(pos_map, nrm_map, fur_fields[0])

    nrm_rgb, rough_rgb = build_shared_normal_and_roughness_maps(pos_map, nrm_map, tan_map, bitan_map, flow_surf, masks)
    shared_nrm_img = numpy_to_packed_image("Tex_Shared_FurNormal", nrm_rgb, colorspace="Non-Color", as_jpeg=False)
    shared_rgh_img = numpy_to_packed_image("Tex_Shared_FurRough", rough_rgb, colorspace="Non-Color", as_jpeg=False)
    shared_cornea_mat = make_cornea_material("Mat_Shared_Cornea")

    all_mats = {}
    for var in ("tabby", "calico", "tuxedo", "blue"):
        spec = COAT_SPECS[var]
        albedo_rgb = paint_coat_albedo(var, pos_map, nrm_map, fur_fields, masks)
        alb_img = numpy_to_packed_image(f"Tex_{var}_FurBase", albedo_rgb, colorspace="sRGB", as_jpeg=True, jpeg_quality=90)
        eye_img = numpy_to_packed_image(f"Tex_{var}_Eye", paint_realistic_eye_texture(spec), colorspace="sRGB", as_jpeg=True, jpeg_quality=95)

        all_mats[var] = {
            "fur": make_fur_pbr_material(f"Mat_{var}_Fur", alb_img, shared_nrm_img, shared_rgh_img),
            "eye": make_eye_material(f"Mat_{var}_Eye", eye_img),
            "cornea": shared_cornea_mat,
        }
    return all_mats


# ---------------------------------------------------------------------------
# 4. 29-Bone Digitigrade Feline Skeleton & Smooth Anatomical Skinning
# ---------------------------------------------------------------------------
BONE_DEFS = [
    # (name, parent, head, tail)
    ("Root",        None,          (0.000,  0.000, 0.000), (0.000, -0.055, 0.000)),
    ("Pelvis",      "Root",        (0.000,  0.192, 0.232), (0.000,  0.118, 0.228)),
    ("Spine1",      "Pelvis",      (0.000,  0.118, 0.228), (0.000,  0.036, 0.220)),
    ("Spine2",      "Spine1",      (0.000,  0.036, 0.220), (0.000, -0.052, 0.218)),
    ("Chest",       "Spine2",      (0.000, -0.052, 0.218), (0.000, -0.130, 0.240)),
    ("Neck",        "Chest",       (0.000, -0.130, 0.240), (0.000, -0.210, 0.324)),
    ("Head",        "Neck",        (0.000, -0.210, 0.324), (0.000, -0.285, 0.340)),
    ("Ear_L",       "Head",        (0.028, -0.214, 0.368), (0.048, -0.220, 0.425)),
    ("Ear_R",       "Head",        (-0.028, -0.214, 0.368), (-0.048, -0.220, 0.425)),

    # 4-segment whip tail spanning ~0.34m arc
    ("Tail1",       "Pelvis",      (0.000,  0.242, 0.254), (0.000,  0.324, 0.238)),
    ("Tail2",       "Tail1",       (0.000,  0.324, 0.238), (0.000,  0.414, 0.246)),
    ("Tail3",       "Tail2",       (0.000,  0.414, 0.246), (0.000,  0.492, 0.288)),
    ("Tail4",       "Tail3",       (0.000,  0.492, 0.288), (0.000,  0.554, 0.354)),

    # Front Left Digitigrade Leg: Scapula -> Shoulder -> Elbow -> Wrist -> Compact Paw
    ("Shoulder_L",  "Chest",       (0.034, -0.120, 0.248), (0.043, -0.136, 0.208)),
    ("UpperLeg_FL", "Shoulder_L",  (0.043, -0.136, 0.208), (0.042, -0.114, 0.150)),
    ("LowerLeg_FL", "UpperLeg_FL", (0.042, -0.114, 0.150), (0.039, -0.134, 0.042)),
    ("Paw_FL",      "LowerLeg_FL", (0.039, -0.134, 0.042), (0.039, -0.168, 0.010)),

    # Front Right Digitigrade Leg
    ("Shoulder_R",  "Chest",       (-0.034, -0.120, 0.248), (-0.043, -0.136, 0.208)),
    ("UpperLeg_FR", "Shoulder_R",  (-0.043, -0.136, 0.208), (-0.042, -0.114, 0.150)),
    ("LowerLeg_FR", "UpperLeg_FR", (-0.042, -0.114, 0.150), (-0.039, -0.134, 0.042)),
    ("Paw_FR",      "LowerLeg_FR", (-0.039, -0.134, 0.042), (-0.039, -0.168, 0.010)),

    # Hind Left Digitigrade Leg: Hip -> Femur(Knee) -> Crus(Hock) -> Metatarsus+Paw
    ("Hip_L",       "Pelvis",      (0.030,  0.186, 0.238), (0.046,  0.184, 0.218)),
    ("UpperLeg_BL", "Hip_L",       (0.046,  0.184, 0.218), (0.045,  0.156, 0.152)),
    ("LowerLeg_BL", "UpperLeg_BL", (0.045,  0.156, 0.152), (0.043,  0.212, 0.088)),
    ("Paw_BL",      "LowerLeg_BL", (0.043,  0.212, 0.088), (0.042,  0.180, 0.012)),

    # Hind Right Digitigrade Leg
    ("Hip_R",       "Pelvis",      (-0.030,  0.186, 0.238), (-0.046,  0.184, 0.218)),
    ("UpperLeg_BR", "Hip_R",       (-0.046,  0.184, 0.218), (-0.045,  0.156, 0.152)),
    ("LowerLeg_BR", "UpperLeg_BR", (-0.045,  0.156, 0.152), (-0.043,  0.212, 0.088)),
    ("Paw_BR",      "LowerLeg_BR", (-0.043,  0.212, 0.088), (-0.042,  0.180, 0.012)),
]


def build_armature():
    arm_data = bpy.data.armatures.new("CatArmature")
    arm_obj = bpy.data.objects.new("CatArmature", arm_data)
    bpy.context.collection.objects.link(arm_obj)

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    ebones = {}
    for name, parent, head, tail in BONE_DEFS:
        eb = arm_data.edit_bones.new(name)
        eb.head = Vector(head)
        eb.tail = Vector(tail)
        if parent is not None:
            eb.parent = ebones[parent]
            eb.use_connect = False
        bdir = (eb.tail - eb.head).normalized()
        world_x = Vector((1.0, 0.0, 0.0))
        if abs(bdir.dot(world_x)) < 0.90:
            target_z = world_x.cross(bdir).normalized()
            eb.align_roll(target_z)
        else:
            eb.align_roll(Vector((0.0, 0.0, 1.0)))
        ebones[name] = eb

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    return arm_obj


def pt_seg_dist(p, a, b):
    ab = b - a
    denom = ab.dot(ab)
    if denom < 1e-10:
        return (p - a).length, 0.0
    t = max(0.0, min(1.0, (p - a).dot(ab) / denom))
    proj = a + ab * t
    return (p - proj).length, t


def assign_anatomical_weights(body_obj, parts_dict, arm_obj):
    bone_segs = {name: (Vector(head), Vector(tail)) for name, _, head, tail in BONE_DEFS}
    for name, _, _, _ in BONE_DEFS:
        body_obj.vertex_groups.new(name=name)

    mesh = body_obj.data
    n_verts = len(mesh.vertices)
    adj = [[] for _ in range(n_verts)]
    for e in mesh.edges:
        a, b = e.vertices
        adj[a].append(b)
        adj[b].append(a)

    spine_bones = ["Pelvis", "Spine1", "Spine2", "Chest", "Neck", "Head"]
    tail_bones = ["Tail1", "Tail2", "Tail3", "Tail4"]
    fl_bones = ["Shoulder_L", "UpperLeg_FL", "LowerLeg_FL", "Paw_FL"]
    fr_bones = ["Shoulder_R", "UpperLeg_FR", "LowerLeg_FR", "Paw_FR"]
    bl_bones = ["Hip_L", "UpperLeg_BL", "LowerLeg_BL", "Paw_BL"]
    br_bones = ["Hip_R", "UpperLeg_BR", "LowerLeg_BR", "Paw_BR"]

    raw_weights = []
    zone_tags = []

    for v in mesh.vertices:
        p = v.co
        w = {}

        # 1. Triangular Ears (strictly above skull roof Z > 0.368)
        d_el, t_el = pt_seg_dist(p, *bone_segs["Ear_L"])
        d_er, t_er = pt_seg_dist(p, *bone_segs["Ear_R"])
        if p.z > 0.370 and p.x > 0.016 and d_el < 0.034 and t_el > 0.02:
            ear_w = max(0.0, min(1.0, (t_el - 0.04) / 0.34))
            w["Ear_L"] = ear_w
            w["Head"] = 1.0 - ear_w
            zone_tags.append("ear_l")
            raw_weights.append(w)
            continue
        if p.z > 0.370 and p.x < -0.016 and d_er < 0.034 and t_er > 0.02:
            ear_w = max(0.0, min(1.0, (t_er - 0.04) / 0.34))
            w["Ear_R"] = ear_w
            w["Head"] = 1.0 - ear_w
            zone_tags.append("ear_r")
            raw_weights.append(w)
            continue

        # 2. Slender Whip Tail (behind rump Y > 0.244)
        tail_dists = [(bn, *pt_seg_dist(p, *bone_segs[bn])) for bn in tail_bones]
        min_td = min(d for _, d, _ in tail_dists)
        if p.y > 0.244 and p.z > 0.192 and min_td < 0.042:
            for bn, d, _ in tail_dists:
                w[bn] = math.exp(-((d / 0.034) ** 2))
            if p.y < 0.278:
                w["Pelvis"] = max(0.0, (0.278 - p.y) / 0.034) * 1.15
            zone_tags.append("tail")
            raw_weights.append(w)
            continue

        # 3. Rigid Front Face & Cranium strictly ahead of neck junction (p.y < -0.236) ->
        #    keeps eyes/eyelids/nose/whiskers 100% rigid while letting the entire neck-to-skull blend smoothly!
        if p.y < -0.236 and p.z > 0.295:
            w["Head"] = 1.0
            zone_tags.append("head")
            raw_weights.append(w)
            continue

        # 4. Lower Digitigrade Legs (below torso belly line Z < 0.160)
        if p.z < 0.160 and p.y < 0.255:
            if p.y < 0.010:
                leg_list = fl_bones if p.x >= 0 else fr_bones
                tag = "fl" if p.x >= 0 else "fr"
                anchor = "Chest"
            else:
                leg_list = bl_bones if p.x >= 0 else br_bones
                tag = "bl" if p.x >= 0 else "br"
                anchor = "Pelvis"

            for bn in leg_list:
                d, _ = pt_seg_dist(p, *bone_segs[bn])
                sigma = 0.022 if ("Paw" in bn or "Lower" in bn) else 0.036
                w[bn] = math.exp(-((d / sigma) ** 2))
            if p.z > 0.130 and abs(p.x) < 0.034:
                tb = (p.z - 0.130) / 0.030
                w[anchor] = w.get(anchor, 0.0) + tb * 0.95
            zone_tags.append(tag)
            raw_weights.append(w)
            continue

        # 5. Neck & Torso Spine + Smooth Shoulder / Thigh Muscular Integration
        for bn in spine_bones:
            d, _ = pt_seg_dist(p, *bone_segs[bn])
            sigma = 0.056 if bn in ("Neck", "Head") else 0.074
            w[bn] = math.exp(-((d / sigma) ** 2))

        if p.z < 0.242:
            if p.y < -0.050 and abs(p.x) > 0.028:
                s_bn = "Shoulder_L" if p.x >= 0 else "Shoulder_R"
                u_bn = "UpperLeg_FL" if p.x >= 0 else "UpperLeg_FR"
                ds, _ = pt_seg_dist(p, *bone_segs[s_bn])
                du, _ = pt_seg_dist(p, *bone_segs[u_bn])
                w[s_bn] = math.exp(-((ds / 0.044) ** 2)) * 1.15
                w[u_bn] = math.exp(-((du / 0.040) ** 2)) * 1.40
            elif p.y > 0.075 and abs(p.x) > 0.028:
                h_bn = "Hip_L" if p.x >= 0 else "Hip_R"
                u_bn = "UpperLeg_BL" if p.x >= 0 else "UpperLeg_BR"
                dh, _ = pt_seg_dist(p, *bone_segs[h_bn])
                du, _ = pt_seg_dist(p, *bone_segs[u_bn])
                w[h_bn] = math.exp(-((dh / 0.048) ** 2)) * 1.15
                w[u_bn] = math.exp(-((du / 0.046) ** 2)) * 1.45

        zone_tags.append("torso")
        raw_weights.append(w)

    def norm_top4(wd):
        items = sorted(wd.items(), key=lambda kv: kv[1], reverse=True)[:4]
        tot = sum(v for _, v in items)
        if tot <= 1e-8:
            return {"Pelvis": 1.0}
        return {k: v / tot for k, v in items if v / tot > 1e-4}

    weights = [norm_top4(w) for w in raw_weights]

    for _ in range(5):
        nxt = []
        for i in range(n_verts):
            if zone_tags[i] == "head":
                nxt.append(weights[i])
                continue
            acc = {k: val * 1.65 for k, val in weights[i].items()}
            for nb in adj[i]:
                if zone_tags[nb] in ("ear_l", "ear_r") and zone_tags[i] != zone_tags[nb]:
                    continue
                for k, val in weights[nb].items():
                    acc[k] = acc.get(k, 0.0) + val * 0.35
            nxt.append(norm_top4(acc))
        weights = nxt

    for i, wd in enumerate(weights):
        for bn, val in wd.items():
            body_obj.vertex_groups[bn].add([i], val, "REPLACE")

    for obj in parts_dict.values():
        v_ids = [v.index for v in obj.data.vertices]
        vg = obj.vertex_groups.new(name="Head")
        vg.add(v_ids, 1.0, "REPLACE")

    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    for key in ("whiskers", "eyes", "cornea"):
        parts_dict[key].select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.join()
    body_obj.name = "Cat"

    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    for v in body_obj.data.vertices:
        assert 1 <= len(v.groups) <= 4, f"Vertex {v.index} has {len(v.groups)} weights!"
        s = sum(g.weight for g in v.groups)
        assert abs(s - 1.0) < 1e-3, f"Vertex {v.index} weight sum {s} != 1.0"

    body_obj.parent = arm_obj
    mod = body_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True
    return body_obj


# ---------------------------------------------------------------------------
# 5. Lifelike Feline Animation Engine (14 Seamless 30fps Grounded Loops)
# ---------------------------------------------------------------------------
def clear_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def set_rot(arm_obj, bname, rx=0.0, ry=0.0, rz=0.0):
    pb = arm_obj.pose.bones[bname]
    pb.rotation_euler = (deg(rx), deg(ry), deg(rz))


def set_pelvis_world_offset(arm_obj, dx=0.0, dy=0.0, dz=0.0):
    pb = arm_obj.pose.bones["Pelvis"]
    inv_m = pb.bone.matrix_local.to_3x3().inverted()
    pb.location = inv_m @ Vector((dx, dy, dz))


def eval_min_z(cat_obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = cat_obj.evaluated_get(dg)
    me = ev.to_mesh()
    mat = ev.matrix_world
    min_z = min((mat @ v.co).z for v in me.vertices)
    ev.to_mesh_clear()
    return min_z


def pose_for_clip(arm_obj, clip_name, phase):
    clear_pose(arm_obj)
    w = 2.0 * math.pi * phase
    s1, c1 = math.sin(w), math.cos(w)
    s2, c2 = math.sin(2.0 * w), math.cos(2.0 * w)
    ground_clearance = 0.0

    if clip_name == "Idle":
        br = s1
        set_rot(arm_obj, "Spine1", rx=1.2 * br)
        set_rot(arm_obj, "Spine2", rx=-1.8 * br)
        set_rot(arm_obj, "Chest", rx=-2.0 * br)
        set_rot(arm_obj, "Neck", rx=2.0 * br, rz=3.8 * math.sin(w - 0.5))
        set_rot(arm_obj, "Head", rx=1.6 * math.sin(w - 0.8), ry=2.0 * c1, rz=4.8 * math.sin(w - 0.35))
        flick = max(0.0, math.sin(w * 2.0 - 0.9)) ** 6
        set_rot(arm_obj, "Ear_L", rx=8.0 * flick, ry=-10.0 * flick, rz=7.0 * flick)
        set_rot(arm_obj, "Ear_R", rx=2.0 * s1, rz=-3.0 * c1)
        set_rot(arm_obj, "Tail1", rx=3.0 * s1, ry=6.0 * s1)
        set_rot(arm_obj, "Tail2", rx=4.0 * math.sin(w - 0.6), ry=11.0 * math.sin(w - 0.7))
        set_rot(arm_obj, "Tail3", rx=6.0 * math.sin(w - 1.2), ry=16.0 * math.sin(w - 1.4))
        set_rot(arm_obj, "Tail4", rx=7.0 * math.sin(w - 1.8), ry=18.0 * math.sin(w - 2.1))
        set_pelvis_world_offset(arm_obj, dz=0.0015 * br)

    elif clip_name == "Walk":
        def front_leg(side, ph):
            a = 2.0 * math.pi * ph
            sw = math.sin(a)
            lift = max(0.0, math.cos(a))
            set_rot(arm_obj, f"Shoulder_{side}", rx=7.0 * sw)
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=-20.0 * sw - 8.0 * lift)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=26.0 * lift + 8.0 * max(0.0, sw))
            set_rot(arm_obj, f"Paw_F{side}", rx=-20.0 * lift + 14.0 * sw)

        def hind_leg(side, ph):
            a = 2.0 * math.pi * ph
            sw = math.sin(a)
            lift = max(0.0, math.cos(a))
            set_rot(arm_obj, f"Hip_{side}", rx=5.0 * sw)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-22.0 * sw - 12.0 * lift)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=28.0 * lift + 10.0 * sw)
            set_rot(arm_obj, f"Paw_B{side}", rx=-22.0 * lift - 6.0 * sw)

        hind_leg("L", phase)
        front_leg("L", (phase + 0.22) % 1.0)
        hind_leg("R", (phase + 0.50) % 1.0)
        front_leg("R", (phase + 0.72) % 1.0)

        set_rot(arm_obj, "Pelvis", rx=2.5 * c2, ry=4.0 * s1, rz=5.0 * s1)
        set_rot(arm_obj, "Spine1", rx=-2.0 * c2, rz=-5.5 * s1)
        set_rot(arm_obj, "Spine2", rx=-2.0 * c2, rz=-4.5 * s1)
        set_rot(arm_obj, "Chest", rx=2.5 * c2, ry=-3.5 * s1, rz=4.5 * s1)
        set_rot(arm_obj, "Neck", rx=-2.5 * c2, rz=-3.5 * s1)
        set_rot(arm_obj, "Head", rx=1.8 * c2, rz=-2.5 * s1)

        set_rot(arm_obj, "Tail1", rx=32.0 + 4.0 * c2, ry=10.0 * s1)
        set_rot(arm_obj, "Tail2", rx=18.0, ry=13.0 * math.sin(w - 0.7))
        set_rot(arm_obj, "Tail3", rx=8.0, ry=15.0 * math.sin(w - 1.4))
        set_rot(arm_obj, "Tail4", rx=-6.0, ry=13.0 * math.sin(w - 2.0))
        ground_clearance = 0.002 * (1.0 - c2)

    elif clip_name == "Run":
        ext = s1
        set_rot(arm_obj, "Pelvis", rx=-14.0 * ext)
        set_rot(arm_obj, "Spine1", rx=-15.0 * ext)
        set_rot(arm_obj, "Spine2", rx=-12.0 * ext)
        set_rot(arm_obj, "Chest", rx=14.0 * ext)
        set_rot(arm_obj, "Neck", rx=12.0 * ext)
        set_rot(arm_obj, "Head", rx=-8.0 * ext)
        set_rot(arm_obj, "Ear_L", rx=-12.0, ry=-8.0)
        set_rot(arm_obj, "Ear_R", rx=-12.0, ry=8.0)

        for side, off in (("L", 0.0), ("R", 0.11)):
            a = 2.0 * math.pi * ((phase + off) % 1.0)
            sw = math.sin(a)
            lf = max(0.0, math.cos(a))
            set_rot(arm_obj, f"Shoulder_{side}", rx=-12.0 * sw)
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=-40.0 * sw - 14.0 * lf)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=48.0 * lf + 14.0 * max(0.0, sw))
            set_rot(arm_obj, f"Paw_F{side}", rx=-28.0 * lf + 16.0 * sw)

        for side, off in (("L", 0.48), ("R", 0.59)):
            a = 2.0 * math.pi * ((phase + off) % 1.0)
            sw = math.sin(a)
            lf = max(0.0, math.cos(a))
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-42.0 * sw - 16.0 * lf)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=44.0 * lf + 14.0 * sw)
            set_rot(arm_obj, f"Paw_B{side}", rx=-34.0 * lf - 12.0 * sw)

        set_rot(arm_obj, "Tail1", rx=6.0 + 10.0 * c1)
        set_rot(arm_obj, "Tail2", rx=-8.0 + 10.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=-14.0 + 10.0 * math.sin(w - 1.2))
        set_rot(arm_obj, "Tail4", rx=-12.0 + 8.0 * math.sin(w - 1.8))
        ground_clearance = 0.042 * max(0.0, c1)

    elif clip_name == "Sit":
        # Regal coiled domestic feline sitting posture:
        # Both front paws AND folded hind hocks/rump AND horizontal curled tail rest 100% flush on Z = 0.000!
        br = s1
        set_rot(arm_obj, "Pelvis", rx=-26.0)
        set_rot(arm_obj, "Spine1", rx=-14.0 - 1.2 * br)
        set_rot(arm_obj, "Spine2", rx=-6.0 - 0.8 * br)
        set_rot(arm_obj, "Chest", rx=16.0 + 0.8 * br)
        set_rot(arm_obj, "Neck", rx=20.0 + 1.2 * br, rz=4.0 * math.sin(w - 0.5))
        set_rot(arm_obj, "Head", rx=12.0 + 1.2 * c1, ry=2.5 * s1, rz=5.0 * math.sin(w - 0.3))
        set_rot(arm_obj, "Ear_L", rx=4.0 * max(0.0, s2) ** 4)
        set_rot(arm_obj, "Ear_R", rx=2.0 * s1)

        # Slender straight front legs planted cleanly on exact Z = 0.000 alongside folded hind paws!
        for side, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Shoulder_{side}", rx=12.0, rz=-4.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=18.0, ry=-3.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=-2.0)
            set_rot(arm_obj, f"Paw_F{side}", rx=10.0)

        # Folded hind legs: thigh forward, crus tucked tight, hock & hind paw flat on Z = 0.000!
        for side, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{side}", rx=-8.0, ry=8.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-46.0, ry=8.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=82.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-76.0)

        # Tail stays smoothly horizontal along floor curving neatly around right paws!
        set_rot(arm_obj, "Tail1", rx=16.0, ry=6.0, rz=-34.0 + 3.0 * s1)
        set_rot(arm_obj, "Tail2", rx=6.0, ry=4.0, rz=-36.0 + 5.0 * math.sin(w - 0.7))
        set_rot(arm_obj, "Tail3", rx=-6.0, ry=0.0, rz=-34.0 + 6.0 * math.sin(w - 1.4))
        set_rot(arm_obj, "Tail4", rx=-10.0, ry=0.0, rz=-26.0 + 5.0 * math.sin(w - 2.0))

    elif clip_name == "Sleep":
        # Tightly curled cozy feline donut resting 100% FLUSH on Z = 0.000 (ZERO front-chest hover!):
        # Spine stays strictly horizontal; front & hind limbs fold tightly flush into the belly/flank plane;
        # head rests low on tucked cheek; whip tail coils snugly around floor level!
        br = s1
        set_rot(arm_obj, "Pelvis", rx=0.0, ry=-4.0, rz=14.0)
        set_rot(arm_obj, "Spine1", rx=0.0 + 1.0 * br, ry=-2.0, rz=40.0)
        set_rot(arm_obj, "Spine2", rx=0.0 + 1.4 * br, ry=-2.0, rz=42.0)
        set_rot(arm_obj, "Chest", rx=0.0 + 1.0 * br, ry=-2.0, rz=38.0)
        set_rot(arm_obj, "Neck", rx=28.0, ry=8.0, rz=30.0)
        set_rot(arm_obj, "Head", rx=18.0 + 1.0 * br, ry=20.0, rz=22.0)
        set_rot(arm_obj, "Ear_L", rx=-10.0, ry=8.0)
        set_rot(arm_obj, "Ear_R", rx=-10.0, ry=-8.0)

        # Front limbs tucked high & flat horizontally against the lower chest/ribs so chest & elbows sit 100% flush on floor!
        set_rot(arm_obj, "Shoulder_L", rx=-22.0, ry=-26.0)
        set_rot(arm_obj, "UpperLeg_FL", rx=-26.0, ry=-28.0)
        set_rot(arm_obj, "LowerLeg_FL", rx=150.0, ry=-14.0)
        set_rot(arm_obj, "Paw_FL", rx=-62.0)

        set_rot(arm_obj, "Shoulder_R", rx=-22.0, ry=26.0)
        set_rot(arm_obj, "UpperLeg_FR", rx=-26.0, ry=28.0)
        set_rot(arm_obj, "LowerLeg_FR", rx=150.0, ry=14.0)
        set_rot(arm_obj, "Paw_FR", rx=-62.0)

        # Hind legs folded tight & flat horizontally against flank (flush on Z = 0.000!)
        for side, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{side}", rx=-16.0, ry=30.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-82.0, ry=22.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=122.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-76.0)

        # Whip tail coiled snugly at floor level wrapping around curled body!
        set_rot(arm_obj, "Tail1", rx=-14.0, ry=-4.0, rz=42.0)
        set_rot(arm_obj, "Tail2", rx=-8.0, ry=-2.0, rz=48.0)
        set_rot(arm_obj, "Tail3", rx=-10.0, ry=0.0, rz=48.0 + 2.0 * br)
        set_rot(arm_obj, "Tail4", rx=-12.0, ry=0.0, rz=42.0 + 2.5 * br)
        # Drop 1.2cm so soft belly/chest fluff nestles snugly flush into Z = 0.000 with zero visual gap!
        ground_clearance = -0.010

    elif clip_name == "Eat":
        nibble = math.sin(2.0 * w)
        chew = math.sin(4.0 * w)
        set_rot(arm_obj, "Pelvis", rx=-6.0)
        set_rot(arm_obj, "Spine1", rx=6.0)
        set_rot(arm_obj, "Spine2", rx=9.0)
        set_rot(arm_obj, "Chest", rx=12.0 + 1.5 * nibble)
        set_rot(arm_obj, "Neck", rx=26.0 + 4.5 * nibble)
        set_rot(arm_obj, "Head", rx=12.0 + 5.5 * nibble + 2.0 * chew)
        set_rot(arm_obj, "Ear_L", rx=3.5 * nibble)
        set_rot(arm_obj, "Ear_R", rx=3.5 * nibble)

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=-24.0)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=36.0)
            set_rot(arm_obj, f"Paw_F{side}", rx=-20.0)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-22.0)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=34.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-24.0)

        set_rot(arm_obj, "Tail1", rx=14.0, ry=14.0 * s1)
        set_rot(arm_obj, "Tail2", rx=6.0, ry=16.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=2.0, ry=16.0 * math.sin(w - 1.3))
        set_rot(arm_obj, "Tail4", rx=-6.0, ry=12.0 * math.sin(w - 1.9))

    elif clip_name == "Drink":
        lap = math.sin(3.0 * w)
        set_rot(arm_obj, "Pelvis", rx=-5.0)
        set_rot(arm_obj, "Spine1", rx=5.0)
        set_rot(arm_obj, "Spine2", rx=8.0)
        set_rot(arm_obj, "Chest", rx=10.0 + 1.4 * lap)
        set_rot(arm_obj, "Neck", rx=24.0 + 3.2 * lap)
        set_rot(arm_obj, "Head", rx=14.0 + 4.5 * lap)

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=-20.0)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=30.0)
            set_rot(arm_obj, f"Paw_F{side}", rx=-16.0)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-18.0)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=28.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-18.0)

        set_rot(arm_obj, "Tail1", rx=8.0, ry=9.0 * s1)
        set_rot(arm_obj, "Tail2", rx=2.0, ry=11.0 * math.sin(w - 0.7))
        set_rot(arm_obj, "Tail3", rx=-2.0, ry=11.0 * math.sin(w - 1.4))
        set_rot(arm_obj, "Tail4", rx=-6.0, ry=9.0 * math.sin(w - 2.0))

    elif clip_name == "Play":
        bat_l = max(0.0, s1)
        bat_r = max(0.0, -s1)
        bounce = max(0.0, math.sin(2.0 * w))
        set_rot(arm_obj, "Pelvis", rx=-16.0 + 5.0 * bounce)
        set_rot(arm_obj, "Spine1", rx=-5.0, rz=8.0 * s1)
        set_rot(arm_obj, "Spine2", rx=-4.0, rz=9.0 * s1)
        set_rot(arm_obj, "Chest", rx=6.0, rz=9.0 * s1)
        set_rot(arm_obj, "Neck", rx=12.0, rz=-6.0 * s1)
        set_rot(arm_obj, "Head", rx=6.0 - 5.0 * bounce, ry=7.0 * s1, rz=-9.0 * s1)
        set_rot(arm_obj, "Ear_L", rx=8.0)
        set_rot(arm_obj, "Ear_R", rx=8.0)

        set_rot(arm_obj, "Shoulder_L", rx=-16.0 * bat_l, rz=-10.0 * bat_l)
        set_rot(arm_obj, "UpperLeg_FL", rx=-12.0 - 50.0 * bat_l, ry=-12.0 * bat_l)
        set_rot(arm_obj, "LowerLeg_FL", rx=26.0 + 22.0 * bat_l)
        set_rot(arm_obj, "Paw_FL", rx=-16.0 + 26.0 * bat_l)

        set_rot(arm_obj, "Shoulder_R", rx=-16.0 * bat_r, rz=10.0 * bat_r)
        set_rot(arm_obj, "UpperLeg_FR", rx=-12.0 - 50.0 * bat_r, ry=12.0 * bat_r)
        set_rot(arm_obj, "LowerLeg_FR", rx=26.0 + 22.0 * bat_r)
        set_rot(arm_obj, "Paw_FR", rx=-16.0 + 26.0 * bat_r)

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-38.0 + 10.0 * bounce)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=58.0 - 14.0 * bounce)
            set_rot(arm_obj, f"Paw_B{side}", rx=-40.0 + 10.0 * bounce)

        set_rot(arm_obj, "Tail1", rx=26.0, ry=26.0 * s1)
        set_rot(arm_obj, "Tail2", rx=14.0, ry=30.0 * math.sin(w - 0.5))
        set_rot(arm_obj, "Tail3", rx=8.0, ry=32.0 * math.sin(w - 1.0))
        set_rot(arm_obj, "Tail4", rx=4.0, ry=26.0 * math.sin(w - 1.5))
        ground_clearance = 0.014 * bounce

    elif clip_name == "Scratch":
        rake_l = math.sin(2.0 * w)
        rake_r = math.sin(2.0 * w + math.pi)
        set_rot(arm_obj, "Pelvis", rx=-22.0)
        set_rot(arm_obj, "Spine1", rx=-14.0, ry=3.0 * rake_l)
        set_rot(arm_obj, "Spine2", rx=-10.0, rz=4.0 * rake_l)
        set_rot(arm_obj, "Chest", rx=2.0, rz=5.0 * rake_l)
        set_rot(arm_obj, "Neck", rx=18.0)
        set_rot(arm_obj, "Head", rx=16.0 - 3.0 * c2)

        set_rot(arm_obj, "Shoulder_L", rx=-14.0 - 12.0 * rake_l)
        set_rot(arm_obj, "UpperLeg_FL", rx=-52.0 - 20.0 * rake_l)
        set_rot(arm_obj, "LowerLeg_FL", rx=20.0 + 22.0 * max(0.0, -rake_l))
        set_rot(arm_obj, "Paw_FL", rx=18.0 - 18.0 * rake_l)

        set_rot(arm_obj, "Shoulder_R", rx=-14.0 - 12.0 * rake_r)
        set_rot(arm_obj, "UpperLeg_FR", rx=-52.0 - 20.0 * rake_r)
        set_rot(arm_obj, "LowerLeg_FR", rx=20.0 + 22.0 * max(0.0, -rake_r))
        set_rot(arm_obj, "Paw_FR", rx=18.0 - 18.0 * rake_r)

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-12.0)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=26.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-8.0)

        set_rot(arm_obj, "Tail1", rx=6.0, ry=10.0 * s1)
        set_rot(arm_obj, "Tail2", rx=-4.0, ry=12.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=4.0, ry=12.0 * math.sin(w - 1.2))
        set_rot(arm_obj, "Tail4", rx=8.0, ry=10.0 * math.sin(w - 1.8))

    elif clip_name == "Stretch":
        env = (0.5 * (1.0 - math.cos(w))) ** 0.72
        set_rot(arm_obj, "Pelvis", rx=24.0 * env)
        set_rot(arm_obj, "Spine1", rx=16.0 * env)
        set_rot(arm_obj, "Spine2", rx=-16.0 * env)
        set_rot(arm_obj, "Chest", rx=-22.0 * env)
        set_rot(arm_obj, "Neck", rx=-16.0 * env)
        set_rot(arm_obj, "Head", rx=14.0 * env)

        for side in ("L", "R"):
            set_rot(arm_obj, f"Shoulder_{side}", rx=-24.0 * env)
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=-52.0 * env)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=10.0 * env)
            set_rot(arm_obj, f"Paw_F{side}", rx=28.0 * env)

            set_rot(arm_obj, f"UpperLeg_B{side}", rx=14.0 * env)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=-14.0 * env)
            set_rot(arm_obj, f"Paw_B{side}", rx=-10.0 * env)

        set_rot(arm_obj, "Tail1", rx=42.0 * env, ry=7.0 * s1)
        set_rot(arm_obj, "Tail2", rx=22.0 * env)
        set_rot(arm_obj, "Tail3", rx=12.0 * env)
        set_rot(arm_obj, "Tail4", rx=6.0 * env)

    elif clip_name == "Dig":
        # Authentic rapid alternating front-paw litter scraping with hind paws firmly planted on Z = 0.000!
        dig_l = math.sin(2.0 * w)
        dig_r = math.sin(2.0 * w + math.pi)
        set_rot(arm_obj, "Pelvis", rx=-2.0)
        set_rot(arm_obj, "Spine1", rx=4.0)
        set_rot(arm_obj, "Spine2", rx=6.0, rz=4.0 * dig_l)
        set_rot(arm_obj, "Chest", rx=6.0)
        set_rot(arm_obj, "Neck", rx=34.0)
        set_rot(arm_obj, "Head", rx=24.0 + 3.0 * s2)

        set_rot(arm_obj, "UpperLeg_FL", rx=-24.0 + 28.0 * dig_l)
        set_rot(arm_obj, "LowerLeg_FL", rx=34.0 + 28.0 * max(0.0, dig_l))
        set_rot(arm_obj, "Paw_FL", rx=-22.0 + 24.0 * dig_l)

        set_rot(arm_obj, "UpperLeg_FR", rx=-24.0 + 28.0 * dig_r)
        set_rot(arm_obj, "LowerLeg_FR", rx=34.0 + 28.0 * max(0.0, dig_r))
        set_rot(arm_obj, "Paw_FR", rx=-22.0 + 24.0 * dig_r)

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-8.0)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=12.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-6.0)

        set_rot(arm_obj, "Tail1", rx=22.0, ry=9.0 * s1)
        set_rot(arm_obj, "Tail2", rx=10.0, ry=11.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=4.0)
        set_rot(arm_obj, "Tail4", rx=-4.0)

    elif clip_name == "Pee":
        br = s1
        set_rot(arm_obj, "Pelvis", rx=-22.0)
        set_rot(arm_obj, "Spine1", rx=-4.0 + 1.0 * br)
        set_rot(arm_obj, "Spine2", rx=2.0)
        set_rot(arm_obj, "Chest", rx=12.0 - 1.0 * br)
        set_rot(arm_obj, "Neck", rx=12.0)
        set_rot(arm_obj, "Head", rx=8.0 + 1.4 * br, rz=2.8 * math.sin(w - 0.5))

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=8.0)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=-4.0)
            set_rot(arm_obj, f"Paw_F{side}", rx=6.0)

        for side, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{side}", rx=-6.0, ry=6.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-42.0, ry=6.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=66.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-52.0)

        set_rot(arm_obj, "Tail1", rx=16.0 + 2.0 * br)
        set_rot(arm_obj, "Tail2", rx=2.0)
        set_rot(arm_obj, "Tail3", rx=-6.0 + 2.0 * br)
        set_rot(arm_obj, "Tail4", rx=-10.0 + 2.5 * br)

    elif clip_name == "Poop":
        # Authentic feline arched-back defecation crouch with ALL 4 PAWS planted squarely on Z = 0.000!
        # Pelvis tilts down (-22) while Spine1+Spine2 arch strongly UPWARD (+16/+16) and Chest balances (-24)!
        pulse = 0.5 * (1.0 - c1)
        set_rot(arm_obj, "Pelvis", rx=-22.0 - 2.0 * pulse)
        set_rot(arm_obj, "Spine1", rx=16.0 + 2.5 * pulse)
        set_rot(arm_obj, "Spine2", rx=18.0 + 2.5 * pulse)
        set_rot(arm_obj, "Chest", rx=-22.0 - 1.5 * pulse)
        set_rot(arm_obj, "Neck", rx=10.0)
        set_rot(arm_obj, "Head", rx=6.0 + 1.5 * pulse)
        set_rot(arm_obj, "Ear_L", rx=-8.0 - 3.5 * pulse, ry=-8.0)
        set_rot(arm_obj, "Ear_R", rx=-8.0 - 3.5 * pulse, ry=8.0)

        # Front legs slightly braced & flexed so front paws match exact Z=0 level of crouched hind paws!
        for side, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"UpperLeg_F{side}", rx=-10.0, ry=-4.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_F{side}", rx=24.0)
            set_rot(arm_obj, f"Paw_F{side}", rx=-12.0)

        # Hind legs crouched solidly with paws planted wide & 100% flat on Z = 0.000!
        for side, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{side}", rx=-4.0, ry=10.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-18.0, ry=8.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=32.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-20.0)

        set_rot(arm_obj, "Tail1", rx=42.0 + 3.5 * pulse)
        set_rot(arm_obj, "Tail2", rx=18.0 + 2.5 * pulse)
        set_rot(arm_obj, "Tail3", rx=10.0 + 2.0 * pulse)
        set_rot(arm_obj, "Tail4", rx=4.0)

    elif clip_name == "Bury":
        sw = s1
        lift = max(0.0, c1)
        set_rot(arm_obj, "Pelvis", rx=-2.0, rz=-4.0 * sw)
        set_rot(arm_obj, "Spine1", rx=4.0, rz=-5.0 * sw)
        set_rot(arm_obj, "Spine2", rx=6.0, rz=-6.0 * sw)
        set_rot(arm_obj, "Chest", rx=6.0, rz=-8.0 * sw)
        set_rot(arm_obj, "Neck", rx=32.0, rz=8.0 * sw)
        set_rot(arm_obj, "Head", rx=22.0, rz=10.0 * sw)

        set_rot(arm_obj, "UpperLeg_FL", rx=-10.0)
        set_rot(arm_obj, "LowerLeg_FL", rx=14.0)
        set_rot(arm_obj, "Paw_FL", rx=-10.0)

        set_rot(arm_obj, "Shoulder_R", rx=-14.0 * sw, rz=14.0 * sw)
        set_rot(arm_obj, "UpperLeg_FR", rx=-34.0 + 34.0 * sw - 14.0 * lift, ry=24.0 * sw)
        set_rot(arm_obj, "LowerLeg_FR", rx=30.0 + 24.0 * lift)
        set_rot(arm_obj, "Paw_FR", rx=-18.0 + 22.0 * sw)

        for side in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{side}", rx=-8.0)
            set_rot(arm_obj, f"LowerLeg_B{side}", rx=12.0)
            set_rot(arm_obj, f"Paw_B{side}", rx=-6.0)

        set_rot(arm_obj, "Tail1", rx=18.0, ry=-12.0 * sw)
        set_rot(arm_obj, "Tail2", rx=8.0, ry=-14.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=4.0)
        set_rot(arm_obj, "Tail4", rx=-4.0)

    return ground_clearance


def build_all_animations(arm_obj, cat_obj):
    t0 = time.time()
    arm_obj.animation_data_create()
    while arm_obj.animation_data.nla_tracks:
        arm_obj.animation_data.nla_tracks.remove(arm_obj.animation_data.nla_tracks[0])

    all_bones = [pb for pb in arm_obj.pose.bones if pb.name != "Root"]
    pelvis_pb = arm_obj.pose.bones["Pelvis"]

    for clip_name, cycle_frames in ANIMATION_SPECS:
        act = bpy.data.actions.new(name=clip_name)
        arm_obj.animation_data.action = act

        sample_frames = list(range(1, cycle_frames + 1, 2))
        if sample_frames[-1] != cycle_frames + 1:
            sample_frames.append(cycle_frames + 1)

        frame_poses = []
        active_bones = set()
        for f in sample_frames:
            phase = 0.0 if f == cycle_frames + 1 else (f - 1) / float(cycle_frames)
            clearance = pose_for_clip(arm_obj, clip_name, phase)

            bpy.context.view_layer.update()
            min_z = eval_min_z(cat_obj)
            set_pelvis_world_offset(arm_obj, dz=clearance - min_z)

            rot_snap = {}
            for pb in all_bones:
                re = tuple(pb.rotation_euler)
                rot_snap[pb.name] = re
                if abs(re[0]) > 1e-4 or abs(re[1]) > 1e-4 or abs(re[2]) > 1e-4:
                    active_bones.add(pb.name)
            frame_poses.append((f, tuple(pelvis_pb.location), rot_snap))

        for f, pel_loc, rot_snap in frame_poses:
            pelvis_pb.location = pel_loc
            pelvis_pb.keyframe_insert(data_path="location", frame=f)
            for bname in active_bones:
                pb = arm_obj.pose.bones[bname]
                pb.rotation_euler = rot_snap[bname]
                pb.keyframe_insert(data_path="rotation_euler", frame=f)

        track = arm_obj.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 1, act)
        strip.name = clip_name
        arm_obj.animation_data.action = None

    clear_pose(arm_obj)
    bpy.context.view_layer.update()
    print(f"[Anim] Built {len(ANIMATION_SPECS)} grounded 30fps NLA animations in {time.time()-t0:.2f}s")


# ---------------------------------------------------------------------------
# 6. Export & Strict GLB Audit
# ---------------------------------------------------------------------------
def apply_variant_materials(cat_obj, mats):
    role_map = {"_Fur": "fur", "_Eye": "eye", "_Cornea": "cornea"}
    mesh = cat_obj.data
    for idx, existing in enumerate(mesh.materials):
        if existing is None:
            continue
        for suffix, key in role_map.items():
            if existing.name.endswith(suffix):
                mesh.materials[idx] = mats[key]
                break


def export_and_verify_glb(arm_obj, cat_obj, variant):
    os.makedirs(MODELS_DIR, exist_ok=True)
    out_path = os.path.join(MODELS_DIR, COAT_SPECS[variant]["filename"])

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    cat_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj

    arm_obj.animation_data.action = None
    clear_pose(arm_obj)
    bpy.context.view_layer.update()

    bpy.ops.export_scene.gltf(
        filepath=out_path,
        use_selection=True,
        export_format="GLB",
        export_yup=True,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_bake_animation=True,
        export_frame_step=2,
        export_optimize_animation_size=True,
        export_skins=True,
        export_image_format="AUTO",
    )

    file_size = os.path.getsize(out_path)
    with open(out_path, "rb") as f:
        magic, version, total_len = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF" and version == 2, f"Invalid GLB header in {out_path}"
        chunk_len, chunk_type = struct.unpack("<II", f.read(8))
        assert chunk_type == 0x4E4F534A, "First GLB chunk is not JSON!"
        gj = json.loads(f.read(chunk_len).decode("utf-8"))

    anim_names = [a["name"] for a in gj.get("animations", [])]
    expected_names = [nm for nm, _ in ANIMATION_SPECS]
    missing = [nm for nm in expected_names if nm not in anim_names]
    assert not missing, f"Missing animations in {out_path}: {missing} (found: {anim_names})"

    skin_count = len(gj.get("skins", []))
    joint_count = len(gj["skins"][0]["joints"]) if skin_count else 0
    mat_list = gj.get("materials", [])
    mat_count = len(mat_list)
    exts_used = gj.get("extensionsUsed", [])
    assert "KHR_materials_sheen" not in exts_used, f"Forbidden KHR_materials_sheen found in {out_path}: {exts_used}"
    assert "KHR_materials_specular" not in exts_used, f"Unexpected KHR_materials_specular in {out_path}: {exts_used}"
    for mj in mat_list:
        m_exts = mj.get("extensions", {})
        assert "KHR_materials_sheen" not in m_exts, f"Material {mj.get('name')} still has KHR_materials_sheen!"
        assert "KHR_materials_specular" not in m_exts, f"Material {mj.get('name')} still has KHR_materials_specular!"

    tri_count = 0
    accessors = gj.get("accessors", [])
    for mesh_j in gj.get("meshes", []):
        for prim in mesh_j.get("primitives", []):
            if "indices" in prim:
                tri_count += accessors[prim["indices"]]["count"] // 3

    bvs = gj.get("bufferViews", [])
    img_info = [
        f"{im.get('name', '?')}({im.get('mimeType', '?')}, {bvs[im['bufferView']]['byteLength']//1024}KB)"
        for im in gj.get("images", [])
    ]

    mb = file_size / (1024.0 * 1024.0)
    print(
        f"[GLB VERIFIED] {os.path.basename(out_path)} | size={mb:.2f} MB ({file_size:,} B) | "
        f"tris={tri_count:,} | mats={mat_count} | exts={exts_used} | joints={joint_count} | anims={len(anim_names)} | "
        f"imgs={img_info}"
    )
    assert skin_count == 1, f"Expected 1 skin, got {skin_count}"
    assert tri_count < 9500, f"Triangle count {tri_count} exceeds 9,500 budget!"
    assert file_size < 1_363_148, f"GLB exceeds 1.3 MB budget: {mb:.2f} MB!"
    return {
        "path": out_path,
        "size_bytes": file_size,
        "tris": tri_count,
        "mats": mat_count,
        "joints": joint_count,
        "anims": anim_names,
    }


# ---------------------------------------------------------------------------
# 7. Dramatic *Stray*-Style EEVEE Multi-Panel QA Renderer (#1B2028 Backdrop)
# ---------------------------------------------------------------------------
def setup_dramatic_studio(res_x, res_y):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = (
        "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    )
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    # Moody dark slate backdrop (#1B2028)
    world = bpy.data.worlds.new("StrayStudioWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*srgb_tuple_to_linear((0x1B / 255.0, 0x20 / 255.0, 0x28 / 255.0)), 1.0)
    bg.inputs["Strength"].default_value = 0.28

    # Moody matte dark slate floor matching #1B2028 (low specular so floor stays rich dark slate!)
    bpy.ops.mesh.primitive_plane_add(size=14.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "StudioFloor"
    mat_f = bpy.data.materials.new("Mat_DarkFloor")
    if mat_f.node_tree is None:
        mat_f.use_nodes = True
    bsdf_f = mat_f.node_tree.nodes.get("Principled BSDF")
    bsdf_f.inputs["Base Color"].default_value = (*srgb_tuple_to_linear((0.068, 0.082, 0.106)), 1.0)
    bsdf_f.inputs["Roughness"].default_value = 0.90
    if "Specular IOR Level" in bsdf_f.inputs:
        bsdf_f.inputs["Specular IOR Level"].default_value = 0.12
    floor.data.materials.append(mat_f)

    def add_area_light(name, loc, target, energy, size, color):
        ld = bpy.data.lights.new(name=name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = srgb_tuple_to_linear(color)
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = Vector(loc)
        lo.rotation_euler = (Vector(target) - lo.location).to_track_quat("-Z", "Y").to_euler()
        return lo

    # Cinematic *Stray* Dramatic Lighting: Warm Golden-Hour Key + Subtle Cool Fill + Crisp Cool Rim!
    add_area_light("KeyLight", (1.65, -2.15, 1.45), (0.0, 0.0, 0.24), 165.0, 0.78, (1.00, 0.85, 0.64))
    add_area_light("FillLight", (-2.10, -1.70, 1.25), (0.0, 0.0, 0.23), 26.0, 1.80, (0.62, 0.78, 1.00))
    add_area_light("RimLight", (-0.65, 2.25, 1.30), (0.0, 0.0, 0.25), 175.0, 1.10, (0.70, 0.88, 1.00))
    add_area_light("RimLight2", (1.85, 1.55, 1.05), (0.0, 0.0, 0.25), 75.0, 0.95, (1.00, 0.86, 0.68))

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    return cam_o


def cleanup_studio():
    for nm in ("StudioFloor", "KeyLight", "FillLight", "RimLight", "RimLight2", "StudioCam"):
        if nm in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[nm], do_unlink=True)


def aim_camera(cam_obj, loc, target, lens=60.0):
    cam_obj.data.lens = lens
    cam_obj.location = Vector(loc)
    cam_obj.rotation_euler = (Vector(target) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()


def render_panel_to_array(cam_obj, loc, target, lens, w, h):
    scene = bpy.context.scene
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    aim_camera(cam_obj, loc, target, lens=lens)

    tmp_png = os.path.join(tempfile.gettempdir(), "_pana_panel.png")
    scene.render.filepath = tmp_png
    bpy.ops.render.render(write_still=True)

    img = bpy.data.images.load(tmp_png)
    img.colorspace_settings.name = "Non-Color"  # Read exact already-AgX-encoded sRGB bytes 1:1!
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    try:
        os.remove(tmp_png)
    except OSError:
        pass
    return arr.reshape((h, w, 4))[::-1, :, :3].copy()


def save_composite_png(rgb_top_down, out_path):
    """Saves bit-exact composite PNG using float_buffer=True so zero gamma shift occurs!"""
    h, w, _ = rgb_top_down.shape
    bottom_up = rgb_top_down[::-1, :, :]
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(bottom_up, 0.0, 1.0)
    img = bpy.data.images.new(name="_CompositeOut", width=w, height=h, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba.ravel())
    scene_is = bpy.context.scene.render.image_settings
    old_fmt, old_mode, old_depth = scene_is.file_format, scene_is.color_mode, scene_is.color_depth
    scene_is.file_format = "PNG"
    scene_is.color_mode = "RGB"
    scene_is.color_depth = "8"
    img.filepath_raw = out_path
    img.file_format = "PNG"
    img.save()
    scene_is.file_format, scene_is.color_mode, scene_is.color_depth = old_fmt, old_mode, old_depth
    bpy.data.images.remove(img)


def duplicate_cat_instance(arm_obj, cat_obj, suffix, mats=None):
    new_arm = arm_obj.copy()
    new_arm.data = arm_obj.data.copy()
    new_arm.name = f"Arm_{suffix}"
    new_arm.hide_render = False
    new_arm.hide_viewport = False
    new_arm.animation_data_clear()
    bpy.context.collection.objects.link(new_arm)

    new_cat = cat_obj.copy()
    new_cat.data = cat_obj.data.copy()
    new_cat.name = f"Cat_{suffix}"
    new_cat.hide_render = False
    new_cat.hide_viewport = False
    new_cat.parent = new_arm
    for m in new_cat.modifiers:
        if m.type == "ARMATURE":
            m.object = new_arm
    bpy.context.collection.objects.link(new_cat)
    if mats is not None:
        apply_variant_materials(new_cat, mats)
    return new_arm, new_cat


def render_turnaround_sheet(arm_obj, cat_obj, all_mats):
    """
    Renders crisp 4-panel 1920x1080 EEVEE QA showcase (cats_turnaround.png):
      - Top-Left:     Full Face & Eye Macro Portrait (Tabby — ears to chin, both eyes, nose & whiskers!)
      - Top-Right:    Full Exact Side Profile (Tabby — nose to tail tip, all 4 paws flush on Z=0!)
      - Bottom-Left:  Hero 3/4 Full-Body View (Tabby — golden key + cool rim lighting!)
      - Bottom-Right: All 4 Coats Lineup (Tabby, Calico, Tuxedo, Blue — 100% framed with margin!)
    """
    os.makedirs(PREVIEWS_DIR, exist_ok=True)
    pw, ph = 960, 540
    cam = setup_dramatic_studio(pw, ph)

    arm_obj.hide_render = True
    cat_obj.hide_render = True

    # Clean NLA-free hero Tabby instance for Panels 1, 2, 3
    h_arm, h_cat = duplicate_cat_instance(arm_obj, cat_obj, "hero_tabby", all_mats["tabby"])
    clear_pose(h_arm)
    bpy.context.view_layer.update()

    # Panel 1: Crisp Macro 3/4 Face Portrait (100% of head from ear tips to chin!)
    p_face = render_panel_to_array(cam, (0.16, -0.66, 0.36), (0.0, -0.255, 0.345), lens=72.0, w=pw, h=ph)

    # Panel 2: Full Exact Side Profile (nose Y=-0.294 to tail tip Y=+0.554, Z=0..0.43 fully framed!)
    p_side = render_panel_to_array(cam, (1.68, 0.13, 0.24), (0.0, 0.13, 0.21), lens=55.0, w=pw, h=ph)

    # Panel 3: Hero 3/4 Full-Body Portrait with subtle alert Idle pose
    pose_for_clip(h_arm, "Idle", 0.10)
    bpy.context.view_layer.update()
    p_hero = render_panel_to_array(cam, (0.98, -1.04, 0.42), (0.0, 0.08, 0.21), lens=54.0, w=pw, h=ph)

    bpy.data.objects.remove(h_arm, do_unlink=True)
    bpy.data.objects.remove(h_cat, do_unlink=True)

    # Panel 4: All 4 Coats Lineup (generous framing so all 4 cats fit 100% cleanly!)
    staged = []
    lineup = [
        ("tabby",  (-0.66, -0.02, 0.0),  30.0),
        ("calico", (-0.22,  0.04, 0.0),  16.0),
        ("tuxedo", ( 0.22,  0.04, 0.0), -16.0),
        ("blue",   ( 0.66, -0.02, 0.0), -30.0),
    ]
    for var, loc, yaw_d in lineup:
        a, c = duplicate_cat_instance(arm_obj, cat_obj, f"lineup_{var}", all_mats[var])
        a.location = Vector(loc)
        a.rotation_euler = (0.0, 0.0, deg(yaw_d))
        pose_for_clip(a, "Idle", 0.08)
        staged.extend([a, c])
    bpy.context.view_layer.update()
    p_all4 = render_panel_to_array(cam, (0.0, -2.35, 0.66), (0.0, 0.08, 0.21), lens=44.0, w=pw, h=ph)

    for o in staged:
        bpy.data.objects.remove(o, do_unlink=True)
    cleanup_studio()
    arm_obj.hide_render = False
    cat_obj.hide_render = False

    sheet = np.full((ph * 2, pw * 2, 3), 0.14, dtype=np.float32)
    sheet[0:ph, 0:pw] = p_face
    sheet[0:ph, pw:pw * 2] = p_side
    sheet[ph:ph * 2, 0:pw] = p_hero
    sheet[ph:ph * 2, pw:pw * 2] = p_all4
    sheet[ph - 1 : ph + 1, :, :] = 0.26
    sheet[:, pw - 1 : pw + 1, :] = 0.26

    out_png = os.path.join(PREVIEWS_DIR, "cats_turnaround.png")
    save_composite_png(sheet, out_png)
    print(f"[Preview] Rendered {out_png}")


def render_poses_sheet(arm_obj, cat_obj, all_mats):
    """
    Renders crisp 2x4 (8-panel) 1920x1080 EEVEE Animation Pose QA Sheet (cats_poses.png):
      Top row:    Walk, Sit, Sleep, Stretch
      Bottom row: Dig,  Pee, Poop,  Bury
    Uses a clean NLA-free duplicate instance so every single manual pose renders accurately!
    """
    os.makedirs(PREVIEWS_DIR, exist_ok=True)
    pw, ph = 480, 540
    cam = setup_dramatic_studio(pw, ph)

    arm_obj.hide_render = True
    cat_obj.hide_render = True

    p_arm, p_cat = duplicate_cat_instance(arm_obj, cat_obj, "pose_stage", all_mats["tabby"])

    # (clip_name, phase, variant, cam_loc, cam_target, lens) — generous framing for every pose!
    panels = [
        ("Walk",    0.18, "tabby",  (1.18, -0.78, 0.44), (0.0, 0.10, 0.20), 46.0),
        ("Sit",     0.20, "calico", (0.86, -0.96, 0.42), (0.0, 0.04, 0.20), 48.0),
        ("Sleep",   0.25, "tuxedo", (-0.98, -0.62, 0.62), (-0.12, 0.02, 0.09), 46.0),
        ("Stretch", 0.50, "blue",   (1.28, -0.64, 0.40), (0.0, 0.08, 0.19), 46.0),

        ("Dig",     0.25, "calico", (1.06, -0.88, 0.42), (0.0, 0.04, 0.19), 46.0),
        ("Pee",     0.50, "blue",   (1.22, -0.50, 0.38), (0.0, 0.10, 0.18), 46.0),
        ("Poop",    0.50, "tuxedo", (1.22, -0.48, 0.38), (0.0, 0.10, 0.19), 46.0),
        ("Bury",    0.25, "tabby",  (1.02, -0.92, 0.42), (0.0, 0.04, 0.19), 46.0),
    ]

    sheet = np.full((ph * 2, pw * 4, 3), 0.14, dtype=np.float32)
    for idx, (clip_name, phase, var, cloc, ctgt, lens) in enumerate(panels):
        apply_variant_materials(p_cat, all_mats[var])
        clearance = pose_for_clip(p_arm, clip_name, phase)
        bpy.context.view_layer.update()
        min_z = eval_min_z(p_cat)
        set_pelvis_world_offset(p_arm, dz=clearance - min_z)
        bpy.context.view_layer.update()
        # Diagnostic check: verify front & hind paw bone tails + tail tip Z!
        p_fl = (p_arm.matrix_world @ p_arm.pose.bones["Paw_FL"].tail).z
        p_bl = (p_arm.matrix_world @ p_arm.pose.bones["Paw_BL"].tail).z
        p_tl = (p_arm.matrix_world @ p_arm.pose.bones["Tail4"].tail).z
        print(f"[Pose Check] {clip_name:<8} | Paw_FL.z={p_fl:.3f} | Paw_BL.z={p_bl:.3f} | Tail4.z={p_tl:.3f}")

        img_arr = render_panel_to_array(cam, cloc, ctgt, lens, pw, ph)
        row, col = divmod(idx, 4)
        sheet[row * ph : (row + 1) * ph, col * pw : (col + 1) * pw] = img_arr

    sheet[ph - 1 : ph + 1, :, :] = 0.26
    for c_i in (1, 2, 3):
        sheet[:, c_i * pw - 1 : c_i * pw + 1, :] = 0.26

    bpy.data.objects.remove(p_arm, do_unlink=True)
    bpy.data.objects.remove(p_cat, do_unlink=True)
    cleanup_studio()
    arm_obj.hide_render = False
    cat_obj.hide_render = False

    out_png = os.path.join(PREVIEWS_DIR, "cats_poses.png")
    save_composite_png(sheet, out_png)
    print(f"[Preview] Rendered {out_png}")


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    t_start = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    previews_only = "--previews-only" in argv

    print("=== Building Photorealistic Stray-Inspired Pana 3D Cats (Blender 5.3.1 — Final Polish) ===")
    reset_scene()

    body_obj = build_sculpted_body()
    bbox = [body_obj.matrix_world @ Vector(c) for c in body_obj.bound_box]
    xs, ys, zs = [p.x for p in bbox], [p.y for p in bbox], [p.z for p in bbox]
    print(
        f"[Mesh] Body sculpted: {len(body_obj.data.polygons)} quads | "
        f"X=[{min(xs):.3f}, {max(xs):.3f}] ({max(xs)-min(xs):.3f}m) | "
        f"Y=[{min(ys):.3f}, {max(ys):.3f}] ({max(ys)-min(ys):.3f}m) | "
        f"Z=[{min(zs):.3f}, {max(zs):.3f}] ({max(zs)-min(zs):.3f}m)"
    )

    pos_map, nrm_map, tan_map, bitan_map, _ = rasterize_mesh_to_uv_maps(body_obj, size=ALBEDO_SIZE)
    all_mats = create_all_variant_materials(pos_map, nrm_map, tan_map, bitan_map)

    eyes_obj, cornea_obj = build_eyes_and_cornea()
    whiskers_obj = build_realistic_whiskers()

    for obj, mkey in (
        (body_obj, "fur"),
        (whiskers_obj, "fur"),
        (eyes_obj, "eye"),
        (cornea_obj, "cornea"),
    ):
        obj.data.materials.clear()
        obj.data.materials.append(all_mats["tabby"][mkey])

    arm_obj = build_armature()
    cat_obj = assign_anatomical_weights(
        body_obj,
        {"whiskers": whiskers_obj, "eyes": eyes_obj, "cornea": cornea_obj},
        arm_obj,
    )

    build_all_animations(arm_obj, cat_obj)

    if not previews_only:
        for var in ("tabby", "calico", "tuxedo", "blue"):
            apply_variant_materials(cat_obj, all_mats[var])
            export_and_verify_glb(arm_obj, cat_obj, var)

    render_turnaround_sheet(arm_obj, cat_obj, all_mats)
    render_poses_sheet(arm_obj, cat_obj, all_mats)

    print(f"=== COMPLETE in {time.time()-t_start:.1f}s ===")


if __name__ == "__main__":
    main()
