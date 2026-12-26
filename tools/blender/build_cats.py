"""
Pana Hero 3D Cats Generator (Blender 5.3.1)
===========================================
Deterministically sculpts, retopologizes, UV-unwraps, 3D-paints (1024x1024 NumPy),
rigs (29-bone feline skeleton), animates (14 seamless 30fps clips), exports 4
glTF 2.0 (.glb) hero cats, verifies GLB payloads, and renders EEVEE studio QA sheets.

Run:
  C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_cats.py
"""

import json
import math
import os
import struct
import sys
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
TEX_SIZE = 1024
EYE_TEX_SIZE = 256
COLLAR_TEX_SIZE = 128

# Exact 14 required animation clips: (name, cycle_frames)
# Keyframed on [1 .. cycle_frames + 1] with exact wrap frame(N+1) == frame(1).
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
        "label": "Golden Tabby",
        "eye_top": (0.58, 0.31, 0.04),
        "eye_mid": (0.86, 0.56, 0.12),
        "eye_bot": (0.98, 0.80, 0.28),
        "nose_rgb": (0.88, 0.50, 0.48),
        "collar_rgb": (0.74, 0.08, 0.09),
        "collar_accent": (0.95, 0.78, 0.30),
        "whisker_rgb": (0.96, 0.93, 0.87),
    },
    "calico": {
        "filename": "cat_calico.glb",
        "label": "Cream Calico",
        "eye_top": (0.34, 0.44, 0.14),
        "eye_mid": (0.64, 0.68, 0.24),
        "eye_bot": (0.92, 0.78, 0.32),
        "nose_rgb": (0.91, 0.55, 0.54),
        "collar_rgb": (0.86, 0.24, 0.20),
        "collar_accent": (0.96, 0.82, 0.40),
        "whisker_rgb": (0.97, 0.95, 0.91),
    },
    "tuxedo": {
        "filename": "cat_tuxedo.glb",
        "label": "Velvet Tuxedo",
        "eye_top": (0.12, 0.46, 0.28),
        "eye_mid": (0.24, 0.70, 0.42),
        "eye_bot": (0.54, 0.90, 0.58),
        "nose_rgb": (0.90, 0.53, 0.56),
        "collar_rgb": (0.76, 0.08, 0.09),
        "collar_accent": (0.95, 0.78, 0.30),
        "whisker_rgb": (0.97, 0.96, 0.94),
    },
    "blue": {
        "filename": "cat_blue.glb",
        "label": "British Blue",
        "eye_top": (0.56, 0.23, 0.05),
        "eye_mid": (0.82, 0.45, 0.12),
        "eye_bot": (0.96, 0.68, 0.24),
        "nose_rgb": (0.55, 0.42, 0.45),
        "collar_rgb": (0.50, 0.05, 0.11),
        "collar_accent": (0.94, 0.76, 0.30),
        "whisker_rgb": (0.92, 0.93, 0.95),
    },
}

# Anatomical landmarks (Blender Z-up, Cat facing -Y, paws flush on Z=0.0)
EYE_POS_L = Vector((0.049, -0.223, 0.391))
EYE_POS_R = Vector((-0.049, -0.223, 0.391))
EYE_RADIUS = 0.0280
NOSE_POS = Vector((0.0, -0.264, 0.361))

EAR_BASE_L = Vector((0.068, -0.156, 0.455))
EAR_TIP_L = Vector((0.098, -0.160, 0.542))
EAR_BASE_R = Vector((-0.068, -0.156, 0.455))
EAR_TIP_R = Vector((-0.098, -0.160, 0.542))

TAIL_POINTS = [
    (Vector((0.0, 0.205, 0.248)), 0.035),
    (Vector((0.0, 0.252, 0.282)), 0.031),
    (Vector((0.0, 0.295, 0.326)), 0.028),
    (Vector((0.0, 0.326, 0.380)), 0.026),
    (Vector((0.0, 0.336, 0.436)), 0.025),
    (Vector((0.0, 0.314, 0.484)), 0.023),
]

# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = 60


def srgb_to_linear(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb_tuple_to_linear(rgb):
    return tuple(
        float(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        for v in rgb
    )


def add_ellipsoid_to_bm(bm, center, radii, rot_euler=(0.0, 0.0, 0.0), segs=24, rings=16):
    mat = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0))
    )
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0, matrix=mat)


def add_lofted_tube_to_bm(bm, stations, segs=24, cap_start=True, cap_end=True):
    """
    stations: list of (Vector center, rx, rz_or_ry, rot_mat_or_None)
    Builds a smooth organic loft along a 3D spine with optional rounded hemispherical end caps.
    Each station is (Vector center, float r_side, float r_up, float pitch_override_or_None).
    """
    n = len(stations)
    rings = []
    # Compute smooth tangents along centerline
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

    for i, (ctr, rx, r_perp, _) in enumerate(stations):
        t = tangents[i]
        # Build local frame: side = X-ish, up = perpendicular to t and side
        ref_x = Vector((1.0, 0.0, 0.0))
        if abs(t.dot(ref_x)) > 0.92:
            ref_x = Vector((0.0, 1.0, 0.0))
        up = ref_x.cross(t).normalized()
        side = t.cross(up).normalized()
        # Keep side pointing toward +X when possible
        if side.x < 0:
            side = -side
            up = -up

        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            ca, sa = math.cos(ang), math.sin(ang)
            pt = ctr + side * (ca * rx) + up * (sa * r_perp)
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    # Connect rings
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))

    # Rounded hemispherical caps
    if cap_start:
        c0, rx0, rp0, _ = stations[0]
        t0 = tangents[0]
        r_cap = 0.5 * (rx0 + rp0)
        mid_ring = []
        for v in rings[0]:
            off = v.co - c0
            mid_ring.append(bm.verts.new(c0 + off * 0.72 - t0 * (r_cap * 0.55)))
        tip = bm.verts.new(c0 - t0 * (r_cap * 0.92))
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[0][kn], rings[0][k], mid_ring[k], mid_ring[kn]))
            bm.faces.new((mid_ring[kn], mid_ring[k], tip))

    if cap_end:
        ce, rxe, rpe, _ = stations[-1]
        te = tangents[-1]
        r_cap = 0.5 * (rxe + rpe)
        mid_ring = []
        for v in rings[-1]:
            off = v.co - ce
            mid_ring.append(bm.verts.new(ce + off * 0.72 + te * (r_cap * 0.55)))
        tip = bm.verts.new(ce + te * (r_cap * 0.92))
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[-1][k], rings[-1][kn], mid_ring[kn], mid_ring[k]))
            bm.faces.new((mid_ring[k], mid_ring[kn], tip))


def create_mesh_object(name, bm):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def make_ear_mesh(side_sign):
    """Builds a softly curved, plush triangular feline ear with slightly rounded tip."""
    bm = bmesh.new()
    # Build ear as lofted elliptical-triangular stations from skull base to rounded tip
    base = Vector((0.064 * side_sign, -0.156, 0.448))
    tip = Vector((0.098 * side_sign, -0.160, 0.543))
    ear_axis = (tip - base).normalized()
    # Outward-side vector and front vector
    out_v = Vector((0.88 * side_sign, -0.20, -0.25)).normalized()
    fwd_v = ear_axis.cross(out_v).normalized()
    if fwd_v.y > 0:
        fwd_v = -fwd_v
    out_v = fwd_v.cross(ear_axis).normalized()
    if out_v.x * side_sign < 0:
        out_v = -out_v

    segs = 20
    levels = [
        (0.00, 0.044, 0.032, 0.000),
        (0.20, 0.041, 0.027, 0.003),
        (0.42, 0.035, 0.022, 0.005),
        (0.64, 0.027, 0.017, 0.005),
        (0.83, 0.018, 0.012, 0.003),
        (0.95, 0.010, 0.008, 0.000),
    ]
    rings = []
    length = (tip - base).length
    for frac, w, d, back_bow in levels:
        ctr = base + ear_axis * (frac * length) - fwd_v * back_bow
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            ca, sa = math.cos(ang), math.sin(ang)
            # Slightly flatter in front, fuller convex back
            depth_scale = d * (0.78 if sa > 0 else 1.15)
            pt = ctr + out_v * (ca * w) + fwd_v * (sa * depth_scale)
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(len(rings) - 1):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][kn], rings[i + 1][kn], rings[i + 1][k]))

    # Cap base and rounded tip
    b_ctr = bm.verts.new(base - ear_axis * 0.014)
    t_ctr = bm.verts.new(tip + ear_axis * 0.004)
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((rings[0][kn], rings[0][k], b_ctr))
        bm.faces.new((rings[-1][k], rings[-1][kn], t_ctr))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_object(f"_tmp_ear_{'L' if side_sign > 0 else 'R'}", bm)


def make_paw_assembly(bm, center_xy, is_front, side_sign):
    """Sculpts a plush feline paw resting flat at Z=0 with 3 cute subtle toe puffs."""
    cx, cy = center_xy
    # Main paw pad cushion
    pw = 0.032 if is_front else 0.033
    pl = 0.042 if is_front else 0.046
    ph = 0.026 if is_front else 0.027
    add_ellipsoid_to_bm(bm, (cx, cy, 0.023), (pw, pl, ph), segs=20, rings=14)
    # 3 adorable rounded toe puffs toward -Y
    toe_offsets = [
        (-0.016 * side_sign, -0.026, 0.018, 0.0145),
        (0.000, -0.032, 0.018, 0.0155),
        (0.016 * side_sign, -0.025, 0.018, 0.0145),
    ]
    for dx, dy, tz, tr in toe_offsets:
        add_ellipsoid_to_bm(bm, (cx + dx, cy + dy, tz), (tr, tr * 1.15, tr * 0.92), segs=14, rings=10)


def build_sculpted_body():
    """
    Constructs a seamless, studio-grade stylized feline body:
    1. Organic multi-part sculptural shapes (torso, chest ruff, haunches, neck,
       plump skull, chubby cheek puffs, :3 whisker pads, brow cushions, chin,
       curved ears, feline front & hind legs with plush 3-toe paws, curved plush tail).
    2. Boolean subtractions for recessed eye sockets & concave inner ear bowls!
    3. High-res Voxel Remesh + Corrective Smooth + Symmetric QuadriFlow Remesh (~4,200 quads).
    4. Exact floor grounding so all 4 paws sit flush on Z = 0.000!
    """
    bm = bmesh.new()

    # --- 1. Seamless Torso (Fluffy Chest -> Ribcage -> Waist -> Rounded Haunches) ---
    torso_stations = [
        (Vector((0.0, -0.145, 0.210)), 0.072, 0.068, None),  # Front chest ruff
        (Vector((0.0, -0.105, 0.214)), 0.104, 0.095, None),  # Chest / shoulders
        (Vector((0.0, -0.035, 0.218)), 0.118, 0.105, None),  # Mid ribcage (top ~0.323, width ~0.236)
        (Vector((0.0,  0.045, 0.220)), 0.114, 0.102, None),  # Soft lumbar waist
        (Vector((0.0,  0.125, 0.216)), 0.122, 0.104, None),  # Rounded haunches / pelvis
        (Vector((0.0,  0.188, 0.210)), 0.096, 0.088, None),  # Rump taper
    ]
    add_lofted_tube_to_bm(bm, torso_stations, segs=28)

    # Extra cozy chest fluff & upper back shoulder saddle
    add_ellipsoid_to_bm(bm, (0.0, -0.128, 0.228), (0.092, 0.072, 0.078))
    add_ellipsoid_to_bm(bm, (0.0, -0.070, 0.268), (0.090, 0.090, 0.062))  # Shoulder hump ~0.33m
    add_ellipsoid_to_bm(bm, (0.0,  0.155, 0.222), (0.108, 0.084, 0.090))  # Plush rump

    # --- 2. Smooth Neck Bridge ---
    neck_stations = [
        (Vector((0.0, -0.105, 0.255)), 0.086, 0.082, None),
        (Vector((0.0, -0.132, 0.296)), 0.076, 0.074, None),
        (Vector((0.0, -0.152, 0.342)), 0.078, 0.074, None),
    ]
    add_lofted_tube_to_bm(bm, neck_stations, segs=24)

    # --- 3. Adorable Plump Feline Head ---
    # Main rounded cranium (~0.236m wide across cheeks, ~0.205m tall)
    add_ellipsoid_to_bm(bm, (0.0, -0.162, 0.392), (0.114, 0.098, 0.096), segs=28, rings=20)
    # Forehead / brow dome (slightly gentler forehead slope)
    add_ellipsoid_to_bm(bm, (0.0, -0.182, 0.415), (0.092, 0.076, 0.072), segs=24, rings=16)

    # Chubby cozy cheeks (key to Pana sprite silhouette — softly blended, not lumpy!)
    for s in (1.0, -1.0):
        add_ellipsoid_to_bm(
            bm,
            (0.060 * s, -0.184, 0.354),
            (0.058, 0.056, 0.046),
            rot_euler=(0.0, 0.0, 0.14 * s),
        )
        # Soft upper eyelid brow cushion (frames eye socket warmly & gently hoods upper 12% of eye)
        add_ellipsoid_to_bm(
            bm,
            (0.049 * s, -0.224, 0.417),
            (0.032, 0.024, 0.018),
            rot_euler=(0.18, 0.0, -0.20 * s),
        )
        # Puffy ":3" whisker pads!
        add_ellipsoid_to_bm(
            bm,
            (0.024 * s, -0.242, 0.350),
            (0.030, 0.030, 0.023),
            rot_euler=(0.0, 0.0, -0.14 * s),
        )

    # Gentle nose bridge & cute soft chin
    add_ellipsoid_to_bm(bm, (0.0, -0.235, 0.376), (0.028, 0.032, 0.028))
    add_ellipsoid_to_bm(bm, (0.0, -0.232, 0.324), (0.030, 0.028, 0.020))

    # --- 4. Four Anatomically Styled Plush Legs + Paws ---
    for s in (1.0, -1.0):
        # Front leg (shoulder -> elbow back -> wrist forward -> plush paw at Z=0)
        fl_stations = [
            (Vector((0.072 * s, -0.096, 0.212)), 0.048, 0.052, None),
            (Vector((0.068 * s, -0.082, 0.162)), 0.039, 0.042, None),
            (Vector((0.065 * s, -0.078, 0.122)), 0.035, 0.036, None),
            (Vector((0.063 * s, -0.092, 0.074)), 0.031, 0.031, None),
            (Vector((0.062 * s, -0.104, 0.036)), 0.028, 0.029, None),
        ]
        add_lofted_tube_to_bm(bm, fl_stations, segs=20)
        make_paw_assembly(bm, (0.062 * s, -0.114), is_front=True, side_sign=s)

        # Back leg (plump thigh -> forward knee -> feline hock back -> ankle -> plush paw)
        add_ellipsoid_to_bm(
            bm,
            (0.082 * s, 0.132, 0.195),
            (0.056, 0.068, 0.068),
            rot_euler=(0.15, 0.0, 0.0),
        )
        bl_stations = [
            (Vector((0.078 * s, 0.126, 0.185)), 0.050, 0.056, None),
            (Vector((0.074 * s, 0.108, 0.134)), 0.042, 0.046, None),
            (Vector((0.070 * s, 0.146, 0.084)), 0.032, 0.035, None),
            (Vector((0.068 * s, 0.138, 0.042)), 0.028, 0.030, None),
        ]
        add_lofted_tube_to_bm(bm, bl_stations, segs=20)
        make_paw_assembly(bm, (0.068 * s, 0.122), is_front=False, side_sign=s)

    # --- 5. Plush S-Curved Tail ---
    tail_stations = [(pt, rad, rad, None) for pt, rad in TAIL_POINTS]
    add_lofted_tube_to_bm(bm, tail_stations, segs=20)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    body_obj = create_mesh_object("CatBody", bm)

    # Join sculpted ears cleanly into body before voxel remeshing
    ear_l = make_ear_mesh(1.0)
    ear_r = make_ear_mesh(-1.0)
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    ear_l.select_set(True)
    ear_r.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.join()

    # First Voxel Remesh to fuse into a single clean watertight sculpture
    rem = body_obj.modifiers.new("FuseVoxel", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = 0.0040
    rem.adaptivity = 0.0
    rem.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier="FuseVoxel")

    # Smooth transitions slightly before carving eye sockets & ear hollows
    sm0 = body_obj.modifiers.new("PreSmooth", "SMOOTH")
    sm0.factor = 0.5
    sm0.iterations = 4
    bpy.ops.object.modifier_apply(modifier="PreSmooth")

    # --- 6. Sculpted Cavities: Recessed Eye Sockets + Concave Inner Ears ---
    cut_bm = bmesh.new()
    for s in (1.0, -1.0):
        # Eye socket cavity (recessed cleanly behind soft furry brow and lower cheek lid)
        add_ellipsoid_to_bm(
            cut_bm,
            (EYE_POS_L.x * s, EYE_POS_L.y - 0.007, EYE_POS_L.z - 0.001),
            (EYE_RADIUS * 1.03, EYE_RADIUS * 1.06, EYE_RADIUS * 0.94),
            rot_euler=(0.0, 0.0, -0.16 * s),
            segs=24,
            rings=16,
        )
        # Concave inner ear hollow (scooped smoothly from the front-inner face of each ear)
        add_ellipsoid_to_bm(
            cut_bm,
            (0.080 * s, -0.174, 0.494),
            (0.021, 0.017, 0.036),
            rot_euler=(-0.10, -0.32 * s, -0.22 * s),
            segs=20,
            rings=14,
        )
    bmesh.ops.recalc_face_normals(cut_bm, faces=cut_bm.faces)
    cut_obj = create_mesh_object("_tmp_cutters", cut_bm)

    bool_mod = body_obj.modifiers.new("CarveFeatures", "BOOLEAN")
    bool_mod.operation = "DIFFERENCE"
    bool_mod.solver = "EXACT"
    bool_mod.object = cut_obj
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.modifier_apply(modifier="CarveFeatures")
    bpy.data.objects.remove(cut_obj, do_unlink=True)

    # Flatten bottom of paws slightly against Z=0 plane so paws sit genuinely flat & grounded!
    bm_flat = bmesh.new()
    bm_flat.from_mesh(body_obj.data)
    min_z_raw = min(v.co.z for v in bm_flat.verts)
    for v in bm_flat.verts:
        v.co.z -= min_z_raw
        if v.co.z < 0.0045:
            # Softly flatten paw sole contact patch
            v.co.z = v.co.z * 0.18
    bm_flat.to_mesh(body_obj.data)
    bm_flat.free()

    # Final Voxel Remesh to smooth carved rims seamlessly
    rem2 = body_obj.modifiers.new("FinalVoxel", "REMESH")
    rem2.mode = "VOXEL"
    rem2.voxel_size = 0.0038
    rem2.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier="FinalVoxel")

    sm1 = body_obj.modifiers.new("PlushSmooth", "SMOOTH")
    sm1.factor = 0.5
    sm1.iterations = 5
    bpy.ops.object.modifier_apply(modifier="PlushSmooth")

    # Clean symmetric quad retopology (~3,600 quads = ~7,200 triangles)
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.quadriflow_remesh(
        use_mesh_symmetry=True,
        use_preserve_sharp=False,
        use_preserve_boundary=False,
        smooth_normals=True,
        mode="FACES",
        target_faces=3600,
        seed=42,
    )

    # Gentle polish smooth + exact Z=0.000 grounding
    sm2 = body_obj.modifiers.new("FinalPolish", "SMOOTH")
    sm2.factor = 0.35
    sm2.iterations = 2
    bpy.ops.object.modifier_apply(modifier="FinalPolish")

    min_z = min(v.co.z for v in body_obj.data.vertices)
    for v in body_obj.data.vertices:
        v.co.z -= min_z
        if v.co.z < 0.0012:
            v.co.z = 0.0
    body_obj.data.update()

    # Smooth shading
    for poly in body_obj.data.polygons:
        poly.use_smooth = True

    # Smart UV unwrap (clean non-overlapping UV islands with generous margin for gutter dilation)
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.018, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    return body_obj


