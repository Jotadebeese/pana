"""
Pana (Feline Atlas) — Interactive 3D "Inside My Cat" Organs & X-Ray Model Builder
Photorealistic Medical-Visualization Edition (Stray-grade realistic domestic shorthair
proportions + Apple Vision Pro / National Geographic dark-studio anatomical clarity)

Target: Blender 5.3.1 (headless) -> glTF 2.0 (.glb) for flutter_scene

Usage:
  C:\\tools\\blender\\blender.exe --background --python-exit-code 1 ^
      --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_anatomy.py

Coordinate Convention (Blender):
  - Cat faces -Y (exports to glTF +Z with export_yup=True)
  - +Z is Up (exports to glTF +Y); all 4 paws rest flush on Z = 0.0
  - +X is Cat's Anatomical LEFT, -X is Cat's Anatomical RIGHT
  - Standing length ~0.92m, visual center near (0, 0, 0.38)
"""

import json
import math
import os
import struct

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree


# ---------------------------------------------------------------------------
# Paths & Strict Flutter Naming Contract (DO NOT RENAME!)
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
OUT_GLB = os.path.join(REPO_ROOT, "mobile", "assets", "models", "cat_anatomy.glb")
PREVIEW_DIR = os.path.join(SCRIPT_DIR, "previews")

REQUIRED_NODES = [
    "Organ_Brain",
    "Organ_Spine",
    "Organ_Heart",
    "Organ_Lungs",
    "Organ_Liver",
    "Organ_Stomach",
    "Organ_Intestines",
    "Organ_Kidneys",
    "Organ_Bladder",
    "BodyShell",  # Exported last for clean back-to-front translucent sorting
]

MAX_TRIS_BUDGET = 18000
MAX_SIZE_BYTES = 750 * 1024


# ---------------------------------------------------------------------------
# Color & Material Helpers (Exact sRGB Hex -> Linear RGB for Blender / glTF)
# ---------------------------------------------------------------------------
def srgb_channel_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(hex_str: str, alpha: float = 1.0):
    h = hex_str.lstrip("#")
    r = srgb_channel_to_linear(int(h[0:2], 16) / 255.0)
    g = srgb_channel_to_linear(int(h[2:4], 16) / 255.0)
    b = srgb_channel_to_linear(int(h[4:6], 16) / 255.0)
    return (r, g, b, alpha)


