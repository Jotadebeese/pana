"""
Pana (Feline Atlas) — Interactive 3D "Inside My Cat" Organs & X-Ray Model Builder
Target: Blender 5.3.1 (headless) -> glTF 2.0 (.glb) for flutter_scene

Usage:
  C:\\tools\\blender\\blender.exe --background --python-exit-code 1 ^
      --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_anatomy.py

Coordinate Convention (Blender):
  - Cat faces -Y (exports to glTF +Z with export_yup=True)
  - +Z is Up (exports to glTF +Y); all 4 paws rest cleanly on Z = 0.0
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
# Paths & Flutter Naming Contract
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
    roughness: float = 0.4,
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
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    set_smooth(obj)


def remesh_sculpt_clean(
    obj,
    voxel_size: float,
    smooth_iters: int,
    target_tris: int,
    final_smooth: int = 2,
    final_smooth_factor: float = 0.28,
):
    """Fuse sculptural organic primitives into one seamless watertight smooth surface."""
    remesh = obj.modifiers.new("VoxelRemesh", type="REMESH")
    remesh.mode = "VOXEL"
    remesh.voxel_size = voxel_size
    remesh.use_smooth_shade = True

    if smooth_iters > 0:
        sm = obj.modifiers.new("SmoothPre", type="SMOOTH")
        sm.factor = 0.52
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
        start_tip = bm.verts.new(points[0] - t0 * (r0 * 0.80))
        rings.append(make_ring(points[0] - t0 * (r0 * 0.42), t0, n0, b0, radii_n[0] * 0.72, radii_b[0] * 0.72, 0.0))
    else:
        start_tip = None

    for i in range(n_pts):
        t_v, n_v, b_v = frames[i]
        idx_t = i / max(1, n_pts - 1)
        rings.append(make_ring(points[i], t_v, n_v, b_v, radii_n[i], radii_b[i], idx_t))

    if cap_end and round_caps:
        te, ne, be = frames[-1]
        re = 0.5 * (radii_n[-1] + radii_b[-1])
        rings.append(make_ring(points[-1] + te * (re * 0.42), te, ne, be, radii_n[-1] * 0.72, radii_b[-1] * 0.72, 1.0))
        end_tip = bm.verts.new(points[-1] + te * (re * 0.80))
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


# ---------------------------------------------------------------------------
# 1. BodyShell — Adorable Graceful Domestic Shorthair Cat (Watertight Glass Shell)
# ---------------------------------------------------------------------------
def build_body_shell(mat_shell):
    bm = bmesh.new()

    # Sleek domestic feline torso
    torso_ctrl = [
        (0.0, -0.244, 0.342),  # Soft blended chest front
        (0.0, -0.188, 0.338),  # Shoulders / deep chest
        (0.0, -0.105, 0.334),  # Ribcage barrel
        (0.0, -0.005, 0.332),  # Mid torso
        (0.0, +0.095, 0.334),  # Plush feline abdomen
        (0.0, +0.185, 0.345),  # Flank & pelvis
        (0.0, +0.250, 0.354),  # Rounded rump
    ]
    torso_rx = [0.068, 0.090, 0.095, 0.095, 0.096, 0.092, 0.068]
    torso_rz = [0.072, 0.108, 0.114, 0.116, 0.116, 0.104, 0.078]

    t_pts = sample_catmull_rom(torso_ctrl, 8)
    t_rx = sample_scalar_catmull(torso_rx, 8)
    t_rz = sample_scalar_catmull(torso_rz, 8)

    def torso_profile(t_frac, ang, rn, rb):
        sb = math.sin(ang)
        if sb > 0:
            rb_out = rb * (1.0 + 0.05 * math.sin(t_frac * math.pi))
        else:
            tuck = 1.0 - 0.08 * math.exp(-((t_frac - 0.82) / 0.14) ** 2)
            rb_out = rb * tuck
        return rn, rb_out

    add_elliptical_tube_to_bmesh(
        bm,
        t_pts,
        t_rx,
        t_rz,
        ring_segs=24,
        up_hint=Vector((0, 0, 1)),
        profile_fn=torso_profile,
    )

    # Smooth plush chest front flowing seamlessly from throat to forelegs
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.222, 0.326),
        radii=(0.074, 0.056, 0.082),
        rot_euler=(math.radians(18), 0.0, 0.0),
        u_segs=20,
        v_segs=14,
    )

    # Silky curved feline neck blending nape & throat seamlessly
    neck_ctrl = [
        (0.0, -0.184, 0.376),
        (0.0, -0.232, 0.412),
        (0.0, -0.272, 0.454),
        (0.0, -0.304, 0.490),
    ]
    neck_rx = [0.074, 0.068, 0.063, 0.065]
    neck_rz = [0.078, 0.072, 0.066, 0.067]
    add_elliptical_tube_to_bmesh(
        bm,
        sample_catmull_rom(neck_ctrl, 6),
        sample_scalar_catmull(neck_rx, 6),
        sample_scalar_catmull(neck_rz, 6),
        ring_segs=20,
        up_hint=Vector((0, 1, 0.35)),
    )

    # Adorable round domestic shorthair cat head
    def cranium_deform(p: Vector) -> Vector:
        x, y, z = p.x, p.y, p.z
        cheek_boost = 1.0 + 0.16 * math.exp(-((z + 0.24) / 0.48) ** 2) * math.exp(-((y + 0.12) / 0.70) ** 2)
        x *= cheek_boost
        if y < -0.35:
            y = -0.35 + (y + 0.35) * 0.86
        return Vector((x, y, z))

    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.324, 0.514),
        radii=(0.080, 0.076, 0.074),
        rot_euler=(math.radians(-4), 0.0, 0.0),
        u_segs=24,
        v_segs=18,
        deform_fn=cranium_deform,
    )

    for side in (-1.0, 1.0):
        add_sculpted_ellipsoid(
            bm,
            center=(side * 0.044, -0.338, 0.486),
            radii=(0.048, 0.050, 0.046),
            rot_euler=(0.0, side * math.radians(8), side * math.radians(-10)),
            u_segs=18,
            v_segs=14,
        )

    # Delicate short cat muzzle, whisker pads, tiny nose & soft chin
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.386, 0.495),
        radii=(0.032, 0.028, 0.026),
        rot_euler=(math.radians(-14), 0.0, 0.0),
        u_segs=16,
        v_segs=12,
    )
    for side in (-1.0, 1.0):
        add_sculpted_ellipsoid(
            bm,
            center=(side * 0.017, -0.394, 0.484),
            radii=(0.021, 0.020, 0.017),
            u_segs=14,
            v_segs=10,
        )
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.410, 0.496),
        radii=(0.011, 0.010, 0.0085),
        u_segs=12,
        v_segs=10,
    )
    add_sculpted_ellipsoid(
        bm,
        center=(0.0, -0.372, 0.468),
        radii=(0.028, 0.032, 0.022),
        u_segs=14,
        v_segs=10,
    )

    # Classic triangular domestic feline ears with softly rounded tips
    for side in (-1.0, 1.0):
        ear_ctrl = [
            (side * 0.044, -0.308, 0.552),
            (side * 0.054, -0.312, 0.584),
            (side * 0.060, -0.317, 0.614),
            (side * 0.059, -0.320, 0.630),
        ]
        ear_rn = [0.030, 0.024, 0.015, 0.008]
        ear_rb = [0.032, 0.024, 0.014, 0.007]

        def ear_profile(t_frac, ang, rn, rb):
            cn = math.cos(ang)
            rn_out = rn * 0.62
            if cn > 0.2 and 0.15 < t_frac < 0.85:
                rn_out *= 0.60
            return rn_out, rb * 1.18

        add_elliptical_tube_to_bmesh(
            bm,
            sample_catmull_rom(ear_ctrl, 5),
            sample_scalar_catmull(ear_rn, 5),
            sample_scalar_catmull(ear_rb, 5),
            ring_segs=16,
            up_hint=Vector((side * 0.62, -0.78, 0.0)).normalized(),
            profile_fn=ear_profile,
        )

    # Four graceful standing feline legs & plush paws (planted cleanly on Z = 0.0)
    for side in (-1.0, 1.0):
        y_off_f = -0.008 if side > 0 else +0.010
        x_f = side * 0.052

        add_sculpted_ellipsoid(
            bm,
            center=(x_f * 1.04, -0.184 + y_off_f * 0.4, 0.305),
            radii=(0.044, 0.054, 0.072),
            rot_euler=(math.radians(-14), 0.0, 0.0),
            u_segs=16,
            v_segs=12,
        )
        fore_ctrl = [
            (x_f, -0.180 + y_off_f * 0.5, 0.298),
            (x_f, -0.152 + y_off_f * 0.7, 0.215),
            (x_f, -0.166 + y_off_f * 0.9, 0.125),
            (x_f, -0.176 + y_off_f, 0.055),
            (x_f, -0.190 + y_off_f, 0.022),
        ]
        fore_rx = [0.039, 0.033, 0.027, 0.022, 0.024]
        fore_ry = [0.045, 0.037, 0.029, 0.024, 0.027]
        add_elliptical_tube_to_bmesh(
            bm,
            sample_catmull_rom(fore_ctrl, 6),
            sample_scalar_catmull(fore_rx, 6),
            sample_scalar_catmull(fore_ry, 6),
            ring_segs=16,
            up_hint=Vector((0, -1, 0)),
        )
        add_sculpted_ellipsoid(
            bm,
            center=(x_f, -0.208 + y_off_f, 0.021),
            radii=(0.028, 0.036, 0.023),
            u_segs=16,
            v_segs=12,
        )

        # Hindleg: plush thigh -> forward knee -> swept hock -> rounded paw
        y_off_h = +0.012 if side > 0 else -0.012
        x_h = side * 0.058

        add_sculpted_ellipsoid(
            bm,
            center=(x_h * 0.94, +0.204 + y_off_h * 0.35, 0.312),
            radii=(0.054, 0.078, 0.088),
            rot_euler=(math.radians(15), 0.0, 0.0),
            u_segs=18,
            v_segs=14,
        )
        hind_ctrl = [
            (x_h, +0.206 + y_off_h * 0.4, 0.305),
            (x_h, +0.166 + y_off_h * 0.6, 0.208),
            (x_h, +0.256 + y_off_h * 0.9, 0.125),
            (x_h, +0.236 + y_off_h, 0.054),
            (x_h, +0.214 + y_off_h, 0.022),
        ]
        hind_rx = [0.045, 0.037, 0.025, 0.021, 0.024]
        hind_ry = [0.058, 0.044, 0.030, 0.024, 0.027]
        add_elliptical_tube_to_bmesh(
            bm,
            sample_catmull_rom(hind_ctrl, 7),
            sample_scalar_catmull(hind_rx, 7),
            sample_scalar_catmull(hind_ry, 7),
            ring_segs=16,
            up_hint=Vector((0, -1, 0)),
        )
        add_sculpted_ellipsoid(
            bm,
            center=(x_h, +0.196 + y_off_h, 0.021),
            radii=(0.028, 0.037, 0.023),
            u_segs=16,
            v_segs=12,
        )

    # Cheerful sweeping feline S/J tail
    tail_ctrl = [
        (0.0, +0.228, 0.392),
        (0.0, +0.295, 0.402),
        (0.0, +0.378, 0.432),
        (0.0, +0.440, 0.502),
        (0.0, +0.464, 0.592),
        (0.0, +0.442, 0.664),
        (0.0, +0.396, 0.692),
    ]
    tail_r = [0.032, 0.028, 0.026, 0.025, 0.024, 0.023, 0.020]
    add_elliptical_tube_to_bmesh(
        bm,
        sample_catmull_rom(tail_ctrl, 8),
        sample_scalar_catmull(tail_r, 8),
        sample_scalar_catmull(tail_r, 8),
        ring_segs=16,
    )

    obj = make_mesh_object("BodyShell", bm, mat_shell)
    remesh_sculpt_clean(
        obj,
        voxel_size=0.0038,
        smooth_iters=12,
        target_tris=4800,
        final_smooth=4,
        final_smooth_factor=0.32,
    )

    # Ground all 4 paw soles flush on Z = 0.000
    mesh = obj.data
    min_z = min(v.co.z for v in mesh.vertices)
    for v in mesh.vertices:
        v.co.z -= min_z
        if v.co.z < 0.003:
            v.co.z = 0.0
    mesh.update()
    recalc_normals_outward(obj)
    set_origin_preserve_world(obj, Vector((0.0, 0.0, 0.0)))
    return obj


# ---------------------------------------------------------------------------
# 2. Organ_Brain — Bi-Hemisphere Cerebrum (Gyri/Sulci) + Cerebellum + Brainstem
# ---------------------------------------------------------------------------
def build_organ_brain(mat_cerebrum, mat_cerebellum):
    center = Vector((0.0, -0.326, 0.522))
    parts = []

    bm_cer = bmesh.new()
    for side in (-1.0, 1.0):
        def hemisphere_deform(p: Vector, s=side) -> Vector:
            x, y, z = p.x, p.y, p.z
            if x * s < 0:
                x *= 0.25
            if y < 0:
                x *= 1.0 - 0.22 * (-y)
                z *= 1.0 - 0.16 * (-y)
            if z < -0.35:
                z = -0.35 + (z + 0.35) * 0.55
            ridge = (
                0.072 * math.sin(y * 10.0 + z * 5.5 + s * 0.7)
                + 0.050 * math.cos(z * 11.0 - y * 6.0)
                + 0.032 * math.sin((x * s) * 8.5 + y * 7.5)
            )
            medial_fade = max(0.0, min(1.0, (x * s + 0.20) / 0.50))
            return Vector((x, y, z)) * (1.0 + ridge * medial_fade)

        add_sculpted_ellipsoid(
            bm_cer,
            center=(side * 0.014, -0.330, 0.528),
            radii=(0.0185, 0.030, 0.0215),
            rot_euler=(math.radians(-6), side * math.radians(5), 0.0),
            u_segs=16,
            v_segs=12,
            deform_fn=hemisphere_deform,
        )
        add_sculpted_ellipsoid(
            bm_cer,
            center=(side * 0.006, -0.360, 0.520),
            radii=(0.006, 0.0085, 0.0065),
            rot_euler=(math.radians(-16), 0.0, 0.0),
            u_segs=8,
            v_segs=6,
        )
    parts.append(make_mesh_object("_Brain_Cerebrum", bm_cer, mat_cerebrum))

    bm_cb = bmesh.new()

    def cerebellum_deform(p: Vector) -> Vector:
        folia = 0.085 * math.sin(p.z * 18.0 + abs(p.x) * 2.5)
        vermis = 1.0 + 0.08 * math.exp(-(p.x / 0.28) ** 2)
        return Vector((p.x * (1.0 + folia * 0.45), p.y * (1.0 + folia) * vermis, p.z))

    add_sculpted_ellipsoid(
        bm_cb,
        center=(0.0, -0.298, 0.512),
        radii=(0.018, 0.015, 0.014),
        rot_euler=(math.radians(14), 0.0, 0.0),
        u_segs=14,
        v_segs=10,
        deform_fn=cerebellum_deform,
    )

    stem_pts = sample_catmull_rom(
        [
            (0.0, -0.316, 0.510),
            (0.0, -0.298, 0.498),
            (0.0, -0.280, 0.484),
            (0.0, -0.264, 0.468),
        ],
        3,
    )
    stem_r = sample_scalar_catmull([0.0092, 0.0084, 0.0070, 0.0056], 3)
    add_elliptical_tube_to_bmesh(bm_cb, stem_pts, stem_r, [r * 0.9 for r in stem_r], ring_segs=8)
    parts.append(make_mesh_object("_Brain_Cerebellum", bm_cb, mat_cerebellum))

    return join_objects(parts, "Organ_Brain", target_origin=center)


# ---------------------------------------------------------------------------
# 3. Organ_Spine — Articulated Spine + Tail + Open Ribcage + Sleek Skull Frame + Pelvis
# ---------------------------------------------------------------------------
def build_organ_spine(mat_bone, mat_disc, mat_skull_glass):
    parts = []

    spine_ctrl = [
        (0.0, -0.270, 0.474),
        (0.0, -0.242, 0.440),
        (0.0, -0.205, 0.412),
        (0.0, -0.155, 0.415),
        (0.0, -0.085, 0.418),
        (0.0, +0.000, 0.422),
        (0.0, +0.090, 0.424),
        (0.0, +0.172, 0.418),
        (0.0, +0.230, 0.402),
        (0.0, +0.282, 0.398),
        (0.0, +0.352, 0.416),
        (0.0, +0.420, 0.470),
        (0.0, +0.460, 0.556),
        (0.0, +0.450, 0.635),
        (0.0, +0.408, 0.680),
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

    # Continuous lean spinal core cord connecting every vertebra cleanly
    core_pts = [sample_spine(u * total_len)[0] for u in [i / 36.0 for i in range(37)]]
    core_r = [
        max(0.0018, 0.0052 if (i / 36.0) < 0.62 else 0.0052 * (1.0 - 0.64 * (((i / 36.0) - 0.62) / 0.38)))
        for i in range(37)
    ]
    add_elliptical_tube_to_bmesh(bm_disc, core_pts, core_r, core_r, ring_segs=5, round_caps=True)

    # 25 Articulated Hourglass Vertebrae (cervical -> thoracic -> lumbar -> tapering caudal tail)
    n_verts = 25
    seg_len = total_len / float(n_verts)
    for idx in range(n_verts):
        u = idx / float(n_verts - 1)
        pos, tang = sample_spine(u * total_len)

        up_ref = Vector((0.0, 0.0, 1.0)) if pos.y < 0.35 else Vector((0.0, -0.7, 0.7)).normalized()
        x_ax = tang.cross(up_ref)
        if x_ax.length < 1e-4:
            x_ax = Vector((1.0, 0.0, 0.0))
        x_ax.normalize()
        if x_ax.x < 0:
            x_ax = -x_ax
        z_ax = x_ax.cross(tang).normalized()
        rot_m = Matrix((x_ax, tang, z_ax)).transposed()

        if pos.y < -0.205:
            r_body, l_body, spinous_h, trans_w = 0.0086, seg_len * 0.74, 0.009, 0.012
        elif pos.y <= -0.015:
            t_f = (pos.y - (-0.205)) / 0.19
            r_body, l_body, spinous_h, trans_w = 0.0090, seg_len * 0.76, 0.015 * (1.0 - 0.30 * t_f), 0.011
        elif pos.y <= 0.220:
            r_body, l_body, spinous_h, trans_w = 0.0102, seg_len * 0.76, 0.0115, 0.016
        else:
            tail_u = max(0.0, min(1.0, (u - 0.58) / 0.42))
            r_body = 0.0080 * (1.0 - 0.62 * tail_u)
            l_body = seg_len * 0.78
            spinous_h = 0.005 * max(0.0, 1.0 - 2.4 * tail_u)
            trans_w = 0.0

        segs = 6
        prof_y = [-l_body * 0.5, 0.0, l_body * 0.5]
        prof_r = [r_body * 1.08, r_body * 0.74, r_body * 1.08]
        rings = [
            [
                bm_bone.verts.new(
                    pos + rot_m @ Vector((math.cos(2 * math.pi * k / segs) * pr, py, math.sin(2 * math.pi * k / segs) * pr * 0.92))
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
            sweep = +0.005 if pos.y < 0.02 else -0.003
            sp_pts = [
                pos + rot_m @ Vector((0.0, 0.0, r_body * 0.45)),
                pos + rot_m @ Vector((0.0, sweep, r_body * 0.65 + spinous_h)),
            ]
            add_elliptical_tube_to_bmesh(bm_bone, sp_pts, [0.0028, 0.0018], [0.0046, 0.0028], ring_segs=4, round_caps=False)

        if trans_w > 0.010 and pos.y > -0.25:
            for side in (-1.0, 1.0):
                tp_pts = [
                    pos + rot_m @ Vector((side * r_body * 0.55, 0.0, 0.0)),
                    pos + rot_m @ Vector((side * trans_w, -0.002 if pos.y > 0 else 0.002, -0.002)),
                ]
                add_elliptical_tube_to_bmesh(bm_bone, tp_pts, [0.0024, 0.0015], [0.0030, 0.0019], ring_segs=4, round_caps=False)

    # Sternum keel
    sternum_ctrl = [
        (0.0, -0.218, 0.296),
        (0.0, -0.172, 0.266),
        (0.0, -0.112, 0.258),
        (0.0, -0.060, 0.264),
    ]
    st_pts = sample_catmull_rom(sternum_ctrl, 3)
    st_rx = sample_scalar_catmull([0.0062, 0.0068, 0.0062, 0.0046], 3)
    st_rz = sample_scalar_catmull([0.0050, 0.0048, 0.0044, 0.0034], 3)
    add_elliptical_tube_to_bmesh(bm_bone, st_pts, st_rx, st_rz, ring_segs=6)

    # 8 Graceful Open Ribcage Arches (wide windows so crimson Heart & coral Lungs shine vividly!)
    n_ribs = 8
    for r_i in range(n_ribs):
        u = r_i / float(n_ribs - 1)
        y_top = -0.198 + u * 0.172
        z_top = 0.415 + 0.006 * math.sin(u * math.pi)
        max_x = 0.046 + 0.029 * math.sin((u ** 0.78) * math.pi * 0.88)

        if r_i < 6:
            st_u = r_i / 5.0
            y_bot = -0.210 + st_u * 0.145
            z_bot = 0.292 - 0.032 * math.sin(st_u * math.pi * 0.74)
            x_bot = 0.005
        else:
            a_u = (r_i - 5) / 2.0
            y_bot = -0.056 + a_u * 0.032
            z_bot = 0.272 + a_u * 0.028
            x_bot = 0.026 + a_u * 0.024

        y_mid = y_top + 0.016 + 0.015 * u
        z_mid = 0.5 * (z_top + z_bot) + 0.010

        for side in (-1.0, 1.0):
            rib_ctrl = [
                (side * 0.008, y_top, z_top),
                (side * max_x * 0.74, y_top + 0.010, z_top - 0.016),
                (side * max_x, y_mid, z_mid),
                (side * max_x * 0.74, y_bot + 0.016, z_bot + 0.020),
                (side * x_bot, y_bot, z_bot),
            ]
            rib_pts = sample_catmull_rom(rib_ctrl, 3)
            add_elliptical_tube_to_bmesh(
                bm_bone, rib_pts, [0.0023] * len(rib_pts), [0.0031] * len(rib_pts), ring_segs=5, round_caps=False
            )

    # Sleek Feline Pelvis Saddle framing Bladder & Colon
    for side in (-1.0, 1.0):
        pelv_ctrl = [
            (side * 0.016, +0.172, 0.408),
            (side * 0.035, +0.200, 0.384),
            (side * 0.042, +0.220, 0.354),
            (side * 0.030, +0.250, 0.338),
            (side * 0.010, +0.232, 0.320),
        ]
        p_pts = sample_catmull_rom(pelv_ctrl, 3)
        p_rn = sample_scalar_catmull([0.0052, 0.0062, 0.0080, 0.0056, 0.0042], 3)
        p_rb = sample_scalar_catmull([0.0088, 0.0072, 0.0088, 0.0066, 0.0050], 3)
        add_elliptical_tube_to_bmesh(bm_bone, p_pts, p_rn, p_rb, ring_segs=5)

    # Sleek Sculpted Feline Skull Frame (Orbital rings, cheekbones, maxilla, short mandible!)
    for side in (-1.0, 1.0):
        orb_center = Vector((side * 0.021, -0.362, 0.514))
        orb_pts = []
        n_orb = 10
        for k in range(n_orb + 1):
            ang = 2.0 * math.pi * k / n_orb
            lx = math.cos(ang) * 0.0135
            lz = math.sin(ang) * 0.0145
            ly = -0.0035 * math.cos(ang)
            orb_pts.append(orb_center + Vector((lx * 0.65 - side * ly * 0.72, ly * 0.65 - lx * side * 0.60, lz)))
        add_elliptical_tube_to_bmesh(
            bm_bone, orb_pts, [0.0026] * len(orb_pts), [0.0030] * len(orb_pts), ring_segs=5, cap_start=False, cap_end=False, round_caps=False
        )

        # Maxilla-zygomatic cheek arch connecting orbit smoothly to upper jaw & temple
        z_pts = sample_catmull_rom(
            [
                (side * 0.010, -0.386, 0.495),  # Upper dental arch / canine corner
                (side * 0.028, -0.362, 0.499),  # Under orbit
                (side * 0.039, -0.338, 0.496),  # Zygomatic cheek
                (side * 0.033, -0.306, 0.498),  # Temporal arch
                (side * 0.018, -0.288, 0.502),  # Occipital base
            ],
            3,
        )
        add_elliptical_tube_to_bmesh(bm_bone, z_pts, [0.0032] * len(z_pts), [0.0044] * len(z_pts), ring_segs=5)

        # Lower Mandible (jawbone)
        j_pts = sample_catmull_rom(
            [
                (side * 0.030, -0.310, 0.495),
                (side * 0.028, -0.336, 0.479),
                (side * 0.018, -0.366, 0.476),
                (side * 0.004, -0.382, 0.478),
            ],
            3,
        )
        j_r = sample_scalar_catmull([0.0038, 0.0048, 0.0044, 0.0040], 3)
        add_elliptical_tube_to_bmesh(bm_bone, j_pts, [r * 0.75 for r in j_r], j_r, ring_segs=5)

    # Short feline nasal bridge / premaxilla uniting both orbits
    nose_arch = sample_catmull_rom(
        [
            (0.0, -0.356, 0.536),
            (0.0, -0.376, 0.522),
            (0.0, -0.390, 0.504),
            (0.0, -0.384, 0.494),
        ],
        3,
    )
    add_elliptical_tube_to_bmesh(
        bm_bone,
        nose_arch,
        sample_scalar_catmull([0.011, 0.0095, 0.012, 0.013], 3),
        sample_scalar_catmull([0.0045, 0.0045, 0.0055, 0.0050], 3),
        ring_segs=6,
    )

    # Cranial floor cradle beneath Organ_Brain
    add_sculpted_ellipsoid(
        bm_bone,
        center=(0.0, -0.318, 0.496),
        radii=(0.029, 0.034, 0.010),
        rot_euler=(math.radians(-6), 0.0, 0.0),
        u_segs=10,
        v_segs=8,
    )

    # Delicate pearl-ivory translucent cranium dome cradling Organ_Brain
    bm_cap = bmesh.new()
    add_sculpted_ellipsoid(
        bm_cap,
        center=(0.0, -0.324, 0.524),
        radii=(0.041, 0.047, 0.035),
        rot_euler=(math.radians(-6), 0.0, 0.0),
        u_segs=12,
        v_segs=10,
    )

    parts.append(make_mesh_object("_Spine_Bone", bm_bone, mat_bone))
    parts.append(make_mesh_object("_Spine_Core", bm_disc, mat_disc))
    parts.append(make_mesh_object("_Spine_SkullCap", bm_cap, mat_skull_glass))

    return join_objects(parts, "Organ_Spine", target_origin=Vector((0.0, 0.0, 0.40)))


# ---------------------------------------------------------------------------
# 4. Organ_Heart — Glossy 4-Chamber Crimson Heart + Prominent Aortic Arch
# ---------------------------------------------------------------------------
def build_organ_heart(mat_heart, mat_vessels):
    # Positioned prominently in the lower-left chest cardiac notch between ribs 3–6!
    heart_center = Vector((+0.016, -0.150, 0.308))
    parts = []

    bm_myo = bmesh.new()

    def heart_deform(p: Vector) -> Vector:
        x, y, z = p.x, p.y, p.z
        apex_taper = 1.0 if z > 0.1 else max(0.30, 1.0 - 0.60 * ((0.1 - z) / 1.1) ** 1.25)
        x *= apex_taper
        y *= apex_taper
        if z < 0:
            x += 0.14 * (-z)
            y += 0.18 * (-z)
        groove = math.exp(-(((x - 0.25 * z - 0.10) / 0.18) ** 2)) * (1.0 - abs(z) * 0.5)
        if y < 0.25:
            x *= 1.0 - 0.11 * groove
            y *= 1.0 - 0.11 * groove
        return Vector((x, y, z))

    add_sculpted_ellipsoid(
        bm_myo,
        center=heart_center + Vector((0.0, 0.002, -0.005)),
        radii=(0.0265, 0.0295, 0.0375),
        rot_euler=(math.radians(24), math.radians(-10), math.radians(10)),
        u_segs=18,
        v_segs=14,
        deform_fn=heart_deform,
    )
    add_sculpted_ellipsoid(
        bm_myo,
        center=heart_center + Vector((+0.013, -0.006, +0.023)),
        radii=(0.0155, 0.0175, 0.0145),
        rot_euler=(math.radians(15), math.radians(-18), 0.0),
        u_segs=12,
        v_segs=10,
    )
    add_sculpted_ellipsoid(
        bm_myo,
        center=heart_center + Vector((-0.013, -0.010, +0.021)),
        radii=(0.0145, 0.0165, 0.0135),
        rot_euler=(math.radians(18), math.radians(16), 0.0),
        u_segs=12,
        v_segs=10,
    )
    myo_obj = make_mesh_object("_Heart_Myocardium", bm_myo, mat_heart)
    remesh_sculpt_clean(myo_obj, voxel_size=0.0021, smooth_iters=5, target_tris=680, final_smooth=1)
    parts.append(myo_obj)

    # Sculpted Aortic Arch & Great Vessels
    bm_ves = bmesh.new()
    aorta_ctrl = [
        heart_center + Vector((0.001, -0.003, +0.018)),
        heart_center + Vector((0.005, -0.022, +0.046)),
        heart_center + Vector((0.007, -0.004, +0.064)),
        heart_center + Vector((0.005, +0.028, +0.063)),
        heart_center + Vector((0.002, +0.058, +0.057)),
    ]
    aorta_pts = sample_catmull_rom(aorta_ctrl, 4)
    aorta_r = sample_scalar_catmull([0.0076, 0.0072, 0.0068, 0.0060, 0.0052], 4)
    add_elliptical_tube_to_bmesh(bm_ves, aorta_pts, aorta_r, aorta_r, ring_segs=7)

    for off_y, off_x in ((-0.014, -0.002), (-0.002, +0.005)):
        br_pts = sample_catmull_rom(
            [
                heart_center + Vector((0.004 + off_x * 0.4, off_y, +0.056)),
                heart_center + Vector((0.004 + off_x, off_y - 0.008, +0.072)),
                heart_center + Vector((0.003 + off_x * 1.3, off_y - 0.015, +0.081)),
            ],
            2,
        )
        add_elliptical_tube_to_bmesh(bm_ves, br_pts, [0.0034] * len(br_pts), [0.0034] * len(br_pts), ring_segs=6)

    pulm_pts = sample_catmull_rom(
        [
            heart_center + Vector((-0.006, -0.015, +0.014)),
            heart_center + Vector((+0.009, -0.016, +0.034)),
            heart_center + Vector((+0.018, +0.004, +0.040)),
        ],
        3,
    )
    add_elliptical_tube_to_bmesh(bm_ves, pulm_pts, [0.0058] * len(pulm_pts), [0.0058] * len(pulm_pts), ring_segs=6)

    vc_pts = sample_catmull_rom(
        [
            heart_center + Vector((-0.014, -0.008, +0.018)),
            heart_center + Vector((-0.014, -0.028, +0.036)),
            heart_center + Vector((-0.012, -0.048, +0.046)),
        ],
        3,
    )
    add_elliptical_tube_to_bmesh(bm_ves, vc_pts, [0.0050] * len(vc_pts), [0.0050] * len(vc_pts), ring_segs=6)
    parts.append(make_mesh_object("_Heart_Vessels", bm_ves, mat_vessels))

    return join_objects(parts, "Organ_Heart", target_origin=heart_center)


# ---------------------------------------------------------------------------
# 5. Organ_Lungs — Cohesive Multi-Lobed Wing Lungs (Open Cardiac Notch) + Ringed Trachea
# ---------------------------------------------------------------------------
def build_organ_lungs(mat_lungs, mat_trachea):
    chest_center = Vector((0.0, -0.120, 0.348))
    parts = []

    for side, name in ((-1.0, "_Lung_Right"), (+1.0, "_Lung_Left")):
        bm_l = bmesh.new()
        if side < 0:  # Right lung (-X)
            ctrl = [
                (side * 0.026, -0.190, 0.366),
                (side * 0.036, -0.152, 0.370),
                (side * 0.042, -0.112, 0.360),
                (side * 0.036, -0.068, 0.364),
            ]
            rn = [0.017, 0.024, 0.028, 0.024]
            rb = [0.024, 0.036, 0.041, 0.035]
        else:  # Left lung (+X): higher cranially so Heart & Aortic Arch shine openly!
            ctrl = [
                (side * 0.028, -0.184, 0.376),
                (side * 0.036, -0.146, 0.382),
                (side * 0.042, -0.104, 0.360),
                (side * 0.036, -0.066, 0.362),
            ]
            rn = [0.016, 0.021, 0.028, 0.024]
            rb = [0.020, 0.023, 0.040, 0.035]

        l_pts = sample_catmull_rom(ctrl, 5)
        l_rn = sample_scalar_catmull(rn, 5)
        l_rb = sample_scalar_catmull(rb, 5)

        def lung_profile(t_frac, ang, r_n, r_b, s=side):
            fissure1 = 1.0 - 0.14 * math.exp(-((t_frac - 0.36) / 0.06) ** 2)
            fissure2 = 1.0 - 0.12 * math.exp(-((t_frac - 0.68) / 0.06) ** 2) if s < 0 else 1.0
            cn = math.cos(ang)
            medial_trim = 0.72 if (cn * s < 0) else 1.0
            return r_n * fissure1 * fissure2 * medial_trim, r_b * fissure1 * fissure2

        add_elliptical_tube_to_bmesh(
            bm_l, l_pts, l_rn, l_rb, ring_segs=16, up_hint=Vector((0, 0, 1)), profile_fn=lung_profile
        )
        add_sculpted_ellipsoid(
            bm_l,
            center=(side * 0.038, -0.086, 0.320),
            radii=(0.022, 0.033, 0.031),
            rot_euler=(math.radians(24), side * math.radians(-10), 0.0),
            u_segs=12,
            v_segs=10,
        )

        l_obj = make_mesh_object(name, bm_l, mat_lungs)
        remesh_sculpt_clean(l_obj, voxel_size=0.0025, smooth_iters=6, target_tris=580, final_smooth=2)
        parts.append(l_obj)

    # Ringed Trachea + Larynx + Primary Bronchi
    bm_tr = bmesh.new()
    trach_ctrl = [
        (0.0, -0.296, 0.456),
        (0.0, -0.262, 0.424),
        (0.0, -0.222, 0.392),
        (0.0, -0.178, 0.376),
        (0.0, -0.144, 0.370),
    ]
    trach_pts = sample_catmull_rom(trach_ctrl, 6)
    n_t = len(trach_pts)
    tr_r = [
        (0.0080 if (i / (n_t - 1)) > 0.08 else 0.0102) + 0.0013 * (0.5 + 0.5 * math.sin((i / (n_t - 1)) * 12.0 * 2.0 * math.pi))
        for i in range(n_t)
    ]
    add_elliptical_tube_to_bmesh(bm_tr, trach_pts, tr_r, [r * 0.94 for r in tr_r], ring_segs=8)

    for side in (-1.0, 1.0):
        br_pts = sample_catmull_rom(
            [
                (0.0, -0.146, 0.370),
                (side * 0.016, -0.134, 0.366),
                (side * 0.032, -0.122, 0.362),
            ],
            2,
        )
        add_elliptical_tube_to_bmesh(bm_tr, br_pts, [0.0054] * len(br_pts), [0.0054] * len(br_pts), ring_segs=6)

    parts.append(make_mesh_object("_Lungs_Trachea", bm_tr, mat_trachea))
    return join_objects(parts, "Organ_Lungs", target_origin=chest_center)


# ---------------------------------------------------------------------------
# 6. Organ_Liver — Unified Multi-Lobed Mahogany-Terracotta Liver
# ---------------------------------------------------------------------------
def build_organ_liver(mat_liver):
    liver_center = Vector((-0.008, -0.034, 0.330))
    bm = bmesh.new()

    lv_ctrl = [
        (-0.044, -0.022, 0.354),
        (-0.034, -0.038, 0.324),
        (-0.004, -0.048, 0.304),
        (+0.028, -0.040, 0.326),
        (+0.034, -0.028, 0.352),
    ]
    lv_pts = sample_catmull_rom(lv_ctrl, 5)
    lv_rn = sample_scalar_catmull([0.016, 0.024, 0.022, 0.022, 0.014], 5)
    lv_rb = sample_scalar_catmull([0.026, 0.038, 0.032, 0.034, 0.022], 5)

    def liver_profile(t_frac, ang, rn, rb):
        n1 = 1.0 - 0.16 * math.exp(-((t_frac - 0.35) / 0.05) ** 2)
        n2 = 1.0 - 0.18 * math.exp(-((t_frac - 0.66) / 0.05) ** 2)
        return rn * n1 * n2, rb * n1 * n2

    add_elliptical_tube_to_bmesh(bm, lv_pts, lv_rn, lv_rb, ring_segs=14, up_hint=Vector((0, 0, 1)), profile_fn=liver_profile)
    add_sculpted_ellipsoid(
        bm,
        center=(-0.014, -0.038, 0.344),
        radii=(0.038, 0.026, 0.042),
        rot_euler=(math.radians(-18), math.radians(10), 0.0),
        u_segs=14,
        v_segs=10,
    )

    obj = make_mesh_object("Organ_Liver", bm, mat_liver)
    remesh_sculpt_clean(obj, voxel_size=0.0025, smooth_iters=6, target_tris=880, final_smooth=2)
    set_origin_preserve_world(obj, liver_center)
    return obj


# ---------------------------------------------------------------------------
# 7. Organ_Stomach — Sleek Classic J-Shaped Peach-Ochre Stomach Behind Left Liver
# ---------------------------------------------------------------------------
def build_organ_stomach(mat_stomach):
    stomach_center = Vector((+0.020, +0.020, 0.342))
    bm = bmesh.new()

    stom_ctrl = [
        (+0.006, -0.012, 0.370),
        (+0.030, +0.014, 0.368),
        (+0.038, +0.036, 0.342),
        (+0.024, +0.034, 0.314),
        (+0.000, +0.020, 0.312),
        (-0.020, +0.012, 0.326),
    ]
    stom_pts = sample_catmull_rom(stom_ctrl, 5)
    stom_r = sample_scalar_catmull([0.0085, 0.0215, 0.0220, 0.0190, 0.0140, 0.0085], 5)

    def stomach_profile(t_frac, ang, rn, rb):
        bulge = 1.0 + 0.045 * math.sin(t_frac * math.pi * 5.0) * math.sin(t_frac * math.pi)
        return rn * bulge, rb * bulge * 0.96

    add_elliptical_tube_to_bmesh(bm, stom_pts, stom_r, stom_r, ring_segs=14, profile_fn=stomach_profile)

    obj = make_mesh_object("Organ_Stomach", bm, mat_stomach)
    recalc_normals_outward(obj)
    set_origin_preserve_world(obj, stomach_center)
    return obj


# ---------------------------------------------------------------------------
# 8. Organ_Intestines — Compact Lush Sinuous Small Intestine Coils + C-Shaped Colon
# ---------------------------------------------------------------------------
def build_organ_intestines(mat_small, mat_large):
    center = Vector((0.0, +0.086, 0.288))
    parts = []

    # Compact, smoothly curved organic cushion of continuous hairpin loops (ZERO straight rods!)
    si_ctrl = [
        (-0.020, +0.016, 0.322),  # Duodenum leaving pylorus
        (-0.042, +0.042, 0.312),  # Right cranial curve
        (-0.040, +0.084, 0.304),  # Right mid loop
        (-0.028, +0.124, 0.294),  # Right caudal bend
        (-0.036, +0.104, 0.270),  # Ventral right fold 1
        (-0.016, +0.072, 0.266),  # Ventral center-right tuck
        (-0.030, +0.046, 0.282),  # Cranial right U-turn
        (+0.002, +0.044, 0.270),  # Ventral front bridge
        (+0.028, +0.064, 0.266),  # Ventral left fold 1
        (+0.042, +0.098, 0.272),  # Left-lateral lower bend
        (+0.026, +0.130, 0.284),  # Left-caudal hairpin
        (+0.040, +0.114, 0.308),  # Upper-left S-curve 1
        (+0.024, +0.080, 0.310),  # Upper-left S-curve 2
        (+0.040, +0.056, 0.292),  # Left-cranial turn
        (+0.010, +0.088, 0.286),  # Central coil weave
        (-0.006, +0.124, 0.302),  # Caudal-mid rise
        (-0.026, +0.114, 0.320),  # Ileum meeting cecum/colon!
    ]
    si_pts = sample_catmull_rom(si_ctrl, 5)
    n_si = len(si_pts)
    si_r = [0.0094 * (1.0 + 0.08 * math.sin((i / (n_si - 1)) * 30.0 * math.pi)) for i in range(n_si)]

    bm_si = bmesh.new()
    add_elliptical_tube_to_bmesh(bm_si, si_pts, si_r, si_r, ring_segs=8, round_caps=True)
    parts.append(make_mesh_object("_Intestines_Small", bm_si, mat_small))

    # C-Shaped Large Intestine / Colon curving gracefully back to the pelvis
    li_ctrl = [
        (-0.028, +0.112, 0.326),
        (-0.030, +0.064, 0.336),
        (0.000, +0.054, 0.338),
        (+0.028, +0.078, 0.338),
        (+0.022, +0.132, 0.340),
        (+0.006, +0.184, 0.350),
        (0.000, +0.232, 0.362),
    ]
    li_pts = sample_catmull_rom(li_ctrl, 4)
    n_li = len(li_pts)
    li_r = [
        0.0124 * (1.0 + 0.08 * math.sin((i / (n_li - 1)) * 16.0 * math.pi)) * (1.0 - 0.24 * ((i / (n_li - 1)) ** 2))
        for i in range(n_li)
    ]
    bm_li = bmesh.new()
    add_elliptical_tube_to_bmesh(bm_li, li_pts, li_r, li_r, ring_segs=9, round_caps=True)
    parts.append(make_mesh_object("_Intestines_Colon", bm_li, mat_large))

    return join_objects(parts, "Organ_Intestines", target_origin=center)


# ---------------------------------------------------------------------------
# 9. Organ_Kidneys — Paired Plump Glossy Bean Kidneys (Right Cranial!) + Ureters
# ---------------------------------------------------------------------------
def build_organ_kidneys(mat_kidney, mat_ureter):
    rk_pos = Vector((-0.033, +0.056, 0.378))  # Right kidney slightly cranial
    lk_pos = Vector((+0.033, +0.100, 0.376))  # Left kidney slightly caudal
    kidneys_center = 0.5 * (rk_pos + lk_pos)
    parts = []

    bm_k = bmesh.new()
    for pos, side in ((rk_pos, -1.0), (lk_pos, +1.0)):
        def bean_deform(p: Vector, s=side) -> Vector:
            x, y, z = p.x, p.y, p.z
            x += 0.34 * (y * y) * (-s)
            if x * s < 0.20:
                hilum = math.exp(-((y / 0.34) ** 2)) * math.exp(-((z / 0.55) ** 2))
                x += s * 0.56 * hilum
            return Vector((x, y, z))

        add_sculpted_ellipsoid(
            bm_k,
            center=pos,
            radii=(0.018, 0.0265, 0.017),
            rot_euler=(math.radians(-6), side * math.radians(14), side * math.radians(-8)),
            u_segs=14,
            v_segs=10,
            deform_fn=bean_deform,
        )
    parts.append(make_mesh_object("_Kidneys_Beans", bm_k, mat_kidney))

    bm_u = bmesh.new()
    for pos, side in ((rk_pos, -1.0), (lk_pos, +1.0)):
        u_ctrl = [
            pos + Vector((-side * 0.009, +0.002, -0.002)),
            Vector((side * 0.022, pos.y + 0.034, 0.352)),
            Vector((side * 0.017, +0.148, 0.326)),
            Vector((side * 0.008, +0.184, 0.304)),
        ]
        u_pts = sample_catmull_rom(u_ctrl, 4)
        add_elliptical_tube_to_bmesh(bm_u, u_pts, [0.0027] * len(u_pts), [0.0027] * len(u_pts), ring_segs=6)
    parts.append(make_mesh_object("_Kidneys_Ureters", bm_u, mat_ureter))

    return join_objects(parts, "Organ_Kidneys", target_origin=kidneys_center)


# ---------------------------------------------------------------------------
# 10. Organ_Bladder — Sculpted Pear-Shaped Warm Amber Bladder + Delicate Urethra
# ---------------------------------------------------------------------------
def build_organ_bladder(mat_bladder):
    bladder_center = Vector((0.0, +0.168, 0.288))
    bm = bmesh.new()

    bl_ctrl = [
        (0.0, +0.146, 0.280),
        (0.0, +0.162, 0.286),
        (0.0, +0.180, 0.294),
        (0.0, +0.197, 0.302),
        (0.0, +0.216, 0.306),
        (0.0, +0.236, 0.306),
    ]
    bl_pts = sample_catmull_rom(bl_ctrl, 4)
    bl_r = sample_scalar_catmull([0.018, 0.0245, 0.0170, 0.0072, 0.0036, 0.0030], 4)
    add_elliptical_tube_to_bmesh(bm, bl_pts, bl_r, [r * 0.94 for r in bl_r], ring_segs=14)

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

    print("\n=== GLB EXPORT AUDIT ===")
    print(f"  File       : {out_path}")
    print(f"  Size       : {size_bytes / 1024.0:.1f} KB ({size_bytes / (1024*1024):.3f} MB)")
    print(f"  Total Tris : {total_tris:,}")
    print(f"  BBox X     : [{min(xs):.3f}, {max(xs):.3f}] (width={max(xs)-min(xs):.3f}m)")
    print(f"  BBox Y     : [{min(ys):.3f}, {max(ys):.3f}] (length={max(ys)-min(ys):.3f}m)")
    print(f"  BBox Z     : [{min(zs):.3f}, {max(zs):.3f}] (height={max(zs)-min(zs):.3f}m)")
    print(f"  Nodes ({len(node_names)}): {node_names}")

    if missing:
        raise RuntimeError(f"Missing required GLB nodes: {missing}")
    if bad_scales:
        raise RuntimeError(f"Non-unit scale nodes in GLB: {bad_scales}")
    if size_bytes >= 1.5 * 1024 * 1024:
        raise RuntimeError(f"GLB exceeds 1.5 MB budget: {size_bytes} bytes")
    if not (10000 <= total_tris <= 22000):
        print(f"  NOTE: total_tris={total_tris} outside 10k-22k target window!")
    print("  GLB AUDIT  : PASSED (All 10 exact nodes, unit scales, <1.5 MB!)")


# ---------------------------------------------------------------------------
# Museum-Grade EEVEE Studio Previews (Seamless Backdrop, Luminous Pearl Glass!)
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
    scene.view_settings.exposure = 0.35

    # Seamless rich midnight-slate studio world (zero horizon line slicing through the cat's glass legs!)
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = hex_to_linear_rgba("#1A2232", 1.0)
    bg.inputs["Strength"].default_value = 0.58

    # Subtle radial contact-shadow disc directly under paws (fade-matched to backdrop!)
    bm_fl = bmesh.new()
    bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=0.44, segments=48)
    for v in bm_fl.verts:
        v.co.z = -0.002
    mat_pad = make_material("StudioShadowPad", "#1B2334", roughness=0.95, alpha=0.48, backface_culling=True)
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

    aim = (0.0, 0.0, 0.34)
    # Museum 3-point + crisp pearl rim lighting!
    add_area_light("KeyLight", (1.45, -1.05, 1.30), aim, energy=34.0, size=1.25, hex_col="#FFF7EC")
    add_area_light("FillLight", (-1.35, -0.70, 0.80), aim, energy=16.0, size=1.50, hex_col="#D8E6FF")
    add_area_light("RimLight", (-0.65, +1.35, 1.15), aim, energy=48.0, size=0.85, hex_col="#E4F2FF")
    add_area_light("TopRim", (0.15, -0.05, 1.65), aim, energy=18.0, size=1.00, hex_col="#FFF9F2")
    add_area_light("SoftUnder", (1.05, -0.20, 0.14), aim, energy=9.0, size=1.10, hex_col="#FFE9D4")

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    link_object(cam_obj)
    scene.camera = cam_obj

    def point_cam(loc, target, lens=52.0):
        cam_data.lens = lens
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = (Vector(target) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()

    # 1. anatomy_side.png — Clean side profile showing luminous glass feline silhouette + every organ!
    body_shell.hide_render = False
    floor_obj.hide_render = False
    point_cam((+1.56, +0.02, 0.35), (0.0, +0.02, 0.34), lens=54.0)
    scene.render.filepath = os.path.join(out_dir, "anatomy_side.png")
    bpy.ops.render.render(write_still=True)

    # 2. anatomy_three_quarter.png — Hero front-left 3/4 view showing depth, charm & full anatomy!
    body_shell.hide_render = False
    floor_obj.hide_render = False
    point_cam((+1.10, -1.02, 0.50), (0.0, +0.01, 0.34), lens=50.0)
    scene.render.filepath = os.path.join(out_dir, "anatomy_three_quarter.png")
    bpy.ops.render.render(write_still=True)

    # 3. anatomy_organs_only.png — Crisp pure organs showcase without outer shell!
    body_shell.hide_render = True
    floor_obj.hide_render = True
    point_cam((+1.26, -0.36, 0.46), (0.0, +0.02, 0.40), lens=53.0)
    scene.render.filepath = os.path.join(out_dir, "anatomy_organs_only.png")
    bpy.ops.render.render(write_still=True)

    print(f"\n=== PREVIEWS RENDERED TO {out_dir} ===")


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    clear_scene()

    # Exact requested hex palette + rich medical-showcase PBR calibration
    mat_body_shell = make_material(
        "Mat_BodyShell",
        "#FFF7EE",
        roughness=0.25,
        metallic=0.0,
        alpha=0.24,
        backface_culling=True,
    )
    mat_brain = make_material(
        "Mat_Organ_Brain",
        "#F0A6B8",
        roughness=0.38,
        emission_strength=0.05,
    )
    mat_cerebellum = make_material(
        "Mat_Organ_Cerebellum",
        "#D47A94",
        roughness=0.40,
        emission_strength=0.04,
    )
    mat_bone = make_material(
        "Mat_Organ_Spine",
        "#EDE4D5",
        roughness=0.62,
        emission_strength=0.02,
    )
    mat_disc = make_material(
        "Mat_Spine_Core",
        "#C8BBA6",
        roughness=0.66,
    )
    mat_skull_glass = make_material(
        "Mat_Skull_Translucent",
        "#EDE4D5",
        roughness=0.38,
        alpha=0.20,
        emission_strength=0.06,
        backface_culling=True,
    )
    mat_heart = make_material(
        "Mat_Organ_Heart",
        "#D92E38",
        roughness=0.16,
        emission_hex="#FF3340",
        emission_strength=0.18,
    )
    mat_heart_vessels = make_material(
        "Mat_Heart_Vessels",
        "#AD1E2C",
        roughness=0.22,
        emission_hex="#D92E38",
        emission_strength=0.10,
    )
    mat_lungs = make_material(
        "Mat_Organ_Lungs",
        "#F48C94",
        roughness=0.46,
        emission_strength=0.05,
    )
    mat_trachea = make_material(
        "Mat_Trachea",
        "#F3B5BC",
        roughness=0.44,
        emission_strength=0.04,
    )
    mat_liver = make_material(
        "Mat_Organ_Liver",
        "#8C3B2B",
        roughness=0.28,
        emission_strength=0.05,
    )
    mat_stomach = make_material(
        "Mat_Organ_Stomach",
        "#E8985E",
        roughness=0.35,
        emission_strength=0.06,
    )
    mat_small_int = make_material(
        "Mat_Organ_Intestines",
        "#D98A7C",
        roughness=0.38,
        emission_strength=0.05,
    )
    mat_large_int = make_material(
        "Mat_Organ_Colon",
        "#B96A5C",
        roughness=0.40,
        emission_strength=0.04,
    )
    mat_kidneys = make_material(
        "Mat_Organ_Kidneys",
        "#7A2430",
        roughness=0.18,
        emission_hex="#9C2838",
        emission_strength=0.09,
    )
    mat_ureters = make_material(
        "Mat_Ureters",
        "#EBD5C5",
        roughness=0.40,
        emission_strength=0.05,
    )
    mat_bladder = make_material(
        "Mat_Organ_Bladder",
        "#F2B938",
        roughness=0.18,
        alpha=0.86,
        emission_hex="#FFC438",
        emission_strength=0.22,
        backface_culling=True,
    )

    body_shell = build_body_shell(mat_body_shell)
    organ_brain = build_organ_brain(mat_brain, mat_cerebellum)
    organ_spine = build_organ_spine(mat_bone, mat_disc, mat_skull_glass)
    organ_heart = build_organ_heart(mat_heart, mat_heart_vessels)
    organ_lungs = build_organ_lungs(mat_lungs, mat_trachea)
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