# ---------------------------------------------------------------------------
# Hero Detail Sub-Meshes (Eyes, Nose, Whiskers, Collar, Gold Bell)
# ---------------------------------------------------------------------------
def build_eyes_mesh():
    """Two glossy slightly-oblate 3D feline eyes with distortion-free azimuthal front UVs."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    for s in (1.0, -1.0):
        center = Vector((EYE_POS_L.x * s, EYE_POS_L.y, EYE_POS_L.z))
        # Subtle outward yaw (~8 deg) so both eyes look warmly forward without wall-eye!
        yaw = -0.13 * s
        rot = Euler((0.02, 0.0, yaw), "XYZ").to_matrix()
        mat = (
            Matrix.Translation(center)
            @ rot.to_4x4()
            @ Matrix.Diagonal((EYE_RADIUS, EYE_RADIUS * 0.88, EYE_RADIUS * 1.02, 1.0))
        )
        res = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=14, radius=1.0, matrix=mat)
        inv_rot = rot.inverted()
        max_cone = math.radians(52.0)  # Front ±52° cone covers the warm expressive iris cleanly!
        for v in res["verts"]:
            for loop in v.link_loops:
                local = inv_rot @ (v.co - center)
                d = Vector((local.x / EYE_RADIUS, local.y / (EYE_RADIUS * 0.88), local.z / (EYE_RADIUS * 1.02))).normalized()
                # Forward gaze is -Y: compute exact angular offset from (0, -1, 0)
                if d.y < 0.05:
                    ang_x = math.atan2(d.x, max(0.08, -d.y))
                    ang_z = math.atan2(d.z, max(0.08, math.hypot(d.x, -d.y)))
                    u = 0.5 + 0.46 * (ang_x / max_cone)
                    vv = 0.5 + 0.46 * (ang_z / max_cone)
                else:
                    u, vv = 0.03, 0.03
                loop[uv_layer].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, vv)))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = create_mesh_object("CatEyes", bm)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def build_nose_mesh():
    """Cute sculpted inverted-triangle feline nose button with soft nostril contours."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        # Shape into rounded inverted feline triangle (wider at top, tapered at bottom cleft)
        width_taper = 1.0 + 0.34 * z
        x = x * 0.0145 * width_taper
        z_new = z * 0.0095 - 0.0018 * (x / 0.015) ** 2
        y_new = y * 0.0090
        # Subtle twin nostril dimples on lower front sides
        if y < -0.15 and z < 0.1:
            for ns in (-1.0, 1.0):
                d2 = ((x - ns * 0.0062) / 0.0036) ** 2 + ((z_new + 0.0022) / 0.0028) ** 2
                if d2 < 1.0:
                    y_new += 0.0024 * (1.0 - d2)
        v.co = Vector((x, y_new, z_new)) + NOSE_POS

    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops:
            l[uv_layer].uv = (0.5, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = create_mesh_object("CatNose", bm)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def build_whiskers_mesh():
    """Six slender gracefully curved tapered whiskers emerging cleanly outside the muzzle pads."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # (y_off, z_off, length, z_droop, y_sweep)
    specs = [
        (-0.003,  0.007, 0.082,  0.008, 0.012),
        (-0.004,  0.000, 0.090, -0.002, 0.014),
        (-0.002, -0.007, 0.076, -0.012, 0.012),
    ]
    for s in (1.0, -1.0):
        for dy, dz, length, droop, sweep in specs:
            # Start cleanly on the front-outer whisker pad so cheeks never clip whiskers!
            base = Vector((0.036 * s, -0.256 + dy, 0.351 + dz))
            stations = []
            steps = 6
            for i in range(steps + 1):
                t = i / steps
                # Curve slightly forward initially to clear cheeks, then gently sweep outward & back
                y_curve = -0.005 * math.sin(math.pi * t) + sweep * (t ** 2.2)
                pt = base + Vector((
                    s * length * t,
                    y_curve,
                    droop * (t ** 1.3) - 0.005 * (t ** 2),
                ))
                rad = 0.0022 * (1.0 - 0.62 * t)
                stations.append((pt, rad, rad, None))
            add_lofted_tube_to_bm(bm, stations, segs=6, cap_start=True, cap_end=True)

    for f in bm.faces:
        for l in f.loops:
            l[uv_layer].uv = (0.5, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = create_mesh_object("CatWhiskers", bm)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def build_collar_and_bell(body_obj):
    """
    Japanese chirimen cloth collar aligned strictly perpendicular to the Neck bone axis,
    fitted snugly 360° around the actual neck vertices so it never protrudes or clips,
    plus a sculpted metallic gold brass suzu bell hanging cleanly at the throat!
    """
    # Exact Neck bone axis: head=(0,-0.125,0.272) -> tail=(0,-0.155,0.348)
    # Rotating +22 deg around +X aligns local +Z directly with the Neck bone axis!
    collar_center = Vector((0.0, -0.140, 0.304))
    collar_rot = Euler((math.radians(22.0), 0.0, 0.0), "XYZ").to_matrix()
    inv_rot = collar_rot.inverted()

    # Sample tightly in a thin slice right at the collar plane so shoulders never inflate rear radius!
    u_segs = 32
    v_segs = 12
    minor_r = 0.0098
    bin_max = [0.0] * u_segs
    for v in body_obj.data.vertices:
        loc = inv_rot @ (v.co - collar_center)
        if abs(loc.z) < 0.009:
            r = math.hypot(loc.x, loc.y)
            if 0.042 < r < 0.105:
                ang = math.atan2(loc.y, loc.x)
                idx = int(((ang % (2.0 * math.pi)) / (2.0 * math.pi)) * u_segs) % u_segs
                if r > bin_max[idx]:
                    bin_max[idx] = r

    for i in range(u_segs):
        if bin_max[i] < 0.050:
            bin_max[i] = 0.072
    # Symmetrize L/R & smooth cleanly for a sleek snug rounded collar band
    for _ in range(4):
        sm = []
        for i in range(u_segs):
            sm.append(0.25 * bin_max[(i - 1) % u_segs] + 0.50 * bin_max[i] + 0.25 * bin_max[(i + 1) % u_segs])
        bin_max = sm
    # Tight plush fit hugging right against the neck fur all 360° around!
    neck_radii = [r + minor_r * 0.16 for r in bin_max]

    bm_c = bmesh.new()
    uv_c = bm_c.loops.layers.uv.new("UVMap")
    rings = []
    for i in range(u_segs):
        theta = 2.0 * math.pi * i / u_segs
        ct, st = math.cos(theta), math.sin(theta)
        r_m = neck_radii[i]
        c_local = Vector((r_m * ct, r_m * st, 0.0))
        rad_dir = Vector((ct, st, 0.0))
        up_dir = Vector((0.0, 0.0, 1.0))
        ring = []
        for j in range(v_segs):
            phi = 2.0 * math.pi * j / v_segs
            cp, sp = math.cos(phi), math.sin(phi)
            p_local = c_local + rad_dir * (cp * minor_r * 0.78) + up_dir * (sp * minor_r * 1.28)
            p_world = collar_center + (collar_rot @ p_local)
            ring.append(bm_c.verts.new(p_world))
        rings.append(ring)

    for i in range(u_segs):
        inext = (i + 1) % u_segs
        for j in range(v_segs):
            jnext = (j + 1) % v_segs
            f = bm_c.faces.new((rings[i][j], rings[inext][j], rings[inext][jnext], rings[i][jnext]))
            u0, u1 = (i / u_segs) * 4.0, ((i + 1) / u_segs) * 4.0
            v0, v1 = j / v_segs, (j + 1) / v_segs
            f.loops[0][uv_c].uv = (u0, v0)
            f.loops[1][uv_c].uv = (u1, v0)
            f.loops[2][uv_c].uv = (u1, v1)
            f.loops[3][uv_c].uv = (u0, v1)

    # Front throat knot at theta = 3*pi/2 (-Y local)
    front_idx = int(0.75 * u_segs) % u_segs
    front_r = neck_radii[front_idx]
    front_local = Vector((0.0, -(front_r + 0.005), 0.0))
    front_world = collar_center + (collar_rot @ front_local)
    add_ellipsoid_to_bm(bm_c, front_world, (0.015, 0.012, 0.014), segs=12, rings=8)
    for f in bm_c.faces:
        for l in f.loops:
            if l[uv_c].uv.length == 0.0:
                l[uv_c].uv = (0.5, 0.5)

    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    collar_obj = create_mesh_object("CatCollar", bm_c)
    for p in collar_obj.data.polygons:
        p.use_smooth = True

    # --- Sculpted Gold Brass Suzu Bell hanging cleanly right beneath front collar knot! ---
    bell_center = front_world + Vector((0.0, -0.014, -0.024))
    bell_r = 0.0185
    bm_b = bmesh.new()
    uv_b = bm_b.loops.layers.uv.new("UVMap")

    res = bmesh.ops.create_uvsphere(bm_b, u_segments=18, v_segments=12, radius=bell_r)
    for v in res["verts"]:
        p = v.co.copy()
        eq = math.exp(-((p.z / 0.0032) ** 2))
        p.x *= 1.0 + 0.10 * eq
        p.y *= 1.0 + 0.10 * eq
        if p.z < -0.004 and abs(p.x) < 0.0045 and p.y < 0.006:
            slit = math.exp(-((p.x / 0.0022) ** 2)) * min(1.0, (-p.z - 0.004) / 0.006)
            p *= 1.0 - 0.25 * slit
        v.co = p + bell_center

    ring_ctr = bell_center + Vector((0.0, 0.005, bell_r + 0.004))
    r_major, r_minor = 0.0065, 0.0022
    t_u, t_v = 12, 8
    j_rings = []
    for i in range(t_u):
        th = 2.0 * math.pi * i / t_u
        ct, st = math.cos(th), math.sin(th)
        c = ring_ctr + Vector((0.0, ct * r_major, st * r_major))
        rdir = Vector((0.0, ct, st))
        jr = []
        for j in range(t_v):
            ph = 2.0 * math.pi * j / t_v
            pt = c + rdir * (math.cos(ph) * r_minor) + Vector((math.sin(ph) * r_minor, 0.0, 0.0))
            jr.append(bm_b.verts.new(pt))
        j_rings.append(jr)
    for i in range(t_u):
        inext = (i + 1) % t_u
        for j in range(t_v):
            jnext = (j + 1) % t_v
            bm_b.faces.new((j_rings[i][j], j_rings[inext][j], j_rings[inext][jnext], j_rings[i][jnext]))

    for f in bm_b.faces:
        for l in f.loops:
            l[uv_b].uv = (0.5, 0.5)
    bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
    bell_obj = create_mesh_object("CatBell", bm_b)
    for p in bell_obj.data.polygons:
        p.use_smooth = True

    return collar_obj, bell_obj


# ---------------------------------------------------------------------------
# Fast Vectorized 3D-to-UV Baking & Procedural Texture Generators (NumPy)
# ---------------------------------------------------------------------------
def rasterize_mesh_to_uv_maps(body_obj, size=TEX_SIZE):
    """
    Rasterizes every UV triangle of body_obj into (size, size, 3) rest-pose 3D position
    and normal arrays, plus a boolean mask, then applies 8-pixel UV gutter dilation.
    This guarantees ZERO UV seam breaks across stripes, calico spots, and tuxedo bibs!
    """
    t0 = time.time()
    mesh = body_obj.data
    mesh.calc_loop_triangles()
    uv_data = mesh.uv_layers[0].data

    verts = np.array([v.co[:] for v in mesh.vertices], dtype=np.float32)
    v_nrms = np.array([v.normal[:] for v in mesh.vertices], dtype=np.float32)

    pos_map = np.zeros((size, size, 3), dtype=np.float32)
    nrm_map = np.zeros((size, size, 3), dtype=np.float32)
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
        pos_map[py, px] = pw0 * verts[vi0] + pw1 * verts[vi1] + pw2 * verts[vi2]
        n = pw0 * v_nrms[vi0] + pw1 * v_nrms[vi1] + pw2 * v_nrms[vi2]
        nlen = np.linalg.norm(n, axis=1, keepdims=True) + 1e-8
        nrm_map[py, px] = n / nlen
        mask[py, px] = True

    # 8-pass morphological UV gutter dilation so mipmaps NEVER bleed seams
    cur_mask = mask.copy()
    for _ in range(8):
        if np.all(cur_mask):
            break
        # Check 4-neighbors
        acc_p = np.zeros_like(pos_map)
        acc_n = np.zeros_like(nrm_map)
        cnt = np.zeros((size, size), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sm = np.roll(cur_mask, shift=(dy, dx), axis=(0, 1))
            # Zero out wrap edges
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
                sp = np.roll(pos_map, shift=(dy, dx), axis=(0, 1))
                sn = np.roll(nrm_map, shift=(dy, dx), axis=(0, 1))
                acc_p[valid] += sp[valid]
                acc_n[valid] += sn[valid]
                cnt[valid] += 1.0
        fill = cnt > 0
        pos_map[fill] = acc_p[fill] / cnt[fill, None]
        nrm_map[fill] = acc_n[fill] / cnt[fill, None]
        cur_mask |= fill

    print(f"[UV Bake] Rasterized {len(mesh.loop_triangles)} tris into {size}x{size} in {time.time()-t0:.2f}s")
    return pos_map, nrm_map, cur_mask


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def fur_fbm(x, y, z):
    """Deterministic smooth 3D multi-frequency fur micro-grain (tactile plush without PNG static)."""
    # Directional fur strands stretched gently along body length & gravity
    n1 = np.sin(x * 95.0 + np.cos(y * 38.0 + z * 55.0) * 1.4) * np.cos(z * 85.0 - y * 32.0)
    n2 = np.sin(x * 165.0 - y * 68.0 + z * 115.0) * np.cos(x * 120.0 + z * 140.0)
    n3 = np.sin((x + y * 0.6) * 28.0 + np.sin(z * 24.0) * 1.6)
    return 0.45 * n1 + 0.30 * n2 + 0.25 * n3


def blob_field(x, y, z, blobs):
    """Smooth organic 3D metaball field for natural calico patches."""
    field = np.zeros_like(x, dtype=np.float32)
    # Soft organic wobble so patch borders feel hand-painted & furry
    wx = 0.014 * np.sin(y * 28.0 + z * 24.0)
    wy = 0.014 * np.cos(x * 30.0 - z * 26.0)
    wz = 0.012 * np.sin(x * 26.0 + y * 22.0)
    xp, yp, zp = x + wx, y + wy, z + wz
    for cx, cy, cz, rx, ry, rz in blobs:
        d2 = ((xp - cx) / rx) ** 2 + ((yp - cy) / ry) ** 2 + ((zp - cz) / rz) ** 2
        field = np.maximum(field, np.exp(-d2 * 1.35))
    return field


def paint_coat_texture(variant, pos_map, nrm_map):
    """Generates a lush 1024x1024 procedural coat texture in sRGB float32 [H, W, 3]."""
    x = pos_map[:, :, 0]
    y = pos_map[:, :, 1]
    z = pos_map[:, :, 2]
    nx = nrm_map[:, :, 0]
    ny = nrm_map[:, :, 1]
    nz = nrm_map[:, :, 2]
    ax = np.abs(x)

    # Smooth fur micro-grain (subtle plush texture)
    grain = fur_fbm(x, y, z)
    macro_var = np.sin(x * 16.0 + y * 14.0) * np.cos(z * 18.0 - y * 11.0)

    # --- Shared Anatomical Region Masks ---
    # Tail mask (behind rump & elevated)
    is_tail = smoothstep(0.195, 0.225, y) * smoothstep(0.215, 0.250, z)
    # Tail arc progress t in [0..1]
    tail_t = np.clip(((y - 0.205) * 0.52 + (z - 0.245) * 0.85) / 0.285, 0.0, 1.0)

    # Head & face masks
    is_head = smoothstep(0.295, 0.340, z) * smoothstep(-0.065, -0.105, y)
    # Inner ear concave hollow (front -Y facing surface inside upper ears)
    d_ear_hollow = np.sqrt(((ax - 0.080) / 0.025) ** 2 + ((y + 0.168) / 0.026) ** 2 + ((z - 0.494) / 0.037) ** 2)
    inner_ear = smoothstep(1.08, 0.58, d_ear_hollow) * smoothstep(-0.15, -0.58, ny)

    # Soft eye socket dark lash rim
    d_eye_l = np.sqrt((x - EYE_POS_L.x) ** 2 + (y - EYE_POS_L.y) ** 2 + (z - EYE_POS_L.z) ** 2)
    d_eye_r = np.sqrt((x - EYE_POS_R.x) ** 2 + (y - EYE_POS_R.y) ** 2 + (z - EYE_POS_R.z) ** 2)
    d_eye = np.minimum(d_eye_l, d_eye_r)
    eyeliner = smoothstep(0.0365, 0.0295, d_eye) * smoothstep(0.368, 0.398, z) * smoothstep(-0.19, -0.22, y)

    # Cute ":3" smile line directly beneath nose & puffy whisker pads
    philtrum = np.exp(-((ax / 0.0030) ** 2)) * smoothstep(0.358, 0.353, z) * smoothstep(0.336, 0.341, z)
    # Twin curved ":3" smile arcs
    smile_z = 0.338 + 0.016 * ((ax - 0.013) / 0.015) ** 2
    smile_arc = np.exp(-(((z - smile_z) / 0.0026) ** 2)) * smoothstep(0.031, 0.024, ax) * smoothstep(0.001, 0.005, ax)
    mouth_mask = np.clip(philtrum + smile_arc, 0.0, 1.0) * smoothstep(-0.228, -0.244, y)

    # Subtle cozy cheek blush
    d_blush = np.sqrt(((ax - 0.070) / 0.028) ** 2 + ((y + 0.215) / 0.026) ** 2 + ((z - 0.354) / 0.020) ** 2)
    blush = smoothstep(1.0, 0.25, d_blush) * 0.20

    # Paws mask (low near floor Z=0)
    paw_tips = smoothstep(0.056, 0.026, z)
    front_chest = smoothstep(-0.080, -0.140, y) * smoothstep(0.315, 0.265, z) * smoothstep(0.110, 0.175, z) * smoothstep(0.088, 0.042, ax)
    belly_strip = smoothstep(0.165, 0.118, z) * smoothstep(0.072, 0.030, ax) * smoothstep(0.17, 0.11, y) * smoothstep(-0.16, -0.10, y) * smoothstep(0.05, -0.45, nz)

    # Subtle artistic AO (under belly, under chin, inside ear depth, between toes)
    ao = np.ones_like(x, dtype=np.float32)
    ao -= 0.14 * smoothstep(0.0, -0.75, nz) * smoothstep(0.06, 0.13, z)  # Soft underbelly shadow
    ao -= 0.12 * np.exp(-(((z - 0.295) / 0.026) ** 2)) * smoothstep(-0.12, -0.18, y)  # Under-chin neck shadow
    ao -= 0.10 * inner_ear * smoothstep(0.85, 0.30, d_ear_hollow)  # Inner ear depth
    ao -= 0.08 * smoothstep(0.022, 0.003, z)  # Floor contact grounding shadow on paws

    # ------------------------------------------------------------------
    # Variant-specific Coat Painting
    # ------------------------------------------------------------------
    if variant == "tabby":
        base_mid = np.array([0.90, 0.59, 0.27], dtype=np.float32)     # Warm golden-orange
        base_warm = np.array([0.82, 0.45, 0.16], dtype=np.float32)    # Rich dorsal ginger
        stripe_col = np.array([0.55, 0.25, 0.08], dtype=np.float32)   # Deep tiger tabby stripe
        cream_col = np.array([0.98, 0.94, 0.85], dtype=np.float32)    # Soft cream belly/chin/paws
        ear_pink = np.array([0.94, 0.69, 0.63], dtype=np.float32)

        # Warm dorsal-to-flank gradient
        dorsal_w = smoothstep(0.18, 0.36, z) * smoothstep(0.11, 0.02, ax)
        col = base_mid * (1.0 - 0.55 * dorsal_w[..., None]) + base_warm * (0.55 * dorsal_w[..., None])

        # Cream chin, lower whisker pads, chest ruff, belly, and cute cream paw tips
        muzzle_cream = (
            smoothstep(0.376, 0.348, z)
            * smoothstep(-0.188, -0.228, y)
            * smoothstep(0.062, 0.028, ax)
        )
        cream_mask = np.clip(muzzle_cream * 0.92 + front_chest * 0.82 + belly_strip * 0.85 + paw_tips * 0.88, 0.0, 1.0)
        # Keep cream soft and warm
        col = col * (1.0 - cream_mask[..., None]) + cream_col * cream_mask[..., None]

        # --- Tiger Tabby Stripes ---
        # 1. Classic Forehead "M" marking (center prong + twin curved outer M prongs)
        fh_zone = smoothstep(-0.180, -0.215, y) * smoothstep(0.402, 0.418, z) * smoothstep(0.492, 0.468, z) * smoothstep(0.072, 0.050, ax)
        m_center = np.exp(-((ax / 0.0065) ** 2))
        # Outer prongs flare slightly outward as z rises
        prong_x = 0.024 + 0.015 * np.clip((z - 0.415) / 0.055, 0.0, 1.0)
        m_outer = np.exp(-(((ax - prong_x) / 0.0072) ** 2))
        # Diagonal connecting legs of the "M"
        diag_z = 0.448 - 0.55 * np.abs(ax - 0.013)
        m_diag = np.exp(-(((z - diag_z) / 0.0065) ** 2)) * smoothstep(0.032, 0.022, ax)
        forehead_m = np.clip(np.maximum(np.maximum(m_center, m_outer), m_diag * 0.8), 0.0, 1.0) * fh_zone

        # 2. Cheek mascara stripes (2 cute horizontal streaks radiating back from outer eyes)
        cheek_zone = smoothstep(0.048, 0.070, ax) * smoothstep(-0.120, -0.150, y) * smoothstep(-0.240, -0.205, y) * smoothstep(0.320, 0.342, z) * smoothstep(0.405, 0.388, z)
        cs1 = np.exp(-(((z - (0.378 - 0.14 * (y + 0.21))) / 0.0068) ** 2))
        cs2 = np.exp(-(((z - (0.354 - 0.10 * (y + 0.21))) / 0.0068) ** 2))
        cheek_stripes = np.clip(cs1 + cs2, 0.0, 1.0) * cheek_zone

        # 3. Dorsal spine stripe + mackerel torso rib stripes
        torso_zone = smoothstep(-0.125, -0.080, y) * smoothstep(0.220, 0.180, y) * (1.0 - is_tail)
        spine_stripe = np.exp(-((ax / 0.022) ** 2)) * smoothstep(0.260, 0.305, z) * torso_zone
        rib_wave = np.sin((y + 0.14 * np.sin(z * 14.0) - 0.22 * ax) * 62.0)
        rib_stripes = smoothstep(0.32, 0.78, rib_wave) * torso_zone * smoothstep(0.115, 0.185, z)

        # 4. Subtle leg bands
        leg_zone = smoothstep(0.185, 0.145, z) * smoothstep(0.042, 0.068, z) * smoothstep(0.032, 0.055, ax)
        leg_bands = smoothstep(0.30, 0.78, np.sin(z * 115.0 + y * 18.0)) * leg_zone * 0.65

        # 5. Crisp ringed tail stripes + darker tail tip
        tail_rings = smoothstep(0.18, 0.72, np.sin(tail_t * math.pi * 11.0)) * is_tail
        tail_tip_dark = smoothstep(0.84, 0.96, tail_t) * is_tail

        stripe_mask = np.clip(
            forehead_m * 0.92
            + cheek_stripes * 0.85
            + spine_stripe * 0.75
            + rib_stripes * 0.72
            + leg_bands
            + tail_rings * 0.88
            + tail_tip_dark * 0.80,
            0.0,
            1.0,
        ) * (1.0 - cream_mask * 0.88) * (1.0 - inner_ear)

        col = col * (1.0 - stripe_mask[..., None]) + stripe_col * stripe_mask[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_pink * inner_ear[..., None]
        mouth_col = np.array([0.36, 0.19, 0.11], dtype=np.float32)

    elif variant == "calico":
        cream_base = np.array([0.97, 0.94, 0.87], dtype=np.float32)   # Warm creamy white
        ginger_col = np.array([0.87, 0.50, 0.21], dtype=np.float32)   # Rich calico orange
        ginger_dark = np.array([0.74, 0.36, 0.12], dtype=np.float32)  # Faint tabby sheen inside orange
        choco_col = np.array([0.26, 0.21, 0.20], dtype=np.float32)    # Warm dark chocolate-charcoal
        ear_pink = np.array([0.95, 0.71, 0.67], dtype=np.float32)

        col = np.broadcast_to(cream_base, pos_map.shape).copy()

        # Organic ginger patches (right ear/forehead, right flank, left hip, tail bands)
        ginger_blobs = [
            (-0.072, -0.155, 0.465, 0.078, 0.082, 0.088),  # Right forehead & right ear!
            (-0.088, -0.185, 0.415, 0.045, 0.048, 0.042),  # Right temple
            (-0.078,  0.025, 0.265, 0.088, 0.095, 0.088),  # Right mid-flank saddle
            ( 0.076,  0.142, 0.228, 0.078, 0.078, 0.080),  # Left haunch
            ( 0.000,  0.295, 0.340, 0.065, 0.062, 0.055),  # Tail mid orange band
        ]
        # Organic dark chocolate-charcoal patches (left ear/forehead, left shoulder/back, left side spot, right rump, tail)
        choco_blobs = [
            ( 0.074, -0.154, 0.468, 0.078, 0.080, 0.088),  # Left forehead & left ear!
            ( 0.088, -0.182, 0.412, 0.044, 0.046, 0.040),  # Left temple
            ( 0.078, -0.052, 0.258, 0.078, 0.082, 0.076),  # Left shoulder/flank (visible from front 3/4!)
            (-0.068,  0.152, 0.242, 0.082, 0.082, 0.082),  # Right rump
            ( 0.000,  0.225, 0.265, 0.055, 0.055, 0.052),  # Tail base chocolate band
            ( 0.000,  0.328, 0.455, 0.068, 0.068, 0.068),  # Tail tip chocolate!
        ]

        g_field = blob_field(x, y, z, ginger_blobs)
        c_field = blob_field(x, y, z, choco_blobs)

        # Keep muzzle, center forehead blaze, belly, chest bib, and paws creamy white!
        keep_white = np.clip(
            smoothstep(0.032, 0.012, ax) * smoothstep(-0.18, -0.22, y) * smoothstep(0.455, 0.410, z)
            + smoothstep(0.372, 0.340, z) * smoothstep(-0.17, -0.21, y)
            + front_chest * 0.95
            + belly_strip
            + paw_tips,
            0.0,
            1.0,
        )
        g_mask = smoothstep(0.36, 0.56, g_field) * (1.0 - keep_white)
        c_mask = smoothstep(0.38, 0.58, c_field) * (1.0 - keep_white)
        # Chocolate cleanly dominates where patches touch
        g_mask = g_mask * (1.0 - c_mask * 0.85)

        # Subtle natural striping texture inside ginger calico patches
        g_stripe = smoothstep(0.25, 0.80, np.sin((y * 55.0 + z * 35.0))) * 0.45
        g_shaded = ginger_col * (1.0 - g_stripe[..., None]) + ginger_dark * g_stripe[..., None]

        col = col * (1.0 - g_mask[..., None]) + g_shaded * g_mask[..., None]
        col = col * (1.0 - c_mask[..., None]) + choco_col * c_mask[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_pink * inner_ear[..., None]
        mouth_col = np.array([0.42, 0.28, 0.25], dtype=np.float32)

    elif variant == "tuxedo":
        # Plush velvet charcoal-black (readable 3D shading!) + crisp cream-white tuxedo markings
        black_base = np.array([0.21, 0.20, 0.22], dtype=np.float32)
        black_sheen = np.array([0.29, 0.28, 0.31], dtype=np.float32)
        white_col = np.array([0.96, 0.94, 0.90], dtype=np.float32)
        ear_pink = np.array([0.74, 0.56, 0.58], dtype=np.float32)

        sheen_w = smoothstep(0.10, 0.85, nz) * 0.45
        col = black_base * (1.0 - sheen_w[..., None]) + black_sheen * sheen_w[..., None]

        # Crisp inverted-V tuxedo mask: white muzzle + cheeks + narrow triangular nose blaze
        blaze_half_w = 0.014 + 0.052 * smoothstep(0.415, 0.352, z)
        tux_blaze = (
            smoothstep(blaze_half_w + 0.008, blaze_half_w - 0.006, ax)
            * smoothstep(0.428, 0.402, z)
            * smoothstep(-0.175, -0.215, y)
        )
        tux_chin = smoothstep(0.356, 0.332, z) * smoothstep(-0.165, -0.205, y) * smoothstep(0.072, 0.052, ax)

        # Crisp white chest bib tapering into narrow white belly strip
        bib_w = 0.074 * smoothstep(0.115, 0.245, z) + 0.022
        tux_bib = (
            smoothstep(-0.075, -0.118, y)
            * smoothstep(0.305, 0.270, z)
            * smoothstep(0.105, 0.145, z)
            * smoothstep(bib_w + 0.010, bib_w - 0.008, ax)
        )
        tux_belly = belly_strip * 0.90

        # 4 Crisp White Sock Paws (clean ankle mittens!)
        tux_socks = smoothstep(0.064, 0.048, z)
        # Cute White Tail Tip!
        tux_tail_tip = smoothstep(0.76, 0.86, tail_t) * is_tail

        white_mask = np.clip(
            np.maximum.reduce([tux_blaze, tux_chin, tux_bib, tux_belly, tux_socks, tux_tail_tip]),
            0.0,
            1.0,
        ) * (1.0 - inner_ear)

        # Cute subtle silver-grey eyebrow dots on charcoal forehead
        d_brow = np.sqrt(((ax - 0.036) / 0.011) ** 2 + ((y + 0.215) / 0.016) ** 2 + ((z - 0.434) / 0.012) ** 2)
        brow_dots = smoothstep(1.0, 0.35, d_brow) * 0.25

        col = col * (1.0 - white_mask[..., None]) + white_col * white_mask[..., None]
        col = col * (1.0 - brow_dots[..., None]) + np.array([0.52, 0.50, 0.54], dtype=np.float32) * brow_dots[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_pink * inner_ear[..., None]
        mouth_col = np.array([0.38, 0.27, 0.28], dtype=np.float32)

    else:  # "blue" — Plush British Shorthair Dusty Blue-Grey
        blue_base = np.array([0.52, 0.57, 0.64], dtype=np.float32)    # Dusty plush blue-grey
        blue_deep = np.array([0.41, 0.46, 0.54], dtype=np.float32)    # Deeper slate dorsal/ear tips
        silver_col = np.array([0.84, 0.84, 0.83], dtype=np.float32)   # Soft silver-cream chin/belly sheen
        ear_pink = np.array([0.78, 0.62, 0.65], dtype=np.float32)

        dorsal_w = smoothstep(0.18, 0.36, z) * smoothstep(0.11, 0.01, ax)
        ear_tips = smoothstep(0.495, 0.538, z)
        col = blue_base * (1.0 - 0.48 * dorsal_w[..., None]) + blue_deep * (0.48 * dorsal_w[..., None])
        col = col * (1.0 - 0.35 * ear_tips[..., None]) + blue_deep * (0.35 * ear_tips[..., None])

        # Soft silver-cream chin, muzzle highlights, chest ruff, belly sheen
        chin_silver = (
            smoothstep(0.365, 0.332, z)
            * smoothstep(-0.185, -0.228, y)
            * smoothstep(0.056, 0.022, ax)
        )
        muzzle_pad_sheen = (
            smoothstep(0.370, 0.348, z)
            * smoothstep(-0.205, -0.238, y)
            * smoothstep(0.048, 0.022, ax)
            * 0.45
        )
        silver_mask = np.clip(
            chin_silver * 0.85 + muzzle_pad_sheen + front_chest * 0.48 + belly_strip * 0.62,
            0.0,
            0.88,
        )
        col = col * (1.0 - silver_mask[..., None]) + silver_col * silver_mask[..., None]

        # Subtle British Shorthair ghost tail rings & forehead whisper-stripes
        ghost_tail = smoothstep(0.25, 0.78, np.sin(tail_t * math.pi * 9.0)) * is_tail * 0.32
        col = col * (1.0 - ghost_tail[..., None]) + blue_deep * ghost_tail[..., None]
        col = col * (1.0 - inner_ear[..., None]) + ear_pink * inner_ear[..., None]
        mouth_col = np.array([0.28, 0.25, 0.29], dtype=np.float32)

    # --- Shared Facial Polish, Blush, Fur Grain & Artistic AO ---
    blush_col = np.array([0.96, 0.62, 0.60], dtype=np.float32)
    blush_eff = blush * (0.55 if variant == "tuxedo" else 1.0)
    col = col * (1.0 - blush_eff[..., None]) + blush_col * blush_eff[..., None]

    # Soft dark eyeliner around eye socket rim
    liner_col = np.array([0.14, 0.11, 0.10], dtype=np.float32)
    col = col * (1.0 - eyeliner[..., None] * 0.62) + liner_col * (eyeliner[..., None] * 0.62)

    # Crisp cute ":3" smile line
    col = col * (1.0 - mouth_mask[..., None] * 0.82) + mouth_col * (mouth_mask[..., None] * 0.82)

    # Tactile plush fur grain + gentle warm/cool modulation + cozy AO
    fur_mod = 1.0 + 0.042 * grain + 0.022 * macro_var
    col = col * fur_mod[..., None] * ao[..., None]

    return np.clip(col, 0.0, 1.0)


def paint_eye_texture(spec, size=EYE_TEX_SIZE):
    """
    Generates a lush 512x512 glossy feline eye texture:
    - Warm ivory sclera outside the iris
    - Crisp dark limbal border ring
    - Rich vertical-gradient iris (shaded top under eyelid, glowing crescent bottom!)
    - Fine radial iris fibers
    - Adorable wide-almond vertical feline pupil
    - Twin crisp bright white specular catchlights!
    """
    ys = np.linspace(-1.0, 1.0, size, dtype=np.float32)[:, None]
    xs = np.linspace(-1.0, 1.0, size, dtype=np.float32)[None, :]
    r = np.sqrt(xs * xs + ys * ys)
    ang = np.arctan2(ys, xs)

    sclera = np.array([0.93, 0.90, 0.85], dtype=np.float32)
    col = np.broadcast_to(sclera, (size, size, 3)).copy()

    # Large warm soulful iris (fills 94% of visible eye opening like Pana sprites & Pixar cats!)
    iris_r = 0.94
    iris_mask = smoothstep(iris_r + 0.025, iris_r - 0.025, r)

    # Vertical iris gradient (rich deep top under brow shadow, glowing warm crescent bottom!)
    grad_t = np.clip((ys + iris_r) / (2.0 * iris_r), 0.0, 1.0)
    c_top = np.array(spec["eye_top"], dtype=np.float32)
    c_mid = np.array(spec["eye_mid"], dtype=np.float32)
    c_bot = np.array(spec["eye_bot"], dtype=np.float32)

    iris_col = np.where(
        grad_t[..., None] < 0.5,
        c_bot * (1.0 - 2.0 * grad_t[..., None]) + c_mid * (2.0 * grad_t[..., None]),
        c_mid * (2.0 - 2.0 * grad_t[..., None]) + c_top * (2.0 * grad_t[..., None] - 1.0),
    )

    # Delicate radial iris striations
    fibers = 0.5 + 0.5 * np.sin(ang * 44.0 + np.sin(r * 18.0) * 1.2)
    iris_col = iris_col * (0.91 + 0.14 * fibers[..., None])

    # Soft radiant crescent glow in lower iris (signature cozy warmth!)
    glow = np.exp(-(((xs) / 0.52) ** 2 + ((ys + 0.36) / 0.28) ** 2))
    iris_col = np.clip(iris_col + 0.26 * glow[..., None] * c_bot, 0.0, 1.0)

    # Crisp dark limbal border ring around outer iris edge
    limbal = smoothstep(iris_r - 0.14, iris_r - 0.02, r)
    limbal_col = np.array([0.07, 0.05, 0.05], dtype=np.float32)
    iris_col = iris_col * (1.0 - limbal[..., None] * 0.90) + limbal_col * (limbal[..., None] * 0.90)

    # Upper eyelid soft cozy shadow cast across top of iris
    top_shade = smoothstep(0.10, 0.62, ys)
    iris_col = iris_col * (1.0 - 0.48 * top_shade[..., None])

    col = col * (1.0 - iris_mask[..., None]) + iris_col * iris_mask[..., None]

    # Big adorable feline vertical-almond pupil (matches Pana sprites' melt-your-heart warmth!)
    pupil_d = np.sqrt((xs / 0.43) ** 2 + (ys / 0.58) ** 2)
    pupil_mask = smoothstep(1.05, 0.92, pupil_d)
    pupil_col = np.array([0.04, 0.03, 0.04], dtype=np.float32)
    col = col * (1.0 - pupil_mask[..., None]) + pupil_col * pupil_mask[..., None]

    # Crisp twin white catchlights (prominent upper-left sparkle + subtle lower-right gleam!)
    cl1 = smoothstep(0.23, 0.17, np.sqrt(((xs + 0.25) / 1.0) ** 2 + ((ys - 0.27) / 0.90) ** 2))
    cl2 = smoothstep(0.095, 0.062, np.sqrt((xs - 0.27) ** 2 + (ys + 0.28) ** 2))
    catch = np.clip(cl1 + cl2 * 0.85, 0.0, 1.0)
    col = col * (1.0 - catch[..., None]) + np.array([1.0, 1.0, 1.0], dtype=np.float32) * catch[..., None]

    return np.clip(col, 0.0, 1.0)


def paint_collar_texture(spec, size=COLLAR_TEX_SIZE):
    """Generates a cozy woven Japanese chirimen silk collar texture with subtle gold flecks."""
    ys = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]
    base = np.array(spec["collar_rgb"], dtype=np.float32)
    accent = np.array(spec["collar_accent"], dtype=np.float32)

    # Fine chirimen crepe weave (keep rich deep red/coral/crimson fabric tone!)
    weave = 0.5 + 0.5 * np.sin(xs * math.pi * 64.0) * np.cos(ys * math.pi * 48.0)
    col = base * (0.90 + 0.12 * weave[..., None])

    # Delicate tiny traditional gold blossom dots & crisp thin gold edge trim
    gx = (xs * 10.0) % 1.0 - 0.5
    gy = (ys * 2.0) % 1.0 - 0.5
    d = np.sqrt(gx * gx + gy * gy)
    dots = smoothstep(0.11, 0.06, d) * smoothstep(0.26, 0.40, ys) * smoothstep(0.74, 0.60, ys)
    trim = (smoothstep(0.045, 0.022, np.abs(ys - 0.08)) + smoothstep(0.045, 0.022, np.abs(ys - 0.92))) * 0.65
    gold_m = np.clip(dots * 0.55 + trim, 0.0, 0.72)
    col = col * (1.0 - gold_m[..., None]) + accent * gold_m[..., None]
    return np.clip(col, 0.0, 1.0)


def numpy_to_packed_image(name, rgb_srgb, as_jpeg=False, jpeg_quality=92):
    """Creates a Blender image from HxWx3 float32 sRGB array and packs it cleanly (PNG or JPEG)."""
    h, w, _ = rgb_srgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = rgb_srgb
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(rgba.ravel())
    if as_jpeg:
        import tempfile
        tmp_path = os.path.join(tempfile.gettempdir(), f"{name}.jpg")
        scene_is = bpy.context.scene.render.image_settings
        old_fmt, old_q = scene_is.file_format, scene_is.quality
        scene_is.file_format = "JPEG"
        scene_is.quality = jpeg_quality
        img.filepath_raw = tmp_path
        img.file_format = "JPEG"
        img.save()
        scene_is.file_format, scene_is.quality = old_fmt, old_q
        bpy.data.images.remove(img)
        img = bpy.data.images.load(tmp_path)
        img.name = name
        img.colorspace_settings.name = "sRGB"
        img.pack()
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    else:
        img.pack()
    return img


def make_pbr_material(name, base_color=None, image=None, roughness=0.8, metallic=0.0, specular=0.35):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular

    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    elif base_color is not None:
        lin = srgb_tuple_to_linear(base_color)
        bsdf.inputs["Base Color"].default_value = (lin[0], lin[1], lin[2], 1.0)

    return mat


def create_materials_for_variant(variant, pos_map, nrm_map):
    spec = COAT_SPECS[variant]
    # Pack 1024x1024 plush coat as high-quality JPEG (~95 KB vs 530 KB PNG -> keeps GLB <1.0 MB!)
    coat_img = numpy_to_packed_image(f"Tex_{variant}_Coat", paint_coat_texture(variant, pos_map, nrm_map), as_jpeg=True, jpeg_quality=92)
    # Keep glossy eyes & woven collar crisp lossless PNG!
    eye_img = numpy_to_packed_image(f"Tex_{variant}_Eye", paint_eye_texture(spec), as_jpeg=False)
    collar_img = numpy_to_packed_image(f"Tex_{variant}_Collar", paint_collar_texture(spec), as_jpeg=False)

    return {
        "fur": make_pbr_material(f"Mat_{variant}_Fur", image=coat_img, roughness=0.82, metallic=0.0, specular=0.28),
        "eye": make_pbr_material(f"Mat_{variant}_Eye", image=eye_img, roughness=0.05, metallic=0.0, specular=0.85),
        "nose": make_pbr_material(f"Mat_{variant}_Nose", base_color=spec["nose_rgb"], roughness=0.35, metallic=0.0, specular=0.50),
        "whisker": make_pbr_material(f"Mat_{variant}_Whisker", base_color=spec["whisker_rgb"], roughness=0.45, metallic=0.0, specular=0.35),
        "collar": make_pbr_material(f"Mat_{variant}_Collar", image=collar_img, roughness=0.72, metallic=0.0, specular=0.30),
        "bell": make_pbr_material(f"Mat_{variant}_Bell", base_color=(0.95, 0.76, 0.28), roughness=0.18, metallic=0.90, specular=0.65),
    }


# ---------------------------------------------------------------------------
# Armature (29 Bones, Consistent Local +X Pitch Axes) & Clean Skinning
# ---------------------------------------------------------------------------
BONE_DEFS = [
    # (name, parent, head, tail)
    ("Root",        None,          (0.000,  0.000, 0.000), (0.000, -0.060, 0.000)),
    ("Pelvis",      "Root",        (0.000,  0.145, 0.215), (0.000,  0.065, 0.218)),
    ("Spine1",      "Pelvis",      (0.000,  0.065, 0.218), (0.000, -0.015, 0.222)),
    ("Spine2",      "Spine1",      (0.000, -0.015, 0.222), (0.000, -0.085, 0.232)),
    ("Chest",       "Spine2",      (0.000, -0.085, 0.232), (0.000, -0.125, 0.272)),
    ("Neck",        "Chest",       (0.000, -0.125, 0.272), (0.000, -0.155, 0.348)),
    ("Head",        "Neck",        (0.000, -0.155, 0.348), (0.000, -0.185, 0.445)),
    ("Ear_L",       "Head",        (0.066, -0.156, 0.455), (0.098, -0.160, 0.542)),
    ("Ear_R",       "Head",        (-0.066, -0.156, 0.455), (-0.098, -0.160, 0.542)),

    ("Tail1",       "Pelvis",      (0.000,  0.205, 0.248), (0.000,  0.268, 0.294)),
    ("Tail2",       "Tail1",       (0.000,  0.268, 0.294), (0.000,  0.314, 0.354)),
    ("Tail3",       "Tail2",       (0.000,  0.314, 0.354), (0.000,  0.336, 0.422)),
    ("Tail4",       "Tail3",       (0.000,  0.336, 0.422), (0.000,  0.314, 0.484)),

    ("Shoulder_L",  "Chest",       (0.044, -0.096, 0.232), (0.070, -0.098, 0.205)),
    ("UpperLeg_FL", "Shoulder_L",  (0.070, -0.098, 0.205), (0.065, -0.078, 0.122)),
    ("LowerLeg_FL", "UpperLeg_FL", (0.065, -0.078, 0.122), (0.062, -0.104, 0.032)),
    ("Paw_FL",      "LowerLeg_FL", (0.062, -0.104, 0.032), (0.062, -0.148, 0.015)),

    ("Shoulder_R",  "Chest",       (-0.044, -0.096, 0.232), (-0.070, -0.098, 0.205)),
    ("UpperLeg_FR", "Shoulder_R",  (-0.070, -0.098, 0.205), (-0.065, -0.078, 0.122)),
    ("LowerLeg_FR", "UpperLeg_FR", (-0.065, -0.078, 0.122), (-0.062, -0.104, 0.032)),
    ("Paw_FR",      "LowerLeg_FR", (-0.062, -0.104, 0.032), (-0.062, -0.148, 0.015)),

    ("Hip_L",       "Pelvis",      (0.046,  0.135, 0.214), (0.078,  0.130, 0.190)),
    ("UpperLeg_BL", "Hip_L",       (0.078,  0.130, 0.190), (0.074,  0.108, 0.130)),
    ("LowerLeg_BL", "UpperLeg_BL", (0.074,  0.108, 0.130), (0.068,  0.142, 0.034)),
    ("Paw_BL",      "LowerLeg_BL", (0.068,  0.142, 0.034), (0.068,  0.096, 0.015)),

    ("Hip_R",       "Pelvis",      (-0.046,  0.135, 0.214), (-0.078,  0.130, 0.190)),
    ("UpperLeg_BR", "Hip_R",       (-0.078,  0.130, 0.190), (-0.074,  0.108, 0.130)),
    ("LowerLeg_BR", "UpperLeg_BR", (-0.074,  0.108, 0.130), (-0.068,  0.142, 0.034)),
    ("Paw_BR",      "LowerLeg_BR", (-0.068,  0.142, 0.034), (-0.068,  0.096, 0.015)),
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
        # Align local +X to World +X so rotation_euler.x is ALWAYS pure sagittal pitch!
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
    """
    Merges body + eyes + nose + whiskers + collar + bell into ONE clean skinned mesh
    with 6 material slots and deterministic, smooth, normalized (<=4 bone) weights.
    Zero detached floating parts and zero unweighted vertices!
    """
    bone_segs = {
        name: (Vector(head), Vector(tail)) for name, _, head, tail in BONE_DEFS
    }

    # Pre-assign vertex groups on body_obj cleanly BEFORE joining rigid accessories
    for name, _, _, _ in BONE_DEFS:
        body_obj.vertex_groups.new(name=name)

    mesh = body_obj.data
    n_verts = len(mesh.vertices)
    # Build adjacency list for Laplacian weight smoothing on body fur
    adj = [[] for _ in range(n_verts)]
    for e in mesh.edges:
        a, b = e.vertices
        adj[a].append(b)
        adj[b].append(a)

    raw_weights = []
    # Anatomical region tags so smoothing doesn't bleed across disconnected limbs/ears
    zone_tags = []

    spine_bones = ["Pelvis", "Spine1", "Spine2", "Chest", "Neck", "Head"]
    tail_bones = ["Tail1", "Tail2", "Tail3", "Tail4"]
    fl_bones = ["Shoulder_L", "UpperLeg_FL", "LowerLeg_FL", "Paw_FL"]
    fr_bones = ["Shoulder_R", "UpperLeg_FR", "LowerLeg_FR", "Paw_FR"]
    bl_bones = ["Hip_L", "UpperLeg_BL", "LowerLeg_BL", "Paw_BL"]
    br_bones = ["Hip_R", "UpperLeg_BR", "LowerLeg_BR", "Paw_BR"]

    for v in mesh.vertices:
        p = v.co
        w = {}

        # 1. Check Ears first (strictly upper ear geometry)
        d_el, t_el = pt_seg_dist(p, *bone_segs["Ear_L"])
        d_er, t_er = pt_seg_dist(p, *bone_segs["Ear_R"])
        if p.z > 0.448 and p.x > 0.036 and d_el < 0.048 and t_el > 0.02:
            ear_w = max(0.0, min(1.0, (t_el - 0.04) / 0.35))
            w["Ear_L"] = ear_w
            w["Head"] = 1.0 - ear_w
            zone_tags.append("ear_l")
            raw_weights.append(w)
            continue
        if p.z > 0.448 and p.x < -0.036 and d_er < 0.048 and t_er > 0.02:
            ear_w = max(0.0, min(1.0, (t_er - 0.04) / 0.35))
            w["Ear_R"] = ear_w
            w["Head"] = 1.0 - ear_w
            zone_tags.append("ear_r")
            raw_weights.append(w)
            continue

        # 2. Check Tail (behind rump Y > 0.195 and elevated near tail chain)
        tail_dists = [(bn, *pt_seg_dist(p, *bone_segs[bn])) for bn in tail_bones]
        min_td = min(d for _, d, _ in tail_dists)
        if p.y > 0.195 and p.z > 0.210 and min_td < 0.052:
            for bn, d, _ in tail_dists:
                w[bn] = math.exp(-((d / 0.044) ** 2))
            if p.y < 0.235:
                pel_blend = max(0.0, (0.235 - p.y) / 0.040)
                w["Pelvis"] = pel_blend * 1.1
            zone_tags.append("tail")
            raw_weights.append(w)
            continue

        # 3. Check Legs (strictly below torso underside OR near limb capsules on left/right!)
        def limb_min_dist(bnames):
            return min(pt_seg_dist(p, *bone_segs[bn])[0] for bn in bnames[1:])

        d_fl = limb_min_dist(fl_bones)
        d_fr = limb_min_dist(fr_bones)
        d_bl = limb_min_dist(bl_bones)
        d_br = limb_min_dist(br_bones)

        # Lower limbs (below Z = 0.145) belong strictly to their respective leg!
        if p.z < 0.150:
            if p.y < 0.015:
                leg_list = fl_bones if p.x >= 0 else fr_bones
                tag = "fl" if p.x >= 0 else "fr"
                torso_anchor = "Chest"
            else:
                leg_list = bl_bones if p.x >= 0 else br_bones
                tag = "bl" if p.x >= 0 else "br"
                torso_anchor = "Pelvis"

            for bn in leg_list:
                d, _ = pt_seg_dist(p, *bone_segs[bn])
                sigma = 0.034 if "Paw" in bn or "Lower" in bn else 0.048
                w[bn] = math.exp(-((d / sigma) ** 2))
            if p.z > 0.118 and abs(p.x) < 0.058:
                # Blend chest/belly inner seam gently into torso
                tb = (p.z - 0.118) / 0.032
                w[torso_anchor] = w.get(torso_anchor, 0.0) + tb * 0.9
            zone_tags.append(tag)
            raw_weights.append(w)
            continue

        # 4. Head, Neck, Torso + smooth shoulder/hip leg integration
        # Rigid plush head above Z=0.335 & forward of Y=-0.065 (keeps eyes/nose/muzzle rock-solid!)
        if p.z > 0.340 and p.y < -0.075:
            head_blend = max(0.0, min(1.0, (p.z - 0.340) / 0.032))
            w["Head"] = head_blend + 0.15
            if head_blend < 1.0:
                w["Neck"] = 1.0 - head_blend
            zone_tags.append("head")
            raw_weights.append(w)
            continue

        # Spine chain smooth Gaussian weights
        for bn in spine_bones:
            d, _ = pt_seg_dist(p, *bone_segs[bn])
            sigma = 0.068 if bn in ("Neck", "Head") else 0.088
            w[bn] = math.exp(-((d / sigma) ** 2))

        # Smooth shoulder/hip integration on upper limb flanks
        if p.z < 0.225:
            if p.y < -0.030:
                s_bn = "Shoulder_L" if p.x >= 0 else "Shoulder_R"
                u_bn = "UpperLeg_FL" if p.x >= 0 else "UpperLeg_FR"
                ds, _ = pt_seg_dist(p, *bone_segs[s_bn])
                du, _ = pt_seg_dist(p, *bone_segs[u_bn])
                if abs(p.x) > 0.042:
                    w[s_bn] = math.exp(-((ds / 0.055) ** 2)) * 1.15
                    w[u_bn] = math.exp(-((du / 0.048) ** 2)) * 1.35
            elif p.y > 0.055:
                h_bn = "Hip_L" if p.x >= 0 else "Hip_R"
                u_bn = "UpperLeg_BL" if p.x >= 0 else "UpperLeg_BR"
                dh, _ = pt_seg_dist(p, *bone_segs[h_bn])
                du, _ = pt_seg_dist(p, *bone_segs[u_bn])
                if abs(p.x) > 0.045:
                    w[h_bn] = math.exp(-((dh / 0.058) ** 2)) * 1.15
                    w[u_bn] = math.exp(-((du / 0.054) ** 2)) * 1.35

        zone_tags.append("torso")
        raw_weights.append(w)

    # Normalize raw weights first
    def norm_top4(wd):
        items = sorted(wd.items(), key=lambda kv: kv[1], reverse=True)[:4]
        tot = sum(v for _, v in items)
        if tot <= 1e-8:
            return {"Pelvis": 1.0}
        return {k: v / tot for k, v in items if v / tot > 1e-4}

    weights = [norm_top4(w) for w in raw_weights]

    # 5 passes of gentle edge-graph smoothing (buttery soft shoulders/ankles, rock-solid head!)
    for _ in range(5):
        nxt = []
        for i in range(n_verts):
            if zone_tags[i] == "head":
                nxt.append(weights[i])
                continue
            acc = {}
            for k, val in weights[i].items():
                acc[k] = val * 1.6
            for nb in adj[i]:
                # Don't bleed weights between incompatible zones (e.g., head->ear or fl->fr)
                if zone_tags[nb] in ("ear_l", "ear_r") and zone_tags[i] != zone_tags[nb]:
                    continue
                for k, val in weights[nb].items():
                    acc[k] = acc.get(k, 0.0) + val * 0.4
            nxt.append(norm_top4(acc))
        weights = nxt

    for i, wd in enumerate(weights):
        for bn, val in wd.items():
            body_obj.vertex_groups[bn].add([i], val, "REPLACE")

    # Assign crisp rigid weights to hero detail sub-meshes BEFORE joining!
    rigid_map = {
        "eyes": [("Head", 1.0)],
        "nose": [("Head", 1.0)],
        "whiskers": [("Head", 1.0)],
        "collar": [("Neck", 1.0)],
        "bell": [("Neck", 1.0)],
    }
    for key, obj in parts_dict.items():
        v_ids = [v.index for v in obj.data.vertices]
        for bn, val in rigid_map[key]:
            vg = obj.vertex_groups.new(name=bn)
            vg.add(v_ids, val, "REPLACE")

    # Join all parts into ONE single skinned mesh ("Cat")!
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    for obj in parts_dict.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.join()
    body_obj.name = "Cat"

    # Guarantee limit_total(4) & normalize_all on the joined mesh
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Verify ZERO unweighted vertices and exact normalization!
    for v in body_obj.data.vertices:
        assert 1 <= len(v.groups) <= 4, f"Vertex {v.index} has {len(v.groups)} weights!"
        s = sum(g.weight for g in v.groups)
        assert abs(s - 1.0) < 1e-3, f"Vertex {v.index} weight sum {s} != 1.0"

    # Bind cleanly to Armature
    body_obj.parent = arm_obj
    mod = body_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True

    return body_obj


# ---------------------------------------------------------------------------
# Animation Engine (14 Smooth 30fps Loops + Auto Floor Grounding!)
# ---------------------------------------------------------------------------
def clear_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def deg(a):
    return math.radians(a)


def set_rot(arm_obj, bname, rx=0.0, ry=0.0, rz=0.0):
    """Sets bone local XYZ Euler rotation in degrees.
    Because local +X == World +X on every bone:
      - Spine/Neck/Head: +rx = pitch DOWN, -rx = pitch UP; +rz = yaw LEFT, -rz = yaw RIGHT; +ry = roll
      - Legs (pointing down): +rx = swing BACK, -rx = swing FORWARD!
      - Tail (pointing back-up): +rx = curl FORWARD/UP over back, -rx = lower DOWN!
    """
    pb = arm_obj.pose.bones[bname]
    pb.rotation_euler = (deg(rx), deg(ry), deg(rz))


def set_pelvis_world_offset(arm_obj, dx=0.0, dy=0.0, dz=0.0):
    """Translates Pelvis in WORLD space (converts to Pelvis local bone rest frame)."""
    pb = arm_obj.pose.bones["Pelvis"]
    inv_m = pb.bone.matrix_local.to_3x3().inverted()
    pb.location = inv_m @ Vector((dx, dy, dz))


def eval_min_z(cat_obj):
    """Evaluates deformed mesh via depsgraph and returns exact minimum world Z."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = cat_obj.evaluated_get(dg)
    me = ev.to_mesh()
    mat = ev.matrix_world
    min_z = min((mat @ v.co).z for v in me.vertices)
    ev.to_mesh_clear()
    return min_z


def pose_for_clip(arm_obj, clip_name, phase):
    """
    Sets the exact analytic pose for clip_name at normalized cycle phase in [0.0, 1.0].
    Note: phase=0.0 and phase=1.0 MUST produce identical transforms for seamless looping!
    """
    clear_pose(arm_obj)
    w = 2.0 * math.pi * phase
    s1 = math.sin(w)
    c1 = math.cos(w)
    s2 = math.sin(2.0 * w)
    c2 = math.cos(2.0 * w)

    # Return desired extra ground clearance (0.0 = flush on Z=0 floor!)
    ground_clearance = 0.0

    if clip_name == "Idle":
        # Gentle chest breathing, relaxed head sway, soft tail S-wave, cute ear twitch
        breath = s1
        set_rot(arm_obj, "Spine1", rx=1.5 * breath)
        set_rot(arm_obj, "Spine2", rx=-2.0 * breath)
        set_rot(arm_obj, "Chest", rx=-2.5 * breath)
        set_rot(arm_obj, "Neck", rx=2.5 * breath, rz=4.5 * math.sin(w - 0.5))
        set_rot(arm_obj, "Head", rx=2.0 * math.sin(w - 0.7), ry=2.5 * c1, rz=5.5 * math.sin(w - 0.4))
        # Cute occasional ear flick on one side
        twitch = max(0.0, math.sin(w * 2.0 - 1.0)) ** 6
        set_rot(arm_obj, "Ear_L", rx=10.0 * twitch, rz=6.0 * twitch)
        set_rot(arm_obj, "Ear_R", rx=3.0 * s1)
        # Graceful feline tail S-wave
        set_rot(arm_obj, "Tail1", rx=4.0 * s1, ry=10.0 * math.sin(w))
        set_rot(arm_obj, "Tail2", rx=6.0 * math.sin(w - 0.6), ry=14.0 * math.sin(w - 0.8))
        set_rot(arm_obj, "Tail3", rx=8.0 * math.sin(w - 1.2), ry=16.0 * math.sin(w - 1.5))
        set_rot(arm_obj, "Tail4", rx=8.0 * math.sin(w - 1.8), ry=14.0 * math.sin(w - 2.1))
        set_pelvis_world_offset(arm_obj, dz=0.002 * breath)

    elif clip_name == "Walk":
        # Fluid 4-beat feline walk stride (FL=0.0, BR=0.25, FR=0.5, BL=0.75)
        def front_leg(side, ph):
            a = 2.0 * math.pi * ph
            swing = math.sin(a)
            lift = max(0.0, math.cos(a))
            sh = f"Shoulder_{side}"
            up = f"UpperLeg_F{side}"
            lo = f"LowerLeg_F{side}"
            pw = f"Paw_F{side}"
            set_rot(arm_obj, sh, rx=6.0 * swing)
            set_rot(arm_obj, up, rx=-22.0 * swing - 10.0 * lift)
            set_rot(arm_obj, lo, rx=28.0 * lift + 10.0 * max(0.0, swing))
            set_rot(arm_obj, pw, rx=-14.0 * lift + 12.0 * swing)

        def back_leg(side, ph):
            a = 2.0 * math.pi * ph
            swing = math.sin(a)
            lift = max(0.0, math.cos(a))
            hp = f"Hip_{side}"
            up = f"UpperLeg_B{side}"
            lo = f"LowerLeg_B{side}"
            pw = f"Paw_B{side}"
            set_rot(arm_obj, hp, rx=5.0 * swing)
            set_rot(arm_obj, up, rx=-24.0 * swing - 12.0 * lift)
            set_rot(arm_obj, lo, rx=26.0 * lift + 8.0 * swing)
            set_rot(arm_obj, pw, rx=-10.0 * lift + 10.0 * swing)

        front_leg("L", phase)
        back_leg("R", (phase + 0.25) % 1.0)
        front_leg("R", (phase + 0.50) % 1.0)
        back_leg("L", (phase + 0.75) % 1.0)

        # Subtle feline spine sway & head stabilization
        set_rot(arm_obj, "Pelvis", rx=2.5 * c2, ry=3.5 * s1, rz=4.5 * s1)
        set_rot(arm_obj, "Spine1", rx=-2.5 * c2, rz=-5.0 * s1)
        set_rot(arm_obj, "Spine2", rx=-2.0 * c2, rz=-4.0 * s1)
        set_rot(arm_obj, "Chest", rx=2.5 * c2, rz=4.0 * s1)
        set_rot(arm_obj, "Neck", rx=-3.0 * c2, rz=-3.0 * s1)
        set_rot(arm_obj, "Head", rx=2.0 * c2, rz=-2.0 * s1)
        # Cheerful gently swaying raised tail
        set_rot(arm_obj, "Tail1", rx=10.0 + 4.0 * c2, ry=12.0 * s1)
        set_rot(arm_obj, "Tail2", rx=8.0, ry=14.0 * math.sin(w - 0.7))
        set_rot(arm_obj, "Tail3", rx=4.0, ry=15.0 * math.sin(w - 1.4))
        set_rot(arm_obj, "Tail4", rx=-4.0, ry=12.0 * math.sin(w - 2.0))
        ground_clearance = 0.002 * (1.0 - c2)

    elif clip_name == "Run":
        # Joyful bounding feline gallop (flexion + extension!)
        ext = s1  # +1 stretched open, -1 gathered underneath
        set_rot(arm_obj, "Pelvis", rx=-10.0 * ext)
        set_rot(arm_obj, "Spine1", rx=-12.0 * ext)
        set_rot(arm_obj, "Spine2", rx=-10.0 * ext)
        set_rot(arm_obj, "Chest", rx=12.0 * ext)
        set_rot(arm_obj, "Neck", rx=10.0 * ext)
        set_rot(arm_obj, "Head", rx=-6.0 * ext)
        set_rot(arm_obj, "Ear_L", rx=-10.0)
        set_rot(arm_obj, "Ear_R", rx=-10.0)

        # Front legs reach forward together (slight L/R lead offset)
        for s_name, off in (("L", 0.0), ("R", 0.12)):
            a = 2.0 * math.pi * ((phase + off) % 1.0)
            sw = math.sin(a)
            lf = max(0.0, math.cos(a))
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=-36.0 * sw - 14.0 * lf)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=42.0 * lf + 14.0 * max(0.0, sw))
            set_rot(arm_obj, f"Paw_F{s_name}", rx=-18.0 * lf)

        # Hind legs drive backward in opposite phase
        for s_name, off in (("L", 0.50), ("R", 0.62)):
            a = 2.0 * math.pi * ((phase + off) % 1.0)
            sw = math.sin(a)
            lf = max(0.0, math.cos(a))
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-38.0 * sw - 16.0 * lf)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=40.0 * lf + 10.0 * sw)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-12.0 * lf)

        # Streaming balanced tail
        set_rot(arm_obj, "Tail1", rx=-38.0 + 10.0 * c1)
        set_rot(arm_obj, "Tail2", rx=-18.0 + 10.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=-10.0 + 10.0 * math.sin(w - 1.2))
        set_rot(arm_obj, "Tail4", rx=-6.0 + 10.0 * math.sin(w - 1.8))
        # Subtle bounding airborne hop
        ground_clearance = 0.036 * max(0.0, c1)

    elif clip_name == "Sit":
        # Adorable upright seated cat: pelvis low on floor, spine ~48° upright, hind legs tucked cleanly forward, front paws planted!
        br = s1
        set_rot(arm_obj, "Pelvis", rx=-32.0)
        set_rot(arm_obj, "Spine1", rx=-16.0 - 1.5 * br)
        set_rot(arm_obj, "Spine2", rx=-8.0 - 1.0 * br)
        set_rot(arm_obj, "Chest", rx=14.0 + 1.0 * br)
        set_rot(arm_obj, "Neck", rx=28.0 + 1.5 * br, rz=4.5 * math.sin(w - 0.5))
        set_rot(arm_obj, "Head", rx=14.0 + 1.5 * c1, ry=3.5 * s1, rz=5.5 * math.sin(w - 0.3))
        set_rot(arm_obj, "Ear_L", rx=5.0 * max(0.0, s2) ** 4)
        set_rot(arm_obj, "Ear_R", rx=2.0 * s1)

        # Front legs straight & neatly planted in front of haunches
        for s_name, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Shoulder_{s_name}", rx=16.0, rz=-4.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=26.0, ry=-3.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=-8.0)
            set_rot(arm_obj, f"Paw_F{s_name}", rx=10.0)

        # Hind legs folded cleanly forward flat against the floor beside haunches
        for s_name, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{s_name}", rx=-12.0, ry=10.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-52.0, ry=10.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=68.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-18.0)

        # Tail sweeps down along floor and wraps gently around right side!
        set_rot(arm_obj, "Tail1", rx=-64.0, ry=-26.0 + 4.0 * s1, rz=-22.0)
        set_rot(arm_obj, "Tail2", rx=-10.0, ry=-32.0 + 6.0 * math.sin(w - 0.7), rz=-26.0)
        set_rot(arm_obj, "Tail3", rx=8.0, ry=-32.0 + 7.0 * math.sin(w - 1.4), rz=-24.0)
        set_rot(arm_obj, "Tail4", rx=10.0, ry=-24.0 + 6.0 * math.sin(w - 2.0), rz=-18.0)

    elif clip_name == "Sleep":
        # Cozy curled cinnamon-roll donut nap resting FLAT on Z=0 floor, cheek nestled on tucked paws!
        br = s1
        set_rot(arm_obj, "Pelvis", rx=8.0, ry=-20.0, rz=14.0)
        set_rot(arm_obj, "Spine1", rx=10.0 + 1.5 * br, ry=-8.0, rz=34.0)
        set_rot(arm_obj, "Spine2", rx=10.0 + 2.0 * br, ry=-6.0, rz=36.0)
        set_rot(arm_obj, "Chest", rx=10.0 + 1.5 * br, ry=-6.0, rz=32.0)
        set_rot(arm_obj, "Neck", rx=34.0, ry=16.0, rz=26.0)
        set_rot(arm_obj, "Head", rx=28.0 + 1.5 * br, ry=32.0, rz=22.0)
        set_rot(arm_obj, "Ear_L", rx=-18.0, ry=12.0)
        set_rot(arm_obj, "Ear_R", rx=-18.0, ry=-12.0)

        # Front legs tucked snugly inward underneath chin/cheek!
        set_rot(arm_obj, "Shoulder_L", rx=-16.0, ry=-16.0)
        set_rot(arm_obj, "UpperLeg_FL", rx=-62.0, ry=-22.0)
        set_rot(arm_obj, "LowerLeg_FL", rx=82.0, ry=-12.0)
        set_rot(arm_obj, "Paw_FL", rx=-18.0)

        set_rot(arm_obj, "Shoulder_R", rx=-18.0, ry=14.0)
        set_rot(arm_obj, "UpperLeg_FR", rx=-66.0, ry=18.0)
        set_rot(arm_obj, "LowerLeg_FR", rx=84.0, ry=10.0)
        set_rot(arm_obj, "Paw_FR", rx=-18.0)

        # Hind legs folded flat & tucked tightly underneath belly
        set_rot(arm_obj, "Hip_L", rx=-18.0, ry=30.0)
        set_rot(arm_obj, "UpperLeg_BL", rx=-82.0, ry=22.0)
        set_rot(arm_obj, "LowerLeg_BL", rx=74.0)
        set_rot(arm_obj, "Paw_BL", rx=-14.0)

        set_rot(arm_obj, "Hip_R", rx=-16.0, ry=-24.0)
        set_rot(arm_obj, "UpperLeg_BR", rx=-78.0, ry=-18.0)
        set_rot(arm_obj, "LowerLeg_BR", rx=70.0)
        set_rot(arm_obj, "Paw_BR", rx=-14.0)

        # Plush tail curled flat along the floor wrapping snugly around the curled body!
        set_rot(arm_obj, "Tail1", rx=-78.0, ry=36.0, rz=28.0)
        set_rot(arm_obj, "Tail2", rx=-8.0, ry=42.0, rz=34.0)
        set_rot(arm_obj, "Tail3", rx=6.0, ry=42.0 + 2.5 * br, rz=34.0)
        set_rot(arm_obj, "Tail4", rx=8.0, ry=36.0 + 3.0 * br, rz=26.0)

    elif clip_name == "Eat":
        # Graceful feeding crouch leaning smoothly forward toward food dish, rhythmic happy nibbling!
        nibble = math.sin(2.0 * w)
        chew = math.sin(4.0 * w)
        set_rot(arm_obj, "Pelvis", rx=-6.0)
        set_rot(arm_obj, "Spine1", rx=6.0)
        set_rot(arm_obj, "Spine2", rx=9.0)
        set_rot(arm_obj, "Chest", rx=12.0 + 1.8 * nibble)
        set_rot(arm_obj, "Neck", rx=24.0 + 5.0 * nibble)
        set_rot(arm_obj, "Head", rx=10.0 + 6.5 * nibble + 2.0 * chew)
        set_rot(arm_obj, "Ear_L", rx=4.0 * nibble)
        set_rot(arm_obj, "Ear_R", rx=4.0 * nibble)

        # Front & hind legs softly bent in a graceful feeding stance
        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=-28.0)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=40.0)
            set_rot(arm_obj, f"Paw_F{s_name}", rx=-22.0)
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-22.0)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=30.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-8.0)

        set_rot(arm_obj, "Tail1", rx=10.0, ry=16.0 * s1)
        set_rot(arm_obj, "Tail2", rx=8.0, ry=18.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=4.0, ry=18.0 * math.sin(w - 1.3))
        set_rot(arm_obj, "Tail4", rx=-4.0, ry=14.0 * math.sin(w - 1.9))

    elif clip_name == "Drink":
        # Graceful crouch hovering over water bowl with delicate rhythmic lapping bob
        lap = math.sin(3.0 * w)
        set_rot(arm_obj, "Pelvis", rx=-5.0)
        set_rot(arm_obj, "Spine1", rx=5.0)
        set_rot(arm_obj, "Spine2", rx=8.0)
        set_rot(arm_obj, "Chest", rx=10.0 + 1.5 * lap)
        set_rot(arm_obj, "Neck", rx=22.0 + 3.5 * lap)
        set_rot(arm_obj, "Head", rx=12.0 + 5.0 * lap)

        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=-24.0)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=34.0)
            set_rot(arm_obj, f"Paw_F{s_name}", rx=-18.0)
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-18.0)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=26.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-6.0)

        set_rot(arm_obj, "Tail1", rx=6.0, ry=10.0 * s1)
        set_rot(arm_obj, "Tail2", rx=4.0, ry=12.0 * math.sin(w - 0.7))
        set_rot(arm_obj, "Tail3", rx=2.0, ry=12.0 * math.sin(w - 1.4))
        set_rot(arm_obj, "Tail4", rx=-2.0, ry=10.0 * math.sin(w - 2.0))

    elif clip_name == "Play":
        # Playful crouch with alternating front-paw batting swipes + joyous bounce + swishing tail!
        bat_l = max(0.0, s1)
        bat_r = max(0.0, -s1)
        bounce = max(0.0, math.sin(2.0 * w))
        set_rot(arm_obj, "Pelvis", rx=-18.0 + 5.0 * bounce)
        set_rot(arm_obj, "Spine1", rx=-6.0, rz=8.0 * s1)
        set_rot(arm_obj, "Spine2", rx=-4.0, rz=10.0 * s1)
        set_rot(arm_obj, "Chest", rx=6.0, rz=10.0 * s1)
        set_rot(arm_obj, "Neck", rx=14.0, rz=-6.0 * s1)
        set_rot(arm_obj, "Head", rx=6.0 - 6.0 * bounce, ry=8.0 * s1, rz=-10.0 * s1)
        set_rot(arm_obj, "Ear_L", rx=8.0)
        set_rot(arm_obj, "Ear_R", rx=8.0)

        # Alternating playful front-paw swipes!
        set_rot(arm_obj, "Shoulder_L", rx=-18.0 * bat_l, rz=-12.0 * bat_l)
        set_rot(arm_obj, "UpperLeg_FL", rx=-10.0 - 52.0 * bat_l, ry=-12.0 * bat_l)
        set_rot(arm_obj, "LowerLeg_FL", rx=28.0 + 18.0 * bat_l)
        set_rot(arm_obj, "Paw_FL", rx=-15.0 + 25.0 * bat_l)

        set_rot(arm_obj, "Shoulder_R", rx=-18.0 * bat_r, rz=12.0 * bat_r)
        set_rot(arm_obj, "UpperLeg_FR", rx=-10.0 - 52.0 * bat_r, ry=12.0 * bat_r)
        set_rot(arm_obj, "LowerLeg_FR", rx=28.0 + 18.0 * bat_r)
        set_rot(arm_obj, "Paw_FR", rx=-15.0 + 25.0 * bat_r)

        # Coiled playful hind legs
        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-42.0 + 12.0 * bounce)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=56.0 - 14.0 * bounce)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-16.0)

        # Excited swishing tail!
        set_rot(arm_obj, "Tail1", rx=18.0, ry=28.0 * s1)
        set_rot(arm_obj, "Tail2", rx=14.0, ry=32.0 * math.sin(w - 0.5))
        set_rot(arm_obj, "Tail3", rx=12.0, ry=34.0 * math.sin(w - 1.0))
        set_rot(arm_obj, "Tail4", rx=10.0, ry=28.0 * math.sin(w - 1.5))
        ground_clearance = 0.014 * bounce

    elif clip_name == "Scratch":
        # Hind legs planted, torso tilted upward ~40 deg, alternating vertical front-paw raking!
        rake_l = math.sin(2.0 * w)
        rake_r = math.sin(2.0 * w + math.pi)
        set_rot(arm_obj, "Pelvis", rx=-22.0)
        set_rot(arm_obj, "Spine1", rx=-14.0, ry=3.0 * rake_l)
        set_rot(arm_obj, "Spine2", rx=-10.0, rz=4.0 * rake_l)
        set_rot(arm_obj, "Chest", rx=2.0, rz=5.0 * rake_l)
        set_rot(arm_obj, "Neck", rx=18.0)
        set_rot(arm_obj, "Head", rx=16.0 - 3.0 * c2)

        # Front paws reaching high forward and alternating vertical raking strokes!
        set_rot(arm_obj, "Shoulder_L", rx=-16.0 - 12.0 * rake_l)
        set_rot(arm_obj, "UpperLeg_FL", rx=-52.0 - 22.0 * rake_l)
        set_rot(arm_obj, "LowerLeg_FL", rx=22.0 + 20.0 * max(0.0, -rake_l))
        set_rot(arm_obj, "Paw_FL", rx=18.0 - 18.0 * rake_l)

        set_rot(arm_obj, "Shoulder_R", rx=-16.0 - 12.0 * rake_r)
        set_rot(arm_obj, "UpperLeg_FR", rx=-52.0 - 22.0 * rake_r)
        set_rot(arm_obj, "LowerLeg_FR", rx=22.0 + 20.0 * max(0.0, -rake_r))
        set_rot(arm_obj, "Paw_FR", rx=18.0 - 18.0 * rake_r)

        # Hind legs firmly planted & bracing
        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-12.0)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=24.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=10.0)

        set_rot(arm_obj, "Tail1", rx=-18.0, ry=12.0 * s1)
        set_rot(arm_obj, "Tail2", rx=-10.0, ry=14.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=8.0, ry=14.0 * math.sin(w - 1.2))
        set_rot(arm_obj, "Tail4", rx=14.0, ry=10.0 * math.sin(w - 1.8))

    elif clip_name == "Stretch":
        # Classic big feline bow: front paws stretched far forward, chest low, rump & tail high, then smooth recovery!
        # Smooth bell envelope peaking gracefully around phase=0.45..0.55
        env = 0.5 * (1.0 - math.cos(w))
        env = env ** 0.75  # Hold full stretch comfortably
        set_rot(arm_obj, "Pelvis", rx=22.0 * env)
        set_rot(arm_obj, "Spine1", rx=16.0 * env)
        set_rot(arm_obj, "Spine2", rx=-14.0 * env)
        set_rot(arm_obj, "Chest", rx=-22.0 * env)
        set_rot(arm_obj, "Neck", rx=-16.0 * env)
        set_rot(arm_obj, "Head", rx=12.0 * env)

        for s_name in ("L", "R"):
            set_rot(arm_obj, f"Shoulder_{s_name}", rx=-24.0 * env)
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=-48.0 * env)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=12.0 * env)
            set_rot(arm_obj, f"Paw_F{s_name}", rx=22.0 * env)

            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=14.0 * env)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=-10.0 * env)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-12.0 * env)

        # Tail curls joyfully high!
        set_rot(arm_obj, "Tail1", rx=24.0 * env, ry=8.0 * s1)
        set_rot(arm_obj, "Tail2", rx=20.0 * env)
        set_rot(arm_obj, "Tail3", rx=16.0 * env)
        set_rot(arm_obj, "Tail4", rx=12.0 * env)

    elif clip_name == "Dig":
        # Looking down in litter box, rapid alternating front-paw backward digging strokes!
        dig_l = math.sin(2.0 * w)
        dig_r = math.sin(2.0 * w + math.pi)
        set_rot(arm_obj, "Pelvis", rx=-6.0)
        set_rot(arm_obj, "Spine1", rx=8.0)
        set_rot(arm_obj, "Spine2", rx=12.0, rz=4.0 * dig_l)
        set_rot(arm_obj, "Chest", rx=14.0)
        set_rot(arm_obj, "Neck", rx=30.0)
        set_rot(arm_obj, "Head", rx=22.0 + 3.0 * s2)

        # Rapid front-paw raking backward
        set_rot(arm_obj, "UpperLeg_FL", rx=-26.0 + 32.0 * dig_l)
        set_rot(arm_obj, "LowerLeg_FL", rx=34.0 + 28.0 * max(0.0, dig_l))
        set_rot(arm_obj, "Paw_FL", rx=-22.0 + 24.0 * dig_l)

        set_rot(arm_obj, "UpperLeg_FR", rx=-26.0 + 32.0 * dig_r)
        set_rot(arm_obj, "LowerLeg_FR", rx=34.0 + 28.0 * max(0.0, dig_r))
        set_rot(arm_obj, "Paw_FR", rx=-22.0 + 24.0 * dig_r)

        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-18.0)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=26.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-8.0)

        set_rot(arm_obj, "Tail1", rx=14.0, ry=10.0 * s1)
        set_rot(arm_obj, "Tail2", rx=10.0, ry=12.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=6.0)
        set_rot(arm_obj, "Tail4", rx=2.0)

    elif clip_name == "Pee":
        # Authentic natural feline urination squat:
        # Hind knees bent smoothly low near floor, pelvis lowered, back gently sloped,
        # tail held level / slightly lifted clear of litter, calm focused posture!
        br = s1
        set_rot(arm_obj, "Pelvis", rx=-18.0)
        set_rot(arm_obj, "Spine1", rx=-4.0 + 1.0 * br)
        set_rot(arm_obj, "Spine2", rx=2.0)
        set_rot(arm_obj, "Chest", rx=10.0 - 1.0 * br)
        set_rot(arm_obj, "Neck", rx=10.0)
        set_rot(arm_obj, "Head", rx=6.0 + 1.5 * br, rz=3.0 * math.sin(w - 0.5))

        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=6.0)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=-4.0)
            set_rot(arm_obj, f"Paw_F{s_name}", rx=4.0)

        # Smooth natural crouched hind legs (zero ankle kink!)
        for s_name, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{s_name}", rx=-6.0, ry=5.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-38.0, ry=5.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=50.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-12.0)

        set_rot(arm_obj, "Tail1", rx=-16.0 + 2.0 * br)
        set_rot(arm_obj, "Tail2", rx=-14.0)
        set_rot(arm_obj, "Tail3", rx=-6.0 + 2.5 * br)
        set_rot(arm_obj, "Tail4", rx=4.0 + 3.0 * br)

    elif clip_name == "Poop":
        # Authentic natural feline defecation posture:
        # Hind paws planted slightly wider, pelvis low, spine DISTINCTLY ARCHED UPWARD,
        # tail curled high, subtle gentle rhythm!
        pulse = 0.5 * (1.0 - c1)
        set_rot(arm_obj, "Pelvis", rx=-26.0 - 3.0 * pulse)
        set_rot(arm_obj, "Spine1", rx=20.0 + 3.0 * pulse)
        set_rot(arm_obj, "Spine2", rx=22.0 + 3.0 * pulse)
        set_rot(arm_obj, "Chest", rx=14.0 + 2.0 * pulse)
        set_rot(arm_obj, "Neck", rx=-10.0)
        set_rot(arm_obj, "Head", rx=-8.0 + 2.0 * pulse)
        set_rot(arm_obj, "Ear_L", rx=-8.0 - 4.0 * pulse)
        set_rot(arm_obj, "Ear_R", rx=-8.0 - 4.0 * pulse)

        for s_name, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"UpperLeg_F{s_name}", rx=-12.0, ry=-5.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_F{s_name}", rx=8.0)
            set_rot(arm_obj, f"Paw_F{s_name}", rx=-10.0)

        for s_name, sgn in (("L", 1.0), ("R", -1.0)):
            set_rot(arm_obj, f"Hip_{s_name}", rx=-8.0, ry=12.0 * sgn)
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-42.0, ry=10.0 * sgn)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=56.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-14.0)

        set_rot(arm_obj, "Tail1", rx=28.0 + 4.0 * pulse)
        set_rot(arm_obj, "Tail2", rx=20.0 + 3.0 * pulse)
        set_rot(arm_obj, "Tail3", rx=16.0 + 3.0 * pulse)
        set_rot(arm_obj, "Tail4", rx=14.0)

    elif clip_name == "Bury":
        # Looking down, front-right paw sweeping inward/backward in rhythmic covering arcs!
        sw = s1
        lift = max(0.0, c1)
        set_rot(arm_obj, "Pelvis", rx=-6.0, rz=-4.0 * sw)
        set_rot(arm_obj, "Spine1", rx=8.0, rz=-5.0 * sw)
        set_rot(arm_obj, "Spine2", rx=10.0, rz=-6.0 * sw)
        set_rot(arm_obj, "Chest", rx=14.0, rz=-8.0 * sw)
        set_rot(arm_obj, "Neck", rx=28.0, rz=8.0 * sw)
        set_rot(arm_obj, "Head", rx=20.0, rz=10.0 * sw)

        # Front-left paw planted steadily as anchor
        set_rot(arm_obj, "UpperLeg_FL", rx=-10.0)
        set_rot(arm_obj, "LowerLeg_FL", rx=14.0)
        set_rot(arm_obj, "Paw_FL", rx=-10.0)

        # Front-right paw performs wide inward/backward litter-covering sweep!
        set_rot(arm_obj, "Shoulder_R", rx=-14.0 * sw, rz=14.0 * sw)
        set_rot(arm_obj, "UpperLeg_FR", rx=-38.0 + 38.0 * sw - 14.0 * lift, ry=24.0 * sw)
        set_rot(arm_obj, "LowerLeg_FR", rx=30.0 + 24.0 * lift)
        set_rot(arm_obj, "Paw_FR", rx=-16.0 + 22.0 * sw)

        for s_name in ("L", "R"):
            set_rot(arm_obj, f"UpperLeg_B{s_name}", rx=-16.0)
            set_rot(arm_obj, f"LowerLeg_B{s_name}", rx=22.0)
            set_rot(arm_obj, f"Paw_B{s_name}", rx=-6.0)

        set_rot(arm_obj, "Tail1", rx=10.0, ry=-12.0 * sw)
        set_rot(arm_obj, "Tail2", rx=8.0, ry=-14.0 * math.sin(w - 0.6))
        set_rot(arm_obj, "Tail3", rx=6.0)
        set_rot(arm_obj, "Tail4", rx=2.0)

    return ground_clearance