def make_material(
    name: str,
    hex_color: str,
    roughness: float = 0.35,
    metallic: float = 0.0,
    alpha: float = 1.0,
    emission_hex: str | None = None,
    emission_strength: float = 0.0,
    backface_culling: bool = False,
):
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_to_linear_rgba(hex_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Alpha"].default_value = alpha

    if emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear_rgba(emission_hex or hex_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if alpha < 0.999:
        mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = backface_culling
        if hasattr(mat, "use_transparent_shadow"):
            mat.use_transparent_shadow = True
    else:
        mat.blend_method = "OPAQUE"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "DITHERED"
        mat.use_backface_culling = backface_culling

    return mat


# ---------------------------------------------------------------------------
# Scene & Mesh Utilities
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def link_object(obj, collection=None):
    col = collection or bpy.context.scene.collection
    if obj.name not in col.objects:
        col.objects.link(obj)
    return obj


def set_smooth(obj):
    if obj.type != "MESH":
        return
    mesh = obj.data
    if len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()


def make_mesh_object(name: str, bm: bmesh.types.BMesh, material=None):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj)
    if material is not None:
        obj.data.materials.append(material)
    set_smooth(obj)
    return obj


def apply_all_modifiers(obj):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    for mod in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def recalc_normals_outward(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.validate(verbose=False)
    set_smooth(obj)


def remesh_sculpt_clean(
    obj,
    voxel_size: float,
    smooth_iters: int,
    target_tris: int,
    pre_smooth_factor: float = 0.46,
    final_smooth: int = 2,
    final_smooth_factor: float = 0.22,
):
    """Fuse sculptural organic primitives into one seamless watertight smooth surface."""
    remesh = obj.modifiers.new("VoxelRemesh", type="REMESH")
    remesh.mode = "VOXEL"
    remesh.voxel_size = voxel_size
    remesh.use_smooth_shade = True

    if smooth_iters > 0:
        sm = obj.modifiers.new("SmoothPre", type="SMOOTH")
        sm.factor = pre_smooth_factor
        sm.iterations = smooth_iters

    apply_all_modifiers(obj)

    cur_tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    if cur_tris > target_tris:
        dec = obj.modifiers.new("Decimate", type="DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = target_tris / float(cur_tris)
        apply_all_modifiers(obj)

    if final_smooth > 0:
        sm2 = obj.modifiers.new("SmoothPost", type="SMOOTH")
        sm2.factor = final_smooth_factor
        sm2.iterations = final_smooth
        apply_all_modifiers(obj)

    recalc_normals_outward(obj)
    return obj


def set_origin_preserve_world(obj, world_origin: Vector):
    """Move object origin to world_origin preserving world vertices, with unit scale (1,1,1)."""
    bpy.context.view_layer.update()
    mw = obj.matrix_world.copy()
    mesh = obj.data
    mesh.transform(mw)
    mesh.transform(Matrix.Translation(-world_origin))
    obj.matrix_world = Matrix.Translation(world_origin)
    obj.scale = (1.0, 1.0, 1.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    mesh.update()


def join_objects(objs, final_name: str, target_origin: Vector | None = None):
    assert len(objs) > 0
    bpy.context.view_layer.update()
    for o in objs:
        apply_all_modifiers(o)
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)

    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = final_name
    merged.data.name = final_name
    recalc_normals_outward(merged)
    set_origin_preserve_world(merged, target_origin if target_origin is not None else Vector((0.0, 0.0, 0.0)))
    return merged


# ---------------------------------------------------------------------------
# Spline & Organic Loft Primitives
# ---------------------------------------------------------------------------
def catmull_rom_point(p0: Vector, p1: Vector, p2: Vector, p3: Vector, t: float) -> Vector:
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def sample_catmull_rom(ctrl_pts, samples_per_seg: int = 8):
    pts = [Vector(p) for p in ctrl_pts]
    n = len(pts)
    if n < 2:
        return pts
    out = []
    for i in range(n - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(n - 1, i + 2)]
        for s in range(samples_per_seg):
            out.append(catmull_rom_point(p0, p1, p2, p3, s / float(samples_per_seg)))
    out.append(pts[-1].copy())
    return out


def sample_scalar_catmull(vals, samples_per_seg: int = 8):
    n = len(vals)
    out = []
    for i in range(n - 1):
        v0 = vals[max(0, i - 1)]
        v1 = vals[i]
        v2 = vals[i + 1]
        v3 = vals[min(n - 1, i + 2)]
        for s in range(samples_per_seg):
            t = s / float(samples_per_seg)
            t2 = t * t
            t3 = t2 * t
            v = 0.5 * (
                (2.0 * v1)
                + (-v0 + v2) * t
                + (2.0 * v0 - 5.0 * v1 + 4.0 * v2 - v3) * t2
                + (-v0 + 3.0 * v1 - 3.0 * v2 + v3) * t3
            )
            out.append(max(1e-4, v))
    out.append(max(1e-4, vals[-1]))
    return out


def compute_parallel_transport_frames(points):
    n = len(points)
    tangents = []
    for i in range(n):
        if i == 0:
            t = points[1] - points[0]
        elif i == n - 1:
            t = points[-1] - points[-2]
        else:
            t = points[i + 1] - points[i - 1]
        if t.length < 1e-8:
            t = Vector((0, 1, 0))
        tangents.append(t.normalized())

    t0 = tangents[0]
    ref = Vector((1, 0, 0)) if abs(t0.x) < 0.85 else Vector((0, 0, 1))
    n0 = (ref - t0 * ref.dot(t0)).normalized()
    b0 = t0.cross(n0).normalized()

    frames = [(t0, n0, b0)]
    prev_t, prev_n, prev_b = t0, n0, b0
    for i in range(1, n):
        cur_t = tangents[i]
        axis = prev_t.cross(cur_t)
        if axis.length > 1e-6:
            axis.normalize()
            angle = math.acos(max(-1.0, min(1.0, prev_t.dot(cur_t))))
            cur_n = (Matrix.Rotation(angle, 3, axis) @ prev_n).normalized()
        else:
            cur_n = prev_n.copy()
        cur_n = (cur_n - cur_t * cur_n.dot(cur_t)).normalized()
        cur_b = cur_t.cross(cur_n).normalized()
        frames.append((cur_t, cur_n, cur_b))
        prev_t, prev_n, prev_b = cur_t, cur_n, cur_b
    return frames


def add_elliptical_tube_to_bmesh(
    bm: bmesh.types.BMesh,
    points,
    radii_n,
    radii_b=None,
    ring_segs: int = 12,
    cap_start: bool = True,
    cap_end: bool = True,
    round_caps: bool = True,
    up_hint: Vector | None = None,
    profile_fn=None,
):
    if radii_b is None:
        radii_b = radii_n

    n_pts = len(points)
    if up_hint is not None:
        frames = []
        for i in range(n_pts):
            if i == 0:
                t = (points[1] - points[0]).normalized()
            elif i == n_pts - 1:
                t = (points[-1] - points[-2]).normalized()
            else:
                t = (points[i + 1] - points[i - 1]).normalized()
            n_vec = t.cross(up_hint)
            if n_vec.length < 1e-5:
                n_vec = t.cross(Vector((1, 0, 0)))
            n_vec.normalize()
            b_vec = n_vec.cross(t).normalized()
            frames.append((t, n_vec, b_vec))
    else:
        frames = compute_parallel_transport_frames(points)

    rings = []

    def make_ring(center, t_vec, n_vec, b_vec, rn, rb, idx_t):
        verts = []
        for k in range(ring_segs):
            ang = 2.0 * math.pi * k / ring_segs
            cn, sb = math.cos(ang), math.sin(ang)
            if profile_fn is not None:
                rn_m, rb_m = profile_fn(idx_t, ang, rn, rb)
            else:
                rn_m, rb_m = rn, rb
            p = center + n_vec * (cn * rn_m) + b_vec * (sb * rb_m)
            verts.append(bm.verts.new(p))
        return verts

    if cap_start and round_caps:
        t0, n0, b0 = frames[0]
        r0 = 0.5 * (radii_n[0] + radii_b[0])
        start_tip = bm.verts.new(points[0] - t0 * (r0 * 0.78))
        rings.append(make_ring(points[0] - t0 * (r0 * 0.40), t0, n0, b0, radii_n[0] * 0.72, radii_b[0] * 0.72, 0.0))
    else:
        start_tip = None

    for i in range(n_pts):
        t_v, n_v, b_v = frames[i]
        idx_t = i / max(1, n_pts - 1)
        rings.append(make_ring(points[i], t_v, n_v, b_v, radii_n[i], radii_b[i], idx_t))

    if cap_end and round_caps:
        te, ne, be = frames[-1]
        re = 0.5 * (radii_n[-1] + radii_b[-1])
        rings.append(make_ring(points[-1] + te * (re * 0.40), te, ne, be, radii_n[-1] * 0.72, radii_b[-1] * 0.72, 1.0))
        end_tip = bm.verts.new(points[-1] + te * (re * 0.78))
    else:
        end_tip = None

    for i in range(len(rings) - 1):
        r1, r2 = rings[i], rings[i + 1]
        for k in range(ring_segs):
            kn = (k + 1) % ring_segs
            bm.faces.new((r1[k], r1[kn], r2[kn], r2[k]))

    if cap_start:
        if start_tip is not None:
            r0 = rings[0]
            for k in range(ring_segs):
                bm.faces.new((start_tip, r0[(k + 1) % ring_segs], r0[k]))
        else:
            bm.faces.new(list(reversed(rings[0])))

    if cap_end:
        if end_tip is not None:
            re_r = rings[-1]
            for k in range(ring_segs):
                bm.faces.new((re_r[k], re_r[(k + 1) % ring_segs], end_tip))
        else:
            bm.faces.new(rings[-1])


def add_sculpted_ellipsoid(
    bm: bmesh.types.BMesh,
    center,
    radii,
    rot_euler=(0.0, 0.0, 0.0),
    u_segs: int = 16,
    v_segs: int = 12,
    deform_fn=None,
):
    c = Vector(center)
    rx, ry, rz = radii
    rot = Euler(rot_euler, "XYZ").to_matrix()
    tmp = bmesh.new()
    bmesh.ops.create_uvsphere(tmp, u_segments=u_segs, v_segments=v_segs, radius=1.0)
    for v in tmp.verts:
        p = v.co.copy()
        if deform_fn is not None:
            p = deform_fn(p)
        v.co = c + (rot @ Vector((p.x * rx, p.y * ry, p.z * rz)))

    vmap = {v.index: bm.verts.new(v.co) for v in tmp.verts}
    for f in tmp.faces:
        bm.faces.new([vmap[v.index] for v in f.verts])
    tmp.free()


def add_concave_feline_ear(bm: bmesh.types.BMesh, side: float):
    """Sculpt a realistic domestic shorthair ear with natural base depth and concave inner pinna."""
    base = Vector((side * 0.035, -0.328, 0.540))
    tip = Vector((side * 0.052, -0.335, 0.620))
    axis_up = (tip - base).normalized()
    length = (tip - base).length

    # Pinna opening faces forward (-Y) and gently outward (±X)
    raw_fwd = Vector((side * 0.34, -0.93, 0.12))
    axis_fwd = (raw_fwd - axis_up * raw_fwd.dot(axis_up)).normalized()
    axis_lat = axis_up.cross(axis_fwd).normalized()
    if axis_lat.x * side < 0:
        axis_lat = -axis_lat

    n_h = 14
    n_c = 20
    rings = []

    for ih in range(n_h):
        t = ih / float(n_h - 1)
        curve_fwd = 0.004 * math.sin(t * math.pi)
        curve_lat = 0.0025 * math.sin(t * math.pi * 0.85)
        center = base + axis_up * (t * length) + axis_fwd * curve_fwd + axis_lat * curve_lat

        # Classic domestic shorthair triangular ear: broad grounded base, softly rounded apex (not spiky!)
        width_half = 0.032 * ((1.0 - t) ** 0.72) + 0.0048 * math.sin(t * math.pi)
        width_half = max(0.0045, width_half)
        if t > 0.86:
            cap_f = math.cos(((t - 0.86) / 0.14) * math.pi * 0.5)
            width_half = max(0.0032, width_half * max(0.36, cap_f))

        # Authentic concave pinna bowl facing forward-outward, with fuller anatomical ear base
        cup_depth = 0.0135 * (math.sin(min(1.0, t * 1.04) * math.pi) ** 0.68) * (1.0 - 0.28 * t)
        wall_thick = 0.0115 * ((1.0 - t) ** 0.75) + 0.0046

        ring = []
        for k in range(n_c):
            ang = 2.0 * math.pi * k / n_c
            s = math.cos(ang)       # [-1, +1] medial (-1) to lateral (+1)
            face = math.sin(ang)    # >0 front inner pinna, <0 back outer pinna

            lat_asym = 1.14 if s > 0 else 0.86
            base_pocket = 1.0 + (0.16 * math.exp(-((t - 0.15) / 0.13) ** 2) if s > 0.30 else 0.0)
            lat_pos = s * width_half * lat_asym * base_pocket

            # Parabolic concave cup: rims curve forward (+axis_fwd), center recesses backward (-axis_fwd)
            fwd_mid = -cup_depth * (1.0 - s * s)
            # Fuller posterior concha near base so side profile reads naturally rounded, not paper-thin
            back_boost = 1.32 if (face < 0 and t < 0.45) else 1.0
            half_t = 0.5 * wall_thick * (0.56 + 0.44 * (1.0 - s * s)) * back_boost
            fwd_pos = fwd_mid + face * half_t

            p = center + axis_lat * lat_pos + axis_fwd * fwd_pos
            ring.append(bm.verts.new(p))
        rings.append(ring)

    base_center_v = bm.verts.new(base - axis_up * 0.006)
    tip_center_v = bm.verts.new(tip + axis_up * 0.0024)

    for ih in range(n_h - 1):
        r1, r2 = rings[ih], rings[ih + 1]
        for k in range(n_c):
            kn = (k + 1) % n_c
            bm.faces.new((r1[k], r1[kn], r2[kn], r2[k]))

    for k in range(n_c):
        kn = (k + 1) % n_c
        bm.faces.new((base_center_v, rings[0][kn], rings[0][k]))
        bm.faces.new((rings[-1][k], rings[-1][kn], tip_center_v))


# ---------------------------------------------------------------------------
# 1. BodyShell — Sleek Photorealistic Domestic Shorthair Cat (Crystal X-Ray Glass)
# ---------------------------------------------------------------------------
def build_body_shell(mat_shell):
    bm = bmesh.new()

    # ------------------------------------------------------------------
    # A. Lean Athletic Feline Torso (Deep Narrow Ribcage -> Tucked Waist -> Croup)
    # ------------------------------------------------------------------
    torso_ctrl = [
        (0.0, -0.236, 0.346),  # Point of breastbone / thoracic inlet
        (0.0, -0.184, 0.344),  # Deep athletic chest under withers
        (0.0, -0.112, 0.342),  # Laterally sleek ribcage
        (0.0, -0.025, 0.344),  # Last ribs transitioning to waist
        (0.0, +0.068, 0.352),  # Lean athletic feline waist (gentle ventral tuck)
        (0.0, +0.160, 0.362),  # Muscular lumbar / flank tuck
        (0.0, +0.232, 0.368),  # Sculpted feline croup / pelvis
        (0.0, +0.264, 0.362),  # Tapered rump into tail base
    ]
    # Narrower horizontally than a toy cat (true domestic shorthair feline compression!)
    torso_rx = [0.056, 0.076, 0.081, 0.079, 0.077, 0.074, 0.066, 0.044]
    torso_rz = [0.066, 0.098, 0.102, 0.098, 0.095, 0.090, 0.076, 0.054]

    t_pts = sample_catmull_rom(torso_ctrl, 8)
    t_rx = sample_scalar_catmull(torso_rx, 8)
    t_rz = sample_scalar_catmull(torso_rz, 8)

    def torso_profile(t_frac, ang, rn, rb):
        sb = math.sin(ang)
        cn = math.cos(ang)
        # Subtle dorsal withers / lumbar athletic ridge + sleek ventral tuck at flanks
        if sb > 0:
            rn_out = rn * (1.0 - 0.07 * (sb ** 2))
            withers_bump = 1.0 + 0.055 * math.exp(-((t_frac - 0.18) / 0.12) ** 2)
            lumbar_arc = 1.0 + 0.035 * math.exp(-((t_frac - 0.68) / 0.18) ** 2)
            rb_out = rb * withers_bump * lumbar_arc
        else:
            # Deep sleek chest keel tapering cleanly upward into an athletic waist/groin tuck
            rn_out = rn * (1.0 - 0.09 * (sb ** 2))
            chest_keel = 1.0 + 0.045 * math.exp(-((t_frac - 0.22) / 0.15) ** 2)
            waist_tuck = 1.0 - 0.075 * math.exp(-((t_frac - 0.78) / 0.18) ** 2)
            rb_out = rb * chest_keel * waist_tuck
        rn_out *= 1.0 + 0.02 * abs(cn)
        return rn_out, rb_out

    add_elliptical_tube_to_bmesh(
        bm,
        t_pts,
        t_rx,
        t_rz,
        ring_segs=26,
        up_hint=Vector((0, 0, 1)),
        profile_fn=torso_profile,
    )

    # Sculpted pectorals / sleek sternum prow transitioning smoothly into throat & forelegs
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.218, 0.326),
        radii=(0.052, 0.036, 0.060),
        rot_euler=(math.radians(22), 0.0, 0.0),
        u_segs=18,
        v_segs=14,
    )

    # Defined bilateral Scapula / Shoulder Blade musculature contour on upper front back
    for side in (-1.0, 1.0):
        scap_ctrl = [
            (side * 0.044, -0.156, 0.422),  # Upper dorsal scapula edge (withers)
            (side * 0.056, -0.182, 0.376),  # Scapula spine mid-blade
            (side * 0.052, -0.214, 0.326),  # Point of shoulder (glenoid/humerus head)
        ]
        add_elliptical_tube_to_bmesh(
            bm,
            sample_catmull_rom(scap_ctrl, 5),
            sample_scalar_catmull([0.020, 0.027, 0.031], 5),
            sample_scalar_catmull([0.030, 0.036, 0.034], 5),
            ring_segs=16,
            up_hint=Vector((0, -1, 0)),
        )

    # ------------------------------------------------------------------
    # B. Graceful Slender Arched Feline Neck
    # ------------------------------------------------------------------
    neck_ctrl = [
        (0.0, -0.188, 0.386),  # Withers / base of neck
        (0.0, -0.238, 0.418),  # Graceful feline arch
        (0.0, -0.282, 0.464),  # Slender mid-neck
        (0.0, -0.316, 0.500),  # Occipital / throat junction
    ]
    neck_rx = [0.058, 0.048, 0.043, 0.045]
    neck_rz = [0.068, 0.056, 0.049, 0.048]
    add_elliptical_tube_to_bmesh(
        bm,
        sample_catmull_rom(neck_ctrl, 7),
        sample_scalar_catmull(neck_rx, 7),
        sample_scalar_catmull(neck_rz, 7),
        ring_segs=20,
        up_hint=Vector((0, 1, 0.40)),
    )

    # ------------------------------------------------------------------
    # C. Realistic Triangular Domestic Shorthair Skull, Brow, Refined Muzzle & Concave Ears
    # ------------------------------------------------------------------
    def feline_cranium_deform(p: Vector) -> Vector:
        x, y, z = p.x, p.y, p.z
        # Slender domestic shorthair wedge: slightly narrower forehead, crisp cheekbones, tapered occiput
        if y < 0.0:
            # Narrow smoothly toward muzzle/face front
            face_taper = 1.0 - 0.24 * ((-y) ** 1.25)
            x *= face_taper
            # Flatten forehead slope gently toward brow stop
            if z > 0.15:
                z -= 0.10 * (-y) * (z - 0.15)
        else:
            # Sleek tapered occipital dome behind ears
            x *= 1.0 - 0.14 * (y ** 1.3)
            z *= 1.0 - 0.08 * (y ** 1.4)

        # Subtle sculpted zygomatic cheek contour (athletic, NOT plush chubby!)
        cheek = math.exp(-((z + 0.18) / 0.36) ** 2) * math.exp(-((y + 0.18) / 0.46) ** 2)
        x *= 1.0 + 0.12 * cheek

        # Subtle bilateral feline orbital sockets & supraorbital brow ridge!
        eye_socket = (
            math.exp(-((abs(x) - 0.46) / 0.24) ** 2)
            * math.exp(-((y + 0.72) / 0.30) ** 2)
            * math.exp(-((z - 0.08) / 0.28) ** 2)
        )
        brow_ridge = (
            math.exp(-((abs(x) - 0.38) / 0.28) ** 2)
            * math.exp(-((y + 0.74) / 0.26) ** 2)
            * math.exp(-((z - 0.38) / 0.20) ** 2)
        )
        y += 0.11 * eye_socket - 0.06 * brow_ridge
        z += 0.04 * brow_ridge
        return Vector((x, y, z))

    # Main slender triangular domestic shorthair cranium
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.336, 0.520),
        radii=(0.059, 0.066, 0.054),
        rot_euler=(math.radians(-6), 0.0, 0.0),
        u_segs=28,
        v_segs=22,
        deform_fn=feline_cranium_deform,
    )

    # Refined zygomatic cheek planes (sleek wedge transition from temple to muzzle)
    for side in (-1.0, 1.0):
        add_sculpted_ellipsoid(
            bm,
            center=(side * 0.032, -0.352, 0.502),
            radii=(0.028, 0.034, 0.027),
            rot_euler=(math.radians(-6), side * math.radians(10), side * math.radians(-16)),
            u_segs=16,
            v_segs=12,
        )

    # Defined feline nasal bridge (crisp stop sloping gracefully from brow to triangular nose tip!)
    bridge_ctrl = [
        (0.0, -0.376, 0.526),  # Forehead brow stop
        (0.0, -0.398, 0.515),  # Sleek straight nasal bridge
        (0.0, -0.420, 0.503),  # Crisp triangular nose tip
    ]
    add_elliptical_tube_to_bmesh(
        bm,
        sample_catmull_rom(bridge_ctrl, 5),
        sample_scalar_catmull([0.020, 0.0145, 0.0095], 5),
        sample_scalar_catmull([0.016, 0.0135, 0.0090], 5),
        ring_segs=16,
        up_hint=Vector((0, 0, 1)),
    )

    # Tapered feline muzzle + crisp bilateral whisker cushions (refined, NOT bulbous!)
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.398, 0.497),
        radii=(0.023, 0.026, 0.018),
        rot_euler=(math.radians(-12), 0.0, 0.0),
        u_segs=16,
        v_segs=12,
    )
    for side in (-1.0, 1.0):
        add_sculpted_ellipsoid(
            bm,
            center=(side * 0.013, -0.408, 0.492),
            radii=(0.0145, 0.015, 0.012),
            rot_euler=(0.0, 0.0, side * math.radians(-14)),
            u_segs=14,
            v_segs=10,
        )

    # Crisp feline nose leather tip
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.424, 0.501),
        radii=(0.0082, 0.0072, 0.0065),
        rot_euler=(math.radians(8), 0.0, 0.0),
        u_segs=12,
        v_segs=10,
    )

    # Clean sculpted lower jaw & crisp feline chin (tucks cleanly into slender throat!)
    jaw_ctrl = [
        (0.0, -0.342, 0.482),
        (0.0, -0.376, 0.478),
        (0.0, -0.404, 0.481),
    ]
    add_elliptical_tube_to_bmesh(
        bm,
        sample_catmull_rom(jaw_ctrl, 5),
        sample_scalar_catmull([0.026, 0.020, 0.0115], 5),
        sample_scalar_catmull([0.016, 0.013, 0.0090], 5),
        ring_segs=16,
        up_hint=Vector((0, 0, 1)),
    )

    # Thin realistic upright domestic shorthair ears with genuine concave inner pinnae
    for side in (-1.0, 1.0):
        add_concave_feline_ear(bm, side)

    # ------------------------------------------------------------------
    # D. Realistic Athletic Forelegs & Pronounced Digitigrade Hindlegs + Sculpted Paws
    # ------------------------------------------------------------------
    for side in (-1.0, 1.0):
        # --- FORELEG: Shoulder -> angled Humerus -> crisp Elbow -> tapered Forearm -> Wrist -> Pastern -> 4-Toe Paw ---
        y_off_f = -0.009 if side > 0 else +0.011  # Natural poised stance
        x_f = side * 0.044

        fore_ctrl = [
            (x_f * 1.12, -0.212 + y_off_f * 0.25, 0.324),  # Point of shoulder (humerus head)
            (x_f * 1.06, -0.168 + y_off_f * 0.45, 0.244),  # Crisp backward-tucked elbow!
            (x_f * 1.00, -0.172 + y_off_f * 0.72, 0.156),  # Sleek tapered muscular forearm
            (x_f * 0.98, -0.176 + y_off_f * 0.92, 0.072),  # Slender feline carpus / wrist
            (x_f * 0.98, -0.194 + y_off_f * 1.00, 0.022),  # Forward-angled pastern into paw
        ]
        fore_rx = [0.030, 0.024, 0.020, 0.0155, 0.0175]
        fore_ry = [0.036, 0.029, 0.023, 0.0175, 0.0200]
        add_elliptical_tube_to_bmesh(
            bm,
            sample_catmull_rom(fore_ctrl, 7),
            sample_scalar_catmull(fore_rx, 7),
            sample_scalar_catmull(fore_ry, 7),
            ring_segs=18,
            up_hint=Vector((0, -1, 0)),
        )
        # Subtle olecranon elbow prominence & carpal accessory pad
        add_sculpted_ellipsoid(
            bm,
            center=(x_f * 1.05, -0.154 + y_off_f * 0.45, 0.244),
            radii=(0.015, 0.018, 0.018),
            u_segs=12,
            v_segs=10,
        )
        add_sculpted_ellipsoid(
            bm,
            center=(x_f * 0.98, -0.165 + y_off_f * 0.92, 0.068),
            radii=(0.011, 0.011, 0.011),
            u_segs=10,
            v_segs=8,
        )

        # Compact sculpted feline forepaw with 4 distinct toe pads resting flush on Z = 0.0
        paw_fx = x_f * 0.98
        paw_fy = -0.206 + y_off_f
        add_sculpted_ellipsoid(
            bm,
            center=(paw_fx, paw_fy, 0.0175),
            radii=(0.0225, 0.0275, 0.0165),
            u_segs=16,
            v_segs=12,
        )
        # 4 sculpted feline toes (inner 2 slightly longer, outer 2 delicately stepped back)
        for tx, ty_ext, tr in (
            (-0.0138, -0.018, 0.0088),
            (-0.0048, -0.024, 0.0096),
            (+0.0048, -0.024, 0.0096),
            (+0.0138, -0.018, 0.0088),
        ):
            add_sculpted_ellipsoid(
                bm,
                center=(paw_fx + tx, paw_fy + ty_ext, 0.0132),
                radii=(tr, tr * 1.30, tr * 1.02),
                rot_euler=(math.radians(-8), 0.0, 0.0),
                u_segs=10,
                v_segs=8,
            )

        # --- HINDLEG: Athletic Thigh -> Forward Knee -> Swept Tibia -> Sharp Angled Hock -> Vertical Metatarsus -> Paw ---
        y_off_h = +0.014 if side > 0 else -0.014  # Complementary stride balance
        x_h = side * 0.048

        # Athletic muscular upper thigh (biceps femoris / quadriceps — single clean seamless sculpt!)
        add_sculpted_ellipsoid(
            bm,
            center=(x_h * 0.96, +0.204 + y_off_h * 0.30, 0.312),
            radii=(0.036, 0.064, 0.076),
            rot_euler=(math.radians(16), 0.0, 0.0),
            u_segs=18,
            v_segs=14,
        )
        # Sleek feline flank skin-fold bridging lean waist cleanly into the forward stifle (knee)
        add_sculpted_ellipsoid(
            bm,
            center=(x_h * 0.88, +0.156 + y_off_h * 0.42, 0.276),
            radii=(0.025, 0.044, 0.032),
            rot_euler=(math.radians(-24), 0.0, 0.0),
            u_segs=14,
            v_segs=10,
        )

        # Iconic digitigrade Z-chain: Hip -> Forward Knee -> Backward Hock -> Vertical Ankle -> Paw
        hind_ctrl = [
            (x_h * 1.00, +0.210 + y_off_h * 0.30, 0.344),  # Hip / gluteal anchor
            (x_h * 1.04, +0.156 + y_off_h * 0.55, 0.238),  # Distinct forward feline stifle (knee)!
            (x_h * 1.00, +0.208 + y_off_h * 0.78, 0.184),  # Sweeping muscular calf / tibia
            (x_h * 0.98, +0.262 + y_off_h * 0.94, 0.132),  # Crisp backward-angled hock (tarsus)!
            (x_h * 0.98, +0.244 + y_off_h * 0.98, 0.068),  # Slender near-vertical metatarsus
            (x_h * 0.98, +0.228 + y_off_h * 1.00, 0.022),  # Ankle crease into hind paw
        ]
        hind_rx = [0.036, 0.028, 0.021, 0.0165, 0.0148, 0.0170]
        hind_ry = [0.048, 0.035, 0.025, 0.0215, 0.0172, 0.0195]
        add_elliptical_tube_to_bmesh(
            bm,
            sample_catmull_rom(hind_ctrl, 7),
            sample_scalar_catmull(hind_rx, 7),
            sample_scalar_catmull(hind_ry, 7),
            ring_segs=18,
            up_hint=Vector((0, -1, 0)),
        )
        # Crisp calcaneus hock point + taut Achilles tendon profile
        add_sculpted_ellipsoid(
            bm,
            center=(x_h * 0.98, +0.270 + y_off_h * 0.94, 0.135),
            radii=(0.012, 0.016, 0.014),
            rot_euler=(math.radians(-18), 0.0, 0.0),
            u_segs=12,
            v_segs=10,
        )

        # Compact sculpted digitigrade hind paw with 4 toes resting flush on Z = 0.0
        paw_hx = x_h * 0.98
        paw_hy = +0.214 + y_off_h
        add_sculpted_ellipsoid(
            bm,
            center=(paw_hx, paw_hy, 0.0175),
            radii=(0.0220, 0.0280, 0.0162),
            u_segs=16,
            v_segs=12,
        )
        for tx, ty_ext, tr in (
            (-0.0132, -0.018, 0.0086),
            (-0.0046, -0.024, 0.0094),
            (+0.0046, -0.024, 0.0094),
            (+0.0132, -0.018, 0.0086),
        ):
            add_sculpted_ellipsoid(
                bm,
                center=(paw_hx + tx, paw_hy + ty_ext, 0.0132),
                radii=(tr, tr * 1.32, tr * 1.00),
                rot_euler=(math.radians(-8), 0.0, 0.0),
                u_segs=10,
                v_segs=8,
            )

    # ------------------------------------------------------------------
    # E. Fluid Slender Tapered Feline Tail (Poised Graceful S-Curve)
    # ------------------------------------------------------------------
    tail_ctrl = [
        (0.0, +0.244, 0.398),  # Tail root emerging smoothly from croup
        (0.0, +0.312, 0.392),  # Relaxed horizontal-slight-dip feline base sweep
        (0.0, +0.386, 0.424),  # Fluid upward inflecting arc
        (0.0, +0.448, 0.496),  # Poised curving mid-tail
        (0.0, +0.474, 0.580),  # Graceful high S-crest
        (0.0, +0.456, 0.648),  # Delicate upper curl
        (0.0, +0.420, 0.680),  # Slender tapered feline tip
    ]
    tail_r = [0.0235, 0.0205, 0.0185, 0.0170, 0.0155, 0.0140, 0.0122]
    add_elliptical_tube_to_bmesh(
        bm,
        sample_catmull_rom(tail_ctrl, 8),
        sample_scalar_catmull(tail_r, 8),
        sample_scalar_catmull(tail_r, 8),
        ring_segs=16,
    )

    obj = make_mesh_object("BodyShell", bm, mat_shell)
    # High-precision voxel remesh preserves thin concave ears, brow, hocks & sculpted toes!
    remesh_sculpt_clean(
        obj,
        voxel_size=0.0026,
        smooth_iters=6,
        target_tris=5000,
        pre_smooth_factor=0.44,
        final_smooth=2,
        final_smooth_factor=0.20,
    )

    # Plant all 4 paw soles flush on Z = 0.000
    mesh = obj.data
    min_z = min(v.co.z for v in mesh.vertices)
    for v in mesh.vertices:
        v.co.z -= min_z
        if v.co.z < 0.0018:
            v.co.z = 0.0
    mesh.update()
    recalc_normals_outward(obj)
    set_origin_preserve_world(obj, Vector((0.0, 0.0, 0.0)))
    return obj