def build_all_animations(arm_obj, cat_obj):
    """
    Authors all 14 smooth 30fps looping Actions, auto-calibrates Pelvis Z grounding via
    depsgraph so EVERY pose rests cleanly on Z = 0.0, and pushes each Action to its own
    named NLA track (Blender 5.3.1 API — zero use of removed action.fcurves!).
    """
    t0 = time.time()
    arm_obj.animation_data_create()
    # Clear existing NLA tracks if any
    while arm_obj.animation_data.nla_tracks:
        arm_obj.animation_data.nla_tracks.remove(arm_obj.animation_data.nla_tracks[0])

    all_bones = [pb for pb in arm_obj.pose.bones if pb.name != "Root"]
    pelvis_pb = arm_obj.pose.bones["Pelvis"]

    for clip_name, cycle_frames in ANIMATION_SPECS:
        act = bpy.data.actions.new(name=clip_name)
        arm_obj.animation_data.action = act

        # Sample densely (every 2 frames + exact endpoint cycle_frames + 1) for crisp smooth curves!
        sample_frames = list(range(1, cycle_frames + 1, 2))
        if sample_frames[-1] != cycle_frames + 1:
            sample_frames.append(cycle_frames + 1)

        # First pass: collect active bones across the clip so static bones emit zero bloat channels
        frame_poses = []
        active_bones = set()
        for f in sample_frames:
            phase = (f - 1) / float(cycle_frames)
            if f == cycle_frames + 1:
                phase = 0.0  # Exact wrap guarantee!
            clearance = pose_for_clip(arm_obj, clip_name, phase)

            bpy.context.view_layer.update()
            min_z = eval_min_z(cat_obj)
            dz_fix = clearance - min_z
            set_pelvis_world_offset(arm_obj, dz=dz_fix)

            rot_snap = {}
            for pb in all_bones:
                re = tuple(pb.rotation_euler)
                rot_snap[pb.name] = re
                if abs(re[0]) > 1e-4 or abs(re[1]) > 1e-4 or abs(re[2]) > 1e-4:
                    active_bones.add(pb.name)
            frame_poses.append((f, tuple(pelvis_pb.location), rot_snap))

        # Second pass: insert keyframes only on Pelvis location + active bones (keeps GLB super lean!)
        for f, pel_loc, rot_snap in frame_poses:
            pelvis_pb.location = pel_loc
            pelvis_pb.keyframe_insert(data_path="location", frame=f)
            for bname in active_bones:
                pb = arm_obj.pose.bones[bname]
                pb.rotation_euler = rot_snap[bname]
                pb.keyframe_insert(data_path="rotation_euler", frame=f)

        # Push action cleanly onto its own NLA track
        track = arm_obj.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 1, act)
        strip.name = clip_name
        arm_obj.animation_data.action = None

    clear_pose(arm_obj)
    bpy.context.view_layer.update()
    print(f"[Anim] Built {len(ANIMATION_SPECS)} grounded 30fps NLA animations in {time.time()-t0:.2f}s")


# ---------------------------------------------------------------------------
# Export & GLB JSON Verification
# ---------------------------------------------------------------------------
def apply_variant_materials(cat_obj, mats):
    """Safely swaps each material slot by role suffix (_Fur, _Eye, _Nose, _Whisker, _Collar, _Bell)."""
    role_map = {
        "_Fur": "fur",
        "_Eye": "eye",
        "_Nose": "nose",
        "_Whisker": "whisker",
        "_Collar": "collar",
        "_Bell": "bell",
    }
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

    # Select ONLY the cat armature and skinned cat mesh for clean export
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    cat_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj

    # Ensure no active action overrides NLA tracks & mute=False so exporter bakes each track cleanly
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
        export_skins=True,
        export_image_format="AUTO",
    )

    # Parse & verify exported GLB binary JSON chunk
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
    node_count = len(gj.get("nodes", []))
    joint_count = len(gj["skins"][0]["joints"]) if skin_count else 0

    # Compute exported triangle count from primitive index accessors
    tri_count = 0
    accessors = gj.get("accessors", [])
    for mesh_j in gj.get("meshes", []):
        for prim in mesh_j.get("primitives", []):
            if "indices" in prim:
                tri_count += accessors[prim["indices"]]["count"] // 3

    mb = file_size / (1024.0 * 1024.0)
    print(
        f"[GLB VERIFIED] {os.path.basename(out_path)} | size={mb:.2f} MB ({file_size:,} B) | "
        f"tris={tri_count:,} | skins={skin_count} (joints={joint_count}) | nodes={node_count} | "
        f"anims={len(anim_names)}: {anim_names}"
    )
    assert skin_count == 1, f"Expected 1 skin, got {skin_count}"
    assert file_size < 1_258_291, f"GLB exceeds 1.2 MB budget: {mb:.2f} MB!"
    return {
        "path": out_path,
        "size_bytes": file_size,
        "tris": tri_count,
        "skins": skin_count,
        "joints": joint_count,
        "nodes": node_count,
        "anims": anim_names,
    }