# ---------------------------------------------------------------------------
# 2. Organ_Brain — Bilateral Gyri/Sulci Cerebrum + Olfactory Bulbs + Striated Cerebellum
# ---------------------------------------------------------------------------
def build_organ_brain(mat_cerebrum, mat_cerebellum):
    center = Vector((0.0, -0.338, 0.528))
    parts = []

    bm_cer = bmesh.new()
    for side in (-1.0, 1.0):
        def hemisphere_deform(p: Vector, s=side) -> Vector:
            x, y, z = p.x, p.y, p.z
            # Crisp flat medial wall -> unmistakable longitudinal interhemispheric fissure!
            if x * s < 0.0:
                x *= 0.16
            # Taper anteriorly into feline frontal lobes
            if y < 0.0:
                x *= 1.0 - 0.24 * (-y)
                z *= 1.0 - 0.18 * (-y)
            # Flatten ventral orbital base cleanly
            if z < -0.30:
                z = -0.30 + (z + 0.30) * 0.52
            # Sculpted organic sinuous feline gyri & sulci grooves (cruciate + ectosylvian + suprasylvian!)
            g1 = math.sin(y * 13.0 + z * 7.0 + s * 0.8)
            g2 = math.cos(z * 14.0 - y * 8.0 + (x * s) * 4.5)
            g3 = math.sin((x * s) * 11.5 + y * 9.5 - z * 5.0)
            ridge = 0.115 * (0.55 * g1 + 0.30 * g2 + 0.15 * g3)
            sulcus_pinch = -0.065 * (max(0.0, -g1) ** 1.45)
            medial_fade = max(0.0, min(1.0, (x * s + 0.12) / 0.36))
            scale_f = 1.0 + (ridge + sulcus_pinch) * medial_fade
            return Vector((x * scale_f, y * scale_f, z * scale_f))

        add_sculpted_ellipsoid(
            bm_cer,
            center=(side * 0.0130, -0.342, 0.531),
            radii=(0.0155, 0.0275, 0.0195),
            rot_euler=(math.radians(-7), side * math.radians(4), 0.0),
            u_segs=15,
            v_segs=11,
            deform_fn=hemisphere_deform,
        )
        # Paired anterior olfactory bulbs extending toward ethmoid/nasal cavity
        add_sculpted_ellipsoid(
            bm_cer,
            center=(side * 0.0052, -0.370, 0.523),
            radii=(0.0046, 0.0076, 0.0054),
            rot_euler=(math.radians(-16), 0.0, 0.0),
            u_segs=7,
            v_segs=5,
        )
    parts.append(make_mesh_object("_Brain_Cerebrum", bm_cer, mat_cerebrum))

    # Striated Cerebellum (horizontal folia grooves) + Smooth Pons & Brainstem
    bm_cb = bmesh.new()

    def cerebellum_deform(p: Vector) -> Vector:
        # Crisp parallel transverse cerebellar folia + slightly raised central vermis
        folia = 0.115 * math.sin(p.z * 24.0 + abs(p.x) * 3.0)
        vermis = 1.0 + 0.11 * math.exp(-(p.x / 0.26) ** 2)
        return Vector((p.x * (1.0 + folia * 0.35), p.y * (1.0 + folia) * vermis, p.z))

    add_sculpted_ellipsoid(
        bm_cb,
        center=(0.0, -0.312, 0.517),
        radii=(0.0160, 0.0138, 0.0128),
        rot_euler=(math.radians(15), 0.0, 0.0),
        u_segs=12,
        v_segs=10,
        deform_fn=cerebellum_deform,
    )

    stem_pts = sample_catmull_rom(
        [
            (0.0, -0.328, 0.514),
            (0.0, -0.310, 0.502),
            (0.0, -0.292, 0.488),
            (0.0, -0.276, 0.474),
        ],
        2,
    )
    stem_r = sample_scalar_catmull([0.0082, 0.0076, 0.0064, 0.0050], 2)
    add_elliptical_tube_to_bmesh(bm_cb, stem_pts, stem_r, [r * 0.88 for r in stem_r], ring_segs=7)
    parts.append(make_mesh_object("_Brain_Cerebellum", bm_cb, mat_cerebellum))

    return join_objects(parts, "Organ_Brain", target_origin=center)