# ---------------------------------------------------------------------------
# EEVEE Studio Preview Renderer (Turnaround + 8-Pose Showcase)
# ---------------------------------------------------------------------------
def setup_studio_render(res_x=1920, res_y=1080):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.15

    # Warm cozy Japanese studio world light
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    nt = world.node_tree
    if nt is None:
        world.use_nodes = True
        nt = world.node_tree
    bg = nt.nodes.get("Background")
    bg.inputs["Color"].default_value = (*srgb_tuple_to_linear((0.94, 0.90, 0.84)), 1.0)
    bg.inputs["Strength"].default_value = 0.65

    # Clean warm cream tatami-inspired studio backdrop cyclorama
    bpy.ops.mesh.primitive_plane_add(size=14.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "StudioFloor"
    floor.data.materials.append(
        make_pbr_material("Mat_StudioFloor", base_color=(0.90, 0.85, 0.77), roughness=0.88, specular=0.15)
    )

    # 3-Point Warm Studio Lighting
    def add_area_light(name, loc, target, energy, size, color):
        ld = bpy.data.lights.new(name=name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = srgb_tuple_to_linear(color)
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = Vector(loc)
        direction = Vector(target) - lo.location
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lo

    add_area_light("KeyLight", (2.2, -3.2, 2.8), (0.0, 0.0, 0.28), 320.0, 2.2, (1.00, 0.96, 0.90))
    add_area_light("FillLight", (-2.6, -2.5, 1.8), (0.0, 0.0, 0.25), 140.0, 2.8, (0.90, 0.94, 1.00))
    add_area_light("RimLight", (0.2, 3.0, 2.4), (0.0, 0.0, 0.30), 210.0, 2.4, (1.00, 0.93, 0.82))

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    return cam_o


def aim_camera(cam_obj, loc, target, lens=52.0):
    cam_obj.data.lens = lens
    cam_obj.location = Vector(loc)
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def duplicate_cat_instance(arm_obj, cat_obj, suffix, mats=None):
    """Creates an independent linked-data copy of (Armature, CatMesh) for multi-cat studio shots."""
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
    bpy.context.collection.objects.link(new_cat)

    new_cat.parent = new_arm
    for m in new_cat.modifiers:
        if m.type == "ARMATURE":
            m.object = new_arm
    if mats is not None:
        apply_variant_materials(new_cat, mats)
    return new_arm, new_cat


def render_turnaround_sheet(arm_obj, cat_obj, all_mats):
    """
    Renders cats_turnaround.png (1920x1080):
    - Front row: All 4 coats (Tabby, Calico, Tuxedo, Blue) in cozy 3/4 hero angles!
    - Back/side showcase: Hero Tabby straight-front portrait + clean left side profile + rear 3/4!
    """
    os.makedirs(PREVIEWS_DIR, exist_ok=True)
    cam = setup_studio_render(1920, 1080)

    # Hide master rig during preview staging
    arm_obj.hide_render = True
    cat_obj.hide_render = True

    staged = []
    # Front row: All 4 distinct coats facing slightly 3/4 toward camera
    front_lineup = [
        ("tabby",  (-0.84, -0.28, 0.0),  26.0),
        ("calico", (-0.28, -0.28, 0.0),  18.0),
        ("tuxedo", ( 0.28, -0.28, 0.0), -18.0),
        ("blue",   ( 0.84, -0.28, 0.0), -26.0),
    ]
    for var, loc, yaw_deg in front_lineup:
        a, c = duplicate_cat_instance(arm_obj, cat_obj, f"lineup_{var}", all_mats[var])
        a.location = Vector(loc)
        a.rotation_euler = (0.0, 0.0, deg(yaw_deg))
        pose_for_clip(a, "Idle", 0.12)
        staged.extend([a, c])

    back_lineup = [
        ("tabby",  (-0.74, 0.56, 0.0),  90.0),   # Exact Side Profile!
        ("tabby",  ( 0.00, 0.56, 0.0),   0.0),   # Exact Front Portrait!
        ("calico", ( 0.74, 0.56, 0.0), 145.0),   # Rear 3/4 showing calico back & tail!
    ]
    for idx, (var, loc, yaw_deg) in enumerate(back_lineup):
        a, c = duplicate_cat_instance(arm_obj, cat_obj, f"turn_{idx}_{var}", all_mats[var])
        a.location = Vector(loc)
        a.rotation_euler = (0.0, 0.0, deg(yaw_deg))
        clear_pose(a)
        staged.extend([a, c])

    bpy.context.view_layer.update()
    # Pull camera cleanly back so ALL 7 cats are 100% framed with generous breathing room!
    aim_camera(cam, (0.0, -3.15, 1.08), (0.0, 0.12, 0.26), lens=48.0)
    out_png = os.path.join(PREVIEWS_DIR, "cats_turnaround.png")
    bpy.context.scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"[Preview] Rendered {out_png}")

    # Cleanup studio objects & duplicates
    for o in staged:
        bpy.data.objects.remove(o, do_unlink=True)
    for nm in ("StudioFloor", "KeyLight", "FillLight", "RimLight", "StudioCam"):
        if nm in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[nm], do_unlink=True)
    arm_obj.hide_render = False
    cat_obj.hide_render = False