# ---------------------------------------------------------------------------
# 3. Organ_Spine — Crisp Ivory Feline Skull Outline + Spine + Ribs + Scapulae + Pelvis
# ---------------------------------------------------------------------------
def build_organ_spine(mat_bone, mat_disc):
    parts = []

    # Spine centerline faithfully tracking the sleek arched neck, athletic back & S-tail
    spine_ctrl = [
        (0.0, -0.282, 0.478),  # C1 Atlas at foramen magnum
        (0.0, -0.254, 0.448),  # Mid cervical curve
        (0.0, -0.214, 0.416),  # C7/T1 thoracic inlet
        (0.0, -0.162, 0.418),  # Anterior thoracic (withers)
        (0.0, -0.092, 0.418),  # Mid thoracic
        (0.0, -0.008, 0.420),  # Thoracolumbar junction
        (0.0, +0.082, 0.426),  # Sleek athletic lumbar arch
        (0.0, +0.168, 0.426),  # Posterior lumbar / sacrum
        (0.0, +0.236, 0.402),  # Sacrum -> tail root
        (0.0, +0.306, 0.389),  # Proximal caudal base sweep (aligned to grounded BodyShell!)
        (0.0, +0.382, 0.419),  # Inflecting caudal arc
        (0.0, +0.444, 0.491),  # Mid caudal curve
        (0.0, +0.471, 0.574),  # High tail S-crest
        (0.0, +0.456, 0.636),  # Upper tail curl
        (0.0, +0.434, 0.662),  # Distal caudal tip tucked cleanly inside tail tip!
    ]
    spine_dense = sample_catmull_rom(spine_ctrl, 10)
    cum = [0.0]
    for i in range(1, len(spine_dense)):
        cum.append(cum[-1] + (spine_dense[i] - spine_dense[i - 1]).length)
    total_len = cum[-1]

    def sample_spine(s_val):
        s_c = max(0.0, min(total_len, s_val))
        for i in range(len(cum) - 1):
            if cum[i] <= s_c <= cum[i + 1]:
                f = (s_c - cum[i]) / max(1e-7, cum[i + 1] - cum[i])
                return (
                    spine_dense[i].lerp(spine_dense[i + 1], f),
                    (spine_dense[i + 1] - spine_dense[i]).normalized(),
                )
        return spine_dense[-1].copy(), (spine_dense[-1] - spine_dense[-2]).normalized()

    bm_bone = bmesh.new()
    bm_disc = bmesh.new()

    # Lean continuous intervertebral cord / discs
    core_pts = [sample_spine(u * total_len)[0] for u in [i / 26.0 for i in range(27)]]
    core_r = [
        max(0.0014, 0.0044 if (i / 26.0) < 0.60 else 0.0044 * (1.0 - 0.68 * (((i / 26.0) - 0.60) / 0.40)))
        for i in range(27)
    ]
    add_elliptical_tube_to_bmesh(bm_disc, core_pts, core_r, core_r, ring_segs=4, round_caps=False)

    # 25 Articulated Hourglass Vertebrae (Cervical -> Withers Thoracic -> Lumbar -> Tapering Caudal)
    n_verts = 25
    seg_len = total_len / float(n_verts)
    for idx in range(n_verts):
        u = idx / float(n_verts - 1)
        pos, tang = sample_spine(u * total_len)

        up_ref = Vector((0.0, 0.0, 1.0)) if pos.y < 0.34 else Vector((0.0, -0.75, 0.66)).normalized()
        x_ax = tang.cross(up_ref)
        if x_ax.length < 1e-4:
            x_ax = Vector((1.0, 0.0, 0.0))
        x_ax.normalize()
        if x_ax.x < 0:
            x_ax = -x_ax
        z_ax = x_ax.cross(tang).normalized()
        rot_m = Matrix((x_ax, tang, z_ax)).transposed()

        if pos.y < -0.205:
            # Cervical: wider C1 atlas wings & prominent C2 axis crest
            r_body, l_body = 0.0072, seg_len * 0.72
            spinous_h = 0.0090 if idx == 1 else 0.0068
            trans_w = 0.0130 if idx == 0 else 0.0102
        elif pos.y <= -0.015:
            # Thoracic: tall caudally-swept withers spinous processes tapering cleanly
            t_f = max(0.0, min(1.0, (pos.y - (-0.205)) / 0.19))
            r_body, l_body = 0.0076, seg_len * 0.75
            spinous_h = 0.0155 * (1.0 - 0.42 * t_f)
            trans_w = 0.0095
        elif pos.y <= 0.225:
            # Lumbar & Sacrum: stout vertebral bodies with prominent lateral transverse wings
            r_body, l_body = 0.0086, seg_len * 0.76
            spinous_h = 0.0105
            trans_w = 0.0140
        else:
            # Caudal tail vertebrae tapering cleanly to slender tip
            tail_u = max(0.0, min(1.0, (u - 0.56) / 0.44))
            r_body = 0.0064 * (1.0 - 0.66 * tail_u)
            l_body = seg_len * 0.78
            spinous_h = 0.0040 * max(0.0, 1.0 - 2.6 * tail_u)
            trans_w = 0.0

        segs = 5
        prof_y = [-l_body * 0.5, 0.0, l_body * 0.5]
        prof_r = [r_body * 1.10, r_body * 0.72, r_body * 1.10]
        rings = [
            [
                bm_bone.verts.new(
                    pos + rot_m @ Vector((math.cos(2 * math.pi * k / segs) * pr, py, math.sin(2 * math.pi * k / segs) * pr * 0.90))
                )
                for k in range(segs)
            ]
            for py, pr in zip(prof_y, prof_r)
        ]
        for ri in range(len(rings) - 1):
            r1, r2 = rings[ri], rings[ri + 1]
            for k in range(segs):
                kn = (k + 1) % segs
                bm_bone.faces.new((r1[k], r1[kn], r2[kn], r2[k]))
        bm_bone.faces.new(list(reversed(rings[0])))
        bm_bone.faces.new(rings[-1])

        if spinous_h > 0.003:
            sweep = +0.0055 if pos.y < 0.01 else -0.0032
            sp_pts = [
                pos + rot_m @ Vector((0.0, 0.0, r_body * 0.45)),
                pos + rot_m @ Vector((0.0, sweep, r_body * 0.60 + spinous_h)),
            ]
            add_elliptical_tube_to_bmesh(bm_bone, sp_pts, [0.0021, 0.0014], [0.0040, 0.0022], ring_segs=4, round_caps=False)

        if trans_w > 0.010 and pos.y > -0.285:
            for side in (-1.0, 1.0):
                tp_pts = [
                    pos + rot_m @ Vector((side * r_body * 0.52, 0.0, 0.0)),
                    pos + rot_m @ Vector((side * trans_w, -0.0035 if pos.y > 0.0 else 0.0015, -0.0020)),
                ]
                add_elliptical_tube_to_bmesh(bm_bone, tp_pts, [0.0019, 0.0012], [0.0025, 0.0015], ring_segs=4, round_caps=False)

    # Segmented Feline Sternum Keel (Manubrium -> Sternebrae -> Xiphoid)
    sternum_ctrl = [
        (0.0, -0.214, 0.306),
        (0.0, -0.168, 0.274),
        (0.0, -0.108, 0.264),
        (0.0, -0.056, 0.270),
    ]
    st_pts = sample_catmull_rom(sternum_ctrl, 3)
    n_st = len(st_pts)
    st_rx = [0.0050 * (1.0 - 0.25 * (i / (n_st - 1))) * (1.0 + 0.14 * math.sin((i / (n_st - 1)) * 7.0 * math.pi)) for i in range(n_st)]
    st_rz = [r * 0.78 for r in st_rx]
    add_elliptical_tube_to_bmesh(bm_bone, st_pts, st_rx, st_rz, ring_segs=5, round_caps=False)

    # 9 Delicate Curved Thoracic Rib Pairs (sleek open spacing so Heart & Lungs shine vividly!)
    n_ribs = 9
    for r_i in range(n_ribs):
        u = r_i / float(n_ribs - 1)
        y_top = -0.198 + u * 0.172
        z_top = 0.415 + 0.004 * math.sin(u * math.pi)
        max_x = 0.041 + 0.024 * math.sin((u ** 0.76) * math.pi * 0.88)

        if r_i < 7:
            st_u = r_i / 6.0
            y_bot = -0.208 + st_u * 0.146
            z_bot = 0.302 - 0.036 * math.sin(st_u * math.pi * 0.76)
            x_bot = 0.0045
        else:
            a_u = (r_i - 6) / 2.0
            y_bot = -0.054 + a_u * 0.030
            z_bot = 0.276 + a_u * 0.028
            x_bot = 0.024 + a_u * 0.020

        y_mid = y_top + 0.015 + 0.014 * u
        z_mid = 0.5 * (z_top + z_bot) + 0.012

        for side in (-1.0, 1.0):
            rib_ctrl = [
                (side * 0.007, y_top, z_top),
                (side * max_x * 0.76, y_top + 0.010, z_top - 0.015),
                (side * max_x, y_mid, z_mid),
                (side * max_x * 0.74, y_bot + 0.015, z_bot + 0.018),
                (side * x_bot, y_bot, z_bot),
            ]
            rib_pts = sample_catmull_rom(rib_ctrl, 2)
            add_elliptical_tube_to_bmesh(
                bm_bone, rib_pts, [0.0018] * len(rib_pts), [0.0025] * len(rib_pts), ring_segs=4, round_caps=False
            )

    # Bilateral Feline Scapulae (Authentic Sleek Sculpted Triangular Shoulder Blades + Spine Ridge!)
    # Positioned neatly lateral to the cranial ribs so cranial lungs & heart stay 100% unobstructed!
    for side in (-1.0, 1.0):
        scap_axis_pts = [
            Vector((side * 0.046, -0.204, 0.336)),  # Glenoid neck
            Vector((side * 0.052, -0.186, 0.368)),  # Mid blade (clears cranial lung cleanly!)
            Vector((side * 0.044, -0.164, 0.396)),  # Upper blade
            Vector((side * 0.026, -0.152, 0.408)),  # Dorsal vertebral border
        ]
        sc_pts = sample_catmull_rom(scap_axis_pts, 2)
        sc_rn = sample_scalar_catmull([0.0040, 0.0022, 0.0020, 0.0018], 2)   # Sleek bone thickness
        sc_rb = sample_scalar_catmull([0.0058, 0.0138, 0.0178, 0.0128], 2)   # Trim feline fan width

        def scap_profile(t_frac, ang, rn, rb, s=side):
            cn = math.cos(ang)
            sb = math.sin(ang)
            spine_bump = 1.0 + (1.10 * math.exp(-((sb - 0.08) / 0.24) ** 2) if (cn * s > 0.15 and 0.10 < t_frac < 0.90) else 0.0)
            return rn * spine_bump, rb

        add_elliptical_tube_to_bmesh(
            bm_bone,
            sc_pts,
            sc_rn,
            sc_rb,
            ring_segs=8,
            up_hint=Vector((0, -1, 0.25)).normalized(),
            profile_fn=scap_profile,
        )
        add_sculpted_ellipsoid(
            bm_bone,
            center=Vector((side * 0.046, -0.206, 0.334)),
            radii=(0.0048, 0.0060, 0.0054),
            rot_euler=(math.radians(-22), 0.0, 0.0),
            u_segs=7,
            v_segs=5,
        )

    # Refined Feline Pelvis (Flared Ilium Wings, Acetabulum, Ischial Arch & Pubic Symphysis)
    for side in (-1.0, 1.0):
        pelv_ctrl = [
            (side * 0.014, +0.168, 0.418),
            (side * 0.032, +0.198, 0.394),
            (side * 0.038, +0.220, 0.362),
            (side * 0.028, +0.250, 0.346),
            (side * 0.010, +0.234, 0.328),
            (side * 0.004, +0.208, 0.334),
        ]
        p_pts = sample_catmull_rom(pelv_ctrl, 2)
        p_rn = sample_scalar_catmull([0.0042, 0.0052, 0.0066, 0.0045, 0.0035, 0.0033], 2)
        p_rb = sample_scalar_catmull([0.0084, 0.0072, 0.0076, 0.0056, 0.0042, 0.0040], 2)
        add_elliptical_tube_to_bmesh(bm_bone, p_pts, p_rn, p_rb, ring_segs=4, round_caps=False)

    # ------------------------------------------------------------------
    # Crisp Architectural Feline Skull Wireframe/Outline (Framing Organ_Brain Openly!)
    # ------------------------------------------------------------------
    for side in (-1.0, 1.0):
        orb_center = Vector((side * 0.0165, -0.371, 0.517))
        orb_pts = []
        n_orb = 10
        for k in range(n_orb + 1):
            ang = 2.0 * math.pi * k / n_orb
            lx = math.cos(ang) * 0.0110
            lz = math.sin(ang) * 0.0118
            ly = -0.0026 * math.cos(ang)
            orb_pts.append(orb_center + Vector((lx * 0.66 - side * ly * 0.70, ly * 0.66 - lx * side * 0.56, lz)))
        add_elliptical_tube_to_bmesh(
            bm_bone, orb_pts, [0.0020] * len(orb_pts), [0.0024] * len(orb_pts), ring_segs=4, cap_start=False, cap_end=False, round_caps=False
        )

        z_pts = sample_catmull_rom(
            [
                (side * 0.0085, -0.402, 0.498),
                (side * 0.0245, -0.376, 0.502),
                (side * 0.0365, -0.350, 0.502),
                (side * 0.0310, -0.318, 0.506),
                (side * 0.0170, -0.296, 0.510),
            ],
            2,
        )
        add_elliptical_tube_to_bmesh(bm_bone, z_pts, [0.0025] * len(z_pts), [0.0035] * len(z_pts), ring_segs=4, round_caps=False)

        j_pts = sample_catmull_rom(
            [
                (side * 0.0255, -0.324, 0.514),
                (side * 0.0275, -0.322, 0.498),
                (side * 0.0235, -0.350, 0.484),
                (side * 0.0145, -0.382, 0.482),
                (side * 0.0035, -0.396, 0.485),
            ],
            2,
        )
        j_r = sample_scalar_catmull([0.0022, 0.0034, 0.0038, 0.0035, 0.0032], 2)
        add_elliptical_tube_to_bmesh(bm_bone, j_pts, [r * 0.72 for r in j_r], j_r, ring_segs=4, round_caps=False)

        uc_pts = [Vector((side * 0.0095, -0.400, 0.498)), Vector((side * 0.0095, -0.401, 0.489))]
        add_elliptical_tube_to_bmesh(bm_bone, uc_pts, [0.0020, 0.0005], [0.0022, 0.0005], ring_segs=4, round_caps=False)
        lc_pts = [Vector((side * 0.0072, -0.395, 0.485)), Vector((side * 0.0074, -0.396, 0.492))]
        add_elliptical_tube_to_bmesh(bm_bone, lc_pts, [0.0017, 0.0004], [0.0018, 0.0004], ring_segs=4, round_caps=False)

        cr_arch = sample_catmull_rom(
            [
                (side * 0.014, -0.366, 0.542),
                (side * 0.032, -0.340, 0.542),
                (side * 0.026, -0.308, 0.530),
                (side * 0.014, -0.296, 0.512),
            ],
            3,
        )
        add_elliptical_tube_to_bmesh(bm_bone, cr_arch, [0.0017] * len(cr_arch), [0.0022] * len(cr_arch), ring_segs=4, round_caps=False)

    sagittal_arch = sample_catmull_rom(
        [
            (0.0, -0.406, 0.502),
            (0.0, -0.394, 0.514),
            (0.0, -0.372, 0.534),
            (0.0, -0.342, 0.556),
            (0.0, -0.308, 0.546),
            (0.0, -0.292, 0.518),
        ],
        3,
    )
    sag_rx = sample_scalar_catmull([0.0075, 0.0068, 0.0072, 0.0024, 0.0024, 0.0038], 3)
    sag_rz = sample_scalar_catmull([0.0032, 0.0034, 0.0032, 0.0026, 0.0028, 0.0036], 3)
    add_elliptical_tube_to_bmesh(bm_bone, sagittal_arch, sag_rx, sag_rz, ring_segs=4, round_caps=False)

    add_sculpted_ellipsoid(
        bm_bone,
        center=(0.0, -0.330, 0.502),
        radii=(0.024, 0.030, 0.0075),
        rot_euler=(math.radians(-6), 0.0, 0.0),
        u_segs=8,
        v_segs=5,
    )

    parts.append(make_mesh_object("_Spine_Bone", bm_bone, mat_bone))
    parts.append(make_mesh_object("_Spine_Core", bm_disc, mat_disc))

    return join_objects(parts, "Organ_Spine", target_origin=Vector((0.0, 0.0, 0.40)))