def render_poses_sheet(arm_obj, cat_obj, all_mats):
    """
    Renders cats_poses.png (1920x1080):
    2x4 studio showcase of the 8 key required animation poses:
    Top row:    Walk, Sit, Sleep, Eat
    Bottom row: Play, Scratch, Pee, Poop
    Each cat rests cleanly on the Z=0 studio floor with alternating coats for clarity!
    """
    os.makedirs(PREVIEWS_DIR, exist_ok=True)
    cam = setup_studio_render(1920, 1080)

    arm_obj.hide_render = True
    cat_obj.hide_render = True

    # Clean 100% un-occluded 2x4 staging with elevated studio view so every paw & tail reads!
    # Top row:    Walk, Sit, Sleep, Eat
    # Bottom row: Play, Scratch, Pee, Poop
    poses_grid = [
        ("Walk",    0.15, "tabby",  (-1.14,  0.76, 0.0),  60.0),
        ("Sit",     0.20, "calico", (-0.38,  0.76, 0.0),  34.0),
        ("Sleep",   0.25, "tuxedo", ( 0.38,  0.76, 0.0), -18.0),
        ("Eat",     0.25, "blue",   ( 1.14,  0.76, 0.0), -62.0),

        ("Play",    0.25, "calico", (-1.08, -0.52, 0.0),  46.0),
        ("Scratch", 0.25, "tabby",  (-0.36, -0.52, 0.0),  56.0),
        ("Pee",     0.50, "blue",   ( 0.36, -0.52, 0.0), -66.0),
        ("Poop",    0.50, "tuxedo", ( 1.08, -0.52, 0.0), -70.0),
    ]

    staged = []
    for clip_name, phase, var, loc, yaw_deg in poses_grid:
        a, c = duplicate_cat_instance(arm_obj, cat_obj, f"pose_{clip_name}", all_mats[var])
        a.location = Vector(loc)
        a.rotation_euler = (0.0, 0.0, deg(yaw_deg))
        clearance = pose_for_clip(a, clip_name, phase)
        bpy.context.view_layer.update()
        min_z = eval_min_z(c)
        set_pelvis_world_offset(a, dz=clearance - min_z)
        bpy.context.view_layer.update()
        staged.extend([a, c])

    aim_camera(cam, (0.0, -3.55, 1.85), (0.0, 0.12, 0.18), lens=44.0)
    out_png = os.path.join(PREVIEWS_DIR, "cats_poses.png")
    bpy.context.scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"[Preview] Rendered {out_png}")

    for o in staged:
        bpy.data.objects.remove(o, do_unlink=True)
    for nm in ("StudioFloor", "KeyLight", "FillLight", "RimLight", "StudioCam"):
        if nm in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[nm], do_unlink=True)
    arm_obj.hide_render = False
    cat_obj.hide_render = False


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    t_start = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    previews_only = "--previews-only" in argv

    print("=== Building Pana Hero 3D Cats (Blender 5.3.1) ===")
    reset_scene()

    # 1. Sculpt & QuadriFlow Retopo Hero Seamless Body
    body_obj = build_sculpted_body()
    bbox = [body_obj.matrix_world @ Vector(c) for c in body_obj.bound_box]
    xs = [p.x for p in bbox]
    ys = [p.y for p in bbox]
    zs = [p.z for p in bbox]
    print(
        f"[Mesh] Body sculpted: {len(body_obj.data.polygons)} quads | "
        f"X=[{min(xs):.3f}, {max(xs):.3f}] ({max(xs)-min(xs):.3f}m) | "
        f"Y=[{min(ys):.3f}, {max(ys):.3f}] ({max(ys)-min(ys):.3f}m) | "
        f"Z=[{min(zs):.3f}, {max(zs):.3f}] ({max(zs)-min(zs):.3f}m)"
    )

    # 2. Bake 3D-to-UV maps once for all 4 coats
    pos_map, nrm_map, _ = rasterize_mesh_to_uv_maps(body_obj, size=TEX_SIZE)

    # 3. Generate materials & packed textures for all 4 coat variants
    all_mats = {}
    for var in ("tabby", "calico", "tuxedo", "blue"):
        all_mats[var] = create_materials_for_variant(var, pos_map, nrm_map)

    # 4. Build hero detail sub-meshes & assign initial material slots before joining
    eyes_obj = build_eyes_mesh()
    nose_obj = build_nose_mesh()
    whiskers_obj = build_whiskers_mesh()
    collar_obj, bell_obj = build_collar_and_bell(body_obj)

    for obj, mkey in (
        (body_obj, "fur"),
        (eyes_obj, "eye"),
        (nose_obj, "nose"),
        (whiskers_obj, "whisker"),
        (collar_obj, "collar"),
        (bell_obj, "bell"),
    ):
        obj.data.materials.clear()
        obj.data.materials.append(all_mats["tabby"][mkey])

    # 5. Build 29-bone Armature & cleanly join/skin single unified Cat mesh
    arm_obj = build_armature()
    cat_obj = assign_anatomical_weights(
        body_obj,
        {
            "eyes": eyes_obj,
            "nose": nose_obj,
            "whiskers": whiskers_obj,
            "collar": collar_obj,
            "bell": bell_obj,
        },
        arm_obj,
    )

    # 6. Author all 14 grounded 30fps looping animations onto NLA tracks
    build_all_animations(arm_obj, cat_obj)

    # 7. Export & verify all 4 .glb models
    if not previews_only:
        reports = []
        for var in ("tabby", "calico", "tuxedo", "blue"):
            apply_variant_materials(cat_obj, all_mats[var])
            reports.append(export_and_verify_glb(arm_obj, cat_obj, var))

    # 8. Render EEVEE studio QA sheets
    render_turnaround_sheet(arm_obj, cat_obj, all_mats)
    render_poses_sheet(arm_obj, cat_obj, all_mats)

    print(f"=== COMPLETE in {time.time()-t_start:.1f}s ===")


if __name__ == "__main__":
    main()