# ---------------------------------------------------------------------------
# 4. Organ_Heart — Arterial Crimson 4-Chamber Heart + Aortic Arch & Venae Cavae
# ---------------------------------------------------------------------------
def build_organ_heart(mat_heart, mat_artery, mat_vein):
    # Centered cleanly in the left-ventral cardiac notch between ribs 3–6 (open visibility & beat clearance!)
    heart_center = Vector((+0.013, -0.144, 0.305))
    parts = []

    # Sculpted Left & Right Ventricles with unmistakable oblique paraconal interventricular groove
    bm_myo = bmesh.new()

    def heart_deform(p: Vector) -> Vector:
        x, y, z = p.x, p.y, p.z
        # Conical feline ventricular apex curving caudoventrally & slightly left
        apex_taper = 1.0 if z > 0.15 else max(0.28, 1.0 - 0.64 * ((0.15 - z) / 1.15) ** 1.25)
        x *= apex_taper
        y *= apex_taper
        if z < 0.0:
            x += 0.16 * (-z)
            y += 0.22 * (-z)
        # Prominent oblique paraconal interventricular sulcus separating Right (-X/cranial) & Left (+X/caudal) ventricles
        groove = math.exp(-(((x - 0.32 * z - 0.06) / 0.15) ** 2)) * max(0.0, 1.0 - abs(z) * 0.55)
        # Subtle coronary sulcus waist near upper base
        coronary = math.exp(-(((z - 0.56) / 0.14) ** 2))
        radial = 1.0 - 0.14 * groove - 0.08 * coronary
        return Vector((x * radial, y * radial, z))

    add_sculpted_ellipsoid(
        bm_myo,
        center=heart_center + Vector((0.0, 0.002, -0.005)),
        radii=(0.0235, 0.0270, 0.0345),
        rot_euler=(math.radians(26), math.radians(-10), math.radians(12)),
        u_segs=20,
        v_segs=16,
        deform_fn=heart_deform,
    )
    myo_obj = make_mesh_object("_Heart_Myocardium", bm_myo, mat_heart)
    remesh_sculpt_clean(myo_obj, voxel_size=0.0019, smooth_iters=3, target_tris=460, pre_smooth_factor=0.40, final_smooth=1)
    parts.append(myo_obj)

    # Distinct Scalloped Left & Right Auricles (Atrial Appendages crowning the coronary groove)
    bm_aur = bmesh.new()
    for sx, sy, sz, rot_y in ((+0.0125, -0.005, +0.021, -20), (-0.0125, -0.010, +0.019, +18)):
        def auricle_deform(p: Vector) -> Vector:
            scallop = 1.0 + 0.08 * math.sin(p.y * 9.0 + p.z * 6.0)
            return Vector((p.x * scallop, p.y * scallop, p.z))

        add_sculpted_ellipsoid(
            bm_aur,
            center=heart_center + Vector((sx, sy, sz)),
            radii=(0.0130, 0.0155, 0.0120),
            rot_euler=(math.radians(16), math.radians(rot_y), 0.0),
            u_segs=9,
            v_segs=7,
            deform_fn=auricle_deform,
        )
    parts.append(make_mesh_object("_Heart_Auricles", bm_aur, mat_heart))

    # Ascending Aortic Arch + Brachiocephalic & Left Subclavian Stubs + Pulmonary Trunk
    bm_art = bmesh.new()
    aorta_ctrl = [
        heart_center + Vector((0.001, -0.002, +0.016)),
        heart_center + Vector((0.004, -0.020, +0.044)),
        heart_center + Vector((0.005, -0.003, +0.060)),
        heart_center + Vector((0.003, +0.026, +0.060)),
        heart_center + Vector((0.001, +0.054, +0.055)),
    ]
    aorta_pts = sample_catmull_rom(aorta_ctrl, 3)
    aorta_r = sample_scalar_catmull([0.0068, 0.0064, 0.0060, 0.0054, 0.0046], 3)
    add_elliptical_tube_to_bmesh(bm_art, aorta_pts, aorta_r, aorta_r, ring_segs=6)

    # Brachiocephalic trunk & Left subclavian arterial stubs rising crisply cranially
    for off_y, off_x, r_br in ((-0.013, -0.002, 0.0032), (-0.001, +0.004, 0.0027)):
        br_pts = sample_catmull_rom(
            [
                heart_center + Vector((0.003 + off_x * 0.4, off_y, +0.053)),
                heart_center + Vector((0.003 + off_x, off_y - 0.008, +0.068)),
                heart_center + Vector((0.002 + off_x * 1.2, off_y - 0.015, +0.077)),
            ],
            2,
        )
        add_elliptical_tube_to_bmesh(bm_art, br_pts, [r_br] * len(br_pts), [r_br] * len(br_pts), ring_segs=5, round_caps=False)

    # Pulmonary trunk curving from right ventricle across left base
    pulm_pts = sample_catmull_rom(
        [
            heart_center + Vector((-0.005, -0.014, +0.012)),
            heart_center + Vector((+0.008, -0.015, +0.032)),
            heart_center + Vector((+0.017, +0.004, +0.038)),
        ],
        2,
    )
    add_elliptical_tube_to_bmesh(bm_art, pulm_pts, [0.0052] * len(pulm_pts), [0.0052] * len(pulm_pts), ring_segs=6, round_caps=False)
    parts.append(make_mesh_object("_Heart_Arteries", bm_art, mat_artery))

    # Cranial & Caudal Vena Cava Stubs (deeper venous plum-crimson for medical readability!)
    bm_vein = bmesh.new()
    cran_vc_pts = sample_catmull_rom(
        [
            heart_center + Vector((-0.012, -0.007, +0.016)),
            heart_center + Vector((-0.012, -0.026, +0.034)),
            heart_center + Vector((-0.010, -0.046, +0.045)),
        ],
        2,
    )
    add_elliptical_tube_to_bmesh(bm_vein, cran_vc_pts, [0.0046] * len(cran_vc_pts), [0.0046] * len(cran_vc_pts), ring_segs=5, round_caps=False)

    caud_vc_pts = sample_catmull_rom(
        [
            heart_center + Vector((-0.011, +0.004, +0.010)),
            heart_center + Vector((-0.012, +0.026, +0.004)),
            heart_center + Vector((-0.011, +0.046, +0.002)),
        ],
        2,
    )
    add_elliptical_tube_to_bmesh(bm_vein, caud_vc_pts, [0.0042] * len(caud_vc_pts), [0.0042] * len(caud_vc_pts), ring_segs=5, round_caps=False)
    parts.append(make_mesh_object("_Heart_VenaCava", bm_vein, mat_vein))

    return join_objects(parts, "Organ_Heart", target_origin=heart_center)


# ---------------------------------------------------------------------------
# 5. Organ_Lungs — Clearly Separated Multi-Lobed Feline Lungs + Ringed Trachea
# ---------------------------------------------------------------------------
def build_organ_lungs(mat_lungs, mat_trachea, mat_trachea_rings):
    chest_center = Vector((0.0, -0.122, 0.354))
    parts = []

    bm_lungs = bmesh.new()

    def add_lung_lobe(center, radii, rot_euler, side: float, diaphragmatic: bool = False):
        def lobe_deform(p: Vector) -> Vector:
            x, y, z = p.x, p.y, p.z
            # Flatten medial mediastinal wall slightly & give sleek rib-hugging lateral dome
            if x * side < 0.0:
                x *= 0.58
            # Taper ventral cardiac/costal margin cleanly into a realistic anatomical wedge edge
            if z < -0.20:
                t_v = min(1.0, (-0.20 - z) / 0.80)
                x *= 1.0 - 0.36 * (t_v ** 1.3)
            # Concave caudal diaphragmatic dome wrapping cleanly around Organ_Liver!
            if diaphragmatic and y > 0.15:
                cup = max(0.0, (y - 0.15) / 0.85)
                y -= 0.24 * cup * math.exp(-(x * x + z * z) * 0.9)
            return Vector((x, y, z))

        add_sculpted_ellipsoid(
            bm_lungs,
            center=center,
            radii=radii,
            rot_euler=rot_euler,
            u_segs=11,
            v_segs=8,
            deform_fn=lobe_deform,
        )

    # --- RIGHT LUNG (-X): Cohesive 3-Lobe Wing with Crisp Oblique Interlobar Fissures ---
    # 1. Right Cranial Lobe (tapered cranial wing curving forward over right base of heart)
    add_lung_lobe(
        center=(-0.028, -0.168, 0.368),
        radii=(0.022, 0.032, 0.029),
        rot_euler=(math.radians(-22), math.radians(10), math.radians(-8)),
        side=-1.0,
    )
    # 2. Right Middle Lobe (sleek nested wedge tucked tightly between cranial & caudal lobes!)
    add_lung_lobe(
        center=(-0.035, -0.128, 0.342),
        radii=(0.023, 0.028, 0.037),
        rot_euler=(math.radians(24), math.radians(11), math.radians(5)),
        side=-1.0,
    )
    # 3. Right Caudal Lobe (broad sweeping diaphragmatic dome hugging the middle fissure!)
    add_lung_lobe(
        center=(-0.035, -0.088, 0.356),
        radii=(0.026, 0.039, 0.044),
        rot_euler=(math.radians(20), math.radians(8), math.radians(-4)),
        side=-1.0,
        diaphragmatic=True,
    )

    # --- LEFT LUNG (+X): Cohesive Divided Cranial (Open Cardiac Notch!) + Broad Caudal Lobe ---
    # 1. Left Cranial Lobe (cranial part — dorsal/cranial apex)
    add_lung_lobe(
        center=(+0.027, -0.168, 0.380),
        radii=(0.021, 0.030, 0.022),
        rot_euler=(math.radians(-18), math.radians(-10), math.radians(8)),
        side=+1.0,
    )
    # 2. Left Cranial Lobe (caudal part — curved gracefully right over the heart notch!)
    add_lung_lobe(
        center=(+0.034, -0.132, 0.376),
        radii=(0.023, 0.028, 0.026),
        rot_euler=(math.radians(18), math.radians(-9), math.radians(-4)),
        side=+1.0,
    )
    # 3. Left Caudal Lobe (broad posterior wing sweeping down behind heart against diaphragm!)
    add_lung_lobe(
        center=(+0.035, -0.090, 0.354),
        radii=(0.026, 0.038, 0.043),
        rot_euler=(math.radians(20), math.radians(-8), math.radians(4)),
        side=+1.0,
        diaphragmatic=True,
    )

    parts.append(make_mesh_object("_Lungs_Lobes", bm_lungs, mat_lungs))

    # --- Cartilaginous Ringed Trachea + Larynx + Primary Bronchi ---
    bm_tr = bmesh.new()
    trach_ctrl = [
        (0.0, -0.312, 0.464),  # Larynx / thyroid cartilage
        (0.0, -0.274, 0.432),  # Upper cervical trachea
        (0.0, -0.232, 0.398),  # Lower cervical trachea
        (0.0, -0.184, 0.378),  # Thoracic inlet
        (0.0, -0.146, 0.372),  # Carina bifurcation
    ]
    trach_pts = sample_catmull_rom(trach_ctrl, 5)
    n_t = len(trach_pts)
    tr_r = [0.0086 if (i / (n_t - 1)) < 0.09 else 0.0068 for i in range(n_t)]
    add_elliptical_tube_to_bmesh(bm_tr, trach_pts, tr_r, [r * 0.92 for r in tr_r], ring_segs=7)

    # Left & Right Primary Bronchi entering lung hila cleanly
    for side in (-1.0, 1.0):
        br_pts = sample_catmull_rom(
            [
                (0.0, -0.148, 0.372),
                (side * 0.015, -0.136, 0.368),
                (side * 0.030, -0.124, 0.364),
            ],
            2,
        )
        add_elliptical_tube_to_bmesh(bm_tr, br_pts, [0.0048] * len(br_pts), [0.0048] * len(br_pts), ring_segs=5, round_caps=False)
    parts.append(make_mesh_object("_Lungs_TracheaTube", bm_tr, mat_trachea))

    # Crisp C-shaped Cartilaginous Tracheal Rings (visually unmistakable on dark studio backdrop!)
    bm_rings = bmesh.new()
    frames = compute_parallel_transport_frames(trach_pts)
    for r_idx in range(10):
        f_idx = int(2 + r_idx * ((n_t - 4) / 9.0))
        f_idx = max(1, min(n_t - 2, f_idx))
        c_pos = trach_pts[f_idx]
        t_v, n_v, b_v = frames[f_idx]
        ring_pts_seg = [c_pos - t_v * 0.0022, c_pos + t_v * 0.0022]
        rad = 0.0082
        add_elliptical_tube_to_bmesh(
            bm_rings, ring_pts_seg, [rad, rad], [rad * 0.93, rad * 0.93], ring_segs=7, cap_start=True, cap_end=True, round_caps=False
        )
    parts.append(make_mesh_object("_Lungs_TracheaRings", bm_rings, mat_trachea_rings))

    return join_objects(parts, "Organ_Lungs", target_origin=chest_center)


# ---------------------------------------------------------------------------
# 6. Organ_Liver — Glossy Mahogany-Burgundy Multi-Lobed Feline Liver
# ---------------------------------------------------------------------------
def build_organ_liver(mat_liver):
    liver_center = Vector((-0.006, -0.036, 0.334))
    bm = bmesh.new()

    def add_hepatic_lobe(center, radii, rot_euler, side_sign: float = 0.0):
        def hepatic_deform(p: Vector) -> Vector:
            x, y, z = p.x, p.y, p.z
            # Crisp thin feline ventral/caudal hepatic edge (real cat liver has sharp sculpted margins!)
            if z < -0.15:
                edge_t = min(1.0, (-0.15 - z) / 0.85)
                y *= 1.0 - 0.44 * (edge_t ** 1.2)
            # Gentle cranial convex diaphragmatic curvature
            if y < 0.0:
                y *= 1.08
            # Slight concave visceral face cradling the stomach
            if y > 0.20:
                y -= 0.14 * (y - 0.20) * math.exp(-(x * x + z * z) * 0.8)
            return Vector((x, y, z))

        add_sculpted_ellipsoid(
            bm,
            center=center,
            radii=radii,
            rot_euler=rot_euler,
            u_segs=10,
            v_segs=8,
            deform_fn=hepatic_deform,
        )

    # 1. Right Lateral Lobe (broad dorsal-right hepatic wing)
    add_hepatic_lobe(
        center=(-0.031, -0.032, 0.348),
        radii=(0.019, 0.023, 0.036),
        rot_euler=(math.radians(-18), math.radians(12), math.radians(-10)),
    )
    # 2. Right Medial Lobe (sleek glossy ventral-right lobe)
    add_hepatic_lobe(
        center=(-0.016, -0.043, 0.322),
        radii=(0.019, 0.021, 0.035),
        rot_euler=(math.radians(-22), math.radians(7), math.radians(-5)),
    )
    # 3. Quadrate Central Lobe (hugging ventral xiphoid midline)
    add_hepatic_lobe(
        center=(+0.001, -0.046, 0.314),
        radii=(0.018, 0.019, 0.030),
        rot_euler=(math.radians(-24), 0.0, 0.0),
    )
    # 4. Left Medial Lobe
    add_hepatic_lobe(
        center=(+0.017, -0.039, 0.328),
        radii=(0.018, 0.020, 0.033),
        rot_euler=(math.radians(-18), math.radians(-7), math.radians(7)),
    )
    # 5. Left Lateral Lobe (broad curved left feline wing cradling the stomach fundus!)
    add_hepatic_lobe(
        center=(+0.028, -0.030, 0.344),
        radii=(0.019, 0.023, 0.035),
        rot_euler=(math.radians(-14), math.radians(-12), math.radians(12)),
    )
    # 6. Caudate Process (dorsal-right hepatic lobe extending just cranial to right kidney)
    add_hepatic_lobe(
        center=(-0.026, -0.010, 0.368),
        radii=(0.014, 0.018, 0.016),
        rot_euler=(math.radians(10), math.radians(8), 0.0),
    )

    obj = make_mesh_object("Organ_Liver", bm, mat_liver)
    recalc_normals_outward(obj)
    set_origin_preserve_world(obj, liver_center)
    return obj


# ---------------------------------------------------------------------------
# 7. Organ_Stomach — Warm Peach-Coral J-Shaped Feline Stomach with Organic Folds
# ---------------------------------------------------------------------------
def build_organ_stomach(mat_stomach):
    stomach_center = Vector((+0.018, +0.020, 0.346))
    bm = bmesh.new()

    # Cardia -> Domed Fundus -> Greater-Curvature Body -> Pyloric Antrum -> Constricted Pylorus
    stom_ctrl = [
        (+0.004, -0.014, 0.376),  # Abdominal cardia entering dorsally
        (+0.028, +0.012, 0.374),  # Rounded left-dorsal fundus
        (+0.035, +0.036, 0.348),  # Broad curved gastric body
        (+0.022, +0.036, 0.318),  # Ventral greater curvature bend
        (-0.002, +0.022, 0.316),  # Pyloric antrum curving right
        (-0.020, +0.014, 0.330),  # Tapered pyloric sphincter meeting duodenum
    ]
    stom_pts = sample_catmull_rom(stom_ctrl, 4)
    stom_r = sample_scalar_catmull([0.0072, 0.0210, 0.0215, 0.0185, 0.0132, 0.0074], 4)

    def stomach_profile(t_frac, ang, rn, rb):
        # Subtle organic muscular rugae / peristaltic undulations along the gastric body
        env = math.sin(t_frac * math.pi)
        transverse_fold = 0.068 * math.sin(t_frac * math.pi * 7.0) * env
        longit_fold = 0.044 * math.cos(ang * 5.0 + t_frac * 4.5) * env
        greater_bias = 1.0 + 0.08 * math.sin(ang) * env
        f = (1.0 + transverse_fold + longit_fold) * greater_bias
        return rn * f, rb * f * 0.94

    add_elliptical_tube_to_bmesh(bm, stom_pts, stom_r, stom_r, ring_segs=12, profile_fn=stomach_profile)

    obj = make_mesh_object("Organ_Stomach", bm, mat_stomach)
    recalc_normals_outward(obj)
    set_origin_preserve_world(obj, stomach_center)
    return obj


# ---------------------------------------------------------------------------
# 8. Organ_Intestines — Dense Coiled Small Intestine Loops + Thicker Colonic Arch
# ---------------------------------------------------------------------------
def build_organ_intestines(mat_small, mat_large):
    center = Vector((0.0, +0.088, 0.312))
    parts = []

    # Rich, realistic, tightly folded small-intestine garlands tucked cleanly inside the lean waist
    si_ctrl = [
        (-0.020, +0.016, 0.334),  # Cranial duodenum leaving pylorus
        (-0.036, +0.044, 0.328),  # Descending right duodenum
        (-0.036, +0.086, 0.322),  # Caudal right bend
        (-0.024, +0.122, 0.314),  # Caudal right hairpin 1
        (-0.032, +0.104, 0.298),  # Ventral right coil 1
        (-0.016, +0.076, 0.294),  # Ventral center-right tuck
        (-0.030, +0.050, 0.304),  # Cranial right U-turn
        (-0.006, +0.044, 0.296),  # Cranial ventral bridge
        (+0.016, +0.056, 0.292),  # Ventral left coil 1
        (+0.034, +0.080, 0.296),  # Left lateral low bend
        (+0.028, +0.116, 0.304),  # Left caudal hairpin 1
        (+0.010, +0.130, 0.302),  # Caudal ventral weave
        (-0.012, +0.112, 0.298),  # Mid-caudal return
        (+0.006, +0.088, 0.306),  # Central sinuous loop
        (+0.032, +0.102, 0.320),  # Upper-left S-curve 1
        (+0.022, +0.070, 0.322),  # Upper-left S-curve 2
        (+0.032, +0.050, 0.310),  # Left cranial fold
        (+0.008, +0.076, 0.316),  # Central rising weave
        (-0.006, +0.118, 0.324),  # Caudal-mid ileum
        (-0.024, +0.112, 0.336),  # Ileocecal junction!
    ]
    si_pts = sample_catmull_rom(si_ctrl, 4)
    n_si = len(si_pts)
    si_r = [0.0080 * (1.0 + 0.085 * math.sin((i / (n_si - 1)) * 34.0 * math.pi)) for i in range(n_si)]

    bm_si = bmesh.new()
    add_elliptical_tube_to_bmesh(bm_si, si_pts, si_r, si_r, ring_segs=7, round_caps=True)
    parts.append(make_mesh_object("_Intestines_Small", bm_si, mat_small))

    # Thicker Feline Colonic Arch (Cecum bud -> Ascending -> Transverse -> Gently Sinuous Descending Colon -> Rectum)
    li_ctrl = [
        (-0.026, +0.118, 0.338),  # Blind feline cecum pouch
        (-0.026, +0.090, 0.346),  # Short right ascending colon
        (-0.022, +0.060, 0.354),  # Right colic flexure
        (+0.002, +0.054, 0.358),  # Transverse colon arch
        (+0.025, +0.076, 0.352),  # Left colic flexure
        (+0.021, +0.122, 0.348),  # Natural gentle ventral dip in descending colon
        (+0.012, +0.172, 0.358),  # Graceful rise into pelvic inlet
        (0.000, +0.228, 0.366),   # Rectum cleanly framed by pelvis!
    ]
    li_pts = sample_catmull_rom(li_ctrl, 4)
    n_li = len(li_pts)
    li_r = [
        0.0114 * (1.0 + 0.115 * math.sin((i / (n_li - 1)) * 22.0 * math.pi)) * (1.0 - 0.22 * ((i / (n_li - 1)) ** 2))
        for i in range(n_li)
    ]
    bm_li = bmesh.new()
    add_elliptical_tube_to_bmesh(bm_li, li_pts, li_r, li_r, ring_segs=8, round_caps=True)
    parts.append(make_mesh_object("_Intestines_Colon", bm_li, mat_large))

    return join_objects(parts, "Organ_Intestines", target_origin=center)


# ---------------------------------------------------------------------------
# 9. Organ_Kidneys — Paired Glossy Deep Plum-Red Bean Kidneys + Slender Ureters
# ---------------------------------------------------------------------------
def build_organ_kidneys(mat_kidney, mat_ureter):
    # True feline lumbar asymmetry: Right kidney slightly cranial, Left kidney slightly caudal!
    rk_pos = Vector((-0.029, +0.056, 0.384))
    lk_pos = Vector((+0.029, +0.100, 0.382))
    kidneys_center = 0.5 * (rk_pos + lk_pos)
    parts = []

    bm_k = bmesh.new()
    for pos, side in ((rk_pos, -1.0), (lk_pos, +1.0)):
        def bean_deform(p: Vector, s=side) -> Vector:
            x, y, z = p.x, p.y, p.z
            # Smooth bean arch curving outward laterally
            x += 0.36 * (y * y) * (-s)
            # Crisp concave medial renal hilum indentation
            if x * s < 0.22:
                hilum = math.exp(-((y / 0.32) ** 2)) * math.exp(-((z / 0.52) ** 2))
                x += s * 0.62 * hilum
            return Vector((x, y, z))

        add_sculpted_ellipsoid(
            bm_k,
            center=pos,
            radii=(0.0165, 0.0245, 0.0155),
            rot_euler=(math.radians(-5), side * math.radians(14), side * math.radians(-8)),
            u_segs=12,
            v_segs=9,
            deform_fn=bean_deform,
        )
    parts.append(make_mesh_object("_Kidneys_Beans", bm_k, mat_kidney))

    # Thin Slender Retroperitoneal Ureters curving cleanly from each renal hilum into Organ_Bladder trigone
    bm_u = bmesh.new()
    for pos, side in ((rk_pos, -1.0), (lk_pos, +1.0)):
        u_ctrl = [
            pos + Vector((-side * 0.008, +0.002, -0.002)),
            Vector((side * 0.020, pos.y + 0.032, 0.364)),
            Vector((side * 0.015, +0.148, 0.340)),
            Vector((side * 0.007, +0.184, 0.324)),
        ]
        u_pts = sample_catmull_rom(u_ctrl, 3)
        add_elliptical_tube_to_bmesh(bm_u, u_pts, [0.0022] * len(u_pts), [0.0022] * len(u_pts), ring_segs=5, round_caps=False)
    parts.append(make_mesh_object("_Kidneys_Ureters", bm_u, mat_ureter))

    return join_objects(parts, "Organ_Kidneys", target_origin=kidneys_center)


# ---------------------------------------------------------------------------
# 10. Organ_Bladder — Translucent Warm Golden-Amber Teardrop Urinary Bladder
# ---------------------------------------------------------------------------
def build_organ_bladder(mat_bladder):
    bladder_center = Vector((0.0, +0.172, 0.318))
    bm = bmesh.new()

    # Smooth pear/teardrop apex tapering cleanly into bladder neck & curved pelvic urethra
    bl_ctrl = [
        (0.0, +0.150, 0.312),  # Rounded cranial apex
        (0.0, +0.166, 0.316),  # Plump teardrop body
        (0.0, +0.184, 0.322),  # Tapering trigone / bladder neck (receives ureters!)
        (0.0, +0.200, 0.328),  # Proximal urethra
        (0.0, +0.218, 0.330),  # Mid pelvic urethra
        (0.0, +0.236, 0.328),  # Distal pelvic urethra curving gracefully
    ]
    bl_pts = sample_catmull_rom(bl_ctrl, 3)
    bl_r = sample_scalar_catmull([0.0160, 0.0222, 0.0150, 0.0062, 0.0032, 0.0026], 3)
    add_elliptical_tube_to_bmesh(bm, bl_pts, bl_r, [r * 0.94 for r in bl_r], ring_segs=12)

    obj = make_mesh_object("Organ_Bladder", bm, mat_bladder)
    recalc_normals_outward(obj)
    set_origin_preserve_world(obj, bladder_center)
    return obj


# ---------------------------------------------------------------------------
# Containment Proof (BVH Inside-BodyShell) & glTF Export Audit
# ---------------------------------------------------------------------------
def verify_organs_inside_body_shell(body_shell, organ_objs):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(body_shell, depsgraph)
    body_mw_inv = body_shell.matrix_world.inverted()

    all_ok = True
    print("\n=== ANATOMY CONTAINMENT & CLEARANCE CHECK ===")
    for obj in organ_objs:
        mw = obj.matrix_world
        outside_count = 0
        min_clearance = 999.0
        worst_pt = None
        for v in obj.data.vertices:
            wp = mw @ v.co
            lp = body_mw_inv @ wp
            loc, normal, idx, dist = bvh.find_nearest(lp)
            if loc is None:
                continue
            dot = (lp - loc).dot(normal)
            if dot > 1e-4:
                outside_count += 1
                if -dist < min_clearance:
                    min_clearance = -dist
                    worst_pt = wp
            else:
                if dist < min_clearance:
                    min_clearance = dist
                    worst_pt = wp
        tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
        status = "OK" if outside_count == 0 else f"POKE_OUT ({outside_count} verts!)"
        if outside_count > 0:
            all_ok = False
        print(
            f"  {obj.name:<18} | tris={tris:>5} | min_clearance={min_clearance*1000:>+6.2f} mm | {status}"
            + (f" worst=({worst_pt.x:.3f},{worst_pt.y:.3f},{worst_pt.z:.3f})" if outside_count > 0 else "")
        )
    shell_tris = sum(len(p.vertices) - 2 for p in body_shell.data.polygons)
    print(f"  {'BodyShell':<18} | tris={shell_tris:>5} | watertight outer shell")
    return all_ok


def reorder_glb_nodes_canonical(glb_path: str, desired_order: list[str]):
    """Reorder flat root glTF nodes so BodyShell is guaranteed LAST for translucent sorting."""
    with open(glb_path, "rb") as f:
        data = f.read()

    magic, version, total_len = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF" and version == 2
    json_len, json_type = struct.unpack_from("<I4s", data, 12)
    assert json_type == b"JSON"
    json_start = 20
    json_end = json_start + json_len
    gltf = json.loads(data[json_start:json_end].decode("utf-8"))
    rest = data[json_end:]  # BIN chunk unchanged

    old_nodes = gltf.get("nodes", [])
    name_to_old = {n.get("name"): idx for idx, n in enumerate(old_nodes)}
    ordered_names = [nm for nm in desired_order if nm in name_to_old]
    ordered_names += [n.get("name") for n in old_nodes if n.get("name") not in ordered_names]

    new_nodes = [old_nodes[name_to_old[nm]] for nm in ordered_names]
    old_to_new = {name_to_old[nm]: new_idx for new_idx, nm in enumerate(ordered_names)}

    for node in new_nodes:
        if "children" in node:
            node["children"] = [old_to_new[c] for c in node["children"]]
    gltf["nodes"] = new_nodes
    for scene in gltf.get("scenes", []):
        if "nodes" in scene:
            scene["nodes"] = [old_to_new[i] for i in scene["nodes"]]
            scene["nodes"].sort()

    new_json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    pad = (4 - (len(new_json_bytes) % 4)) % 4
    new_json_bytes += b" " * pad

    new_total_len = 12 + 8 + len(new_json_bytes) + len(rest)
    header = struct.pack("<4sII", b"glTF", 2, new_total_len)
    json_chunk = struct.pack("<I4s", len(new_json_bytes), b"JSON") + new_json_bytes
    with open(glb_path, "wb") as f:
        f.write(header + json_chunk + rest)


def export_and_audit_glb(all_objs, out_path: str):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    for o in all_objs:
        assert all(abs(s - 1.0) < 1e-5 for s in o.scale), f"Non-unit scale on {o.name}: {o.scale}"

    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = all_objs[0]

    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=False,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )

    # Guarantee exact canonical node ordering with BodyShell LAST for clean translucent sorting
    reorder_glb_nodes_canonical(out_path, REQUIRED_NODES)

    size_bytes = os.path.getsize(out_path)
    with open(out_path, "rb") as f:
        magic, version, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF"
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        assert chunk_type == b"JSON"
        gltf_json = json.loads(f.read(chunk_len).decode("utf-8"))

    node_names = [n.get("name") for n in gltf_json.get("nodes", [])]
    missing = [req for req in REQUIRED_NODES if req not in node_names]
    bad_scales = [
        (n.get("name"), n.get("scale"))
        for n in gltf_json.get("nodes", [])
        if "scale" in n and any(abs(s - 1.0) > 1e-4 for s in n["scale"])
    ]
    total_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in all_objs)

    xs, ys, zs = [], [], []
    for o in all_objs:
        mw = o.matrix_world
        for v in o.data.vertices:
            wp = mw @ v.co
            xs.append(wp.x)
            ys.append(wp.y)
            zs.append(wp.z)

    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))

    print("\n=== GLB EXPORT AUDIT ===")
    print(f"  File       : {out_path}")
    print(f"  Size       : {size_bytes / 1024.0:.1f} KB ({size_bytes / (1024*1024):.3f} MB)")
    print(f"  Total Tris : {total_tris:,} (budget < {MAX_TRIS_BUDGET:,})")
    print(f"  BBox X     : [{min(xs):.3f}, {max(xs):.3f}] (width={max(xs)-min(xs):.3f}m)")
    print(f"  BBox Y     : [{min(ys):.3f}, {max(ys):.3f}] (length={max(ys)-min(ys):.3f}m)")
    print(f"  BBox Z     : [{min(zs):.3f}, {max(zs):.3f}] (height={max(zs)-min(zs):.3f}m)")
    print(f"  BBox Center: ({cx:.3f}, {cy:.3f}, {cz:.3f})")
    print(f"  Nodes ({len(node_names)}): {node_names}")

    if missing:
        raise RuntimeError(f"Missing required GLB nodes: {missing}")
    if node_names[-1] != "BodyShell":
        raise RuntimeError(f"Last GLB node is {node_names[-1]} (expected BodyShell last!)")
    if bad_scales:
        raise RuntimeError(f"Non-unit scale nodes in GLB: {bad_scales}")
    if size_bytes >= MAX_SIZE_BYTES:
        raise RuntimeError(f"GLB exceeds {MAX_SIZE_BYTES/1024:.0f} KB budget: {size_bytes/1024:.1f} KB")
    if total_tris >= MAX_TRIS_BUDGET:
        raise RuntimeError(f"GLB exceeds {MAX_TRIS_BUDGET:,} triangle budget: {total_tris:,} tris")
    print("  GLB AUDIT  : PASSED (All 10 exact nodes, BodyShell last, unit scales, <18k tris, <750 KB!)")


# ---------------------------------------------------------------------------
# Dark Obsidian Studio Previews (#0C131B) — Apple Vision Pro / NatGeo Aesthetic
# ---------------------------------------------------------------------------
def setup_studio_and_render(body_shell, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 64
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.25

    # Exact dark obsidian studio background (#0C131B calibrated cleanly for AgX)
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = hex_to_linear_rgba("#0C131B", 1.0)
    bg.inputs["Strength"].default_value = 0.92

    # Matte obsidian shadow plinth seamlessly fused into the dark studio backdrop
    bm_fl = bmesh.new()
    bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=0.40, segments=64)
    for v in bm_fl.verts:
        v.co.z = -0.0015
    mat_pad = make_material("StudioShadowPad", "#0D151E", roughness=0.98, metallic=0.0, alpha=0.40, backface_culling=True)
    bsdf_pad = mat_pad.node_tree.nodes.get("Principled BSDF")
    if "Specular IOR Level" in bsdf_pad.inputs:
        bsdf_pad.inputs["Specular IOR Level"].default_value = 0.04
    floor_obj = make_mesh_object("_Studio_Pad", bm_fl, mat_pad)

    def add_area_light(name, loc, target, energy, size, hex_col):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = hex_to_linear_rgba(hex_col)[:3]
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        link_object(lobj)
        lobj.location = Vector(loc)
        lobj.rotation_euler = (Vector(target) - lobj.location).to_track_quat("-Z", "Y").to_euler()
        return lobj

    aim = (0.0, 0.0, 0.35)
    # Apple Vision Pro / NatGeo dark-studio lighting: crisp cool rim glass edges + rich organ clarity!
    add_area_light("KeyLight", (1.45, -1.15, 1.38), aim, energy=26.0, size=0.95, hex_col="#FFF9F2")
    add_area_light("FillLight", (-1.35, -0.75, 0.85), aim, energy=11.0, size=1.40, hex_col="#C0DCFF")
    add_area_light("BackRim", (-0.65, +1.35, 1.15), aim, energy=78.0, size=0.68, hex_col="#D8EEFF")
    add_area_light("TopSpec", (0.15, -0.05, 1.68), aim, energy=32.0, size=0.72, hex_col="#EEF6FF")
    add_area_light("SoftUnder", (1.00, -0.20, 0.14), aim, energy=7.0, size=0.95, hex_col="#FFEFE0")

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    link_object(cam_obj)
    scene.camera = cam_obj

    def point_cam(loc, target, lens=52.0):
        cam_data.lens = lens
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = (Vector(target) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()

    # 1. anatomy_side.png — Side profile proving realistic Stray-grade silhouette + crisp organ clarity
    body_shell.hide_render = False
    floor_obj.hide_render = False
    point_cam((+1.54, +0.02, 0.35), (0.0, +0.02, 0.35), lens=54.0)
    scene.render.filepath = os.path.join(out_dir, "anatomy_side.png")
    bpy.ops.render.render(write_still=True)

    # 2. anatomy_three_quarter.png — Hero front-left 3/4 medical visualization view
    body_shell.hide_render = False
    floor_obj.hide_render = False
    point_cam((+1.08, -1.04, 0.48), (0.0, +0.00, 0.34), lens=50.0)
    scene.render.filepath = os.path.join(out_dir, "anatomy_three_quarter.png")
    bpy.ops.render.render(write_still=True)

    # 3. anatomy_organs_only.png — Crisp pure organs + skeleton showcase without outer shell
    body_shell.hide_render = True
    floor_obj.hide_render = True
    point_cam((+1.26, -0.34, 0.46), (0.0, +0.01, 0.40), lens=53.0)
    scene.render.filepath = os.path.join(out_dir, "anatomy_organs_only.png")
    bpy.ops.render.render(write_still=True)

    print(f"\n=== PREVIEWS RENDERED TO {out_dir} ===")


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    clear_scene()

    # Sleek crystal-glass X-Ray PBR finish for BodyShell
    mat_body_shell = make_material(
        "Mat_BodyShell",
        "#DCEAF6",
        roughness=0.16,
        metallic=0.04,
        alpha=0.24,
        backface_culling=True,
    )

    # Vivid, Glossy Organic Medical-Visualization PBR Palette
    mat_brain = make_material(
        "Mat_Organ_Brain",
        "#E8B0BA",
        roughness=0.35,
        emission_strength=0.04,
    )
    mat_cerebellum = make_material(
        "Mat_Organ_Cerebellum",
        "#D490A0",
        roughness=0.37,
        emission_strength=0.04,
    )
    mat_bone = make_material(
        "Mat_Organ_Spine",
        "#EAE3D2",
        roughness=0.42,
        emission_strength=0.02,
    )
    mat_disc = make_material(
        "Mat_Spine_Core",
        "#CFC4B0",
        roughness=0.48,
    )
    mat_heart = make_material(
        "Mat_Organ_Heart",
        "#C92A37",
        roughness=0.22,
        emission_hex="#DC3240",
        emission_strength=0.08,
    )
    mat_heart_artery = make_material(
        "Mat_Heart_Arteries",
        "#B82432",
        roughness=0.24,
        emission_hex="#C92A37",
        emission_strength=0.07,
    )
    mat_heart_vein = make_material(
        "Mat_Heart_VenaCava",
        "#8A1E32",
        roughness=0.24,
        emission_hex="#9E243B",
        emission_strength=0.05,
    )
    mat_lungs = make_material(
        "Mat_Organ_Lungs",
        "#E2858B",
        roughness=0.34,
        emission_strength=0.04,
    )
    mat_trachea = make_material(
        "Mat_Trachea_Tube",
        "#D998A0",
        roughness=0.36,
        emission_strength=0.03,
    )
    mat_trachea_rings = make_material(
        "Mat_Trachea_Rings",
        "#EFE0DC",
        roughness=0.38,
        emission_strength=0.03,
    )
    mat_liver = make_material(
        "Mat_Organ_Liver",
        "#7E262B",
        roughness=0.20,
        emission_hex="#962C32",
        emission_strength=0.04,
    )
    mat_stomach = make_material(
        "Mat_Organ_Stomach",
        "#E09872",
        roughness=0.30,
        emission_strength=0.04,
    )
    mat_small_int = make_material(
        "Mat_Organ_Intestines",
        "#D98D82",
        roughness=0.32,
        emission_strength=0.03,
    )
    mat_large_int = make_material(
        "Mat_Organ_Colon",
        "#C4776D",
        roughness=0.34,
        emission_strength=0.03,
    )
    mat_kidneys = make_material(
        "Mat_Organ_Kidneys",
        "#9E3548",
        roughness=0.22,
        emission_hex="#B53E53",
        emission_strength=0.06,
    )
    mat_ureters = make_material(
        "Mat_Ureters",
        "#E6D3C5",
        roughness=0.36,
        emission_strength=0.04,
    )
    mat_bladder = make_material(
        "Mat_Organ_Bladder",
        "#E6B03C",
        roughness=0.18,
        alpha=0.84,
        emission_hex="#F2BC45",
        emission_strength=0.10,
        backface_culling=True,
    )

    body_shell = build_body_shell(mat_body_shell)
    organ_brain = build_organ_brain(mat_brain, mat_cerebellum)
    organ_spine = build_organ_spine(mat_bone, mat_disc)
    organ_heart = build_organ_heart(mat_heart, mat_heart_artery, mat_heart_vein)
    organ_lungs = build_organ_lungs(mat_lungs, mat_trachea, mat_trachea_rings)
    organ_liver = build_organ_liver(mat_liver)
    organ_stomach = build_organ_stomach(mat_stomach)
    organ_intestines = build_organ_intestines(mat_small_int, mat_large_int)
    organ_kidneys = build_organ_kidneys(mat_kidneys, mat_ureters)
    organ_bladder = build_organ_bladder(mat_bladder)

    organs = [
        organ_brain,
        organ_spine,
        organ_heart,
        organ_lungs,
        organ_liver,
        organ_stomach,
        organ_intestines,
        organ_kidneys,
        organ_bladder,
    ]
    export_objs = organs + [body_shell]

    containment_ok = verify_organs_inside_body_shell(body_shell, organs)
    export_and_audit_glb(export_objs, OUT_GLB)
    setup_studio_and_render(body_shell, PREVIEW_DIR)

    if not containment_ok:
        raise RuntimeError("Containment check FAILED: one or more organ vertices poked outside BodyShell!")


if __name__ == "__main__":
    main()
