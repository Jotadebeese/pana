"""Build and export all 5 photorealistic, moody, lived-in Stray-inspired Japanese rooms.

Usage:
    C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_rooms.py
    C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_rooms.py -- --only room_living_room
"""

from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Iterable

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Paths & Shared Coordinate Contract (MUST MATCH CATS, FURNITURE & RoomFloor!)
# ---------------------------------------------------------------------------
ROOT_DIR = Path(r"C:\Users\juanb\Desktop\feline-atlas")
MODELS_DIR = ROOT_DIR / "mobile" / "assets" / "models"
PREVIEWS_DIR = ROOT_DIR / "tools" / "blender" / "previews"

# Playable interior floor contract (clear at Z=0.0 across X in [-2.10,+2.10], Y in [-1.90,+1.90])
FLOOR_X_MIN = -2.10
FLOOR_X_MAX = 2.10
FLOOR_Y_MIN = -1.90
FLOOR_Y_MAX = 1.90

# Extended full-bleed cinematic architectural shell (zero floating toy box!)
FLOOR_FRONT_Y = -4.40
WALL_FRONT_Y = -4.50
WALL_LEFT_X = -2.14   # Inner face; wall slab X in [-2.30, -2.14], center -2.22
WALL_RIGHT_X = 2.14   # Inner face; wall slab X in [+2.14, +2.30], center +2.22
WALL_BACK_Y = 1.96    # Inner face; wall slab Y in [+1.96, +2.14]
WALL_THICK = 0.16
WALL_HEIGHT = 3.50
CEILING_Z = 3.35
CEILING_FRONT_Y = -4.65  # Extends cleanly behind Play Camera Y=-4.45 so ZERO corner sky leaks!

# Intimate low-angle Stray Play Camera (portrait 720x1280)
CAM_LOCATION = (0.35, -4.45, 2.05)
CAM_TARGET = (0.0, 0.35, 0.72)
CAM_LENS = 30.0
PREVIEW_W = 720
PREVIEW_H = 1280

TEX_SIZE = 512


def srgb_to_linear(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert intuitive sRGB [0..1] color to Blender linear RGB."""
    out = []
    for c in rgb:
        c = max(0.0, min(1.0, c))
        if c <= 0.04045:
            out.append(c / 12.92)
        else:
            out.append(((c + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2])


# ---------------------------------------------------------------------------
# Fast Compact PNG Writer (Pure NumPy + zlib, Optimal Sub/Up Filter, 512x512)
# ---------------------------------------------------------------------------
def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _save_compact_png(
    filepath: Path,
    rgb_or_rgba: np.ndarray,
    quant_step: int = 1,
) -> None:
    """Write a crisp, high-compression 8-bit PNG directly from float32 [0..1] array.

    Note: NumPy array row 0 is UV v=0 (bottom), while PNG row 0 is top -> flipud.
    """
    arr_f = np.clip(rgb_or_rgba * 255.0, 0.0, 255.0)
    if quant_step > 1:
        # Round cleanly in float before casting to uint8 so 0 stays 0 and 255 stays 255 (ZERO uint8 wrap!)
        arr_f = np.clip(np.round(arr_f / quant_step) * quant_step, 0.0, 255.0)
    arr = np.round(arr_f).astype(np.uint8)
    arr = np.flipud(arr)  # PNG top-to-bottom -> Blender loads back as bottom-to-top!
    h, w, ch = arr.shape
    color_type = 6 if ch == 4 else 2

    # PNG Sub filter (filter byte = 1) excels on structured wood/plaster/stone/normal maps
    bpp = ch
    raw_rows = bytearray()
    for r in range(h):
        row = arr[r].reshape(-1)
        # Try Sub filter vs Up filter quickly? Sub is fast & great for horizontal grain/normals
        diff = np.empty_like(row)
        diff[:bpp] = row[:bpp]
        diff[bpp:] = (row[bpp:].astype(np.int16) - row[:-bpp].astype(np.int16)) & 0xFF
        raw_rows.append(1)
        raw_rows.extend(diff.tobytes())

    compressed = zlib.compress(bytes(raw_rows), level=9)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )
    filepath.write_bytes(png_bytes)


def _height_to_normal(height: np.ndarray, strength: float = 3.0) -> np.ndarray:
    """Convert seamless [0..1] heightfield (row 0 = bottom v=0) to OpenGL tangent-space normal RGB."""
    # Sobel-like periodic gradient for crisp, low-aliasing normal maps
    h_l = np.roll(height, 1, axis=1)
    h_r = np.roll(height, -1, axis=1)
    h_d = np.roll(height, 1, axis=0)   # v - 1
    h_u = np.roll(height, -1, axis=0)  # v + 1

    dx = (h_r - h_l) * 0.5 * strength
    dy = (h_u - h_d) * 0.5 * strength

    nx = -dx
    ny = -dy
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len
    return np.clip(np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1), 0.0, 1.0)


def _pack_orm(roughness: np.ndarray, metallic: float = 0.0, ao: np.ndarray | None = None) -> np.ndarray:
    """Pack R=AO, G=Roughness, B=Metallic into glTF-native ORM RGB array."""
    g = np.clip(roughness, 0.04, 1.0).astype(np.float32)
    r = np.ones_like(g, dtype=np.float32) if ao is None else np.broadcast_to(np.clip(ao, 0.0, 1.0), g.shape).astype(np.float32)
    b = np.full_like(g, metallic, dtype=np.float32)
    return np.stack([r, g, b], axis=-1)


# ---------------------------------------------------------------------------
# Procedural Seamless 512x512 True-PBR Texture Generators (Color + Normal + ORM)
# ---------------------------------------------------------------------------
def _tileable_noise_rect(size: int, gx: int, gy: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    coarse = rng.random((gy, gx), dtype=np.float32)
    ys = np.linspace(0.0, gy, size, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, gx, size, endpoint=False, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32) % gy
    x0 = np.floor(xs).astype(np.int32) % gx
    y1 = (y0 + 1) % gy
    x1 = (x0 + 1) % gx
    ty = ys - np.floor(ys)
    tx = xs - np.floor(xs)
    sy = ty * ty * (3.0 - 2.0 * ty)
    sx = tx * tx * (3.0 - 2.0 * tx)
    c00 = coarse[np.ix_(y0, x0)]
    c10 = coarse[np.ix_(y0, x1)]
    c01 = coarse[np.ix_(y1, x0)]
    c11 = coarse[np.ix_(y1, x1)]
    top = c00 * (1.0 - sx[None, :]) + c10 * sx[None, :]
    bot = c01 * (1.0 - sx[None, :]) + c11 * sx[None, :]
    return top * (1.0 - sy[:, None]) + bot * sy[:, None]


def _tileable_noise(size: int, grid: int, seed: int) -> np.ndarray:
    return _tileable_noise_rect(size, grid, grid, seed)


def _fbm(size: int, octaves: list[tuple[int, float]], seed: int) -> np.ndarray:
    acc = np.zeros((size, size), dtype=np.float32)
    wsum = 0.0
    for idx, (grid, weight) in enumerate(octaves):
        acc += _tileable_noise(size, grid, seed + idx * 97) * weight
        wsum += weight
    return acc / max(wsum, 1e-6)


def _gen_wood_planks_pbr(
    size: int = TEX_SIZE,
    seed: int = 201,
    planks: int = 4,
    rough_min: float = 0.36,
    rough_max: float = 0.58,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Aged Japanese cedar/walnut planks with beveled seams, anisotropic fibers, satin wear sheen.

    Neutral warm weathered tone so tinted materials share ONE packed texture set!
    """
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    # Grain stretched along X (horizontal plank length)
    broad = _tileable_noise_rect(size, 3, 18, seed)
    mid = _tileable_noise_rect(size, 6, 44, seed + 17)
    fine = _tileable_noise_rect(size, 14, 96, seed + 37)
    wear = _fbm(size, [(4, 0.6), (10, 0.4)], seed + 71)

    # Gentle organic growth-ring cathedral undulation (non-repetitive!)
    warp = (broad - 0.5) * 0.14
    ring_field = np.sin((y * 16.0 + warp * 8.0 + mid * 1.4) * 2.0 * math.pi) * 0.5 + 0.5
    grain = 0.36 * broad + 0.28 * mid + 0.20 * fine + 0.16 * ring_field

    # Per-plank tone & staggered butt joints
    p_idx = np.floor(y[:, 0] * planks).astype(np.int32) % planks
    rng = np.random.default_rng(seed + 109)
    p_tone = rng.uniform(-0.11, 0.11, size=planks).astype(np.float32)[p_idx][:, None]
    p_joint_x = rng.uniform(0.18, 0.82, size=planks).astype(np.float32)[p_idx][:, None]

    # Tight, authentic Japanese joinery beveled plank V-grooves (both longitudinal & butt joints)
    fy = (y * planks) % 1.0
    dist_y = np.minimum(fy, 1.0 - fy)
    seam_y = np.clip(dist_y / 0.024, 0.0, 1.0)
    seam_y = seam_y * seam_y * (3.0 - 2.0 * seam_y)

    dx_j = np.abs(x - p_joint_x)
    dx_j = np.minimum(dx_j, 1.0 - dx_j)
    seam_x = np.clip(dx_j / 0.007, 0.0, 1.0)
    seam_x = seam_x * seam_x * (3.0 - 2.0 * seam_x)
    seam_mask = np.minimum(seam_y, seam_x)

    # Neutral weathered cedar/walnut base (ideal for multiply tinting!)
    val = np.clip(0.58 + (grain - 0.5) * 0.30 + p_tone + (wear - 0.5) * 0.11, 0.18, 0.92)
    ao = 0.36 + 0.64 * seam_mask
    r = np.clip(val * 1.05 * ao, 0.0, 1.0)
    g = np.clip(val * 0.85 * ao, 0.0, 1.0)
    b = np.clip(val * 0.65 * ao, 0.0, 1.0)
    col = np.stack([r, g, b], axis=-1)

    # Heightfield: crisp plank bevel + fine wood grain pores
    height = np.clip(seam_mask * 0.68 + grain * 0.32, 0.0, 1.0)
    nrm = _height_to_normal(height, strength=3.4)

    # Satin foot-worn sheen on faces (0.36-0.58), matte dust in plank bevel grooves (0.88)
    face_rough = rough_min + (rough_max - rough_min) * np.clip(0.55 * (1.0 - grain) + 0.45 * wear, 0.0, 1.0)
    rough = face_rough * seam_mask + 0.88 * (1.0 - seam_mask)
    orm = _pack_orm(rough, metallic=0.0, ao=ao)
    return col, nrm, orm


def _gen_wood_timber_pbr(
    size: int = TEX_SIZE,
    seed: int = 233,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Architectural timber beams/posts/wainscot grain (seamless continuous wood without plank seams)."""
    broad = _tileable_noise_rect(size, 3, 20, seed)
    mid = _tileable_noise_rect(size, 6, 52, seed + 19)
    fine = _tileable_noise_rect(size, 14, 112, seed + 41)
    patina = _fbm(size, [(4, 0.65), (10, 0.35)], seed + 73)

    grain = np.clip(0.38 * broad + 0.34 * mid + 0.28 * fine, 0.0, 1.0)
    streak = np.clip((mid - 0.36) * 1.65, 0.0, 1.0)
    t = np.clip(0.68 * grain + 0.32 * streak, 0.0, 1.0)

    val = np.clip(0.46 + (t - 0.5) * 0.36 + (patina - 0.5) * 0.14, 0.14, 0.88)
    col = np.stack([
        np.clip(val * 1.06, 0.0, 1.0),
        np.clip(val * 0.84, 0.0, 1.0),
        np.clip(val * 0.64, 0.0, 1.0),
    ], axis=-1)
    nrm = _height_to_normal(t, strength=2.8)
    rough = 0.44 + (1.0 - t) * 0.18 + (patina - 0.5) * 0.08
    orm = _pack_orm(np.clip(rough, 0.38, 0.68), metallic=0.0)
    return col, nrm, orm


def _gen_tatami_pbr(size: int = TEX_SIZE, seed: int = 101) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Authentic aged Kyoto woven igusa rush tatami with horizontal reed normal map & patina."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    reeds = 84
    reed_phase = y * reeds * 2.0 * math.pi
    reed_ridge = 0.5 + 0.5 * np.sin(reed_phase)

    rng = np.random.default_rng(seed)
    reed_idx = np.floor(y[:, 0] * reeds).astype(np.int32) % reeds
    reed_tone = rng.uniform(-0.048, 0.048, size=reeds).astype(np.float32)[reed_idx][:, None]

    # Alternating warp stitches every reed
    warp_phase = (x * 42.0 + (reed_idx[:, None] % 2) * 0.5) * 2.0 * math.pi
    warp = 0.5 + 0.5 * np.cos(warp_phase)
    weave = 0.60 * reed_ridge + 0.40 * (reed_ridge * (0.65 + 0.35 * warp))

    macro = _fbm(size, [(3, 0.55), (8, 0.30), (20, 0.15)], seed + 13)
    # Aged realistic Kyoto olive-straw patina (NOT neon lime!)
    base_r = np.float32(0.565)
    base_g = np.float32(0.545)
    base_b = np.float32(0.365)

    shade = (weave - 0.5) * 0.17 + (macro - 0.5) * 0.11 + reed_tone
    r = np.clip(base_r + shade * 1.04, 0.0, 1.0)
    g = np.clip(base_g + shade * 0.98 + (macro - 0.5) * 0.025, 0.0, 1.0)
    b = np.clip(base_b + shade * 0.72, 0.0, 1.0)
    col = np.stack([r, g, b], axis=-1)

    height = np.clip(0.82 * weave + 0.18 * macro, 0.0, 1.0)
    nrm = _height_to_normal(height, strength=3.4)
    # Slightly smoother on raised reed tops (0.72), matte in valleys (0.86)
    rough = 0.86 - 0.14 * weave + (macro - 0.5) * 0.04
    orm = _pack_orm(np.clip(rough, 0.72, 0.88), metallic=0.0)
    return col, nrm, orm


def _gen_plaster_pbr(
    base_rgb: tuple[float, float, float] = (0.70, 0.65, 0.56),
    size: int = TEX_SIZE,
    seed: int = 301,
    vertical_grime: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weathered Japanese shikkui/juraku hand-troweled clay plaster with baseboard grime near v=0."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Broad sweeping plaster trowel clouds + fine mineral grit
    trowel_a = _tileable_noise_rect(size, 5, 8, seed)
    trowel_b = _tileable_noise_rect(size, 11, 7, seed + 17)
    cloud = _fbm(size, [(4, 0.45), (12, 0.35), (28, 0.20)], seed + 31)
    grit = _tileable_noise(size, 64, seed + 53)

    trowel = 0.50 * trowel_a + 0.30 * trowel_b + 0.20 * cloud
    # Subtle trowel ridge highlight
    ridge = np.abs(trowel_a - trowel_b)

    # Vertical patina: lived-in dark warm baseboard grime near Z=0 (v < 0.20) & subtle ceiling shadow (v > 0.86)
    if vertical_grime:
        base_grime = (np.clip((0.22 - y) / 0.22, 0.0, 1.0) ** 1.7) * (0.65 + 0.70 * cloud)
        top_shade = np.clip((y - 0.84) / 0.16, 0.0, 1.0) ** 1.6 * 0.18
    else:
        base_grime = np.zeros((size, size), dtype=np.float32)
        top_shade = np.zeros((size, size), dtype=np.float32)

    delta = (trowel - 0.5) * 0.12 + (grit - 0.5) * 0.045 - ridge * 0.04
    grime_mul = np.clip(1.0 - base_grime * 0.34 - top_shade, 0.55, 1.0)

    r = np.clip((base_rgb[0] + delta * 1.00) * grime_mul, 0.0, 1.0)
    g = np.clip((base_rgb[1] + delta * 0.96) * (grime_mul * (1.0 - base_grime * 0.04)), 0.0, 1.0)
    b = np.clip((base_rgb[2] + delta * 0.88) * (grime_mul * (1.0 - base_grime * 0.08)), 0.0, 1.0)
    col = np.stack([r, g, b], axis=-1)

    height = np.clip(0.60 * trowel + 0.25 * grit + 0.15 * (1.0 - ridge), 0.0, 1.0)
    nrm = _height_to_normal(height, strength=2.6)
    rough = 0.82 + 0.10 * (1.0 - trowel) + base_grime * 0.05
    orm = _pack_orm(np.clip(rough, 0.80, 0.94), metallic=0.0)
    return col, nrm, orm


def _gen_wet_slate_pbr(
    size: int = TEX_SIZE,
    seed: int = 611,
    tiles: int = 3,
    moss_amount: float = 0.22,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Wet Kyoto dark slate / mossy flagstone with recessed grout seams & damp satin sheen (0.18-0.38)."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    rock = _fbm(size, [(4, 0.45), (12, 0.30), (28, 0.15), (56, 0.10)], seed)
    wet_pockets = _fbm(size, [(3, 0.65), (9, 0.35)], seed + 29)
    moss_noise = _fbm(size, [(5, 0.6), (16, 0.4)], seed + 61)

    if tiles > 0:
        # Running-bond Kyoto stone flagstones
        row_idx = np.floor(y[:, 0] * tiles).astype(np.int32) % tiles
        x_shift = (x + (row_idx[:, None] % 2) * 0.5 / tiles) % 1.0
        fx = (x_shift * tiles) % 1.0
        fy = (y * tiles) % 1.0
        dx = np.minimum(fx, 1.0 - fx)
        dy = np.minimum(fy, 1.0 - fy)
        edge = np.minimum(dx, dy)
        grout = np.clip(edge / 0.052, 0.0, 1.0)
        grout = grout * grout * (3.0 - 2.0 * grout)
        rng = np.random.default_rng(seed + 89)
        tx = np.floor(x_shift * tiles).astype(np.int32) % tiles
        ty = np.floor(y * tiles).astype(np.int32) % tiles
        t_var = rng.uniform(-0.045, 0.045, size=(tiles, tiles)).astype(np.float32)[ty, tx]
    else:
        grout = np.ones((size, size), dtype=np.float32)
        t_var = np.zeros((size, size), dtype=np.float32)

    # Deep charcoal-blue Kyoto slate base
    sr = np.clip(0.24 + (rock - 0.5) * 0.14 + t_var, 0.08, 0.50)
    sg = np.clip(0.26 + (rock - 0.5) * 0.14 + t_var, 0.08, 0.52)
    sb = np.clip(0.28 + (rock - 0.5) * 0.15 + t_var, 0.09, 0.55)

    # Organic dark moss clinging preferentially near stone crevices & shaded patches
    crevice_boost = (1.0 - grout) * 0.45
    moss = np.clip((moss_noise + crevice_boost - (0.62 - moss_amount * 0.45)) / 0.22, 0.0, 1.0) * moss_amount
    r = sr * (1.0 - moss) + 0.17 * moss
    g = sg * (1.0 - moss) + 0.27 * moss
    b = sb * (1.0 - moss) + 0.13 * moss

    # Recessed dark mortar grout
    ao = 0.38 + 0.62 * grout
    col = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0.0, 1.0)

    height = np.clip(grout * (0.55 + 0.45 * rock), 0.0, 1.0)
    nrm = _height_to_normal(height, strength=4.6)

    # Damp satin sheen on slate (0.18-0.38), matte in grout/moss (0.82)
    stone_r = 0.18 + 0.20 * wet_pockets + (rock - 0.5) * 0.06
    rough = stone_r * grout * (1.0 - moss * 0.7) + 0.84 * (1.0 - grout * (1.0 - moss * 0.7))
    orm = _pack_orm(np.clip(rough, 0.18, 0.88), metallic=0.0, ao=ao)
    return col, nrm, orm


def _gen_kitchen_tile_pbr(size: int = TEX_SIZE, seed: int = 641) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Moody hand-glazed Japanese stoneware kitchen tiles with recessed mortar grout & kiln sheen."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    cols, rows = 4, 8
    row_i = np.floor(y[:, 0] * rows).astype(np.int32) % rows
    xs = (x + (row_i[:, None] % 2) * (0.5 / cols)) % 1.0
    fx = (xs * cols) % 1.0
    fy = (y * rows) % 1.0
    tx = np.floor(xs * cols).astype(np.int32) % cols
    ty = np.floor(y * rows).astype(np.int32) % rows

    rng = np.random.default_rng(seed)
    t_var = rng.uniform(-0.06, 0.06, size=(rows, cols)).astype(np.float32)[ty, tx]
    glaze = _fbm(size, [(5, 0.55), (14, 0.30), (32, 0.15)], seed + 11)

    # Curved pillowed stoneware tile face
    px = np.sin(fx * math.pi)
    py = np.sin(fy * math.pi)
    pillow = np.power(np.clip(px * py, 0.0, 1.0), 0.32)

    dx = np.minimum(fx, 1.0 - fx)
    dy = np.minimum(fy, 1.0 - fy)
    grout_x = np.clip(dx / 0.042, 0.0, 1.0)
    grout_y = np.clip(dy / 0.070, 0.0, 1.0)
    tile_mask = np.minimum(grout_x, grout_y)
    tile_mask = tile_mask * tile_mask * (3.0 - 2.0 * tile_mask)

    # Rich Kyoto smoked celadon-slate & warm kiln-edge stoneware glaze
    edge_warm = (1.0 - pillow) * 0.18
    r = 0.25 + t_var + (glaze - 0.5) * 0.08 + edge_warm * 0.45
    g = 0.31 + t_var * 0.9 + (glaze - 0.5) * 0.09 + edge_warm * 0.25
    b = 0.30 + t_var * 0.8 + (glaze - 0.5) * 0.08 + edge_warm * 0.10

    gr, gg, gb = 0.20, 0.19, 0.17
    r = r * tile_mask + gr * (1.0 - tile_mask)
    g = g * tile_mask + gg * (1.0 - tile_mask)
    b = b * tile_mask + gb * (1.0 - tile_mask)
    col = np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)

    height = np.clip(tile_mask * (0.62 + 0.28 * pillow + 0.10 * glaze), 0.0, 1.0)
    nrm = _height_to_normal(height, strength=4.2)

    rough = (0.18 + 0.12 * glaze) * tile_mask + 0.88 * (1.0 - tile_mask)
    orm = _pack_orm(np.clip(rough, 0.16, 0.90), metallic=0.0)
    return col, nrm, orm


def _gen_washi_pbr(size: int = TEX_SIZE, seed: int = 501) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Translucent handmade kozo mulberry shoji rice paper with delicate fiber normal map."""
    soft = _fbm(size, [(4, 0.55), (12, 0.30), (28, 0.15)], seed)
    rng = np.random.default_rng(seed + 23)
    fibers = np.zeros((size, size), dtype=np.float32)
    for _ in range(140):
        x0 = rng.integers(0, size)
        y0 = rng.integers(0, size)
        ang = rng.uniform(0, math.pi * 2)
        length = rng.integers(14, 42)
        for s in range(length):
            px = int(x0 + math.cos(ang) * s) % size
            py = int(y0 + math.sin(ang) * s) % size
            fibers[py, px] = 1.0
    # Slight blur on fibers so normal map is smooth & compresses compactly
    fib_blur = 0.25 * (
        fibers + np.roll(fibers, 1, axis=0) + np.roll(fibers, 1, axis=1) + np.roll(fibers, -1, axis=1)
    )

    r = np.clip(0.92 + (soft - 0.5) * 0.07 - fib_blur * 0.05, 0.0, 1.0)
    g = np.clip(0.86 + (soft - 0.5) * 0.08 - fib_blur * 0.06, 0.0, 1.0)
    b = np.clip(0.74 + (soft - 0.5) * 0.09 - fib_blur * 0.07, 0.0, 1.0)
    col = np.stack([r, g, b], axis=-1)
    nrm = _height_to_normal(np.clip(0.65 * soft + 0.35 * fib_blur, 0.0, 1.0), strength=1.4)
    orm = _pack_orm(np.clip(0.78 + 0.10 * (1.0 - soft), 0.75, 0.90), metallic=0.0)
    return col, nrm, orm


def _gen_bamboo_fence_pbr(size: int = TEX_SIZE, seed: int = 701) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Aged weathered Kyoto bamboo privacy fence with cylindrical culm curvature & node normal map."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    culms = 12
    fx = (x * culms) % 1.0
    c_idx = np.floor(x[0, :] * culms).astype(np.int32) % culms
    rng = np.random.default_rng(seed)
    c_var = rng.uniform(-0.07, 0.07, size=culms).astype(np.float32)[c_idx]
    node_off = rng.uniform(0.0, 1.0, size=culms).astype(np.float32)[c_idx]

    cyl = np.power(np.clip(np.sin(fx * math.pi), 0.0, 1.0), 0.65)
    ny = (y * 3.0 + node_off[None, :]) % 1.0
    node_ring = np.exp(-((ny - 0.5) / 0.022) ** 2)
    grain = _tileable_noise_rect(size, 32, 6, seed + 19)
    weather = _fbm(size, [(4, 0.6), (12, 0.4)], seed + 41)

    crevice = np.clip(np.minimum(fx, 1.0 - fx) / 0.07, 0.0, 1.0)
    # Aged darkened smoked-tan Kyoto bamboo (rich moody tone, not bright toy yellow!)
    ao = 0.25 + 0.75 * crevice
    r = np.clip((0.50 + c_var[None, :] + (grain - 0.5) * 0.06 + (weather - 0.5) * 0.09) * ao - node_ring * 0.12, 0.06, 0.80)
    g = np.clip((0.41 + c_var[None, :] * 0.85 + (grain - 0.5) * 0.05 + (weather - 0.5) * 0.08) * ao - node_ring * 0.11, 0.05, 0.72)
    b = np.clip((0.25 + c_var[None, :] * 0.55 + (grain - 0.5) * 0.04 + (weather - 0.5) * 0.06) * ao - node_ring * 0.07, 0.03, 0.52)
    col = np.stack([r, g, b], axis=-1)

    height = np.clip(cyl * 0.78 + node_ring * 0.14 + grain * 0.08, 0.0, 1.0)
    nrm = _height_to_normal(height, strength=4.2)
    rough = 0.42 + 0.24 * (1.0 - cyl) + 0.12 * (1.0 - weather)
    orm = _pack_orm(np.clip(rough, 0.36, 0.80), metallic=0.0, ao=ao)
    return col, nrm, orm


def _gen_pond_water_pbr(size: int = TEX_SIZE, seed: int = 841) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Moody glossy dark-teal Kyoto koi pond water (roughness 0.04!) with gentle ripple normal map."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    n1 = _fbm(size, [(4, 0.55), (10, 0.30), (22, 0.15)], seed)
    # Soft rain-kissed concentric pond ripples (tiled seamlessly via 3x3 wrap)
    ripples = np.zeros((size, size), dtype=np.float32)
    for cx, cy, freq in [(0.28, 0.34, 24.0), (0.72, 0.66, 20.0), (0.55, 0.22, 28.0)]:
        dx = ((x - cx + 0.5) % 1.0) - 0.5
        dy = ((y - cy + 0.5) % 1.0) - 0.5
        d = np.sqrt(dx * dx + dy * dy)
        ripples += np.sin(d * freq * 2.0 * math.pi) * np.exp(-d * 9.0) * 0.22

    # Rich atmospheric Kyoto deep jade-teal water with faint twilight caustics (catches lantern & sky sheen!)
    n2 = _fbm(size, [(6, 0.55), (16, 0.45)], seed + 37)
    caustic = np.exp(-(((n1 - n2) / 0.075) ** 2)) * 0.14
    r = np.clip(0.065 + (n1 - 0.5) * 0.04 + caustic * 0.55, 0.02, 0.24)
    g = np.clip(0.215 + (n1 - 0.5) * 0.07 + caustic * 0.85, 0.08, 0.42)
    b = np.clip(0.235 + (n1 - 0.5) * 0.07 + caustic * 0.80, 0.09, 0.45)
    col = np.stack([r, g, b], axis=-1)

    height = np.clip(0.50 + (n1 - 0.5) * 0.32 + ripples, 0.0, 1.0)
    nrm = _height_to_normal(height, strength=1.35)
    orm = _pack_orm(np.full((size, size), 0.040, dtype=np.float32), metallic=0.04)
    return col, nrm, orm


def _gen_noren_pbr(size: int = TEX_SIZE, seed: int = 401) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Lived-in Kyoto aizome indigo slub linen noren curtain with subtle Seigaiha hem & woven normal."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    weave_x = 0.5 + 0.5 * np.sin(x * 96.0 * 2.0 * math.pi)
    weave_y = 0.5 + 0.5 * np.sin(y * 96.0 * 2.0 * math.pi)
    slub = _tileable_noise_rect(size, 6, 48, seed + 5)
    cloth = _fbm(size, [(5, 0.6), (16, 0.4)], seed)

    r = 0.075 + (cloth - 0.5) * 0.032 + (slub - 0.5) * 0.018
    g = 0.115 + (cloth - 0.5) * 0.038 + (slub - 0.5) * 0.020
    b = 0.205 + (cloth - 0.5) * 0.048 + (slub - 0.5) * 0.025

    # Subtle weathered white-indigo Seigaiha wave resist arcs on lower third
    cols, rows = 4.0, 9.0
    wave_mask = np.zeros((size, size), dtype=np.float32)
    for row in range(int(rows) - 1, -1, -1):
        cy = (row - 0.15) / rows
        if cy > 0.45:
            continue
        x_off = 0.5 / cols if (row % 2 == 1) else 0.0
        for col_i in range(-1, int(cols) + 2):
            cx = (col_i + 0.5) / cols + x_off
            dx = (x - cx) * cols
            dy = (y - cy) * rows * 0.52
            dist = np.sqrt(dx * dx + dy * dy)
            in_disk = dist <= 0.56
            ring_val = np.zeros_like(dist)
            for rad in (0.15, 0.29, 0.43):
                ring_val = np.maximum(ring_val, np.exp(-((dist - rad) / 0.030) ** 2))
            wave_mask = np.where(in_disk, ring_val, wave_mask)

    band = np.clip((0.40 - y) / 0.035, 0.0, 1.0)
    w = np.clip(wave_mask * band * 0.62 + np.exp(-((y - 0.41) / 0.006) ** 2) * 0.42, 0.0, 0.72)
    r = r * (1.0 - w) + 0.68 * w
    g = g * (1.0 - w) + 0.71 * w
    b = b * (1.0 - w) + 0.76 * w
    col = np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)

    height = np.clip(0.45 * weave_x + 0.45 * weave_y + 0.10 * slub, 0.0, 1.0)
    nrm = _height_to_normal(height, strength=1.8)
    orm = _pack_orm(np.clip(0.84 + 0.08 * (1.0 - cloth), 0.80, 0.94), metallic=0.0)
    return col, nrm, orm


def _gen_night_sky_rgb(size: int = TEX_SIZE, seed: int = 901) -> np.ndarray:
    """Atmospheric Kyoto midnight indigo sky with crisp stars, silver moon halo & distant mountains."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    r = 0.018 + (1.0 - y) * 0.048
    g = 0.042 + (1.0 - y) * 0.095
    b = 0.115 + (1.0 - y) * 0.175

    mist = _fbm(size, [(4, 0.6), (10, 0.4)], seed)
    r = r + (mist - 0.5) * 0.025
    g = g + (mist - 0.5) * 0.040
    b = b + (mist - 0.5) * 0.065

    # Soft lunar halo around upper right of moon window
    halo = np.exp(-(((x - 0.58) ** 2 + (y - 0.64) ** 2) / 0.055)) * 0.24
    r = r + halo * 0.70
    g = g + halo * 0.82
    b = b + halo * 1.00

    rng = np.random.default_rng(seed + 13)
    for _ in range(110):
        sx = rng.uniform(0.06, 0.94)
        sy = rng.uniform(0.28, 0.94)
        rad = rng.uniform(0.0025, 0.0062)
        bright = rng.uniform(0.55, 0.98)
        glow = np.exp(-((x - sx) ** 2 + (y - sy) ** 2) / (rad * rad)) * bright
        r = np.maximum(r, np.minimum(1.0, r + glow * 0.92))
        g = np.maximum(g, np.minimum(1.0, g + glow * 0.96))
        b = np.maximum(b, np.minimum(1.0, b + glow * 1.00))

    hill1 = 0.22 + 0.055 * np.sin(x * 5.2 + 0.7) + 0.025 * np.cos(x * 11.0)
    hill2 = 0.14 + 0.040 * np.sin(x * 7.5 + 2.1)
    r = np.where(y < hill1, 0.032, r)
    g = np.where(y < hill1, 0.070, g)
    b = np.where(y < hill1, 0.125, b)
    r = np.where(y < hill2, 0.018, r)
    g = np.where(y < hill2, 0.044, g)
    b = np.where(y < hill2, 0.080, b)
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_dusk_sky_rgb(size: int = TEX_SIZE, seed: int = 951) -> np.ndarray:
    """Moody Stray-style golden-dusk to twilight indigo Japanese sky with soft amber clouds."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    # Rich amber-peach horizon blending cleanly into slate-indigo dusk zenith
    r = 0.11 + (1.0 - y) ** 1.5 * 0.68
    g = 0.16 + (1.0 - y) ** 1.3 * 0.44
    b = 0.30 + (1.0 - y) * 0.22

    c_noise = _fbm(size, [(3, 0.55), (8, 0.30), (18, 0.15)], seed)
    cloud = np.clip((c_noise - 0.48) / 0.18, 0.0, 1.0) * 0.65
    cr = 0.92 - y * 0.48
    cg = 0.66 - y * 0.36
    cb = 0.48 - y * 0.14
    r = r * (1.0 - cloud) + cr * cloud
    g = g * (1.0 - cloud) + cg * cloud
    b = b * (1.0 - cloud) + cb * cloud
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_props_atlas_rgb(size: int = 128) -> np.ndarray:
    """Compact 4x4 moody curated prop swatch atlas (1 draw call for books, scrolls, ceramics, koi!).

    Grid indices (col 0..3 left-to-right, row 0..3 bottom-to-top):
      row 0: 0=oxblood leather, 1=deep indigo cloth, 2=moss linen, 3=aged ochre leather
      row 1: 4=aged parchment/scroll, 5=charcoal slate ceramic, 6=celadon glaze, 7=smoked terracotta
      row 2: 8=sumi ink mount silk, 9=sumi ink charcoal, 10=vermilion hanko/torii, 11=dark espresso leather
      row 3: 12=koi deep orange, 13=koi ivory pearl, 14=koi warm gold, 15=muted plum cloth
    """
    palette = [
        # Row 0
        (0.42, 0.14, 0.13), (0.14, 0.21, 0.34), (0.19, 0.31, 0.21), (0.58, 0.41, 0.18),
        # Row 1
        (0.76, 0.70, 0.56), (0.20, 0.22, 0.24), (0.32, 0.44, 0.38), (0.54, 0.25, 0.17),
        # Row 2
        (0.68, 0.62, 0.49), (0.15, 0.16, 0.18), (0.58, 0.19, 0.12), (0.24, 0.17, 0.13),
        # Row 3
        (0.84, 0.29, 0.10), (0.88, 0.85, 0.78), (0.82, 0.58, 0.16), (0.36, 0.17, 0.25),
    ]
    img = np.zeros((size, size, 3), dtype=np.float32)
    cell = size // 4
    noise = _fbm(size, [(8, 0.6), (24, 0.4)], 777)
    for idx, (cr, cg, cb) in enumerate(palette):
        row = idx // 4
        col = idx % 4
        y0, y1 = row * cell, (row + 1) * cell
        x0, x1 = col * cell, (col + 1) * cell
        n = (noise[y0:y1, x0:x1] - 0.5) * 0.08
        img[y0:y1, x0:x1, 0] = np.clip(cr + n, 0.0, 1.0)
        img[y0:y1, x0:x1, 1] = np.clip(cg + n, 0.0, 1.0)
        img[y0:y1, x0:x1, 2] = np.clip(cb + n, 0.0, 1.0)
    return img


def _pack_png_image(
    name: str,
    rgb: np.ndarray,
    tmp_dir: Path,
    colorspace: str = "sRGB",
    quant_step: int = 3,
) -> bpy.types.Image:
    """Save compact 8-bit PNG and pack directly inside Blender for glTF embedding."""
    png_path = tmp_dir / f"{name}.png"
    _save_compact_png(png_path, rgb, quant_step=quant_step)
    packed = bpy.data.images.load(str(png_path))
    packed.name = name
    packed.colorspace_settings.name = colorspace
    packed.pack()
    return packed


# ---------------------------------------------------------------------------
# True-PBR Material Library (Shared Packed 512x512 PNG Maps -> Compact GLBs!)
# ---------------------------------------------------------------------------
class MaterialLibrary:
    def __init__(self, tmp_dir: Path):
        self.tmp_dir = tmp_dir
        self._mats: dict[str, bpy.types.Material] = {}
        self._imgs: dict[str, bpy.types.Image] = {}
        self._pbr_sets: dict[str, tuple[bpy.types.Image, bpy.types.Image, bpy.types.Image]] = {}

    def _get_pbr_set(
        self,
        key: str,
        generator,
        col_q: int = 4,
        nrm_q: int = 4,
        orm_q: int = 4,
    ) -> tuple[bpy.types.Image, bpy.types.Image, bpy.types.Image]:
        if key not in self._pbr_sets:
            col, nrm, orm = generator()
            i_col = _pack_png_image(f"{key}_col", col, self.tmp_dir, colorspace="sRGB", quant_step=col_q)
            i_nrm = _pack_png_image(f"{key}_nrm", nrm, self.tmp_dir, colorspace="Non-Color", quant_step=nrm_q)
            i_orm = _pack_png_image(f"{key}_orm", orm, self.tmp_dir, colorspace="Non-Color", quant_step=orm_q)
            self._pbr_sets[key] = (i_col, i_nrm, i_orm)
        return self._pbr_sets[key]

    def _get_single_image(
        self,
        key: str,
        generator,
        colorspace: str = "sRGB",
        quant_step: int = 3,
    ) -> bpy.types.Image:
        if key not in self._imgs:
            self._imgs[key] = _pack_png_image(key, generator(), self.tmp_dir, colorspace=colorspace, quant_step=quant_step)
        return self._imgs[key]

    def pbr(
        self,
        name: str,
        set_key: str,
        generator,
        tint: tuple[float, float, float] | None = None,
        normal_strength: float = 0.90,
        emission_srgb: tuple[float, float, float] | None = None,
        emission_strength: float = 0.0,
        use_tex_emission: bool = False,
        backface_cull: bool = False,
        alpha: float = 1.0,
        col_q: int = 4,
        nrm_q: int = 4,
        orm_q: int = 4,
    ) -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]

        i_col, i_nrm, i_orm = self._get_pbr_set(set_key, generator, col_q=col_q, nrm_q=nrm_q, orm_q=orm_q)
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        mat.use_backface_culling = backface_cull
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Alpha"].default_value = alpha
        if alpha < 0.999 and hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"

        tex_col = nt.nodes.new("ShaderNodeTexImage")
        tex_col.image = i_col

        color_out = tex_col.outputs["Color"]
        if tint is not None:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (*srgb_to_linear(tint), 1.0)
            nt.links.new(color_out, mix.inputs[6])
            color_out = mix.outputs[2]
        nt.links.new(color_out, bsdf.inputs["Base Color"])

        # Tangent-space Normal Map
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.image = i_nrm
        nrm_node = nt.nodes.new("ShaderNodeNormalMap")
        nrm_node.space = "TANGENT"
        nrm_node.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
        nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

        # Packed ORM (G=Roughness, B=Metallic)
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        tex_orm.image = i_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        if emission_strength > 0.0:
            if use_tex_emission:
                nt.links.new(color_out, bsdf.inputs["Emission Color"])
            elif emission_srgb is not None:
                bsdf.inputs["Emission Color"].default_value = (*srgb_to_linear(emission_srgb), 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength

        self._mats[name] = mat
        return mat

    def solid(
        self,
        name: str,
        srgb_color: tuple[float, float, float],
        roughness: float = 0.68,
        metallic: float = 0.0,
        emission_srgb: tuple[float, float, float] | None = None,
        emission_strength: float = 0.0,
        backface_cull: bool = False,
        alpha: float = 1.0,
    ) -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        mat.use_backface_culling = backface_cull
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(srgb_color), 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Alpha"].default_value = alpha
        if alpha < 0.999 and hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        if emission_srgb is not None and emission_strength > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*srgb_to_linear(emission_srgb), 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        self._mats[name] = mat
        return mat

    def unlit_tex(
        self,
        name: str,
        img_key: str,
        generator,
        emission_strength: float = 0.85,
        roughness: float = 1.0,
        quant_step: int = 3,
    ) -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Roughness"].default_value = roughness
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = self._get_single_image(img_key, generator, quant_step=quant_step)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if emission_strength > 0.0:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        self._mats[name] = mat
        return mat

    # --- Curated Stray-Photorealistic Architectural PBR Presets ---
    def floor_planks(
        self,
        name: str = "mat_cedar_floor",
        tint: tuple[float, float, float] = (0.78, 0.62, 0.48),
        rough_min: float = 0.36,
        rough_max: float = 0.56,
        normal_strength: float = 0.90,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            "pbr_wood_planks",
            lambda: _gen_wood_planks_pbr(seed=201, planks=4, rough_min=rough_min, rough_max=rough_max),
            tint=tint,
            normal_strength=normal_strength,
            col_q=3, nrm_q=3, orm_q=4,
        )

    def timber(
        self,
        name: str = "mat_cedar_dark",
        tint: tuple[float, float, float] = (0.48, 0.36, 0.28),
        normal_strength: float = 0.85,
        backface_cull: bool = False,
    ) -> bpy.types.Material:
        # Shares the SAME packed wood plank/timber textures cleanly across beams/trim/ceiling!
        return self.pbr(
            name,
            "pbr_wood_planks",
            lambda: _gen_wood_planks_pbr(seed=201, planks=4, rough_min=0.38, rough_max=0.58),
            tint=tint,
            normal_strength=normal_strength,
            backface_cull=backface_cull,
            col_q=3, nrm_q=3, orm_q=4,
        )

    def ceiling_wood(
        self,
        name: str = "mat_ceiling_cedar",
        tint: tuple[float, float, float] = (0.36, 0.27, 0.21),
    ) -> bpy.types.Material:
        """Single-sided downward-facing timber ceiling (`use_backface_culling = True`)."""
        return self.timber(name=name, tint=tint, normal_strength=0.90, backface_cull=True)

    def tatami(self) -> bpy.types.Material:
        return self.pbr(
            "mat_tatami",
            "pbr_tatami",
            lambda: _gen_tatami_pbr(seed=101),
            normal_strength=0.95,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def plaster(
        self,
        name: str = "mat_plaster_wall",
        base_rgb: tuple[float, float, float] = (0.72, 0.67, 0.58),
        tint: tuple[float, float, float] | None = None,
        seed: int = 301,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            f"pbr_plaster_{seed}",
            lambda: _gen_plaster_pbr(base_rgb=base_rgb, seed=seed, vertical_grime=True),
            tint=tint,
            normal_strength=0.85,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def wet_slate(
        self,
        name: str = "mat_wet_slate",
        tint: tuple[float, float, float] | None = None,
        moss_amount: float = 0.26,
        tiles: int = 3,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            f"pbr_slate_{tiles}_{int(moss_amount * 100)}",
            lambda: _gen_wet_slate_pbr(seed=611, tiles=tiles, moss_amount=moss_amount),
            tint=tint,
            normal_strength=1.05,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def kitchen_tile(self) -> bpy.types.Material:
        return self.pbr(
            "mat_kitchen_tile",
            "pbr_kitchen_tile",
            lambda: _gen_kitchen_tile_pbr(seed=641),
            normal_strength=1.05,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def shoji_washi(
        self,
        name: str = "mat_shoji_washi",
        tint: tuple[float, float, float] = (1.0, 0.94, 0.84),
        emission: float = 0.28,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            "pbr_shoji_washi",
            lambda: _gen_washi_pbr(seed=501),
            tint=tint,
            normal_strength=0.55,
            emission_strength=emission,
            use_tex_emission=True,
            col_q=4, nrm_q=5, orm_q=5,
        )

    def bamboo_fence(self) -> bpy.types.Material:
        return self.pbr(
            "mat_bamboo_fence",
            "pbr_bamboo_fence",
            lambda: _gen_bamboo_fence_pbr(seed=701),
            normal_strength=1.10,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def pond_water(self) -> bpy.types.Material:
        return self.pbr(
            "mat_pond_water",
            "pbr_pond_water",
            lambda: _gen_pond_water_pbr(seed=841),
            normal_strength=0.55,
            alpha=0.76,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def noren(self) -> bpy.types.Material:
        return self.pbr(
            "mat_noren_indigo",
            "pbr_noren",
            lambda: _gen_noren_pbr(seed=401),
            normal_strength=0.65,
            col_q=5, nrm_q=5, orm_q=5,
        )

    def props_atlas(self, roughness: float = 0.62, name: str = "mat_props_atlas") -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Roughness"].default_value = roughness
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = self._get_single_image("tex_props_atlas", _gen_props_atlas_rgb, quant_step=2)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        self._mats[name] = mat
        return mat

    def dusk_sky(self, emission: float = 0.72) -> bpy.types.Material:
        return self.unlit_tex("mat_dusk_sky", "tex_dusk_sky", _gen_dusk_sky_rgb, emission_strength=emission, quant_step=4)

    def night_sky(self, emission: float = 0.92) -> bpy.types.Material:
        return self.unlit_tex("mat_night_sky", "tex_night_sky", _gen_night_sky_rgb, emission_strength=emission, quant_step=4)


# ---------------------------------------------------------------------------
# Clean BMesh Builder with Baked UV Rotation, Wall Vertical Patina,
# Single-Sided Downward Ceilings, Realistic Botanical Petals & Material Merging!
# ---------------------------------------------------------------------------
class RoomBuilder:
    def __init__(self, room_name: str):
        self.room_name = room_name
        self.objects: list[bpy.types.Object] = []

    def _finalize_bm(
        self,
        bm: bmesh.types.BMesh,
        name: str,
        mat: bpy.types.Material,
        uv_mode: str = "BOX",
        uv_scale: float = 0.75,
        uv_rot_deg: float = 0.0,
        smooth: bool = False,
        recalc_normals: bool = True,
        atlas_cell: int | None = None,
    ) -> bpy.types.Object:
        if recalc_normals:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        uv_layer = bm.loops.layers.uv.verify()

        rad = math.radians(uv_rot_deg)
        cr, sr = math.cos(rad), math.sin(rad)

        if atlas_cell is not None:
            row = atlas_cell // 4
            col = atlas_cell % 4
            u0, u1 = (col + 0.14) / 4.0, (col + 0.86) / 4.0
            v0, v1 = (row + 0.14) / 4.0, (row + 0.86) / 4.0
            for face in bm.faces:
                for idx, loop in enumerate(face.loops):
                    # Map smoothly inside swatch cell
                    u = u0 if (idx % 2 == 0) else u1
                    v = v0 if (idx < 2) else v1
                    loop[uv_layer].uv = (u, v)
        elif uv_mode == "WALL_PATINA":
            # Vertical v in [0,1] from Z=0 to WALL_HEIGHT for authentic baseboard grime + ceiling shade!
            for face in bm.faces:
                n = face.normal
                ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
                for loop in face.loops:
                    co = loop.vert.co
                    if az >= ax and az >= ay:
                        u = co.x * uv_scale
                        v = 0.48 + (co.y * 0.08) % 0.14
                    elif ay >= ax:
                        u = co.x * uv_scale
                        v = max(0.01, min(0.99, co.z / WALL_HEIGHT))
                    else:
                        u = co.y * uv_scale
                        v = max(0.01, min(0.99, co.z / WALL_HEIGHT))
                    loop[uv_layer].uv = (u, v)
        elif uv_mode == "BOX":
            for face in bm.faces:
                n = face.normal
                ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
                for loop in face.loops:
                    co = loop.vert.co
                    if az >= ax and az >= ay:
                        u, v = co.x * uv_scale, co.y * uv_scale
                    elif ay >= ax:
                        u, v = co.x * uv_scale, co.z * uv_scale
                    else:
                        u, v = co.y * uv_scale, co.z * uv_scale
                    if uv_rot_deg != 0.0:
                        u, v = u * cr - v * sr, u * sr + v * cr
                    loop[uv_layer].uv = (u, v)
        elif uv_mode == "PLANAR_XZ":
            xs = [v.co.x for v in bm.verts]
            zs = [v.co.z for v in bm.verts]
            x0, x1 = min(xs), max(xs)
            z0, z1 = min(zs), max(zs)
            dx, dz = max(x1 - x0, 1e-5), max(z1 - z0, 1e-5)
            for face in bm.faces:
                for loop in face.loops:
                    loop[uv_layer].uv = ((loop.vert.co.x - x0) / dx, (loop.vert.co.z - z0) / dz)
        elif uv_mode == "PLANAR_YZ":
            ys = [v.co.y for v in bm.verts]
            zs = [v.co.z for v in bm.verts]
            y0, y1 = min(ys), max(ys)
            z0, z1 = min(zs), max(zs)
            dy, dz = max(y1 - y0, 1e-5), max(z1 - z0, 1e-5)
            for face in bm.faces:
                for loop in face.loops:
                    loop[uv_layer].uv = ((loop.vert.co.y - y0) / dy, (loop.vert.co.z - z0) / dz)
        elif uv_mode == "PLANAR_XY":
            xs = [v.co.x for v in bm.verts]
            ys = [v.co.y for v in bm.verts]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            dx, dy = max(x1 - x0, 1e-5), max(y1 - y0, 1e-5)
            for face in bm.faces:
                for loop in face.loops:
                    u = (loop.vert.co.x - x0) / dx
                    v = (loop.vert.co.y - y0) / dy
                    if uv_rot_deg != 0.0:
                        u, v = u * cr - v * sr, u * sr + v * cr
                    loop[uv_layer].uv = (u, v)

        if smooth:
            for face in bm.faces:
                face.smooth = True

        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat)
        self.objects.append(obj)
        return obj

    def box(
        self,
        name: str,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        z0: float,
        z1: float,
        mat: bpy.types.Material,
        bevel: float = 0.0,
        bevel_segs: int = 1,
        uv_mode: str = "BOX",
        uv_scale: float = 0.72,
        uv_rot_deg: float = 0.0,
        rot_euler: tuple[float, float, float] | None = None,
        pivot: tuple[float, float, float] | None = None,
        atlas_cell: int | None = None,
    ) -> bpy.types.Object:
        sx, sy, sz = abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)
        cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        if bevel > 0.0:
            max_bev = min(sx, sy, sz) * 0.35
            bmesh.ops.bevel(
                bm, geom=list(bm.edges), offset=min(bevel, max_bev),
                segments=bevel_segs, affect="EDGES", clamp_overlap=True,
            )
        bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
        if rot_euler is not None:
            p = Vector(pivot if pivot is not None else (cx, cy, cz))
            bmesh.ops.translate(bm, vec=-p, verts=bm.verts)
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
            bmesh.ops.translate(bm, vec=p, verts=bm.verts)
        return self._finalize_bm(
            bm, name, mat, uv_mode=uv_mode, uv_scale=uv_scale,
            uv_rot_deg=uv_rot_deg, atlas_cell=atlas_cell,
        )

    def downward_ceiling_plane(
        self,
        name: str,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        z: float,
        mat: bpy.types.Material,
        uv_scale: float = 0.55,
        uv_rot_deg: float = 0.0,
    ) -> bpy.types.Object:
        """Single-sided ceiling quad with face normal strictly pointing DOWNWARD (-Z).

        Combined with mat.use_backface_culling = True, this renders rich moody timber
        ceiling from the low Play Camera while staying 100% transparent from Build Mode above!
        """
        bm = bmesh.new()
        v0 = bm.verts.new((x0, y0, z))
        v1 = bm.verts.new((x0, y1, z))
        v2 = bm.verts.new((x1, y1, z))
        v3 = bm.verts.new((x1, y0, z))
        # Winding (v0 -> v1 -> v2 -> v3): (0,+dy,0) x (+dx,0,0) = (0, 0, -dx*dy) -> normal strictly -Z!
        f = bm.faces.new((v0, v1, v2, v3))
        f.normal_update()
        assert f.normal.z < -0.99, f"Expected downward normal, got {f.normal}"
        return self._finalize_bm(
            bm, name, mat, uv_mode="BOX", uv_scale=uv_scale,
            uv_rot_deg=uv_rot_deg, recalc_normals=False,
        )

    def open_top_rafter(
        self,
        name: str,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        z0: float,
        z1: float,
        mat: bpy.types.Material,
        uv_scale: float = 0.65,
        uv_rot_deg: float = 0.0,
    ) -> bpy.types.Object:
        """3D exposed ceiling beam with NO upward +Z top face so Build Mode camera sees straight past it."""
        bm = bmesh.new()
        # Bottom vertices (z0)
        b0 = bm.verts.new((x0, y0, z0))
        b1 = bm.verts.new((x1, y0, z0))
        b2 = bm.verts.new((x1, y1, z0))
        b3 = bm.verts.new((x0, y1, z0))
        # Top vertices (z1)
        t0 = bm.verts.new((x0, y0, z1))
        t1 = bm.verts.new((x1, y0, z1))
        t2 = bm.verts.new((x1, y1, z1))
        t3 = bm.verts.new((x0, y1, z1))

        # Bottom face (normal strictly -Z)
        bm.faces.new((b0, b3, b2, b1))
        # Front (-Y), Back (+Y), Left (-X), Right (+X) outward-facing side faces
        bm.faces.new((b0, b1, t1, t0))
        bm.faces.new((b2, b3, t3, t2))
        bm.faces.new((b3, b0, t0, t3))
        bm.faces.new((b1, b2, t2, t1))
        # Deliberately omit top (+Z) face!
        for face in bm.faces:
            face.normal_update()
        return self._finalize_bm(
            bm, name, mat, uv_mode="BOX", uv_scale=uv_scale,
            uv_rot_deg=uv_rot_deg, recalc_normals=False,
        )

    def single_sided_quad(
        self,
        name: str,
        pts: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
        mat: bpy.types.Material,
        uv_mode: str = "BOX",
        uv_scale: float = 0.55,
        uv_rot_deg: float = 0.0,
    ) -> bpy.types.Object:
        """Explicit winding single-sided quad (used for backface-culled pitched attic ceiling)."""
        bm = bmesh.new()
        vs = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(vs)
        f.normal_update()
        return self._finalize_bm(
            bm, name, mat, uv_mode=uv_mode, uv_scale=uv_scale,
            uv_rot_deg=uv_rot_deg, recalc_normals=False,
        )

    def cylinder(
        self,
        name: str,
        center: tuple[float, float, float],
        radius1: float,
        radius2: float,
        depth: float,
        mat: bpy.types.Material,
        segments: int = 14,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        smooth: bool = True,
        uv_scale: float = 1.0,
        cap_ends: bool = True,
        atlas_cell: int | None = None,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=cap_ends, cap_tris=False, segments=segments,
            radius1=radius1, radius2=radius2, depth=depth,
        )
        if rot_euler != (0.0, 0.0, 0.0):
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
        bmesh.ops.translate(bm, vec=center, verts=bm.verts)
        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=uv_scale, smooth=smooth, atlas_cell=atlas_cell)

    def rock(
        self,
        name: str,
        center: tuple[float, float, float],
        scale: tuple[float, float, float],
        mat: bpy.types.Material,
        subdivisions: int = 2,
        deform_seed: int = 42,
        deform_amp: float = 0.24,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        smooth: bool = False,
    ) -> bpy.types.Object:
        """Faceted weathered boulder/granite rock (strictly for stones/rocks, NEVER foliage!)."""
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=1.0)
        rng = np.random.default_rng(deform_seed)
        dirs = rng.normal(size=(6, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True) + 1e-6
        phases = rng.uniform(0, math.pi * 2, size=6)
        freqs = rng.uniform(1.6, 3.6, size=6)
        for v in bm.verts:
            p = np.array([v.co.x, v.co.y, v.co.z], dtype=np.float64)
            disp = 0.0
            for k in range(6):
                disp += math.sin(float(np.dot(p, dirs[k])) * freqs[k] + phases[k])
            v.co *= 1.0 + (disp / 6.0) * deform_amp
            # Flatten underside subtly so rocks sit organically in moss/gravel
            if v.co.z < -0.4:
                v.co.z = -0.4 + (v.co.z + 0.4) * 0.35
        bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
        if rot_euler != (0.0, 0.0, 0.0):
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
        bmesh.ops.translate(bm, vec=center, verts=bm.verts)
        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=1.1, smooth=smooth)

    def tube(
        self,
        name: str,
        points: list[tuple[float, float, float]],
        radii: list[float],
        mat: bpy.types.Material,
        segments: int = 8,
        cap_ends: bool = True,
        smooth: bool = True,
        atlas_cell: int | None = None,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        rings: list[list[bmesh.types.BMVert]] = []
        pts = [Vector(p) for p in points]

        for i, p in enumerate(pts):
            if i == 0:
                tangent = (pts[1] - pts[0]).normalized()
            elif i == len(pts) - 1:
                tangent = (pts[-1] - pts[-2]).normalized()
            else:
                tangent = (pts[i + 1] - pts[i - 1]).normalized()
            up = Vector((0.0, 0.0, 1.0)) if abs(tangent.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            side = tangent.cross(up).normalized()
            up2 = side.cross(tangent).normalized()

            r = radii[i]
            ring = []
            for s in range(segments):
                ang = (2.0 * math.pi * s) / segments
                pos = p + (side * math.cos(ang) + up2 * math.sin(ang)) * r
                ring.append(bm.verts.new(pos))
            rings.append(ring)

        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for s in range(segments):
                sn = (s + 1) % segments
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))

        if cap_ends and len(rings) >= 2:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])

        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=1.4, smooth=smooth, atlas_cell=atlas_cell)

    def lathe(
        self,
        name: str,
        profile_rz: list[tuple[float, float]],
        center_xy: tuple[float, float],
        z_offset: float,
        mat: bpy.types.Material,
        segments: int = 16,
        smooth: bool = True,
        atlas_cell: int | None = None,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        cx, cy = center_xy
        rings: list[list[bmesh.types.BMVert]] = []
        for r, z in profile_rz:
            if r <= 1e-5:
                rings.append([bm.verts.new((cx, cy, z + z_offset))])
            else:
                ring = []
                for s in range(segments):
                    ang = (2.0 * math.pi * s) / segments
                    ring.append(bm.verts.new((cx + math.cos(ang) * r, cy + math.sin(ang) * r, z + z_offset)))
                rings.append(ring)

        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            if len(r0) == 1 and len(r1) > 1:
                for s in range(segments):
                    sn = (s + 1) % segments
                    bm.faces.new((r0[0], r1[sn], r1[s]))
            elif len(r0) > 1 and len(r1) == 1:
                for s in range(segments):
                    sn = (s + 1) % segments
                    bm.faces.new((r0[s], r0[sn], r1[0]))
            elif len(r0) > 1 and len(r1) > 1:
                for s in range(segments):
                    sn = (s + 1) % segments
                    bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))

        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=2.0, smooth=smooth, atlas_cell=atlas_cell)

    def merge_by_material(self) -> list[bpy.types.Object]:
        """Merge all static room meshes by material so each room has <= 12-16 draw calls!"""
        groups: dict[str, list[bpy.types.Object]] = {}
        for obj in self.objects:
            if obj.type != "MESH" or not obj.data.materials:
                continue
            mname = obj.data.materials[0].name
            groups.setdefault(mname, []).append(obj)

        merged_objects: list[bpy.types.Object] = []
        for mname, objs in groups.items():
            if len(objs) == 1:
                objs[0].name = f"{self.room_name}__{mname}"
                merged_objects.append(objs[0])
                continue

            bpy.ops.object.select_all(action="DESELECT")
            for o in objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = objs[0]
            bpy.ops.object.join()
            joined = bpy.context.view_layer.objects.active
            joined.name = f"{self.room_name}__{mname}"
            merged_objects.append(joined)

        self.objects = merged_objects
        return merged_objects


# ---------------------------------------------------------------------------
# Realistic Botanical Builders (ZERO Pink Marshmallow Spheres!)
# ---------------------------------------------------------------------------
def _add_leaf_blade_to_bm(
    bm: bmesh.types.BMesh,
    origin: Vector,
    direction: Vector,
    length: float,
    width: float,
    droop: float = 0.25,
    roll_rad: float = 0.0,
) -> None:
    """Add a realistic 6-vertex tapered curved leaf blade (4 triangles) to an existing BMesh."""
    fwd = direction.normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(fwd.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    right = fwd.cross(up_ref).normalized()
    up = right.cross(fwd).normalized()

    if abs(roll_rad) > 1e-4:
        cr, sr = math.cos(roll_rad), math.sin(roll_rad)
        right, up = right * cr + up * sr, -right * sr + up * cr

    p_base = origin
    p_mid_l = origin + fwd * (length * 0.42) - right * (width * 0.50) + up * (length * 0.06)
    p_mid_r = origin + fwd * (length * 0.42) + right * (width * 0.50) + up * (length * 0.06)
    p_far_l = origin + fwd * (length * 0.76) - right * (width * 0.26) - up * (length * droop * 0.45)
    p_far_r = origin + fwd * (length * 0.76) + right * (width * 0.26) - up * (length * droop * 0.45)
    p_tip = origin + fwd * length - up * (length * droop)

    vb = bm.verts.new(p_base)
    vml = bm.verts.new(p_mid_l)
    vmr = bm.verts.new(p_mid_r)
    vfl = bm.verts.new(p_far_l)
    vfr = bm.verts.new(p_far_r)
    vt = bm.verts.new(p_tip)

    bm.faces.new((vb, vmr, vml))
    bm.faces.new((vml, vmr, vfr, vfl))
    bm.faces.new((vfl, vfr, vt))


def _add_sakura_blossom_to_bm(
    bm: bmesh.types.BMesh,
    center: Vector,
    normal: Vector,
    radius: float,
    rng: np.random.Generator,
) -> None:
    """Add a crisp 5-petal cupped cherry blossom rosette (5 curved diamond petals = 10 tris)."""
    nrm = normal.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(nrm.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u_ax = nrm.cross(ref).normalized()
    v_ax = nrm.cross(u_ax).normalized()
    base_ang = float(rng.uniform(0.0, math.pi * 2.0))

    for p in range(5):
        a = base_ang + (2.0 * math.pi * p) / 5.0 + float(rng.uniform(-0.12, 0.12))
        dir_p = u_ax * math.cos(a) + v_ax * math.sin(a)
        side_p = -u_ax * math.sin(a) + v_ax * math.cos(a)
        r_p = radius * float(rng.uniform(0.85, 1.15))

        v0 = bm.verts.new(center + dir_p * (r_p * 0.14))
        v1 = bm.verts.new(center + dir_p * (r_p * 0.62) - side_p * (r_p * 0.34) + nrm * (r_p * 0.16))
        v2 = bm.verts.new(center + dir_p * r_p + nrm * (r_p * 0.24))
        v3 = bm.verts.new(center + dir_p * (r_p * 0.62) + side_p * (r_p * 0.34) + nrm * (r_p * 0.16))
        bm.faces.new((v0, v1, v2, v3))


def _smooth_branch_polyline(
    pts: list[tuple[float, float, float]],
    rads: list[float],
    subdivs: int = 3,
) -> tuple[list[tuple[float, float, float]], list[float]]:
    """Catmull-Rom smooth spline subdivision so cherry boughs curve organically with zero stiff elbows."""
    if len(pts) < 3 or subdivs <= 1:
        return pts, rads
    vecs = [Vector(p) for p in pts]
    out_p: list[tuple[float, float, float]] = []
    out_r: list[float] = []
    n = len(vecs)
    for i in range(n - 1):
        p0 = vecs[max(0, i - 1)]
        p1 = vecs[i]
        p2 = vecs[i + 1]
        p3 = vecs[min(n - 1, i + 2)]
        r1, r2 = rads[i], rads[i + 1]
        steps = subdivs if i < n - 2 else subdivs + 1
        for k in range(steps):
            t = k / float(subdivs)
            t2, t3 = t * t, t * t * t
            pos = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out_p.append((pos.x, pos.y, pos.z))
            out_r.append(r1 + (r2 - r1) * t)
    return out_p, out_r


def build_realistic_sakura_tree(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    trunk_pts: list[tuple[float, float, float]],
    trunk_radii: list[float],
    branches: list[tuple[list[tuple[float, float, float]], list[float]]],
    prefix: str = "sakura",
    seed: int = 108,
    blossoms_per_twig: int = 9,
    leaves_per_twig: int = 5,
    blossom_radius: float = 0.055,
    bark_mat: bpy.types.Material | None = None,
) -> None:
    """Gnarled dark-bark cherry tree with smooth curving weeping boughs + crisp 5-petal blossoms & leaves!"""
    m_bark = bark_mat if bark_mat is not None else mats.timber(name="mat_cherry_bark", tint=(0.20, 0.14, 0.12), normal_strength=1.15)
    # Realistic pale sakura blush (NOT bubblegum cotton candy!) + dark bronze-olive spring cherry leaves
    m_petal = mats.solid("mat_sakura_petal", (0.93, 0.79, 0.83), roughness=0.64)
    m_leaf = mats.solid("mat_foliage_dark", (0.17, 0.28, 0.14), roughness=0.54)

    s_tpts, s_trads = _smooth_branch_polyline(trunk_pts, trunk_radii, subdivs=2)
    rb.tube(f"{prefix}_trunk", s_tpts, s_trads, m_bark, segments=8)

    rng = np.random.default_rng(seed)
    bm_petals = bmesh.new()
    bm_leaves = bmesh.new()

    for b_idx, (b_pts, b_rad) in enumerate(branches):
        sb_pts, sb_rad = _smooth_branch_polyline(b_pts, b_rad, subdivs=3)
        rb.tube(f"{prefix}_bough_{b_idx}", sb_pts, sb_rad, m_bark, segments=6)

        # Spawn fine drooping weeping twigs evenly along the outer 75% of each curved bough!
        b_vecs = [Vector(p) for p in sb_pts]
        start_i = max(1, len(b_vecs) // 4)
        twig_anchors = [b_vecs[i] for i in range(start_i, len(b_vecs), max(1, (len(b_vecs) - start_i) // 4))]
        if b_vecs[-1] not in twig_anchors:
            twig_anchors.append(b_vecs[-1])

        for tw_i, base_pt in enumerate(twig_anchors):
            for fork in range(2):
                out_dir = Vector((
                    float(rng.uniform(-0.55, 0.55)),
                    float(rng.uniform(-0.55, 0.45)),
                    float(rng.uniform(-0.15, 0.22)),
                ))
                mid_pt = base_pt + out_dir * 0.30 + Vector((0.0, 0.0, -0.09))
                tip_pt = mid_pt + out_dir * 0.26 + Vector((0.0, 0.0, -0.26))
                rb.tube(
                    f"{prefix}_twig_{b_idx}_{tw_i}_{fork}",
                    [tuple(base_pt), tuple(mid_pt), tuple(tip_pt)],
                    [0.012, 0.007, 0.004],
                    m_bark,
                    segments=4,
                    cap_ends=False,
                )

                # Attach delicate 5-petal sakura rosettes & bronze-green leaves along weeping twig!
                for k in range(blossoms_per_twig):
                    t = float(rng.uniform(0.12, 1.0))
                    anchor = base_pt.lerp(mid_pt, min(1.0, t * 2.0)) if t < 0.5 else mid_pt.lerp(tip_pt, (t - 0.5) * 2.0)
                    jitter = Vector(rng.uniform(-0.12, 0.12, size=3))
                    nrm = Vector((
                        float(rng.uniform(-0.7, 0.7)),
                        float(rng.uniform(-0.95, -0.2)),
                        float(rng.uniform(0.05, 0.85)),
                    ))
                    _add_sakura_blossom_to_bm(
                        bm_petals,
                        anchor + jitter,
                        nrm,
                        blossom_radius * float(rng.uniform(0.74, 1.30)),
                        rng,
                    )

                for k in range(leaves_per_twig):
                    t = float(rng.uniform(0.10, 0.95))
                    anchor = base_pt.lerp(mid_pt, min(1.0, t * 2.0)) if t < 0.5 else mid_pt.lerp(tip_pt, (t - 0.5) * 2.0)
                    ldir = Vector((
                        float(rng.uniform(-0.8, 0.8)),
                        float(rng.uniform(-0.8, 0.5)),
                        float(rng.uniform(-0.4, 0.3)),
                    ))
                    if ldir.length < 0.1:
                        ldir = Vector((0.5, -0.5, -0.2))
                    _add_leaf_blade_to_bm(
                        bm_leaves,
                        anchor + Vector(rng.uniform(-0.07, 0.07, size=3)),
                        ldir,
                        length=float(rng.uniform(0.11, 0.19)),
                        width=float(rng.uniform(0.045, 0.075)),
                        droop=float(rng.uniform(0.24, 0.48)),
                        roll_rad=float(rng.uniform(-0.6, 0.6)),
                    )

    if len(bm_petals.faces) > 0:
        rb._finalize_bm(bm_petals, f"{prefix}_blossoms", m_petal, uv_mode="BOX", uv_scale=4.0, smooth=False, recalc_normals=False)
    else:
        bm_petals.free()

    if len(bm_leaves.faces) > 0:
        rb._finalize_bm(bm_leaves, f"{prefix}_leaves", m_leaf, uv_mode="BOX", uv_scale=4.0, smooth=False, recalc_normals=False)
    else:
        bm_leaves.free()


def build_realistic_bamboo_grove(
    rb: RoomBuilder,
    stalk_specs: list[tuple[list[tuple[float, float, float]], float]],
    stalk_mat: bpy.types.Material,
    leaf_mat: bpy.types.Material,
    prefix: str = "bamboo",
    seed: int = 313,
    leaves_per_node: int = 5,
    leaf_len: float = 0.22,
) -> None:
    """Segmented curving bamboo stalks with pointed lanceolate leaf fans (NO spheres!)."""
    rng = np.random.default_rng(seed)
    bm_leaves = bmesh.new()

    for idx, (pts, base_r) in enumerate(stalk_specs):
        radii = [base_r * (1.0 - 0.42 * (i / max(1, len(pts) - 1))) for i in range(len(pts))]
        rb.tube(f"{prefix}_stalk_{idx}", pts, radii, stalk_mat, segments=7)

        # Spawn slender lanceolate bamboo leaf sprays at upper nodes
        for p_i in range(1, len(pts)):
            node_p = Vector(pts[p_i])
            for k in range(leaves_per_node):
                ang = float(rng.uniform(0.0, math.pi * 2.0))
                ldir = Vector((math.cos(ang), math.sin(ang) * 0.65 - 0.15, float(rng.uniform(-0.15, 0.38))))
                _add_leaf_blade_to_bm(
                    bm_leaves,
                    node_p + Vector((0.0, 0.0, float(rng.uniform(-0.08, 0.08)))),
                    ldir,
                    length=leaf_len * float(rng.uniform(0.75, 1.30)),
                    width=leaf_len * float(rng.uniform(0.14, 0.21)),
                    droop=float(rng.uniform(0.30, 0.55)),
                    roll_rad=float(rng.uniform(-0.5, 0.5)),
                )

    if len(bm_leaves.faces) > 0:
        rb._finalize_bm(bm_leaves, f"{prefix}_leaves", leaf_mat, uv_mode="BOX", uv_scale=4.0, smooth=False, recalc_normals=False)
    else:
        bm_leaves.free()


# ---------------------------------------------------------------------------
# Shared Architectural Components (Ceiling, Tatami, Planks, Shoji, Toro, Pipes)
# ---------------------------------------------------------------------------
def build_flat_timber_ceiling(
    rb: RoomBuilder,
    m_ceil: bpy.types.Material,
    x0: float = WALL_LEFT_X - 0.12,
    x1: float = WALL_RIGHT_X + 0.12,
    y0: float = CEILING_FRONT_Y,
    y1: float = WALL_BACK_Y + 0.18,
    z_ceil: float = CEILING_Z,
    rafter_spacing: float = 0.92,
) -> None:
    """Single-sided downward-facing Japanese cedar ceiling + open-top exposed cross-beams.

    100% opaque from Play Camera below, 100% transparent from Build Mode Camera above!
    """
    rb.downward_ceiling_plane("ceiling_slab", x0, x1, y0, y1, z_ceil, m_ceil, uv_scale=0.52, uv_rot_deg=90.0)
    # Longitudinal purlins
    for px in (-1.10, 0.0, 1.10):
        rb.open_top_rafter(f"ceil_purlin_{px:+.1f}", px - 0.042, px + 0.042, y0, y1, z_ceil - 0.075, z_ceil, m_ceil, uv_scale=0.65, uv_rot_deg=90.0)
    # Heavy exposed transverse cedar tie-beams
    ry = y1 - 0.24
    idx = 0
    while ry >= y0 + 0.15:
        rb.open_top_rafter(f"ceil_beam_{idx}", x0, x1, ry - 0.062, ry + 0.062, z_ceil - 0.145, z_ceil, m_ceil, uv_scale=0.65, uv_rot_deg=0.0)
        ry -= rafter_spacing
        idx += 1


def build_tatami_with_extended_apron(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    m_floor: bpy.types.Material,
    m_heri: bpy.types.Material,
    floor_x0: float = WALL_LEFT_X - 0.04,
    floor_x1: float = WALL_RIGHT_X + 0.04,
    floor_y0: float = FLOOR_FRONT_Y,
    floor_y1: float = WALL_BACK_Y + 0.04,
) -> None:
    """Exact Z=0.0 6-mat authentic woven tatami floor framed by wide satin timber floorboards to Y=-4.20."""
    m_tatami = mats.tatami()
    ax0, ax1 = -1.78, 1.78
    ay0, ay1 = -1.60, 1.60
    z0, z1 = -0.040, 0.000

    # Wide continuous satin cedar planks framing the tatami & running seamlessly past screen bottom (Y=-4.20!)
    rb.box("apron_left", floor_x0, ax0, floor_y0, floor_y1, z0, z1, m_floor, bevel=0.002, uv_scale=0.55, uv_rot_deg=90.0)
    rb.box("apron_right", ax1, floor_x1, floor_y0, floor_y1, z0, z1, m_floor, bevel=0.002, uv_scale=0.55, uv_rot_deg=90.0)
    rb.box("apron_front", ax0, ax1, floor_y0, ay0, z0, z1, m_floor, bevel=0.002, uv_scale=0.55, uv_rot_deg=0.0)
    rb.box("apron_back", ax0, ax1, ay1, floor_y1, z0, z1, m_floor, bevel=0.002, uv_scale=0.55, uv_rot_deg=0.0)

    mats_spec = [
        ("tatami_left", -1.78, -0.89, -1.60, 1.60, 90.0, ("L", "R")),
        ("tatami_right", 0.89, 1.78, -1.60, 1.60, 90.0, ("L", "R")),
        ("tatami_back", -0.89, 0.89, 0.80, 1.60, 0.0, ("B", "T")),
        ("tatami_front", -0.89, 0.89, -1.60, -0.80, 0.0, ("B", "T")),
        ("tatami_mid_l", -0.89, 0.00, -0.80, 0.80, 90.0, ("L", "R")),
        ("tatami_mid_r", 0.00, 0.89, -0.80, 0.80, 90.0, ("L", "R")),
    ]

    heri_w = 0.036
    seam_gap = 0.003
    for name, mx0, mx1, my0, my1, rot, edges in mats_spec:
        ix0 = mx0 + (heri_w if "L" in edges else seam_gap)
        ix1 = mx1 - (heri_w if "R" in edges else seam_gap)
        iy0 = my0 + (heri_w if "B" in edges else seam_gap)
        iy1 = my1 - (heri_w if "T" in edges else seam_gap)

        rb.box(name, ix0, ix1, iy0, iy1, z0, 0.000, m_tatami, bevel=0.0025, uv_scale=0.88, uv_rot_deg=rot)
        hz1 = -0.0012
        if "L" in edges:
            rb.box(f"{name}_hL", mx0 + seam_gap, ix0, my0 + seam_gap, my1 - seam_gap, z0, hz1, m_heri)
        if "R" in edges:
            rb.box(f"{name}_hR", ix1, mx1 - seam_gap, my0 + seam_gap, my1 - seam_gap, z0, hz1, m_heri)
        if "B" in edges:
            rb.box(f"{name}_hB", ix0, ix1, my0 + seam_gap, iy0, z0, hz1, m_heri)
        if "T" in edges:
            rb.box(f"{name}_hT", ix0, ix1, iy1, my1 - seam_gap, z0, hz1, m_heri)

    # Dark subfloor backing inside seams so zero light leaks through 3mm tatami gaps
    rb.box("tatami_subfloor", ax0, ax1, ay0, ay1, -0.042, -0.015, m_heri)


def build_continuous_plank_floor(
    rb: RoomBuilder,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    m_floor: bpy.types.Material,
    uv_scale: float = 0.56,
    uv_rot_deg: float = 90.0,
) -> None:
    """Continuous full-bleed timber plank floor at exact Z=0.0 with beveled seam PBR normal map."""
    rb.box("plank_floor_main", x0, x1, y0, y1, -0.045, 0.000, m_floor, uv_scale=uv_scale, uv_rot_deg=uv_rot_deg)


def build_stone_lantern(
    rb: RoomBuilder,
    m_stone: bpy.types.Material,
    m_glow: bpy.types.Material,
    cx: float,
    cy: float,
    z_base: float,
    scale: float = 1.0,
) -> None:
    """Weathered carved granite Kyoto Toro lantern with glowing warm amber flame core."""
    s = scale
    rb.cylinder("toro_b1", (cx, cy, z_base + 0.045 * s), 0.22 * s, 0.18 * s, 0.09 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_b2", (cx, cy, z_base + 0.12 * s), 0.16 * s, 0.11 * s, 0.07 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_shaft", (cx, cy, z_base + 0.37 * s), 0.074 * s, 0.062 * s, 0.44 * s, m_stone, segments=10, smooth=True)
    rb.cylinder("toro_plat", (cx, cy, z_base + 0.63 * s), 0.11 * s, 0.185 * s, 0.09 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_fire", (cx, cy, z_base + 0.78 * s), 0.088 * s, 0.088 * s, 0.20 * s, m_glow, segments=6, smooth=False)
    for k in range(6):
        ang = k * math.pi / 3.0
        rb.cylinder(
            f"toro_st_{k}",
            (cx + math.cos(ang) * 0.122 * s, cy + math.sin(ang) * 0.122 * s, z_base + 0.78 * s),
            0.018 * s, 0.018 * s, 0.22 * s, m_stone, segments=5, smooth=False,
        )
    rb.cylinder("toro_r1", (cx, cy, z_base + 0.93 * s), 0.29 * s, 0.20 * s, 0.09 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_r2", (cx, cy, z_base + 1.02 * s), 0.20 * s, 0.055 * s, 0.09 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_fin", (cx, cy, z_base + 1.10 * s), 0.048 * s, 0.012 * s, 0.08 * s, m_stone, segments=6, smooth=False)


def build_shoji_panel(
    rb: RoomBuilder,
    name: str,
    x_center: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    wood_mat: bpy.types.Material,
    washi_mat: bpy.types.Material,
    cols: int = 3,
    rows: int = 5,
    kick_h: float = 0.36,
) -> None:
    frame_t = 0.044
    stile_w = 0.054
    rb.box(f"{name}_s0", x_center - frame_t / 2, x_center + frame_t / 2, y0, y0 + stile_w, z0, z1, wood_mat, bevel=0.003)
    rb.box(f"{name}_s1", x_center - frame_t / 2, x_center + frame_t / 2, y1 - stile_w, y1, z0, z1, wood_mat, bevel=0.003)
    rb.box(f"{name}_top", x_center - frame_t / 2, x_center + frame_t / 2, y0 + stile_w, y1 - stile_w, z1 - 0.06, z1, wood_mat, bevel=0.003)
    rb.box(f"{name}_kick", x_center - frame_t / 2, x_center + frame_t / 2, y0 + stile_w, y1 - stile_w, z0, z0 + kick_h, wood_mat, bevel=0.003)

    iy0, iy1 = y0 + stile_w, y1 - stile_w
    iz0, iz1 = z0 + kick_h, z1 - 0.06
    rb.box(f"{name}_washi", x_center - 0.005, x_center + 0.005, iy0, iy1, iz0, iz1, washi_mat, uv_mode="PLANAR_YZ")

    mt, mw = 0.020, 0.016
    for c in range(1, cols):
        yc = iy0 + (iy1 - iy0) * (c / cols)
        rb.box(f"{name}_mv_{c}", x_center - mt / 2, x_center + mt / 2, yc - mw / 2, yc + mw / 2, iz0, iz1, wood_mat)
    for r in range(1, rows):
        zc = iz0 + (iz1 - iz0) * (r / rows)
        rb.box(f"{name}_mh_{r}", x_center - mt / 2, x_center + mt / 2, iy0, iy1, zc - mw / 2, zc + mw / 2, wood_mat)


def build_stray_wall_utilities(
    rb: RoomBuilder,
    m_metal: bpy.types.Material,
    m_wood: bpy.types.Material,
    x_wall: float,
    inward_sign: float,
    y_outlet: float,
    y_pipe: float,
) -> None:
    """Subtle lived-in Stray Japanese apartment conduit pipe, outlet plate & junction box on perimeter wall."""
    # Strictly hugs wall (protrudes <= 0.04m from wall face -> well outside X in [-2.02, +2.02]!)
    sx = inward_sign
    x_face = x_wall + sx * 0.008
    # Japanese 2-gang electrical outlet plate near baseboard
    rb.box(f"outlet_{y_outlet:.1f}", min(x_wall, x_face + sx * 0.012), max(x_wall, x_face + sx * 0.012), y_outlet - 0.042, y_outlet + 0.042, 0.24, 0.36, m_wood, bevel=0.003)
    rb.box(f"outlet_slot_{y_outlet:.1f}", min(x_face + sx * 0.010, x_face + sx * 0.016), max(x_face + sx * 0.010, x_face + sx * 0.016), y_outlet - 0.018, y_outlet + 0.018, 0.27, 0.33, m_metal)
    # Thin vertical dark-iron conduit pipe rising cleanly up wall corner + mounting clips
    rb.cylinder(f"conduit_v_{y_pipe:.1f}", (x_wall + sx * 0.022, y_pipe, 1.72), 0.013, 0.013, 3.25, m_metal, segments=8)
    for cz in (0.55, 1.45, 2.35, 3.05):
        rb.box(f"conduit_clip_{y_pipe:.1f}_{cz:.1f}", min(x_wall, x_wall + sx * 0.038), max(x_wall, x_wall + sx * 0.038), y_pipe - 0.024, y_pipe + 0.024, cz - 0.015, cz + 0.015, m_metal)


def build_pendant_washi_lamp(
    rb: RoomBuilder,
    m_wood: bpy.types.Material,
    m_washi_glow: bpy.types.Material,
    m_metal: bpy.types.Material,
    cx: float,
    cy: float,
    z_bottom: float = 2.48,
    z_ceil: float = CEILING_Z,
) -> None:
    """Warm hanging walnut-and-washi Japanese machiya pendant lamp (Akari/Andon style)."""
    h_shade = 0.34
    r_shade = 0.22
    z_top = z_bottom + h_shade
    # Braided suspension cord + ceiling canopy
    cord_len = max(0.10, z_ceil - z_top)
    rb.cylinder("pendant_cord", (cx, cy, z_top + cord_len * 0.5), 0.008, 0.008, cord_len, m_metal, segments=6)
    rb.cylinder("pendant_canopy", (cx, cy, z_ceil - 0.025), 0.065, 0.045, 0.05, m_wood, segments=10)
    # Walnut top & bottom rim rings + glowing warm cylindrical/hex washi diffuser
    rb.cylinder("pendant_shade", (cx, cy, z_bottom + h_shade * 0.5), r_shade * 0.92, r_shade * 0.82, h_shade, m_washi_glow, segments=12, smooth=True)
    rb.cylinder("pendant_top_rim", (cx, cy, z_top + 0.012), r_shade * 0.90, r_shade * 0.72, 0.032, m_wood, segments=12, smooth=False)
    rb.cylinder("pendant_bot_rim", (cx, cy, z_bottom - 0.008), r_shade * 0.98, r_shade * 0.95, 0.024, m_wood, segments=12, smooth=False)
    # 6 delicate vertical walnut ribs around shade
    for k in range(6):
        ang = (2.0 * math.pi * k) / 6.0
        px = cx + math.cos(ang) * (r_shade * 0.92)
        py = cy + math.sin(ang) * (r_shade * 0.92)
        rb.cylinder(f"pendant_rib_{k}", (px, py, z_bottom + h_shade * 0.5), 0.009, 0.008, h_shade + 0.02, m_wood, segments=5)


# ---------------------------------------------------------------------------
# ROOM 1: Kyoto Machiya Living (`room_living_room.glb`)
# ---------------------------------------------------------------------------
def build_room_living_room(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_living_room")

    # Curated <=15 materials -> <=15 draw calls!
    m_floor = mats.floor_planks("mat_cedar_floor", tint=(0.72, 0.54, 0.39), rough_min=0.36, rough_max=0.54)
    m_cedar = mats.timber("mat_cedar_dark", tint=(0.38, 0.27, 0.19), normal_strength=0.90)
    m_ceil = mats.ceiling_wood("mat_ceiling_cedar", tint=(0.32, 0.23, 0.17))
    m_plaster = mats.plaster("mat_plaster_wall", base_rgb=(0.68, 0.63, 0.54), seed=301)
    m_courtyard_wall = m_plaster
    m_heri = mats.solid("mat_heri_indigo", (0.09, 0.13, 0.20), roughness=0.84)
    m_washi = mats.shoji_washi("mat_shoji_washi", tint=(1.0, 0.92, 0.80), emission=0.28)
    m_noren = mats.noren()
    m_slate = mats.wet_slate("mat_wet_slate", moss_amount=0.34, tiles=3)
    m_bamboo = mats.bamboo_fence()
    m_iron = mats.solid("mat_dark_iron", (0.12, 0.11, 0.11), roughness=0.40, metallic=0.84)
    m_lamp_glow = mats.solid(
        "mat_warm_lamp", (1.0, 0.88, 0.62), roughness=0.45,
        emission_srgb=(1.0, 0.78, 0.40), emission_strength=2.8,
    )
    m_atlas = mats.props_atlas(roughness=0.68)

    # 1. Full-Bleed Z=0.0 Woven Tatami + Continuous Dark-Cedar Planks to Y=-4.20 (NO floating box!)
    build_tatami_with_extended_apron(rb, mats, m_floor, m_heri)

    # 2. Single-Sided Backface-Culled Timber Ceiling & Exposed Rafters at Z=3.35m!
    build_flat_timber_ceiling(rb, m_ceil)

    # 3. Back Wall (Y = +1.96..+2.14, Z = 0..3.50m) with Recessed Tokonoma & EXACT Memento Shelf!
    by0, by1 = WALL_BACK_Y, WALL_BACK_Y + WALL_THICK
    rb.box("back_L", WALL_LEFT_X - WALL_THICK, -0.84, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("back_R", 0.84, WALL_RIGHT_X + WALL_THICK, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("back_topC", -0.84, 0.84, by0, by1, 2.28, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    # Recessed Tokonoma alcove back panel (Y = +2.05..+2.18)
    rb.box("toko_back", -0.84, 0.84, by0 + 0.09, by1 + 0.04, 0.0, 2.28, m_courtyard_wall, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("toko_sill", -0.84, 0.84, by0 - 0.015, by0 + 0.10, 0.0, 0.085, m_cedar, bevel=0.005)
    rb.box("toko_ceil_lip", -0.84, 0.84, by0 - 0.01, by0 + 0.10, 2.22, 2.30, m_cedar, bevel=0.004)

    # Dark cedar hashira posts, baseboards, nageshi tie beam & ranma kumiko transom up to ceiling!
    rb.box("back_base_L", WALL_LEFT_X, -0.84, by0 - 0.032, by0 + 0.01, 0.0, 0.10, m_cedar, bevel=0.005)
    rb.box("back_base_R", 0.84, WALL_RIGHT_X, by0 - 0.032, by0 + 0.01, 0.0, 0.10, m_cedar, bevel=0.005)
    rb.box("back_nageshi", WALL_LEFT_X, WALL_RIGHT_X, by0 - 0.045, by0 + 0.03, 2.26, 2.36, m_cedar, bevel=0.006)
    rb.box("back_cornice", WALL_LEFT_X - 0.04, WALL_RIGHT_X + 0.04, by0 - 0.05, by0 + 0.02, CEILING_Z - 0.10, CEILING_Z, m_cedar, bevel=0.005)
    for px in (WALL_LEFT_X + 0.04, -0.84, 0.84, WALL_RIGHT_X - 0.04):
        rb.box(f"back_post_{px:+.2f}", px - 0.055, px + 0.055, by0 - 0.048, by0 + 0.04, 0.0, CEILING_Z, m_cedar, bevel=0.006)
    # Ranma transom lattice between Z=2.36 and Z=3.25
    for kx in (-1.48, -0.42, 0.0, 0.42, 1.48):
        rb.box(f"ranma_v_{kx:+.2f}", kx - 0.014, kx + 0.014, by0 - 0.026, by0 + 0.01, 2.36, CEILING_Z - 0.10, m_cedar)
    for kz in (2.66, 2.96):
        rb.box(f"ranma_h_{kz:.2f}", WALL_LEFT_X + 0.08, WALL_RIGHT_X - 0.08, by0 - 0.026, by0 + 0.01, kz - 0.014, kz + 0.014, m_cedar)

    # EXACT MEMENTO SHELF on back wall: X in [-0.62, +0.62] (actual [-0.66,+0.66]), Y = +1.82 (spans [1.70, 2.06]), TOP Z = 1.350!
    rb.box("memento_shelf", -0.66, 0.66, 1.70, by0 + 0.10, 1.295, 1.350, m_cedar, bevel=0.007, uv_scale=0.85)
    for bx in (-0.48, 0.48):
        rb.box(f"shelf_br_v_{bx:+.2f}", bx - 0.026, bx + 0.026, 1.88, by0 + 0.10, 1.12, 1.295, m_cedar, bevel=0.004)
        rb.box(f"shelf_br_a_{bx:+.2f}", bx - 0.022, bx + 0.022, 1.74, 1.90, 1.22, 1.295, m_cedar, bevel=0.004)

    # Small weathered stoneware ikebana vase resting on tokonoma sill (strictly Y > 1.94!)
    vase_prof = [(0.0, 0.0), (0.055, 0.0), (0.088, 0.12), (0.072, 0.22), (0.036, 0.28), (0.044, 0.31), (0.032, 0.31), (0.0, 0.25)]
    rb.lathe("toko_vase", vase_prof, (-0.54, 1.98), 0.085, m_atlas, segments=14, atlas_cell=5)

    # Authentic Kakejiku hanging scroll on right back bay (X in [1.14, 1.76])
    rb.box("kake_silk", 1.16, 1.74, by0 - 0.018, by0 - 0.005, 0.88, 2.04, m_atlas, atlas_cell=8)
    rb.box("kake_paper", 1.23, 1.67, by0 - 0.024, by0 - 0.015, 1.04, 1.88, m_atlas, atlas_cell=4)
    # Refined sumi-e misty pine branch + distant slate peak + vertical calligraphy & vermilion hanko seal
    bm_mtn = bmesh.new()
    mtn_pts = [(1.25, 1.12), (1.30, 1.18), (1.36, 1.24), (1.42, 1.21), (1.48, 1.31), (1.55, 1.25), (1.60, 1.19), (1.65, 1.12)]
    bm_mtn.faces.new([bm_mtn.verts.new((px, by0 - 0.027, pz)) for px, pz in mtn_pts])
    rb._finalize_bm(bm_mtn, "kake_mtn_far", m_atlas, atlas_cell=5, recalc_normals=False)
    rb.tube(
        "kake_pine_bough",
        [(1.24, by0 - 0.028, 1.66), (1.36, by0 - 0.028, 1.63), (1.49, by0 - 0.028, 1.56), (1.58, by0 - 0.028, 1.58)],
        [0.008, 0.006, 0.005, 0.003], m_atlas, segments=5, atlas_cell=9,
    )
    for k_i, (kx, kz, kh) in enumerate([(1.56, 1.74, 0.09), (1.56, 1.62, 0.07), (1.60, 1.72, 0.11)]):
        rb.box(f"kake_cal_{k_i}", kx - 0.008, kx + 0.008, by0 - 0.028, by0 - 0.024, kz - kh * 0.5, kz + kh * 0.5, m_atlas, atlas_cell=9)
    rb.box("kake_seal", 1.57, 1.605, by0 - 0.029, by0 - 0.022, 1.08, 1.115, m_atlas, atlas_cell=10)
    rb.cylinder("kake_rod_t", (1.45, by0 - 0.018, 2.05), 0.013, 0.013, 0.64, m_cedar, segments=8, rot_euler=(0.0, math.pi / 2, 0.0))
    rb.cylinder("kake_rod_b", (1.45, by0 - 0.018, 0.87), 0.017, 0.017, 0.66, m_cedar, segments=8, rot_euler=(0.0, math.pi / 2, 0.0))

    # Hanging Warm Washi-and-Walnut Pendant Lamp (high overhead Z=2.52..3.35 -> zero gameplay interference!)
    build_pendant_washi_lamp(rb, m_cedar, m_lamp_glow, m_iron, cx=0.0, cy=0.10, z_bottom=2.54)

    # 4. Left Wall (X = -2.14..-2.30, Y = -3.80..+2.14, Z = 0..3.50m) — Open Sliding Shoji onto Kyoto Garden!
    lx0, lx1 = WALL_LEFT_X - WALL_THICK, WALL_LEFT_X
    # Solid front-left & back-left piers extending to Y=-3.80
    rb.box("left_wall_front", lx0, lx1, WALL_FRONT_Y, -1.52, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("left_wall_back", lx0, lx1, 1.58, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("left_base_front", lx0 - 0.01, lx1 + 0.032, WALL_FRONT_Y, -1.52, 0.0, 0.10, m_cedar, bevel=0.005)
    rb.box("left_jamb_f", lx0 - 0.01, lx1 + 0.036, -1.56, -1.46, 0.0, WALL_HEIGHT, m_cedar, bevel=0.006)
    rb.box("left_jamb_b", lx0 - 0.01, lx1 + 0.036, 1.54, 1.64, 0.0, WALL_HEIGHT, m_cedar, bevel=0.006)
    rb.box("left_lintel", lx0 - 0.015, lx1 + 0.04, WALL_FRONT_Y, by1, 2.26, 2.36, m_cedar, bevel=0.006)
    rb.box("left_track", lx0, lx1, -1.52, 1.58, -0.04, 0.002, m_cedar)
    # Transom shoji above sliding opening (Z = 2.36..3.35)
    rb.box("left_tr_washi", lx0 + 0.072, lx0 + 0.088, -1.52, 1.58, 2.36, CEILING_Z, m_washi, uv_mode="PLANAR_YZ")
    for ty in np.linspace(-1.24, 1.30, 8):
        rb.box(f"left_tr_v_{ty:+.2f}", lx0 + 0.056, lx0 + 0.104, float(ty) - 0.012, float(ty) + 0.012, 2.36, CEILING_Z, m_cedar)
    for tz in (2.68, 3.00):
        rb.box(f"left_tr_h_{tz:.2f}", lx0 + 0.056, lx0 + 0.104, -1.52, 1.58, tz - 0.012, tz + 0.012, m_cedar)
    # Half-open sliding shoji panels (leaving wide atmospheric garden view Y in [-0.88, +0.62]!)
    build_shoji_panel(rb, "shoji_b", lx0 + 0.105, 0.62, 1.58, 0.003, 2.256, m_cedar, m_washi, cols=3, rows=5)
    build_shoji_panel(rb, "shoji_f", lx0 + 0.052, -1.52, -0.84, 0.003, 2.256, m_cedar, m_washi, cols=2, rows=5)

    # 5. Rich Moody Exterior Mossy Kyoto Garden Corridor behind Left Shoji (ZERO empty void!)
    rb.box("garden_engawa", -2.62, lx0, -3.40, 2.50, -0.06, -0.012, m_floor, bevel=0.004, uv_scale=0.65, uv_rot_deg=90.0)
    rb.box("garden_ground", -4.45, -2.60, -3.40, 2.65, -0.10, -0.032, m_slate, uv_scale=0.72)
    # Tall enclosed weathered courtyard compound wall & bamboo fence (X = -4.35, Y = +2.60, Z = 0..4.20m)
    rb.box("court_wall_L", -4.50, -4.32, -3.40, 2.75, -0.10, 4.30, m_courtyard_wall, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("court_wall_B", -4.50, lx0, 2.58, 2.76, -0.10, 4.30, m_courtyard_wall, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("court_wall_F", -4.50, lx0, -3.55, -3.38, -0.10, 4.30, m_courtyard_wall, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("court_bamboo_L", -4.30, -4.22, -3.20, 2.55, -0.04, 1.95, m_bamboo, uv_mode="PLANAR_YZ")
    rb.box("court_bamboo_B", -4.30, lx0, 2.48, 2.56, -0.04, 1.95, m_bamboo, uv_mode="PLANAR_XZ")
    rb.box("court_fence_capL", -4.33, -4.18, -3.20, 2.58, 1.94, 2.02, m_cedar, bevel=0.006)
    rb.box("court_fence_capB", -4.33, lx0, 2.44, 2.58, 1.94, 2.02, m_cedar, bevel=0.006)
    # Mossy boulders, stepping stones & glowing Kyoto Toro lantern positioned DEAD-CENTER along Play Camera shoji sightline!
    for idx, (sx, sy, rad) in enumerate([(-2.82, 0.85, 0.22), (-2.94, 0.25, 0.21), (-2.86, -0.45, 0.23)]):
        rb.cylinder(f"c_step_{idx}", (sx, sy, -0.015), rad, rad * 0.94, 0.045, m_slate, segments=9, smooth=False)
    rb.rock("c_rock_1", (-3.65, 1.85, 0.16), (0.38, 0.34, 0.26), m_slate, subdivisions=2, deform_seed=71, smooth=True)
    rb.rock("c_rock_2", (-3.35, 0.35, 0.11), (0.28, 0.32, 0.18), m_slate, subdivisions=2, deform_seed=83, smooth=True)
    build_stone_lantern(rb, m_slate, m_lamp_glow, cx=-3.12, cy=1.42, z_base=-0.032, scale=1.15)

    # Realistic weeping cherry boughs arching RIGHT into the open shoji courtyard view (ZERO marshmallow spheres!)
    build_realistic_sakura_tree(
        rb, mats,
        trunk_pts=[(-3.98, 2.15, -0.05), (-3.88, 1.98, 0.85), (-3.68, 1.76, 1.72), (-3.35, 1.48, 2.38)],
        trunk_radii=[0.13, 0.105, 0.082, 0.052],
        branches=[
            ([(-3.58, 1.68, 1.95), (-3.18, 1.25, 2.16), (-2.75, 0.82, 2.02), (-2.48, 0.35, 1.78)], [0.048, 0.034, 0.022, 0.014]),
            ([(-3.45, 1.56, 2.20), (-2.95, 1.68, 2.42), (-2.52, 1.42, 2.26)], [0.042, 0.028, 0.016]),
            ([(-3.72, 1.80, 1.65), (-3.45, 0.95, 1.78), (-3.05, 0.15, 1.62)], [0.038, 0.024, 0.014]),
        ],
        prefix="living_sakura",
        seed=108,
        blossoms_per_twig=9,
        leaves_per_twig=5,
        blossom_radius=0.062,
        bark_mat=m_cedar,
    )

    # 6. Right Wall (X = +2.14..+2.30, Y = -3.80..+2.14, Z = 0..3.50m) with Indigo Noren Doorway!
    rx0, rx1 = WALL_RIGHT_X, WALL_RIGHT_X + WALL_THICK
    door_y0, door_y1, door_h = 0.15, 1.45, 2.14
    rb.box("right_front", rx0, rx1, WALL_FRONT_Y, door_y0, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("right_back", rx0, rx1, door_y1, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("right_header", rx0, rx1, door_y0, door_y1, door_h, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)

    rb.box("right_base_f", rx0 - 0.032, rx1 + 0.01, WALL_FRONT_Y, door_y0, 0.0, 0.10, m_cedar, bevel=0.005)
    rb.box("right_base_b", rx0 - 0.032, rx1 + 0.01, door_y1, by0, 0.0, 0.10, m_cedar, bevel=0.005)
    rb.box("right_jamb_0", rx0 - 0.036, rx1 + 0.02, door_y0 - 0.05, door_y0 + 0.03, 0.0, door_h + 0.06, m_cedar, bevel=0.006)
    rb.box("right_jamb_1", rx0 - 0.036, rx1 + 0.02, door_y1 - 0.03, door_y1 + 0.05, 0.0, door_h + 0.06, m_cedar, bevel=0.006)
    rb.box("right_nageshi", rx0 - 0.044, rx1 + 0.02, WALL_FRONT_Y, by1, 2.26, 2.36, m_cedar, bevel=0.006)
    for py in (-2.40, -1.10):
        rb.box(f"right_post_{py:+.1f}", rx0 - 0.044, rx1 + 0.01, py - 0.05, py + 0.05, 0.0, CEILING_Z, m_cedar, bevel=0.006)

    # Deep recessed dim hallway behind the noren doorway
    rb.box("hall_floor", rx0, 3.20, door_y0 - 0.06, door_y1 + 0.06, -0.04, 0.000, m_floor, uv_scale=0.6)
    rb.box("hall_back", 3.10, 3.24, door_y0 - 0.08, door_y1 + 0.08, 0.0, door_h + 0.12, m_courtyard_wall, uv_mode="WALL_PATINA")
    rb.box("hall_s0", rx1, 3.24, door_y0 - 0.10, door_y0, 0.0, door_h + 0.12, m_cedar)
    rb.box("hall_s1", rx1, 3.24, door_y1, door_y1 + 0.10, 0.0, door_h + 0.12, m_cedar)
    rb.box("hall_ceil", rx1, 3.24, door_y0 - 0.10, door_y1 + 0.10, door_h + 0.06, door_h + 0.16, m_cedar)

    # Woven split Indigo Noren curtain with natural fabric wave drape
    rb.cylinder("noren_rod", (rx0 - 0.02, 0.5 * (door_y0 + door_y1), door_h - 0.05), 0.015, 0.015, (door_y1 - door_y0) + 0.12, m_cedar, segments=8, rot_euler=(math.pi / 2, 0.0, 0.0))
    mid_y = 0.5 * (door_y0 + door_y1)
    for p_idx, (py0, py1) in enumerate([(door_y0 + 0.045, mid_y - 0.022), (mid_y + 0.022, door_y1 - 0.045)]):
        bm = bmesh.new()
        ny, nz = 8, 8
        z_bot, z_top = 1.08, door_h - 0.06
        thick = 0.010
        fgrid, bgrid = [], []
        for iz in range(nz + 1):
            vz = iz / nz
            zz = z_bot + (z_top - z_bot) * vz
            frow, brow = [], []
            for iy in range(ny + 1):
                vy = iy / ny
                yy = py0 + (py1 - py0) * vy
                ripple = math.sin(vy * math.pi * 2.0 + p_idx * 1.2) * 0.016 * (1.0 - vz * 0.85) - (1.0 - vz) * 0.014
                xx = rx0 - 0.022 + ripple
                frow.append(bm.verts.new((xx - thick * 0.5, yy, zz)))
                brow.append(bm.verts.new((xx + thick * 0.5, yy, zz)))
            fgrid.append(frow)
            bgrid.append(brow)
        for iz in range(nz):
            for iy in range(ny):
                bm.faces.new((fgrid[iz][iy], fgrid[iz][iy + 1], fgrid[iz + 1][iy + 1], fgrid[iz + 1][iy]))
                bm.faces.new((bgrid[iz][iy + 1], bgrid[iz][iy], bgrid[iz + 1][iy], bgrid[iz + 1][iy + 1]))
        rb._finalize_bm(bm, f"noren_p_{p_idx}", m_noren, uv_mode="PLANAR_YZ", smooth=True)

    # Lived-in Stray apartment utility details (power outlet + conduit pipe on right wall, breaker box)
    build_stray_wall_utilities(rb, m_iron, m_cedar, rx0, -1.0, y_outlet=-0.52, y_pipe=-1.18)
    rb.box("breaker_box", rx0 - 0.055, rx0 + 0.005, -1.88, -1.58, 1.55, 1.88, m_iron, bevel=0.006)
    rb.box("wall_plaque", rx0 - 0.032, rx0 + 0.002, -0.82, -0.34, 1.48, 1.72, m_cedar, bevel=0.004)

    return rb


# ---------------------------------------------------------------------------
# ROOM 2: Sakura Garden Veranda (`room_sakura_garden.glb`)
# ---------------------------------------------------------------------------
def build_room_sakura_garden(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_sakura_garden")

    # Curated <=15 materials -> <=15 draw calls!
    m_engawa = mats.floor_planks("mat_engawa_cedar", tint=(0.62, 0.45, 0.32), rough_min=0.28, rough_max=0.46)
    m_yakisugi = mats.timber("mat_yakisugi", tint=(0.18, 0.15, 0.13), normal_strength=1.10)
    m_cedar = mats.timber("mat_cedar_dark", tint=(0.36, 0.24, 0.17), normal_strength=0.90)
    m_eaves = mats.ceiling_wood("mat_veranda_eaves", tint=(0.24, 0.17, 0.13))
    m_plaster = mats.plaster("mat_exterior_stucco", base_rgb=(0.56, 0.52, 0.45), seed=307)
    m_washi = mats.shoji_washi("mat_shoji_warm", tint=(1.0, 0.90, 0.74), emission=0.34)
    m_tatami = mats.tatami()
    m_heri = mats.solid("mat_heri_forest", (0.10, 0.18, 0.14), roughness=0.84)
    m_slate = mats.wet_slate("mat_mossy_stone", moss_amount=0.42, tiles=0)
    m_bamboo = mats.bamboo_fence()
    m_water = mats.pond_water()
    m_dusk_sky = mats.dusk_sky(emission=0.68)
    m_glow = mats.solid(
        "mat_lantern_flame", (1.0, 0.86, 0.56), roughness=0.40,
        emission_srgb=(1.0, 0.76, 0.34), emission_strength=3.2,
    )
    m_atlas = mats.props_atlas(roughness=0.38)

    # 1. Playable Veranda Deck (engawa) at Z=0.0 extending forward to Y=-4.20 (ZERO floating edge!)
    build_continuous_plank_floor(rb, FLOOR_X_MIN, 1.34, FLOOR_FRONT_Y, FLOOR_Y_MAX, m_engawa, uv_scale=0.58, uv_rot_deg=0.0)
    rb.box("engawa_shikii", 1.34, 1.40, FLOOR_FRONT_Y, FLOOR_Y_MAX, -0.04, 0.002, m_cedar, bevel=0.003)
    # Interior tatami margin along right engawa strip (X in [1.40, +2.14])
    for idx, (ty0, ty1) in enumerate([(FLOOR_FRONT_Y, -1.90), (-1.90, 0.0), (0.0, FLOOR_Y_MAX)]):
        rb.box(f"g_tatami_{idx}", 1.436, WALL_RIGHT_X - 0.036, ty0 + 0.004, ty1 - 0.004, -0.04, 0.000, m_tatami, bevel=0.002, uv_scale=0.88, uv_rot_deg=90.0)
        rb.box(f"g_heriL_{idx}", 1.402, 1.436, ty0 + 0.004, ty1 - 0.004, -0.04, -0.001, m_heri)
        rb.box(f"g_heriR_{idx}", WALL_RIGHT_X - 0.036, WALL_RIGHT_X, ty0 + 0.004, ty1 - 0.004, -0.04, -0.001, m_heri)
    # Deep veranda fascia apron beams dipping down into the koi pond
    rb.box("deck_apron_L", FLOOR_X_MIN - 0.05, FLOOR_X_MIN + 0.01, FLOOR_FRONT_Y, FLOOR_Y_MAX + 0.05, -0.26, -0.002, m_yakisugi, bevel=0.005)
    rb.box("deck_apron_B", FLOOR_X_MIN - 0.05, WALL_RIGHT_X, FLOOR_Y_MAX, FLOOR_Y_MAX + 0.055, -0.26, -0.002, m_yakisugi, bevel=0.005)
    # Timber veranda support posts dipping into water edge
    for py in (-2.60, -0.90, 0.80, 1.90):
        rb.box(f"deck_leg_L_{py:+.1f}", FLOOR_X_MIN - 0.08, FLOOR_X_MIN + 0.04, py - 0.05, py + 0.05, -0.28, -0.01, m_yakisugi)

    # 2. Glossy Dark-Teal Koi Pond Basin (strictly outside playable deck: X < -2.12 and Y > +1.94!)
    rb.box("pond_bed_L", -4.70, FLOOR_X_MIN, FLOOR_FRONT_Y, 3.85, -0.28, -0.22, m_slate, uv_scale=0.55)
    rb.box("pond_bed_B", FLOOR_X_MIN, 0.75, FLOOR_Y_MAX, 3.85, -0.28, -0.22, m_slate, uv_scale=0.55)
    # Glossy dark-teal reflective water surface (roughness 0.045!)
    rb.box("pond_water_L", -4.65, FLOOR_X_MIN - 0.03, FLOOR_FRONT_Y, 3.80, -0.055, -0.042, m_water, uv_scale=0.45)
    rb.box("pond_water_B", FLOOR_X_MIN - 0.03, 0.72, FLOOR_Y_MAX + 0.03, 3.80, -0.055, -0.042, m_water, uv_scale=0.45)
    # Mossy back-right garden earth path (X in [0.68, +2.40], Y in [1.94, 3.85])
    rb.box("garden_bank_R", 0.68, 2.50, FLOOR_Y_MAX + 0.03, 3.85, -0.24, -0.015, m_slate, uv_scale=0.60)
    rb.box("garden_bank_farL", -4.90, -4.45, FLOOR_FRONT_Y, 3.95, -0.24, 0.02, m_slate, uv_scale=0.60)

    # Weathered mossy Kyoto granite boulders lining the pond edge
    rng = np.random.default_rng(303)
    boulder_specs = [
        (-4.25, -2.20, 0.42, 0.36, 0.24), (-4.32, -1.10, 0.48, 0.42, 0.28),
        (-4.28, 0.15, 0.46, 0.44, 0.30), (-4.22, 1.35, 0.50, 0.46, 0.32),
        (-4.10, 2.55, 0.55, 0.48, 0.36), (-3.55, 3.45, 0.52, 0.42, 0.34),
        (-2.50, 3.55, 0.48, 0.38, 0.28), (-1.45, 3.55, 0.50, 0.40, 0.30),
        (-0.40, 3.52, 0.46, 0.38, 0.26), (0.58, 3.25, 0.38, 0.36, 0.24),
        (0.68, 2.40, 0.32, 0.34, 0.18), (-2.24, 1.80, 0.20, 0.24, 0.14),
        (-2.26, 0.30, 0.18, 0.22, 0.12), (-1.10, 2.02, 0.26, 0.18, 0.13),
        (-2.85, -1.75, 0.34, 0.28, 0.18), (-3.60, -2.75, 0.40, 0.32, 0.22),
    ]
    for idx, (rx, ry, sx, sy, sz) in enumerate(boulder_specs):
        rb.rock(
            f"pond_boulder_{idx}", (rx, ry, -0.06 + sz * 0.35), (sx, sy, sz),
            m_slate, subdivisions=2, deform_seed=400 + idx * 17,
            rot_euler=(0.0, 0.0, float(rng.uniform(0, math.pi))), smooth=True,
        )

    # Realistic multi-layered flat notched lily pads + delicate pointed lotus petals!
    m_foliage = mats.solid("mat_foliage_dark", (0.16, 0.29, 0.15), roughness=0.32)
    bm_lilies = bmesh.new()
    lily_specs = [
        (-2.95, 0.55, 0.21, 0.4), (-3.28, 0.22, 0.16, 1.8), (-2.80, -0.55, 0.19, 2.5),
        (-2.75, 1.85, 0.22, 0.9), (-1.65, 2.68, 0.23, 1.3), (-1.30, 2.45, 0.16, 3.1),
        (-0.28, 2.75, 0.20, 2.1), (-3.45, 1.45, 0.18, 0.2),
    ]
    for lx, ly, rad, ang in lily_specs:
        segs = 14
        # Slightly cupped 2-ring flat pad with V-notch
        c_v = bm_lilies.verts.new((lx, ly, -0.036))
        mid_ring, out_ring = [], []
        for s in range(segs):
            a = ang + 0.30 + (2.0 * math.pi - 0.48) * (s / (segs - 1))
            mid_ring.append(bm_lilies.verts.new((lx + math.cos(a) * rad * 0.62, ly + math.sin(a) * rad * 0.62, -0.037)))
            out_ring.append(bm_lilies.verts.new((lx + math.cos(a) * rad, ly + math.sin(a) * rad, -0.032)))
        for s in range(segs - 1):
            bm_lilies.faces.new((c_v, mid_ring[s], mid_ring[s + 1]))
            bm_lilies.faces.new((mid_ring[s], out_ring[s], out_ring[s + 1], mid_ring[s + 1]))
    rb._finalize_bm(bm_lilies, "lily_pads", m_foliage, uv_mode="BOX", uv_scale=2.0, smooth=False, recalc_normals=False)

    # Sleek Organic Koi Fish silhouettes gliding just below glossy water surface!
    koi_specs = [
        ((-2.92, -0.15, -0.072), 0.72, 1.25, 12, 13),
        ((-3.15, 1.20, -0.074), -0.55, 1.15, 13, 12),
        ((-0.88, 2.65, -0.070), 0.18, 1.28, 12, 13),
        ((-2.05, 2.75, -0.072), 2.60, 1.12, 14, 13),
    ]
    for idx, (pos, yaw, sc, c_body, c_fin) in enumerate(koi_specs):
        kx, ky, kz = pos
        cy, sy = math.cos(yaw), math.sin(yaw)

        def _kp(lx: float, ly: float, lz: float) -> tuple[float, float, float]:
            return (kx + (lx * cy - ly * sy) * sc, ky + (lx * sy + ly * cy) * sc, kz + lz * sc)

        pts = [_kp(0.16, 0.0, 0.0), _kp(0.08, 0.016, 0.003), _kp(-0.02, 0.008, 0.002), _kp(-0.11, -0.018, 0.0), _kp(-0.18, -0.036, 0.0)]
        rads = [0.016 * sc, 0.036 * sc, 0.030 * sc, 0.015 * sc, 0.005 * sc]
        rb.tube(f"koi_body_{idx}", pts, rads, m_atlas, segments=8, atlas_cell=c_body)
        # Sleek thin fanned caudal & pectoral fin blades (actual fin quads, NOT spheres!)
        bm_f = bmesh.new()
        t0 = bm_f.verts.new(_kp(-0.16, -0.030, 0.0))
        t1 = bm_f.verts.new(_kp(-0.26, -0.068, 0.006))
        t2 = bm_f.verts.new(_kp(-0.23, -0.044, 0.0))
        t3 = bm_f.verts.new(_kp(-0.25, -0.014, 0.006))
        bm_f.faces.new((t0, t1, t2))
        bm_f.faces.new((t0, t2, t3))
        for side_f in (-1.0, 1.0):
            f0 = bm_f.verts.new(_kp(0.06, side_f * 0.028, -0.004))
            f1 = bm_f.verts.new(_kp(0.01, side_f * 0.072, -0.008))
            f2 = bm_f.verts.new(_kp(-0.02, side_f * 0.045, -0.005))
            bm_f.faces.new((f0, f1, f2) if side_f > 0 else (f0, f2, f1))
        rb._finalize_bm(bm_f, f"koi_fins_{idx}", m_atlas, atlas_cell=c_fin, recalc_normals=False)

    # 3. Authentic Charred-Cedar (Yakisugi) & Aged Bamboo Courtyard Enclosure + Tall Compound Wall (ZERO void!)
    rb.box("fence_bamboo_B", -4.60, 2.35, 3.68, 3.76, -0.05, 1.85, m_bamboo, uv_mode="PLANAR_XZ")
    rb.box("fence_yaki_B_low", -4.60, 2.35, 3.62, 3.70, -0.10, 0.55, m_yakisugi, uv_scale=0.65)
    rb.box("fence_cap_B", -4.64, 2.38, 3.60, 3.80, 1.84, 1.94, m_yakisugi, bevel=0.008)
    for bpx in (-4.45, -3.20, -1.95, -0.70, 0.55, 1.80):
        rb.box(f"fence_post_B_{bpx:+.1f}", bpx - 0.05, bpx + 0.05, 3.60, 3.78, -0.10, 2.02, m_yakisugi, bevel=0.006)
    rb.box("fence_bamboo_L", -4.64, -4.56, FLOOR_FRONT_Y, 3.75, -0.05, 1.85, m_bamboo, uv_mode="PLANAR_YZ")
    rb.box("fence_cap_L", -4.68, -4.50, FLOOR_FRONT_Y, 3.78, 1.84, 1.94, m_yakisugi, bevel=0.008)
    # Taller weathered Kyoto compound plaster wall + dark kawara coping behind bamboo fence (closes horizon!)
    rb.box("compound_wall_B", -4.85, 2.60, 3.88, 4.10, -0.10, 2.42, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.40)
    rb.box("compound_wall_L", -4.88, -4.68, FLOOR_FRONT_Y, 4.10, -0.10, 2.42, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.40)
    rb.box("compound_coping_B", -4.92, 2.66, 3.70, 4.26, 2.40, 2.54, m_yakisugi, bevel=0.018)
    rb.box("compound_coping_L", -5.02, -4.52, FLOOR_FRONT_Y, 4.26, 2.40, 2.54, m_yakisugi, bevel=0.018)
    # Moody twilight sky enclosure high above courtyard walls so ZERO empty void ever bleeds in!
    rb.box("sky_backdrop_B", -5.40, 3.20, 4.35, 4.45, 2.10, 6.20, m_dusk_sky, uv_mode="PLANAR_XZ")
    rb.box("sky_backdrop_L", -5.35, -5.25, -4.20, 4.45, 2.10, 6.20, m_dusk_sky, uv_mode="PLANAR_YZ")

    # Weathered Vermilion-Cedar Garden Torii Gate on Back-Right Stone Path (Y = +3.10)
    tx0, tx1, ty_c = 0.92, 1.88, 3.05
    rb.cylinder("torii_col_L", (tx0, ty_c, 0.95), 0.062, 0.052, 1.96, m_atlas, segments=10, atlas_cell=10)
    rb.cylinder("torii_col_R", (tx1, ty_c, 0.95), 0.062, 0.052, 1.96, m_atlas, segments=10, atlas_cell=10)
    rb.cylinder("torii_bL", (tx0, ty_c, 0.12), 0.078, 0.066, 0.28, m_yakisugi, segments=10)
    rb.cylinder("torii_bR", (tx1, ty_c, 0.12), 0.078, 0.066, 0.28, m_yakisugi, segments=10)
    rb.box("torii_nuki", tx0 - 0.20, tx1 + 0.20, ty_c - 0.036, ty_c + 0.036, 1.56, 1.66, m_atlas, bevel=0.005, atlas_cell=10)
    rb.box("torii_kasagi", tx0 - 0.30, tx1 + 0.30, ty_c - 0.070, ty_c + 0.070, 1.88, 2.00, m_atlas, bevel=0.008, atlas_cell=10)
    rb.box("torii_cap", tx0 - 0.33, tx1 + 0.33, ty_c - 0.080, ty_c + 0.080, 1.99, 2.07, m_yakisugi, bevel=0.007)
    rb.box("torii_gaku", 1.33, 1.47, ty_c - 0.044, ty_c + 0.044, 1.65, 1.89, m_yakisugi)
    for idx, (sx, sy) in enumerate([(1.38, 2.25), (1.42, 2.68), (1.40, 3.15)]):
        rb.cylinder(f"g_step_{idx}", (sx, sy, 0.005), 0.20, 0.18, 0.042, m_slate, segments=9, smooth=False)

    # 4. Weathered Stone Toro Lantern beside Koi Pond with Glowing Warm Flame Core!
    build_stone_lantern(rb, m_slate, m_glow, cx=-3.18, cy=2.72, z_base=-0.04, scale=1.18)

    # 5. Graceful Weeping Cherry Boughs (gnarled dark bark + crisp fine blossom petals & leaves!)
    build_realistic_sakura_tree(
        rb, mats,
        trunk_pts=[(-3.92, 3.18, -0.05), (-3.80, 3.05, 0.85), (-3.55, 2.86, 1.72), (-3.10, 2.65, 2.48), (-2.30, 2.52, 2.95)],
        trunk_radii=[0.17, 0.145, 0.115, 0.085, 0.052],
        branches=[
            ([(-3.42, 2.80, 1.95), (-3.15, 1.95, 2.42), (-2.85, 1.05, 2.55), (-2.62, 0.20, 2.38)], [0.068, 0.048, 0.032, 0.018]),
            ([(-3.00, 2.62, 2.52), (-2.05, 2.68, 2.92), (-1.05, 2.62, 2.95), (-0.20, 2.48, 2.75)], [0.062, 0.044, 0.028, 0.016]),
            ([(-3.35, 2.78, 2.20), (-2.65, 2.35, 2.66), (-1.90, 1.88, 2.68)], [0.052, 0.036, 0.020]),
            ([(-3.65, 2.95, 1.65), (-3.80, 2.15, 2.10), (-3.70, 1.30, 2.18)], [0.050, 0.034, 0.018]),
        ],
        prefix="garden_sakura_L",
        seed=212,
        blossoms_per_twig=7,
        leaves_per_twig=4,
        blossom_radius=0.068,
        bark_mat=m_yakisugi,
    )
    # Secondary cherry bough peeking gracefully over right Torii gate
    build_realistic_sakura_tree(
        rb, mats,
        trunk_pts=[(2.05, 3.45, -0.05), (1.98, 3.38, 1.05), (1.82, 3.28, 2.05), (1.35, 3.12, 2.75)],
        trunk_radii=[0.11, 0.092, 0.070, 0.042],
        branches=[
            ([(1.78, 3.24, 2.18), (1.15, 3.05, 2.68), (0.42, 2.95, 2.78)], [0.048, 0.032, 0.018]),
            ([(1.85, 3.25, 2.05), (1.88, 2.65, 2.55), (1.72, 2.15, 2.60)], [0.044, 0.028, 0.016]),
        ],
        prefix="garden_sakura_R",
        seed=254,
        blossoms_per_twig=7,
        leaves_per_twig=4,
        blossom_radius=0.064,
        bark_mat=m_yakisugi,
    )

    # 6. Right-Side Traditional Machiya Veranda Wall (X = +2.14..+2.30, Y = -3.80..+2.15, Z = 0..3.50m)
    rx0, rx1 = WALL_RIGHT_X, WALL_RIGHT_X + WALL_THICK
    rb.box("house_wall_R", rx0, rx1, WALL_FRONT_Y, 2.18, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("house_yaki_R", rx0 - 0.024, rx0 + 0.01, WALL_FRONT_Y, 2.15, 0.0, 0.96, m_yakisugi, bevel=0.004, uv_scale=0.60, uv_rot_deg=90.0)
    rb.box("house_rail_R", rx0 - 0.04, rx1 + 0.02, WALL_FRONT_Y, 2.18, 2.26, 2.36, m_cedar, bevel=0.006)
    for py in (-3.20, -1.55, 0.10, 1.98):
        rb.box(f"house_post_R_{py:+.1f}", rx0 - 0.045, rx1 + 0.02, py - 0.055, py + 0.055, 0.0, WALL_HEIGHT, m_cedar, bevel=0.006)
    # Warm glowing shoji windows along right machiya facade!
    for w_i, (wy0, wy1) in enumerate([(-1.35, -0.08), (0.28, 1.72)]):
        rb.box(f"v_shoji_fr_{w_i}", rx0 - 0.044, rx0 + 0.01, wy0, wy1, 0.96, 2.26, m_cedar, bevel=0.005)
        rb.box(f"v_shoji_pp_{w_i}", rx0 - 0.048, rx0 - 0.036, wy0 + 0.05, wy1 - 0.05, 1.01, 2.21, m_washi, uv_mode="PLANAR_YZ")
        for c in range(1, 4):
            yc = wy0 + 0.05 + (wy1 - wy0 - 0.10) * (c / 4.0)
            rb.box(f"v_shoji_mv_{w_i}_{c}", rx0 - 0.054, rx0 - 0.032, yc - 0.011, yc + 0.011, 1.01, 2.21, m_cedar)
        for r in range(1, 4):
            zc = 1.01 + 1.20 * (r / 4.0)
            rb.box(f"v_shoji_mh_{w_i}_{r}", rx0 - 0.054, rx0 - 0.032, wy0 + 0.05, wy1 - 0.05, zc - 0.011, zc + 0.011, m_cedar)

    # 7. Dark Timber Veranda Eaves Overhead (Z=3.35m, backface-culled from above!) + Hanging Eave Lantern
    build_flat_timber_ceiling(rb, m_eaves, x0=-1.65, x1=WALL_RIGHT_X + 0.18, y0=CEILING_FRONT_Y, y1=2.05, z_ceil=CEILING_Z, rafter_spacing=0.88)
    # Veranda corner eave post at front-left/back-left edge of eave (strictly outside X in [-2.02,+2.02], Y in [-1.82,+1.82]!)
    rb.box("veranda_eave_fascia", -1.72, -1.60, CEILING_FRONT_Y, 2.08, CEILING_Z - 0.16, CEILING_Z, m_eaves)
    # Warm glowing veranda hanging lantern under right eave
    lx_e, ly_e = 1.55, 0.95
    rb.cylinder("eave_l_cord", (lx_e, ly_e, 2.98), 0.008, 0.008, 0.72, m_yakisugi, segments=6)
    rb.cylinder("eave_l_top", (lx_e, ly_e, 2.62), 0.14, 0.04, 0.07, m_yakisugi, segments=6, smooth=False)
    rb.cylinder("eave_l_core", (lx_e, ly_e, 2.46), 0.088, 0.095, 0.25, m_glow, segments=8, smooth=True)
    rb.cylinder("eave_l_bot", (lx_e, ly_e, 2.32), 0.055, 0.098, 0.04, m_yakisugi, segments=6, smooth=False)

    return rb


# ---------------------------------------------------------------------------
# ROOM 3: Tea Kitchen (`room_tea_kitchen.glb`)
# ---------------------------------------------------------------------------
def build_room_tea_kitchen(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_tea_kitchen")

    # Curated <=14 materials -> <=14 draw calls!
    m_floor = mats.floor_planks("mat_kitchen_floor", tint=(0.56, 0.40, 0.28), rough_min=0.34, rough_max=0.52)
    m_cedar = mats.timber("mat_cedar_dark", tint=(0.35, 0.24, 0.17), normal_strength=0.92)
    m_wainscot = mats.timber("mat_cedar_wainscot", tint=(0.48, 0.34, 0.23), normal_strength=0.95)
    m_ceil = mats.ceiling_wood("mat_ceiling_cedar", tint=(0.24, 0.17, 0.13))
    m_plaster = mats.plaster("mat_kitchen_plaster", base_rgb=(0.64, 0.59, 0.50), seed=311)
    m_tile = mats.kitchen_tile()
    m_slate = mats.wet_slate("mat_slate_counter", moss_amount=0.0, tiles=0)
    m_washi = mats.shoji_washi("mat_frosted_glass", tint=(0.86, 0.90, 0.94), emission=0.22)
    m_copper = mats.solid("mat_aged_copper", (0.78, 0.38, 0.19), roughness=0.24, metallic=0.90)
    m_iron = mats.solid("mat_cast_iron", (0.11, 0.11, 0.12), roughness=0.38, metallic=0.86)
    m_bulb = mats.solid(
        "mat_pendant_glow", (1.0, 0.86, 0.55), roughness=0.25,
        emission_srgb=(1.0, 0.74, 0.32), emission_strength=3.6,
    )
    m_foliage = mats.solid("mat_dusk_foliage", (0.14, 0.24, 0.13), roughness=0.56)
    m_dusk = mats.dusk_sky(emission=0.58)
    m_atlas = mats.props_atlas(roughness=0.32)

    # Recessed back wall at Y = +2.30 so full 46cm-deep kitchen counter sits strictly at Y in [+1.84, +2.30] -> playable floor 100% open!
    k_back_y0 = 2.30
    k_back_y1 = k_back_y0 + WALL_THICK

    # 1. Continuous Aged Cedar Floorboards at Z=0.0 to Y=-4.20!
    build_continuous_plank_floor(rb, WALL_LEFT_X - 0.04, WALL_RIGHT_X + 0.04, FLOOR_FRONT_Y, k_back_y0 + 0.04, m_floor, uv_scale=0.58, uv_rot_deg=90.0)

    # 2. Single-Sided Backface-Culled Timber Ceiling + Exposed Rafters at Z=3.35m!
    build_flat_timber_ceiling(rb, m_ceil, y0=CEILING_FRONT_Y, y1=k_back_y1)

    # 3. Back Wall Built Cleanly Around Frosted Wooden Window (X in [-1.82, -0.76], Z in [1.38, 2.50])
    wx0, wx1, wz0, wz1 = -1.82, -0.76, 1.38, 2.50
    rb.box("kb_L", WALL_LEFT_X - WALL_THICK, wx0, k_back_y0, k_back_y1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("kb_wbot", wx0, wx1, k_back_y0, k_back_y1, 0.0, wz0, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("kb_wtop", wx0, wx1, k_back_y0, k_back_y1, wz1, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("kb_R", wx1, WALL_RIGHT_X + WALL_THICK, k_back_y0, k_back_y1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)

    # Glazed Stoneware Ceramic Tile Backsplash with Recessed Grout Normal Map!
    rb.box("k_backsplash", WALL_LEFT_X + 0.02, WALL_RIGHT_X - 0.02, k_back_y0 - 0.024, k_back_y0 + 0.008, 0.88, 1.54, m_tile, uv_mode="BOX", uv_scale=0.95)
    rb.box("k_tile_trim", WALL_LEFT_X, WALL_RIGHT_X, k_back_y0 - 0.036, k_back_y0 + 0.01, 1.53, 1.58, m_cedar, bevel=0.005)
    rb.box("k_wain_L", WALL_LEFT_X + 0.02, -0.62, k_back_y0 - 0.028, k_back_y0 + 0.01, 0.08, 0.88, m_wainscot, uv_scale=0.65, uv_rot_deg=90.0)
    rb.box("k_curb_L", WALL_LEFT_X, -0.62, k_back_y0 - 0.04, k_back_y0 + 0.01, 0.0, 0.09, m_slate, bevel=0.006)
    for px in (WALL_LEFT_X + 0.04, -0.64, WALL_RIGHT_X - 0.04):
        rb.box(f"k_post_{px:+.2f}", px - 0.055, px + 0.055, k_back_y0 - 0.05, k_back_y0 + 0.03, 0.0, CEILING_Z, m_cedar, bevel=0.006)
    rb.box("k_back_rail", WALL_LEFT_X, WALL_RIGHT_X, k_back_y0 - 0.045, k_back_y0 + 0.02, 2.58, 2.68, m_cedar, bevel=0.006)

    # 4. Frosted Wooden Kitchen Window Looking Into Misty Dusk Courtyard Foliage (ZERO void!)
    rb.box("kwin_sill", wx0 - 0.06, wx1 + 0.06, k_back_y0 - 0.07, k_back_y1 + 0.04, wz0 - 0.045, wz0 + 0.02, m_cedar, bevel=0.006)
    rb.box("kwin_head", wx0 - 0.06, wx1 + 0.06, k_back_y0 - 0.05, k_back_y1 + 0.04, wz1 - 0.02, wz1 + 0.045, m_cedar, bevel=0.006)
    rb.box("kwin_jL", wx0 - 0.045, wx0 + 0.025, k_back_y0 - 0.05, k_back_y1 + 0.04, wz0, wz1, m_cedar, bevel=0.005)
    rb.box("kwin_jR", wx1 - 0.025, wx1 + 0.045, k_back_y0 - 0.05, k_back_y1 + 0.04, wz0, wz1, m_cedar, bevel=0.005)
    # Left half frosted sliding sash + right half open onto misty bamboo dusk!
    sash_mid = -1.26
    rb.box("kwin_sash_st", sash_mid - 0.028, sash_mid + 0.004, k_back_y0 + 0.04, k_back_y0 + 0.08, wz0 + 0.02, wz1 - 0.02, m_cedar)
    rb.box("kwin_frosted", wx0 + 0.025, sash_mid - 0.025, k_back_y0 + 0.055, k_back_y0 + 0.064, wz0 + 0.02, wz1 - 0.02, m_washi, uv_mode="PLANAR_XZ")
    for vx in (-1.62, -1.44):
        rb.box(f"kwin_mv_{vx:.2f}", vx - 0.010, vx + 0.010, k_back_y0 + 0.044, k_back_y0 + 0.076, wz0 + 0.02, wz1 - 0.02, m_cedar)
    for vz in (1.66, 1.94, 2.22):
        rb.box(f"kwin_mh_{vz:.2f}", wx0 + 0.025, sash_mid, k_back_y0 + 0.044, k_back_y0 + 0.076, vz - 0.010, vz + 0.010, m_cedar)
    # Deep dusk courtyard shadow box outside window
    rb.box("kwin_ext_sky", wx0 - 0.35, wx1 + 0.35, k_back_y1 + 0.58, k_back_y1 + 0.64, wz0 - 0.35, wz1 + 0.45, m_dusk, uv_mode="PLANAR_XZ")
    rb.box("kwin_ext_top", wx0 - 0.35, wx1 + 0.35, k_back_y1, k_back_y1 + 0.64, wz1 + 0.38, wz1 + 0.46, m_cedar)
    rb.box("kwin_ext_bot", wx0 - 0.35, wx1 + 0.35, k_back_y1, k_back_y1 + 0.64, wz0 - 0.42, wz0 - 0.34, m_cedar)
    rb.box("kwin_ext_L", wx0 - 0.40, wx0 - 0.34, k_back_y1, k_back_y1 + 0.64, wz0 - 0.40, wz1 + 0.46, m_cedar)
    rb.box("kwin_ext_R", wx1 + 0.34, wx1 + 0.40, k_back_y1, k_back_y1 + 0.64, wz0 - 0.40, wz1 + 0.46, m_cedar)
    build_realistic_bamboo_grove(
        rb,
        [
            ([(-1.08, k_back_y1 + 0.24, wz0 - 0.15), (-1.03, k_back_y1 + 0.24, 1.85), (-0.96, k_back_y1 + 0.26, wz1 + 0.15)], 0.020),
            ([(-0.88, k_back_y1 + 0.34, wz0 - 0.15), (-0.92, k_back_y1 + 0.34, 1.92), (-0.98, k_back_y1 + 0.34, wz1 + 0.15)], 0.018),
        ],
        m_foliage, m_foliage, prefix="kwin_bamboo", seed=341, leaves_per_node=6, leaf_len=0.22,
    )

    # 5. Dark Slate Hearth Counter (strictly Y in [+1.84, +2.30] -> playable floor Y <= 1.82 clear!)
    cx0, cx1 = -0.60, 2.04
    cy0, cy1 = 1.84, k_back_y0 + 0.01
    rb.box("hearth_kick", cx0 + 0.04, cx1 - 0.02, cy0 + 0.05, cy1, 0.0, 0.09, m_iron)
    rb.box("hearth_body", cx0, cx1, cy0 + 0.02, cy1, 0.09, 0.84, m_wainscot, bevel=0.004, uv_scale=0.70, uv_rot_deg=90.0)
    for d_i in range(4):
        dx0 = cx0 + 0.06 + d_i * 0.63
        dx1 = dx0 + 0.56
        rb.box(f"cab_door_{d_i}", dx0, dx1, cy0 + 0.004, cy0 + 0.024, 0.13, 0.78, m_cedar, bevel=0.004)
        rb.box(f"cab_pull_{d_i}", 0.5 * (dx0 + dx1) - 0.055, 0.5 * (dx0 + dx1) + 0.055, cy0 - 0.014, cy0 + 0.006, 0.65, 0.675, m_iron, bevel=0.002)
    # Thick wet dark Kyoto slate countertop slab!
    rb.box("hearth_slate_top", cx0 - 0.03, cx1 + 0.03, cy0 - 0.02, cy1 + 0.01, 0.84, 0.905, m_slate, bevel=0.008, uv_scale=0.65)
    kz = 0.905

    # Cast-iron hearth brazier + gleaming Copper Kettle (`yakan`) + Cast-iron `tetsubin`!
    kx, ky = -0.18, 2.05
    rb.cylinder("hearth_trivet", (kx, ky, kz + 0.022), 0.145, 0.155, 0.044, m_iron, segments=16)
    rb.cylinder("hearth_ember", (kx, ky, kz + 0.042), 0.088, 0.088, 0.008, m_bulb, segments=12)
    ks = 1.15
    kettle_prof = [
        (0.0, 0.0), (0.095 * ks, 0.0), (0.120 * ks, 0.045 * ks), (0.116 * ks, 0.106 * ks),
        (0.082 * ks, 0.152 * ks), (0.058 * ks, 0.166 * ks), (0.064 * ks, 0.176 * ks),
        (0.045 * ks, 0.194 * ks), (0.0, 0.206 * ks),
    ]
    rb.lathe("copper_kettle", kettle_prof, (kx, ky), kz + 0.044, m_copper, segments=18)
    rb.cylinder("kettle_knob", (kx, ky, kz + 0.044 + 0.218 * ks), 0.018 * ks, 0.014 * ks, 0.024 * ks, m_cedar, segments=10)
    rb.tube(
        "kettle_spout",
        [(kx + 0.096 * ks, ky, kz + 0.044 + 0.100 * ks), (kx + 0.148 * ks, ky, kz + 0.044 + 0.138 * ks), (kx + 0.175 * ks, ky, kz + 0.044 + 0.192 * ks)],
        [0.022 * ks, 0.016 * ks, 0.012 * ks], m_copper, segments=8,
    )
    rb.tube(
        "kettle_handle",
        [(kx - 0.092 * ks, ky, kz + 0.044 + 0.145 * ks), (kx - 0.082 * ks, ky, kz + 0.044 + 0.258 * ks),
         (kx, ky, kz + 0.044 + 0.296 * ks), (kx + 0.082 * ks, ky, kz + 0.044 + 0.258 * ks), (kx + 0.092 * ks, ky, kz + 0.044 + 0.145 * ks)],
        [0.010 * ks] * 5, m_iron, segments=6,
    )

    # Authentic Cast-Iron Tetsubin Teapot beside the copper kettle!
    tx, ty = 0.28, 2.04
    tetsubin_prof = [
        (0.0, 0.0), (0.072, 0.0), (0.104, 0.042), (0.102, 0.096),
        (0.068, 0.128), (0.052, 0.138), (0.040, 0.154), (0.0, 0.162),
    ]
    rb.lathe("tetsubin_body", tetsubin_prof, (tx, ty), kz, m_iron, segments=16)
    rb.tube("tetsubin_spout", [(tx + 0.084, ty, kz + 0.072), (tx + 0.132, ty, kz + 0.098), (tx + 0.152, ty, kz + 0.136)], [0.017, 0.012, 0.009], m_iron, segments=7)
    rb.tube("tetsubin_handle", [(tx - 0.078, ty, kz + 0.112), (tx - 0.068, ty, kz + 0.205), (tx, ty, kz + 0.232), (tx + 0.068, ty, kz + 0.205), (tx + 0.078, ty, kz + 0.112)], [0.008] * 5, m_iron, segments=6)

    # Glazed Ceramic Mugs, Matcha Bowls & Spice Jars on Counter + 2 Timber Shelves!
    def _add_mug(name: str, mx: float, my: float, mz: float, cell: int, sc: float = 1.0) -> None:
        prof = [(0.0, 0.0), (0.036 * sc, 0.0), (0.044 * sc, 0.035 * sc), (0.048 * sc, 0.092 * sc), (0.042 * sc, 0.092 * sc), (0.036 * sc, 0.018 * sc), (0.0, 0.016 * sc)]
        rb.lathe(name, prof, (mx, my), mz, m_atlas, segments=12, atlas_cell=cell)

    def _add_jar(name: str, jx: float, jy: float, jz: float, rad: float, h: float, cell: int) -> None:
        rb.cylinder(f"{name}_b", (jx, jy, jz + h * 0.5), rad, rad * 0.96, h, m_atlas, segments=12, atlas_cell=cell)
        rb.cylinder(f"{name}_l", (jx, jy, jz + h + 0.014), rad * 1.04, rad * 0.94, 0.028, m_cedar, segments=12)

    _add_mug("mug_c1", 0.62, 2.02, kz, 6, 1.15)
    _add_mug("mug_c2", 0.78, 2.04, kz, 5, 1.05)
    _add_mug("mug_c3", 0.94, 2.01, kz, 7, 1.10)
    _add_jar("jar_c1", 1.24, 2.06, kz, 0.062, 0.18, 4)
    _add_jar("jar_c2", 1.44, 2.06, kz, 0.058, 0.16, 6)
    _add_jar("jar_c3", 1.64, 2.06, kz, 0.060, 0.20, 7)
    _add_jar("jar_c4", 1.84, 2.06, kz, 0.056, 0.15, 5)

    for s_i, sz in enumerate([1.74, 2.24]):
        rb.box(f"k_shelf_{s_i}", 0.56, 1.98, 2.02, k_back_y0 + 0.01, sz - 0.038, sz, m_cedar, bevel=0.005)
        for bx in (0.72, 1.82):
            rb.box(f"k_sbr_{s_i}_{bx:.1f}", bx - 0.020, bx + 0.020, 2.08, k_back_y0 + 0.01, sz - 0.14, sz - 0.038, m_iron)
    for j_i, (jx, sz, cell) in enumerate([
        (0.76, 1.74, 4), (0.94, 1.74, 6), (1.14, 1.74, 7), (1.36, 1.74, 5), (1.58, 1.74, 3), (1.78, 1.74, 6),
        (0.80, 2.24, 5), (1.02, 2.24, 4), (1.26, 2.24, 7), (1.50, 2.24, 6), (1.74, 2.24, 3),
    ]):
        if j_i % 3 == 0:
            _add_mug(f"sh_mug_{j_i}", jx, 2.15, sz, cell, 1.05)
        else:
            _add_jar(f"sh_jar_{j_i}", jx, 2.15, sz, 0.052, 0.14 + (j_i % 3) * 0.025, cell)

    # Hanging iron utensil rail with copper pan & ladle
    rb.cylinder("utensil_rail", (-0.06, k_back_y0 - 0.05, 1.82), 0.010, 0.010, 0.90, m_iron, segments=8, rot_euler=(0.0, math.pi / 2, 0.0))
    rb.cylinder("pan_handle", (-0.30, k_back_y0 - 0.055, 1.72), 0.009, 0.009, 0.20, m_iron, segments=6)
    rb.cylinder("pan_body", (-0.30, k_back_y0 - 0.055, 1.52), 0.108, 0.098, 0.042, m_copper, segments=16, rot_euler=(math.pi / 2, 0.0, 0.0))
    rb.cylinder("ladle_h", (0.08, k_back_y0 - 0.055, 1.66), 0.010, 0.012, 0.32, m_cedar, segments=6)
    rb.cylinder("ladle_b", (0.08, k_back_y0 - 0.062, 1.49), 0.046, 0.036, 0.042, m_copper, segments=12, rot_euler=(math.pi / 2, 0.0, 0.0))

    # 6. Two Warm Hanging Brass/Enamel Izakaya Pendant Lamps above the Counter!
    for p_i, px in enumerate([-0.15, 1.12]):
        py_l = 1.92
        rb.cylinder(f"kp_cord_{p_i}", (px, py_l, 2.96), 0.007, 0.007, 0.78, m_iron, segments=6)
        rb.cylinder(f"kp_shade_{p_i}", (px, py_l, 2.52), 0.185, 0.052, 0.13, m_iron, segments=14, smooth=True)
        rb.cylinder(f"kp_rim_{p_i}", (px, py_l, 2.46), 0.188, 0.184, 0.014, m_copper, segments=14)
        rb.cylinder(f"kp_bulb_{p_i}", (px, py_l, 2.44), 0.042, 0.032, 0.075, m_bulb, segments=10, smooth=True)

    # 7. Full-Height Left & Right Walls extending forward to Y=-3.80 with Vertical Wainscoting + Stray Pipes!
    for side, wx_in, wx_out, sign in [("L", WALL_LEFT_X, WALL_LEFT_X - WALL_THICK, 1.0), ("R", WALL_RIGHT_X, WALL_RIGHT_X + WALL_THICK, -1.0)]:
        lo, hi = min(wx_in, wx_out), max(wx_in, wx_out)
        rb.box(f"kwall_{side}", lo, hi, WALL_FRONT_Y, k_back_y1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
        w_a, w_b = min(wx_in, wx_in + sign * 0.028), max(wx_in, wx_in + sign * 0.028)
        rb.box(f"kwain_{side}", w_a, w_b, WALL_FRONT_Y, k_back_y0, 0.08, 0.94, m_wainscot, uv_scale=0.65, uv_rot_deg=90.0)
        rb.box(f"kbase_{side}", min(wx_in - sign * 0.01, wx_in + sign * 0.038), max(wx_in - sign * 0.01, wx_in + sign * 0.038), WALL_FRONT_Y, k_back_y0, 0.0, 0.09, m_cedar, bevel=0.004)
        rb.box(f"kchair_{side}", min(wx_in, wx_in + sign * 0.044), max(wx_in, wx_in + sign * 0.044), WALL_FRONT_Y, k_back_y0, 0.93, 0.98, m_cedar, bevel=0.005)
        rb.box(f"krail_{side}", min(wx_in, wx_in + sign * 0.044), max(wx_in, wx_in + sign * 0.044), WALL_FRONT_Y, k_back_y0, 2.58, 2.68, m_cedar, bevel=0.006)
        for py in (-2.60, -1.00, 0.65):
            rb.box(f"kpost_{side}_{py:+.1f}", min(wx_in, wx_in + sign * 0.046), max(wx_in, wx_in + sign * 0.046), py - 0.05, py + 0.05, 0.0, CEILING_Z, m_cedar, bevel=0.006)

    # Copper water pipe & vintage wooden Kyoto tea menu board with calligraphy strokes on right wall (|X| > 2.05)
    build_stray_wall_utilities(rb, m_copper, m_cedar, WALL_RIGHT_X, -1.0, y_outlet=-0.35, y_pipe=0.82)
    rb.box("izakaya_menu", WALL_RIGHT_X - 0.036, WALL_RIGHT_X, -0.15, 0.45, 1.38, 2.02, m_cedar, bevel=0.005)
    rb.box("izakaya_menu_in", WALL_RIGHT_X - 0.041, WALL_RIGHT_X - 0.030, -0.09, 0.39, 1.44, 1.96, m_atlas, atlas_cell=4)
    for m_i, (my, mz0, mz1) in enumerate([(0.28, 1.56, 1.88), (0.16, 1.54, 1.86), (0.04, 1.60, 1.88)]):
        rb.box(f"menu_txt_{m_i}", WALL_RIGHT_X - 0.045, WALL_RIGHT_X - 0.039, my - 0.012, my + 0.012, mz0, mz1, m_atlas, atlas_cell=9)
    rb.box("menu_seal", WALL_RIGHT_X - 0.045, WALL_RIGHT_X - 0.039, -0.04, 0.00, 1.48, 1.52, m_atlas, atlas_cell=10)

    return rb


# ---------------------------------------------------------------------------
# ROOM 4: Attic Loft (`room_attic_loft.glb`) — Stray Clementine Studio!
# ---------------------------------------------------------------------------
def build_room_attic_loft(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_attic_loft")

    # Curated <=13 materials -> <=13 draw calls!
    m_floor = mats.floor_planks("mat_walnut_floor", tint=(0.74, 0.54, 0.36), rough_min=0.35, rough_max=0.54)
    m_cedar = mats.timber("mat_attic_beam", tint=(0.40, 0.28, 0.19), normal_strength=0.90)
    m_wain = mats.timber("mat_attic_wainscot", tint=(0.54, 0.39, 0.27), normal_strength=0.90)
    m_roof_cull = mats.ceiling_wood("mat_attic_roof_cull", tint=(0.48, 0.34, 0.24))
    m_plaster = mats.plaster("mat_attic_plaster", base_rgb=(0.64, 0.58, 0.49), seed=317)
    m_iron = mats.solid("mat_industrial_iron", (0.13, 0.13, 0.14), roughness=0.44, metallic=0.84)
    m_lamp_glow = mats.solid(
        "mat_desk_lamp_glow", (1.0, 0.86, 0.54), roughness=0.32,
        emission_srgb=(1.0, 0.76, 0.32), emission_strength=3.2,
    )
    m_dusk = mats.dusk_sky(emission=0.82)
    m_vine = mats.solid("mat_ivy_leaf", (0.16, 0.32, 0.15), roughness=0.50)
    m_atlas = mats.props_atlas(roughness=0.62)

    # Recessed back wall at Y = +2.26 so built-in perimeter bookcase sits strictly at Y in [+1.84, +2.26] -> playable floor clear!
    by0 = 2.26
    by1 = by0 + WALL_THICK

    # 1. Warm Honey-Walnut Floorboards at Z=0.0 extending forward to Y=-4.20!
    build_continuous_plank_floor(rb, WALL_LEFT_X - 0.04, WALL_RIGHT_X + 0.04, FLOOR_FRONT_Y, by0 + 0.04, m_floor, uv_scale=0.56, uv_rot_deg=0.0)

    # 2. Pitched A-Frame Attic Geometry (Knee walls Z=1.72m -> Ridge Peak Z=3.70m!)
    eave_x = WALL_RIGHT_X + 0.06  # 2.20m
    eave_z = 1.72
    peak_z = 3.70

    def roof_z(x: float) -> float:
        return peak_z - (peak_z - eave_z) * (abs(x) / eave_x)

    def _extrude_xz_poly(pname: str, pts_xz: list[tuple[float, float]], y_a: float, y_b: float, mat: bpy.types.Material) -> None:
        bm = bmesh.new()
        vf = [bm.verts.new((px, y_a, pz)) for px, pz in pts_xz]
        vb = [bm.verts.new((px, y_b, pz)) for px, pz in pts_xz]
        bm.faces.new(vf)
        bm.faces.new(list(reversed(vb)))
        n = len(pts_xz)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((vf[i], vb[i], vb[j], vf[j]))
        rb._finalize_bm(bm, pname, mat, uv_mode="WALL_PATINA", uv_scale=0.45)

    # Back gable wall partitioned cleanly around Gable Window (X in [+0.56, +1.36], Z in [1.56, 2.26])
    gwx0, gwx1, gwz0, gwz1 = 0.56, 1.36, 1.56, 2.26
    _extrude_xz_poly("gable_L", [(-eave_x, 0.0), (gwx0, 0.0), (gwx0, roof_z(gwx0)), (0.0, peak_z), (-eave_x, eave_z)], by0, by1, m_plaster)
    rb.box("gable_wbot", gwx0, gwx1, by0, by1, 0.0, gwz0, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    _extrude_xz_poly("gable_wtop", [(gwx0, gwz1), (gwx1, gwz1), (gwx1, roof_z(gwx1)), (gwx0, roof_z(gwx0))], by0, by1, m_plaster)
    _extrude_xz_poly("gable_R", [(gwx1, 0.0), (eave_x, 0.0), (eave_x, eave_z), (gwx1, roof_z(gwx1))], by0, by1, m_plaster)

    # Back wall timber framing & wainscoting
    rb.box("loft_wain_R", 0.36, WALL_RIGHT_X, by0 - 0.026, by0 + 0.01, 0.08, 1.06, m_wain, uv_scale=0.65, uv_rot_deg=90.0)
    rb.box("loft_base_R", 0.36, WALL_RIGHT_X, by0 - 0.036, by0 + 0.01, 0.0, 0.09, m_cedar, bevel=0.004)
    rb.box("loft_chair_B", WALL_LEFT_X, WALL_RIGHT_X, by0 - 0.042, by0 + 0.01, 1.05, 1.11, m_cedar, bevel=0.005)
    rb.box("loft_post_mid", 0.30, 0.41, by0 - 0.052, by0 + 0.02, 0.0, roof_z(0.36) - 0.06, m_cedar, bevel=0.006)
    rb.box("loft_post_L", WALL_LEFT_X - 0.04, WALL_LEFT_X + 0.06, by0 - 0.05, by0 + 0.02, 0.0, eave_z + 0.06, m_cedar, bevel=0.006)
    rb.box("loft_post_R", WALL_RIGHT_X - 0.06, WALL_RIGHT_X + 0.04, by0 - 0.05, by0 + 0.02, 0.0, eave_z + 0.06, m_cedar, bevel=0.006)

    # 3. Exposed Timber Knee-Walls on BOTH Left & Right Sides Extending to Y=-3.80!
    for side, wx_in, wx_out, sign in [("L", WALL_LEFT_X, WALL_LEFT_X - WALL_THICK, 1.0), ("R", WALL_RIGHT_X, WALL_RIGHT_X + WALL_THICK, -1.0)]:
        lo, hi = min(wx_in, wx_out), max(wx_in, wx_out)
        rb.box(f"knee_{side}", lo, hi, WALL_FRONT_Y, by1, 0.0, eave_z, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
        rb.box(f"kwain_{side}", min(wx_in, wx_in + sign * 0.026), max(wx_in, wx_in + sign * 0.026), WALL_FRONT_Y, by0, 0.08, 1.06, m_wain, uv_scale=0.65, uv_rot_deg=90.0)
        rb.box(f"kbase_{side}", min(wx_in, wx_in + sign * 0.036), max(wx_in, wx_in + sign * 0.036), WALL_FRONT_Y, by0, 0.0, 0.09, m_cedar, bevel=0.004)
        rb.box(f"keave_{side}", min(wx_in - sign * 0.02, wx_in + sign * 0.05), max(wx_in - sign * 0.02, wx_in + sign * 0.05), WALL_FRONT_Y, by1, eave_z - 0.07, eave_z + 0.05, m_cedar, bevel=0.006)
        for py in (-2.70, -1.35, 0.0, 1.25):
            rb.box(f"kpost_{side}_{py:+.1f}", min(wx_in, wx_in + sign * 0.045), max(wx_in, wx_in + sign * 0.045), py - 0.05, py + 0.05, 0.0, eave_z, m_cedar, bevel=0.006)

    # 4. Pitched Single-Sided Backface-Culled Attic Roof + Large Sloped Industrial-Wood Skylight!
    # Left slope basis: (-eave_x, eave_z) -> (0.0, peak_z), inward normal points (+X, -Z) (downward!)
    lp0, lp1 = Vector((-eave_x, 0.0, eave_z)), Vector((0.0, 0.0, peak_z))
    l_len = (lp1 - lp0).length
    l_dir = (lp1 - lp0).normalized()
    l_nrm = Vector((l_dir.z, 0.0, -l_dir.x)).normalized()  # inward/downward (-Z component!)

    # Right slope basis: (+eave_x, eave_z) -> (0.0, peak_z), inward normal MUST point (-X, -Z) (downward!)
    # Note: r_dir.x is negative (-0.74), so +r_dir.x gives negative Z (-0.74)!
    rp0, rp1 = Vector((eave_x, 0.0, eave_z)), Vector((0.0, 0.0, peak_z))
    r_dir = (rp1 - rp0).normalized()
    r_nrm = Vector((-r_dir.z, 0.0, r_dir.x)).normalized()
    assert r_nrm.z < -0.5, f"Right pitched roof normal must point downward (-Z), got {r_nrm}"

    def _inward_slope_panel(name: str, p0: Vector, sdir: Vector, snrm: Vector, s0: float, s1: float, y0: float, y1: float, mat: bpy.types.Material, flip_wind: bool = False) -> None:
        q0 = p0 + sdir * s0 + Vector((0.0, y0, 0.0))
        q1 = p0 + sdir * s1 + Vector((0.0, y0, 0.0))
        q2 = p0 + sdir * s1 + Vector((0.0, y1, 0.0))
        q3 = p0 + sdir * s0 + Vector((0.0, y1, 0.0))
        # Ensure normal aligns with snrm (strictly downward -Z!)
        cand_n = (q1 - q0).cross(q3 - q0)
        pts = (q0, q1, q2, q3) if cand_n.dot(snrm) > 0 else (q0, q3, q2, q1)
        rb.single_sided_quad(name, tuple(tuple(p) for p in pts), mat, uv_mode="BOX", uv_scale=0.52)

    def _open_slope_rafter(name: str, p0: Vector, sdir: Vector, snrm: Vector, s0: float, s1: float, y0: float, y1: float, depth: float, mat: bpy.types.Material) -> None:
        """Exposed pitched rafter open on its outer roof side (normal +Z) so Build Mode sees straight down!"""
        bm = bmesh.new()
        # Outer edge at n=0, inner bottom edge at n=depth (along snrm, pointing into room!)
        o0 = bm.verts.new(p0 + sdir * s0 + Vector((0.0, y0, 0.0)))
        o1 = bm.verts.new(p0 + sdir * s1 + Vector((0.0, y0, 0.0)))
        o2 = bm.verts.new(p0 + sdir * s1 + Vector((0.0, y1, 0.0)))
        o3 = bm.verts.new(p0 + sdir * s0 + Vector((0.0, y1, 0.0)))
        i0 = bm.verts.new(p0 + sdir * s0 + Vector((0.0, y0, 0.0)) + snrm * depth)
        i1 = bm.verts.new(p0 + sdir * s1 + Vector((0.0, y0, 0.0)) + snrm * depth)
        i2 = bm.verts.new(p0 + sdir * s1 + Vector((0.0, y1, 0.0)) + snrm * depth)
        i3 = bm.verts.new(p0 + sdir * s0 + Vector((0.0, y1, 0.0)) + snrm * depth)
        # Inner (downward-facing) face + Y-side faces (omit outer upward face!)
        for quad, target_n in [
            ((i0, i1, i2, i3), snrm),
            ((o0, o1, i1, i0), Vector((0.0, -1.0, 0.0))),
            ((o2, o3, i3, i2), Vector((0.0, 1.0, 0.0))),
        ]:
            n_est = (quad[1].co - quad[0].co).cross(quad[3].co - quad[0].co)
            bm.faces.new(quad if n_est.dot(target_n) > 0 else (quad[0], quad[3], quad[2], quad[1]))
        for f in bm.faces:
            f.normal_update()
        rb._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=0.62, recalc_normals=False)

    # Left roof partitioned around LARGE Sloped Skylight (Y in [-1.15, +1.45], s in [0.32, 2.15])!
    sky_y0, sky_y1 = -1.15, 1.45
    sky_s0, sky_s1 = 0.32, 2.15
    _inward_slope_panel("roof_L_front", lp0, l_dir, l_nrm, 0.0, l_len, CEILING_FRONT_Y, sky_y0, m_roof_cull)
    _inward_slope_panel("roof_L_back", lp0, l_dir, l_nrm, 0.0, l_len, sky_y1, by1, m_roof_cull)
    _inward_slope_panel("roof_L_low", lp0, l_dir, l_nrm, 0.0, sky_s0, sky_y0, sky_y1, m_roof_cull)
    _inward_slope_panel("roof_L_high", lp0, l_dir, l_nrm, sky_s1, l_len, sky_y0, sky_y1, m_roof_cull)
    # Right pitched attic ceiling (single-sided backface-culled from above!)
    _inward_slope_panel("roof_R_full", rp0, r_dir, r_nrm, 0.0, l_len, CEILING_FRONT_Y, by1, m_roof_cull)

    # Exposed pitched dark-cedar rafters, ridge beam & horizontal collar tie beams!
    for r_i, ry in enumerate([-3.85, -2.70, -1.18, 0.15, 1.48, 2.16]):
        _open_slope_rafter(f"rafter_L_{r_i}", lp0, l_dir, l_nrm, 0.0, l_len, ry - 0.052, ry + 0.052, 0.13, m_roof_cull)
        _open_slope_rafter(f"rafter_R_{r_i}", rp0, r_dir, r_nrm, 0.0, l_len, ry - 0.052, ry + 0.052, 0.13, m_roof_cull)
    rb.open_top_rafter("ridge_beam", -0.07, 0.07, CEILING_FRONT_Y, by1, peak_z - 0.17, peak_z, m_roof_cull)
    for cy_t in (-1.18, 0.15, 1.48, 2.16):
        rb.open_top_rafter(f"collar_{cy_t:+.1f}", -1.25, 1.25, cy_t - 0.052, cy_t + 0.052, 2.66, 2.78, m_roof_cull)

    # Industrial-Wood & Dark-Iron Skylight Mullions + Glowing Golden-Dusk Sky Panel outside!
    _open_slope_rafter("sky_fr_y0", lp0, l_dir, l_nrm, sky_s0, sky_s1, sky_y0 - 0.03, sky_y0 + 0.04, 0.10, m_iron)
    _open_slope_rafter("sky_fr_y1", lp0, l_dir, l_nrm, sky_s0, sky_s1, sky_y1 - 0.04, sky_y1 + 0.03, 0.10, m_iron)
    for my in (-0.28, 0.58):
        _open_slope_rafter(f"sky_mv_{my:+.1f}", lp0, l_dir, l_nrm, sky_s0, sky_s1, my - 0.018, my + 0.018, 0.06, m_iron)
    # Transverse industrial iron mullion bars across skylight
    for ms in (sky_s0, 0.5 * (sky_s0 + sky_s1), sky_s1):
        _open_slope_rafter(f"sky_mh_{ms:.2f}", lp0, l_dir, l_nrm, ms - 0.022, ms + 0.022, sky_y0, sky_y1, 0.06, m_iron)
    # Glowing dusk sky panel tucked cleanly behind skylight (single-sided inward so Build Mode sees right through!)
    sky_back_p0 = lp0 - l_nrm * 0.12
    _inward_slope_panel("skylight_sky", sky_back_p0, l_dir, l_nrm, sky_s0 - 0.04, sky_s1 + 0.04, sky_y0 - 0.04, sky_y1 + 0.04, m_dusk)
    mats._mats["mat_dusk_sky"].use_backface_culling = True

    # 5. Back Gable Window + Terracotta Pot with Realistic Heart-Leaf Trailing Ivy Vine!
    rb.box("gw_sill", gwx0 - 0.08, gwx1 + 0.08, by0 - 0.14, by1 + 0.04, gwz0 - 0.05, gwz0 + 0.02, m_cedar, bevel=0.006)
    rb.box("gw_head", gwx0 - 0.06, gwx1 + 0.06, by0 - 0.05, by1 + 0.04, gwz1 - 0.02, gwz1 + 0.05, m_cedar, bevel=0.005)
    rb.box("gw_jL", gwx0 - 0.05, gwx0 + 0.02, by0 - 0.05, by1 + 0.04, gwz0, gwz1, m_cedar, bevel=0.005)
    rb.box("gw_jR", gwx1 - 0.02, gwx1 + 0.05, by0 - 0.05, by1 + 0.04, gwz0, gwz1, m_cedar, bevel=0.005)
    rb.box("gw_mv", 0.5 * (gwx0 + gwx1) - 0.014, 0.5 * (gwx0 + gwx1) + 0.014, by0 + 0.03, by0 + 0.06, gwz0, gwz1, m_iron)
    rb.box("gw_mh", gwx0, gwx1, by0 + 0.03, by0 + 0.06, 0.5 * (gwz0 + gwz1) - 0.014, 0.5 * (gwz0 + gwz1) + 0.014, m_iron)
    rb.box("gw_sky", gwx0, gwx1, by1 + 0.02, by1 + 0.05, gwz0, gwz1, m_dusk, uv_mode="PLANAR_XZ")

    # Terracotta pot + realistic hanging leaf-blade ivy trails (ZERO spheres!)
    px_v, py_v, pz_v = 1.16, by0 - 0.075, gwz0 + 0.02
    pot_prof = [(0.0, 0.0), (0.048, 0.0), (0.070, 0.12), (0.076, 0.14), (0.062, 0.14), (0.052, 0.11), (0.0, 0.11)]
    rb.lathe("ivy_pot", pot_prof, (px_v, py_v), pz_v, m_atlas, segments=12, atlas_cell=7)
    rng_v = np.random.default_rng(454)
    bm_ivy = bmesh.new()
    vine_paths = [
        [(px_v - 0.03, py_v - 0.04, pz_v + 0.12), (px_v - 0.08, py_v - 0.05, pz_v - 0.12), (px_v - 0.03, py_v - 0.04, pz_v - 0.42), (px_v - 0.09, py_v - 0.03, pz_v - 0.68)],
        [(px_v + 0.02, py_v - 0.05, pz_v + 0.12), (px_v + 0.07, py_v - 0.05, pz_v - 0.16), (px_v + 0.02, py_v - 0.04, pz_v - 0.46), (px_v + 0.06, py_v - 0.03, pz_v - 0.74)],
        [(px_v + 0.06, py_v - 0.03, pz_v + 0.12), (px_v + 0.14, py_v - 0.04, pz_v - 0.10), (px_v + 0.11, py_v - 0.03, pz_v - 0.36)],
    ]
    for v_i, vpts in enumerate(vine_paths):
        rb.tube(f"ivy_stem_{v_i}", vpts, [0.006] * len(vpts), m_vine, segments=4)
        for s_i in range(len(vpts) - 1):
            p0, p1 = Vector(vpts[s_i]), Vector(vpts[s_i + 1])
            for frac in (0.25, 0.58, 0.90):
                lp = p0.lerp(p1, frac)
                for side_l in (-1.0, 1.0):
                    _add_leaf_blade_to_bm(
                        bm_ivy, lp, Vector((side_l * 0.75, -0.55, -0.35)),
                        length=0.088 * float(rng_v.uniform(0.8, 1.2)),
                        width=0.058 * float(rng_v.uniform(0.8, 1.2)),
                        droop=0.35, roll_rad=float(rng_v.uniform(-0.4, 0.4)),
                    )
    # Crown foliage blades spilling out of terracotta pot
    for k in range(10):
        a = (2.0 * math.pi * k) / 10.0
        _add_leaf_blade_to_bm(bm_ivy, Vector((px_v, py_v, pz_v + 0.12)), Vector((math.cos(a), math.sin(a), 0.35)), length=0.10, width=0.062, droop=0.55)
    rb._finalize_bm(bm_ivy, "ivy_leaves", m_vine, uv_mode="BOX", uv_scale=4.0, recalc_normals=False)

    # 6. Built-In Perimeter Wall Bookcase (strictly Y in [+1.84, +2.26] -> playable floor clear!) + Warm Ceramic Desk Lamp!
    cbx0, cbx1 = -1.78, 0.30
    cby0, cby1 = 1.84, by0 + 0.01
    cbz1 = 1.12
    rb.box("bc_top", cbx0 - 0.03, cbx1 + 0.03, cby0 - 0.02, cby1, cbz1 - 0.045, cbz1 + 0.01, m_cedar, bevel=0.007)
    rb.box("bc_bot", cbx0, cbx1, cby0, cby1, 0.0, 0.09, m_cedar, bevel=0.004)
    rb.box("bc_mid", cbx0 + 0.03, cbx1 - 0.03, cby0 + 0.01, cby1, 0.56, 0.60, m_wain, bevel=0.004)
    for dx in (cbx0, cbx0 + 0.68, cbx0 + 1.36, cbx1 - 0.04):
        rb.box(f"bc_div_{dx:+.2f}", dx, dx + 0.04, cby0, cby1, 0.08, cbz1 - 0.04, m_cedar, bevel=0.004)
    rb.box("bc_back", cbx0 + 0.02, cbx1 - 0.02, cby1 - 0.025, cby1, 0.08, cbz1 - 0.03, m_wain)

    # Realistic muted leather/linen stacked books (1 single draw call via props_atlas!)
    book_cells = [0, 1, 2, 3, 4, 11, 15, 5]
    rng_b = np.random.default_rng(505)
    for bay_i, bx_start in enumerate([cbx0 + 0.07, cbx0 + 0.75, cbx0 + 1.43]):
        # Upper shelf row
        if bay_i == 1:
            # Horizontal stack + cassette/journal box
            cur_z = 0.60
            for k in range(5):
                rb.box(f"abk_h_{k}", bx_start + 0.02, bx_start + 0.34 - k * 0.014, cby0 + 0.05, cby1 - 0.04, cur_z, cur_z + 0.046, m_atlas, bevel=0.003, atlas_cell=book_cells[(k + 2) % len(book_cells)])
                cur_z += 0.048
        else:
            cx_b = bx_start
            for k in range(9):
                bw = float(rng_b.uniform(0.036, 0.056))
                bh = float(rng_b.uniform(0.25, 0.36))
                if cx_b + bw > bx_start + 0.56:
                    break
                tilt = 0.14 if (k == 8) else 0.0
                rb.box(f"abk_u_{bay_i}_{k}", cx_b, cx_b + bw, cby0 + 0.05, cby1 - 0.04, 0.60, 0.60 + bh, m_atlas, bevel=0.003, rot_euler=(0.0, tilt, 0.0) if tilt else None, atlas_cell=book_cells[(bay_i * 5 + k) % len(book_cells)])
                cx_b += bw + 0.006
        # Lower shelf row
        cx_b = bx_start
        for k in range(8):
            bw = float(rng_b.uniform(0.042, 0.064))
            bh = float(rng_b.uniform(0.28, 0.38))
            if cx_b + bw > bx_start + 0.56:
                break
            rb.box(f"abk_l_{bay_i}_{k}", cx_b, cx_b + bw, cby0 + 0.05, cby1 - 0.04, 0.09, 0.09 + bh, m_atlas, bevel=0.003, atlas_cell=book_cells[(bay_i * 3 + k + 4) % len(book_cells)])
            cx_b += bw + 0.007

    # Warm Ceramic & Linen Studio Desk Lamp on top of bookcase!
    dlx, dly, dlz = -0.18, 2.02, cbz1 + 0.01
    lamp_base_prof = [(0.0, 0.0), (0.062, 0.0), (0.088, 0.085), (0.072, 0.165), (0.032, 0.215), (0.022, 0.245), (0.0, 0.245)]
    rb.lathe("desk_lamp_base", lamp_base_prof, (dlx, dly), dlz, m_atlas, segments=14, atlas_cell=6)
    rb.cylinder("desk_lamp_shade", (dlx, dly, dlz + 0.34), 0.155, 0.115, 0.21, m_lamp_glow, segments=14, smooth=True)
    rb.cylinder("desk_lamp_rim", (dlx, dly, dlz + 0.445), 0.118, 0.114, 0.014, m_iron, segments=14)
    # Book stack on left end of bookcase top
    rb.box("top_bk1", -1.52, -1.16, 1.92, 2.16, cbz1 + 0.01, cbz1 + 0.062, m_atlas, bevel=0.003, atlas_cell=1)
    rb.box("top_bk2", -1.48, -1.20, 1.93, 2.15, cbz1 + 0.063, cbz1 + 0.108, m_atlas, bevel=0.003, atlas_cell=0)

    # Caged industrial pendant lamp hanging from central collar beam (Stray Clementine vibe!)
    lx_p, ly_p = 0.0, 0.15
    rb.cylinder("attic_p_cord", (lx_p, ly_p, 2.55), 0.007, 0.007, 0.34, m_iron, segments=6)
    rb.cylinder("attic_p_cap", (lx_p, ly_p, 2.38), 0.12, 0.042, 0.065, m_iron, segments=10)
    rb.cylinder("attic_p_bulb", (lx_p, ly_p, 2.27), 0.046, 0.052, 0.14, m_lamp_glow, segments=10, smooth=True)
    for k in range(4):
        a = k * math.pi * 0.5 + math.pi * 0.25
        rb.cylinder(f"attic_cage_{k}", (lx_p + math.cos(a) * 0.088, ly_p + math.sin(a) * 0.088, 2.27), 0.006, 0.006, 0.19, m_iron, segments=5)
    rb.cylinder("attic_cage_bot", (lx_p, ly_p, 2.17), 0.095, 0.088, 0.014, m_iron, segments=10)

    # Lived-in Stray attic details on knee-walls (conduit pipe, outlet, framed woodblock print on right knee-wall)
    build_stray_wall_utilities(rb, m_iron, m_cedar, WALL_RIGHT_X, -1.0, y_outlet=-0.65, y_pipe=0.55)
    rb.box("attic_frame", WALL_RIGHT_X - 0.036, WALL_RIGHT_X, -0.45, 0.18, 0.96, 1.50, m_cedar, bevel=0.005)
    rb.box("attic_art", WALL_RIGHT_X - 0.041, WALL_RIGHT_X - 0.030, -0.39, 0.12, 1.02, 1.44, m_atlas, atlas_cell=8)
    rb.box("attic_art_sky", WALL_RIGHT_X - 0.044, WALL_RIGHT_X - 0.039, -0.34, 0.07, 1.24, 1.40, m_atlas, atlas_cell=1)
    rb.box("attic_art_mtn", WALL_RIGHT_X - 0.045, WALL_RIGHT_X - 0.039, -0.34, 0.07, 1.08, 1.24, m_atlas, atlas_cell=5)
    rb.box("attic_art_sun", WALL_RIGHT_X - 0.046, WALL_RIGHT_X - 0.040, -0.10, -0.02, 1.28, 1.36, m_atlas, atlas_cell=10)

    return rb


# ---------------------------------------------------------------------------
# ROOM 5: Moonlit Scholar's Study (`room_moon_study.glb`)
# ---------------------------------------------------------------------------
def build_room_moon_study(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_moon_study")

    # Curated <=13 materials -> <=13 draw calls!
    m_walnut_floor = mats.floor_planks("mat_mahogany_floor", tint=(0.34, 0.21, 0.15), rough_min=0.32, rough_max=0.48)
    m_walnut = mats.timber("mat_walnut_trim", tint=(0.24, 0.15, 0.11), normal_strength=0.92)
    m_ceil = mats.ceiling_wood("mat_study_ceiling", tint=(0.18, 0.12, 0.09))
    m_plaster = mats.plaster("mat_study_plaster", base_rgb=(0.56, 0.52, 0.45), seed=323)
    m_heri = mats.solid("mat_heri_midnight", (0.08, 0.11, 0.18), roughness=0.84)
    m_washi = mats.shoji_washi("mat_moon_washi", tint=(0.82, 0.88, 0.98), emission=0.20)
    m_night_sky = mats.night_sky(emission=0.92)
    m_moon = mats.solid(
        "mat_crescent_moon", (1.0, 0.96, 0.80), roughness=0.20,
        emission_srgb=(1.0, 0.93, 0.72), emission_strength=3.4,
    )
    m_bamboo_sil = mats.solid("mat_moon_bamboo", (0.04, 0.10, 0.13), roughness=0.68)
    m_brass = mats.solid("mat_antique_brass", (0.76, 0.54, 0.20), roughness=0.26, metallic=0.88)
    m_sconce_glow = mats.solid(
        "mat_sconce_amber", (1.0, 0.82, 0.44), roughness=0.24,
        emission_srgb=(1.0, 0.72, 0.26), emission_strength=3.8,
    )
    m_atlas = mats.props_atlas(roughness=0.62)

    # 1. Woven Tatami + Dark Aged Mahogany/Walnut Floorboards extending forward to Y=-4.20!
    build_tatami_with_extended_apron(rb, mats, m_walnut_floor, m_heri)

    # 2. Single-Sided Backface-Culled Coffered Dark Walnut Ceiling & Rafters at Z=3.35m!
    build_flat_timber_ceiling(rb, m_ceil)

    # 3. Back Wall (Y = +1.96..+2.14, Z = 0..3.50m) with Iconic Circular MARUMADO Moon Window!
    by0, by1 = WALL_BACK_Y, WALL_BACK_Y + WALL_THICK
    rb.box("st_back_L", WALL_LEFT_X - WALL_THICK, -0.96, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("st_back_R", 0.96, WALL_RIGHT_X + WALL_THICK, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)

    cx_m, cz_m, rad_m = 0.0, 1.56, 0.78
    bm_m = bmesh.new()
    segs = 36
    in_f, in_b, out_f, out_b = [], [], [], []
    x_lo, x_hi, z_lo, z_hi = -0.96, 0.96, 0.0, WALL_HEIGHT
    for s in range(segs):
        ang = (2.0 * math.pi * s) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        ix, iz = cx_m + ca * rad_m, cz_m + sa * rad_m
        ts = []
        if ca > 1e-6:
            ts.append((x_hi - cx_m) / ca)
        elif ca < -1e-6:
            ts.append((x_lo - cx_m) / ca)
        if sa > 1e-6:
            ts.append((z_hi - cz_m) / sa)
        elif sa < -1e-6:
            ts.append((z_lo - cz_m) / sa)
        t_hit = min(t for t in ts if t > 0)
        ox, oz = cx_m + ca * t_hit, cz_m + sa * t_hit
        in_f.append(bm_m.verts.new((ix, by0, iz)))
        in_b.append(bm_m.verts.new((ix, by1, iz)))
        out_f.append(bm_m.verts.new((ox, by0, oz)))
        out_b.append(bm_m.verts.new((ox, by1, oz)))
    for s in range(segs):
        sn = (s + 1) % segs
        bm_m.faces.new((in_f[s], out_f[s], out_f[sn], in_f[sn]))
        bm_m.faces.new((out_b[s], in_b[s], in_b[sn], out_b[sn]))
        bm_m.faces.new((in_b[s], in_f[s], in_f[sn], in_b[sn]))
        bm_m.faces.new((out_f[s], out_b[s], out_b[sn], out_f[sn]))
    rb._finalize_bm(bm_m, "st_back_marumado", m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)

    # Dark Walnut Post-and-Beam Framing on Back Wall
    rb.box("st_base_B", WALL_LEFT_X, WALL_RIGHT_X, by0 - 0.034, by0 + 0.015, 0.0, 0.10, m_walnut, bevel=0.005)
    rb.box("st_rail_loL", WALL_LEFT_X, -0.96, by0 - 0.032, by0 + 0.015, 0.72, 0.79, m_walnut, bevel=0.004)
    rb.box("st_rail_loR", 0.96, WALL_RIGHT_X, by0 - 0.032, by0 + 0.015, 0.72, 0.79, m_walnut, bevel=0.004)
    rb.box("st_nageshi_B", WALL_LEFT_X, WALL_RIGHT_X, by0 - 0.045, by0 + 0.02, 2.48, 2.58, m_walnut, bevel=0.006)
    for px in (WALL_LEFT_X + 0.04, -0.96, 0.96, WALL_RIGHT_X - 0.04):
        rb.box(f"st_post_B_{px:+.2f}", px - 0.058, px + 0.058, by0 - 0.05, by0 + 0.03, 0.0, CEILING_Z, m_walnut, bevel=0.006)

    # Sculpted Circular Walnut Marumado Ring + Fine Bamboo/Kumiko Side Lattice!
    bm_ring = bmesh.new()
    r_in, r_out = rad_m - 0.02, rad_m + 0.075
    ry0, ry1 = by0 - 0.055, by1 + 0.055
    v_inf, v_inb, v_outf, v_outb = [], [], [], []
    for s in range(segs):
        ang = (2.0 * math.pi * s) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        v_inf.append(bm_ring.verts.new((cx_m + ca * r_in, ry0, cz_m + sa * r_in)))
        v_inb.append(bm_ring.verts.new((cx_m + ca * r_in, ry1, cz_m + sa * r_in)))
        v_outf.append(bm_ring.verts.new((cx_m + ca * r_out, ry0, cz_m + sa * r_out)))
        v_outb.append(bm_ring.verts.new((cx_m + ca * r_out, ry1, cz_m + sa * r_out)))
    for s in range(segs):
        sn = (s + 1) % segs
        bm_ring.faces.new((v_inf[s], v_outf[s], v_outf[sn], v_inf[sn]))
        bm_ring.faces.new((v_outb[s], v_inb[s], v_inb[sn], v_outb[sn]))
        bm_ring.faces.new((v_inb[s], v_inf[s], v_inf[sn], v_inb[sn]))
        bm_ring.faces.new((v_outf[s], v_outb[s], v_outb[sn], v_outf[sn]))
    bmesh.ops.bevel(bm_ring, geom=list(bm_ring.edges), offset=0.008, segments=1, affect="EDGES", clamp_overlap=True)
    rb._finalize_bm(bm_ring, "marumado_ring", m_walnut, uv_scale=1.1, smooth=True)

    # Half-open side kumiko washi screens + delicate bamboo lattice bars on lower arc
    for side_s, tag in [(-1, "L"), (1, "R")]:
        x_edge = side_s * 0.48
        max_dz = math.sqrt(max(0.01, (r_in - 0.01) ** 2 - x_edge ** 2))
        rb.box(f"maru_st_{tag}", x_edge - 0.015, x_edge + 0.015, by0 + 0.03, by0 + 0.068, cz_m - max_dz, cz_m + max_dz, m_walnut)
        bm_wp = bmesh.new()
        arc_pts = []
        a0, a1 = math.asin(-max_dz / (r_in + 0.01)), math.asin(max_dz / (r_in + 0.01))
        for k in range(13):
            a = a0 + (a1 - a0) * (k / 12.0)
            arc_pts.append((side_s * math.cos(a) * (r_in + 0.01), cz_m + math.sin(a) * (r_in + 0.01)))
        vf = [bm_wp.verts.new((px, by0 + 0.044, pz)) for px, pz in arc_pts]
        vb = [bm_wp.verts.new((px, by0 + 0.054, pz)) for px, pz in arc_pts]
        bm_wp.faces.new(vf if side_s > 0 else list(reversed(vf)))
        bm_wp.faces.new(list(reversed(vb)) if side_s > 0 else vb)
        rb._finalize_bm(bm_wp, f"maru_washi_{tag}", m_washi, uv_mode="PLANAR_XZ")
        for dz_bar in (-0.38, -0.19, 0.0, 0.19, 0.38):
            if abs(dz_bar) < max_dz - 0.03:
                x_arc = side_s * math.sqrt(max(0.01, r_in ** 2 - dz_bar ** 2))
                rb.box(f"maru_hb_{tag}_{dz_bar:+.2f}", min(x_edge, x_arc), max(x_edge, x_arc), by0 + 0.036, by0 + 0.064, cz_m + dz_bar - 0.010, cz_m + dz_bar + 0.010, m_walnut)
        xv = side_s * 0.62
        dzv = math.sqrt(max(0.01, r_in ** 2 - xv ** 2))
        rb.box(f"maru_vb_{tag}", xv - 0.010, xv + 0.010, by0 + 0.036, by0 + 0.064, cz_m - dzv, cz_m + dzv, m_walnut)

    # Fine vertical bamboo lattice bars across the bottom-left quarter of the circular opening (authentic Shoji-mado detail!)
    for bx in (-0.34, -0.22, -0.10):
        max_z_b = math.sqrt(max(0.01, r_in ** 2 - bx ** 2))
        rb.cylinder(f"maru_lat_{bx:+.2f}", (bx, by0 + 0.05, cz_m - max_z_b * 0.56), 0.008, 0.008, max_z_b * 0.88, m_walnut, segments=6)

    # Deep Midnight Exterior Shadow Box behind Marumado (Y = +2.14..+3.55 -> rich parallax depth!)
    sky_y = by1 + 1.25
    rb.box("moon_ext_sky", -1.65, 1.65, sky_y, sky_y + 0.08, 0.35, 2.95, m_night_sky, uv_mode="PLANAR_XZ")
    rb.box("moon_ext_top", -1.65, 1.65, by1, sky_y + 0.08, 2.92, 3.00, m_walnut)
    rb.box("moon_ext_bot", -1.65, 1.65, by1, sky_y + 0.08, 0.30, 0.38, m_walnut)
    rb.box("moon_ext_L", -1.72, -1.64, by1, sky_y + 0.08, 0.30, 3.00, m_walnut)
    rb.box("moon_ext_R", 1.64, 1.72, by1, sky_y + 0.08, 0.30, 3.00, m_walnut)

    # Glowing 3D Sculpted Crescent Moon high inside the night sky!
    mx_c, my_c, mz_c = 0.16, sky_y - 0.18, 1.82
    bm_moon = bmesh.new()
    r_outer, n_m = 0.24, 22
    outer_pts, inner_pts = [], []
    ang0, ang1 = math.radians(-128), math.radians(102)
    for k in range(n_m + 1):
        t = k / n_m
        a = ang0 + (ang1 - ang0) * t
        ox, oz = math.cos(a) * r_outer, math.sin(a) * r_outer
        outer_pts.append((ox, oz))
        pinch = math.sin(t * math.pi)
        inner_pts.append((ox - math.cos(a) * (0.13 * pinch), oz - math.sin(a) * (0.13 * pinch)))
    mt = 0.018
    mf_o, mf_i, mb_o, mb_i = [], [], [], []
    for k in range(n_m + 1):
        ox, oz = outer_pts[k]
        ix, iz = inner_pts[k]
        mf_o.append(bm_moon.verts.new((mx_c + ox, my_c - mt, mz_c + oz)))
        mb_o.append(bm_moon.verts.new((mx_c + ox, my_c + mt, mz_c + oz)))
        if 0 < k < n_m:
            mf_i.append(bm_moon.verts.new((mx_c + ix, my_c - mt, mz_c + iz)))
            mb_i.append(bm_moon.verts.new((mx_c + ix, my_c + mt, mz_c + iz)))
        else:
            mf_i.append(mf_o[-1])
            mb_i.append(mb_o[-1])
    for k in range(n_m):
        if k == 0:
            bm_moon.faces.new((mf_o[0], mf_o[1], mf_i[1]))
            bm_moon.faces.new((mb_o[0], mb_i[1], mb_o[1]))
        elif k == n_m - 1:
            bm_moon.faces.new((mf_o[k], mf_o[k + 1], mf_i[k]))
            bm_moon.faces.new((mb_o[k], mb_i[k], mb_o[k + 1]))
        else:
            bm_moon.faces.new((mf_o[k], mf_o[k + 1], mf_i[k + 1], mf_i[k]))
            bm_moon.faces.new((mb_o[k], mb_i[k], mb_i[k + 1], mb_o[k + 1]))
        bm_moon.faces.new((mf_o[k], mb_o[k], mb_o[k + 1], mf_o[k + 1]))
        if mf_i[k] != mf_i[k + 1]:
            bm_moon.faces.new((mf_i[k + 1], mb_i[k + 1], mb_i[k], mf_i[k]))
    rb._finalize_bm(bm_moon, "maru_crescent_moon", m_moon, smooth=True)

    # Real 3D Silhouetted Bamboo Stalks & Pointed Lanceolate Leaves at multiple depths in front of moon!
    build_realistic_bamboo_grove(
        rb,
        [
            ([(-0.46, by1 + 0.42, 0.72), (-0.34, by1 + 0.44, 1.28), (-0.22, by1 + 0.48, 1.82), (-0.12, by1 + 0.50, 2.25)], 0.022),
            ([(-0.22, by1 + 0.65, 0.72), (-0.14, by1 + 0.66, 1.22), (-0.04, by1 + 0.68, 1.66)], 0.018),
            ([(0.44, by1 + 0.52, 0.72), (0.34, by1 + 0.54, 1.22), (0.24, by1 + 0.58, 1.64)], 0.020),
            ([(0.62, by1 + 0.80, 0.72), (0.50, by1 + 0.82, 1.40), (0.38, by1 + 0.84, 1.98)], 0.018),
        ],
        m_bamboo_sil, m_bamboo_sil, prefix="moon_bamboo", seed=612, leaves_per_node=7, leaf_len=0.28,
    )

    # 4. Left Wall (X = -2.14..-2.30, Y = -3.80..+2.14) with RECESSED Built-In Bookshelf (X in [-2.44, -2.04] -> playable clear!)
    lx0, lx1 = WALL_LEFT_X - WALL_THICK, WALL_LEFT_X
    bk_y0, bk_y1 = -0.45, 1.50
    bk_z1 = 2.44
    rb.box("st_left_f", lx0, lx1, WALL_FRONT_Y, bk_y0, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("st_left_b", lx0, lx1, bk_y1, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("st_left_top", lx0, lx1, bk_y0, bk_y1, bk_z1, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("st_left_base_f", lx0 - 0.01, lx1 + 0.034, WALL_FRONT_Y, bk_y0, 0.0, 0.10, m_walnut, bevel=0.005)
    rb.box("st_left_nageshi", lx0 - 0.01, lx1 + 0.044, WALL_FRONT_Y, by1, 2.48, 2.58, m_walnut, bevel=0.006)
    for py in (-2.60, -1.25):
        rb.box(f"st_lpost_{py:+.1f}", lx0 - 0.01, lx1 + 0.044, py - 0.05, py + 0.05, 0.0, CEILING_Z, m_walnut, bevel=0.006)

    # Recessed walnut scholar's bookshelf strictly OUTSIDE X >= -2.02 (front face at X = -2.04, depth 40cm to -2.44!)
    rb.box("sbc_back", -2.48, -2.42, bk_y0 - 0.06, bk_y1 + 0.06, 0.0, bk_z1 + 0.08, m_walnut)
    rb.box("sbc_sf", -2.44, -2.04, bk_y0 - 0.04, bk_y0 + 0.04, 0.0, bk_z1 + 0.06, m_walnut, bevel=0.005)
    rb.box("sbc_sb", -2.44, -2.04, bk_y1 - 0.04, bk_y1 + 0.04, 0.0, bk_z1 + 0.06, m_walnut, bevel=0.005)
    rb.box("sbc_div", -2.44, -2.06, 0.50, 0.54, 0.10, bk_z1, m_walnut, bevel=0.004)
    rb.box("sbc_crown", -2.46, -2.02, bk_y0 - 0.06, bk_y1 + 0.06, bk_z1, bk_z1 + 0.075, m_walnut, bevel=0.007)
    rb.box("sbc_plinth", -2.44, -2.04, bk_y0, bk_y1, 0.0, 0.12, m_walnut, bevel=0.004)

    shelf_zs = [0.12, 0.56, 1.00, 1.44, 1.88]
    for sz in shelf_zs[1:]:
        rb.box(f"sbc_sh_{sz:.2f}", -2.44, -2.05, bk_y0 + 0.03, bk_y1 - 0.03, sz - 0.034, sz, m_walnut, bevel=0.004)

    # Leather/linen antique volumes & tied rolled scrolls (1 draw call via props_atlas!)
    book_cells = [0, 1, 2, 3, 11, 15, 5]
    rng_s = np.random.default_rng(606)
    for s_i, sz in enumerate(shelf_zs):
        for bay, (by_a, by_b) in enumerate([(-0.38, 0.46), (0.58, 1.42)]):
            if (s_i in (1, 3)) and bay == 1:
                for sc_i, (sy_c, sz_c) in enumerate([
                    (by_a + 0.16, sz + 0.046), (by_a + 0.28, sz + 0.046), (by_a + 0.40, sz + 0.046),
                    (by_a + 0.22, sz + 0.132), (by_a + 0.34, sz + 0.132), (by_a + 0.28, sz + 0.218),
                ]):
                    rb.cylinder(f"scroll_{s_i}_{sc_i}", (-2.24, sy_c, sz_c), 0.044, 0.044, 0.30, m_atlas, segments=10, rot_euler=(0.0, math.pi / 2, 0.0), atlas_cell=4)
                    rb.cylinder(f"stie_{s_i}_{sc_i}", (-2.24, sy_c, sz_c), 0.046, 0.046, 0.026, m_atlas, segments=10, rot_euler=(0.0, math.pi / 2, 0.0), atlas_cell=0)
            else:
                cy_b = by_a + 0.02
                k_i = 0
                while cy_b < by_b - 0.07:
                    bw = float(rng_s.uniform(0.042, 0.068))
                    bh = float(rng_s.uniform(0.26, 0.36))
                    tilt = -0.14 if (cy_b + bw > by_b - 0.11 and k_i > 3) else 0.0
                    rb.box(
                        f"sbk_{s_i}_{bay}_{k_i}", -2.40, -2.08, cy_b, cy_b + bw, sz, sz + bh,
                        m_atlas, bevel=0.003, rot_euler=(tilt, 0.0, 0.0) if tilt else None,
                        atlas_cell=book_cells[(s_i * 5 + bay * 3 + k_i) % len(book_cells)],
                    )
                    cy_b += bw + 0.008
                    k_i += 1

    # 5. Right Wall (X = +2.14..+2.30, Y = -3.80..+2.14) with Warm Brass-and-Washi Wall Sconce Lantern!
    rx0, rx1 = WALL_RIGHT_X, WALL_RIGHT_X + WALL_THICK
    rb.box("st_right_wall", rx0, rx1, WALL_FRONT_Y, by1, 0.0, WALL_HEIGHT, m_plaster, uv_mode="WALL_PATINA", uv_scale=0.45)
    rb.box("st_right_base", rx0 - 0.034, rx1 + 0.01, WALL_FRONT_Y, by0, 0.0, 0.10, m_walnut, bevel=0.005)
    rb.box("st_right_rail_lo", rx0 - 0.030, rx1 + 0.01, WALL_FRONT_Y, by0, 0.72, 0.79, m_walnut, bevel=0.004)
    rb.box("st_right_nageshi", rx0 - 0.044, rx1 + 0.01, WALL_FRONT_Y, by1, 2.48, 2.58, m_walnut, bevel=0.006)
    for py in (-2.60, -1.10, 0.30):
        rb.box(f"st_rpost_{py:+.1f}", rx0 - 0.045, rx1 + 0.01, py - 0.05, py + 0.05, 0.0, CEILING_Z, m_walnut, bevel=0.006)

    # Ornate Antique Brass & Warm Washi Wall Sconce Lantern (Y = +0.72, Z = 1.88m)
    sx, sy, sz = rx0 - 0.01, 0.72, 1.88
    rb.cylinder("sc_plate", (sx, sy, sz), 0.072, 0.080, 0.032, m_brass, segments=12, rot_euler=(0.0, math.pi / 2, 0.0))
    rb.tube(
        "sc_arm",
        [(sx, sy, sz), (sx - 0.09, sy, sz + 0.05), (sx - 0.19, sy, sz + 0.12), (sx - 0.27, sy, sz + 0.08), (sx - 0.27, sy, sz + 0.02)],
        [0.016, 0.014, 0.013, 0.012, 0.010], m_brass, segments=8,
    )
    lx_s = sx - 0.27
    rb.cylinder("sc_roof", (lx_s, sy, sz - 0.01), 0.14, 0.030, 0.085, m_brass, segments=6, smooth=False)
    rb.cylinder("sc_glass", (lx_s, sy, sz - 0.16), 0.076, 0.094, 0.24, m_sconce_glow, segments=6, smooth=False)
    rb.cylinder("sc_base", (lx_s, sy, sz - 0.295), 0.036, 0.086, 0.050, m_brass, segments=6, smooth=False)
    for k in range(6):
        ang = k * math.pi / 3.0
        rb.cylinder(f"sc_strut_{k}", (lx_s + math.cos(ang) * 0.090, sy + math.sin(ang) * 0.090, sz - 0.16), 0.008, 0.010, 0.25, m_brass, segments=5)

    # Framed calligraphy tablet on right-front wall with vertical sumi-e brushwork & red stamp
    rb.box("st_plaque_fr", rx0 - 0.035, rx0, -0.82, -0.22, 1.32, 2.08, m_walnut, bevel=0.005)
    rb.box("st_plaque_in", rx0 - 0.040, rx0 - 0.030, -0.76, -0.28, 1.38, 2.02, m_atlas, atlas_cell=8)
    for k_i, (py_c, pz0, pz1) in enumerate([(-0.40, 1.54, 1.94), (-0.54, 1.50, 1.90), (-0.66, 1.62, 1.92)]):
        rb.box(f"st_cal_{k_i}", rx0 - 0.044, rx0 - 0.038, py_c - 0.015, py_c + 0.015, pz0, pz1, m_atlas, atlas_cell=9)
    rb.box("st_seal", rx0 - 0.044, rx0 - 0.038, -0.68, -0.63, 1.44, 1.49, m_atlas, atlas_cell=10)

    return rb


# ---------------------------------------------------------------------------
# Scene Cleanup, GLB Inspection, Export, and Moody Stray EEVEE Previews
# ---------------------------------------------------------------------------
def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def compute_triangle_count(objects: Iterable[bpy.types.Object]) -> int:
    total = 0
    for obj in objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
    return total


def normalize_and_apply_transforms(objects: Iterable[bpy.types.Object]) -> None:
    for obj in objects:
        obj.location = (0.0, 0.0, 0.0)
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.scale = (1.0, 1.0, 1.0)


def inspect_glb_header(filepath: Path) -> tuple[int, int, int, list[str]]:
    """Return (draw_calls, unique_materials, packed_images, single_sided_mats) directly from GLB JSON."""
    data = filepath.read_bytes()
    json_len = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    draw_calls = sum(len(m.get("primitives", [])) for m in gltf.get("meshes", []))
    mats = gltf.get("materials", [])
    n_mats = len(mats)
    n_imgs = len(gltf.get("images", []))
    single_sided = [m.get("name", "?") for m in mats if not m.get("doubleSided", False)]
    return draw_calls, n_mats, n_imgs, single_sided


def export_glb(filepath: Path, objects: list[bpy.types.Object]) -> int:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active = objects[0]

    bpy.ops.export_scene.gltf(
        filepath=str(filepath),
        export_format="GLB",
        export_yup=True,
        export_image_format="AUTO",
        export_apply=True,
        use_selection=True,
    )
    return filepath.stat().st_size


def setup_preview_lighting_and_camera(room_id: str) -> None:
    """Configure full-bleed low-angle Stray Play Camera & dramatic moody studio lighting."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = PREVIEW_W
    scene.render.resolution_y = PREVIEW_H
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"

    # Prevent single-sided downward ceiling from blocking exterior directional sun light in EEVEE,
    # while keeping full visibility from Play Camera below (and backface culling from above)!
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data.materials:
            mat = obj.data.materials[0]
            if mat.use_backface_culling and ("ceiling" in mat.name or "roof" in mat.name or "eaves" in mat.name or "sky" in mat.name):
                obj.visible_shadow = False

    world = bpy.data.worlds.new("StrayWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")

    # Moody dark twilight/dusk ambient base so practical lamps & window sunbeams drive contrast!
    if room_id == "room_moon_study":
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.05, 0.08, 0.16)), 1.0)
        bg.inputs["Strength"].default_value = 0.25
        scene.view_settings.exposure = 0.22
    elif room_id == "room_sakura_garden":
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.10, 0.14, 0.24)), 1.0)
        bg.inputs["Strength"].default_value = 0.35
        scene.view_settings.exposure = 0.16
    else:
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.12, 0.14, 0.20)), 1.0)
        bg.inputs["Strength"].default_value = 0.28
        scene.view_settings.exposure = 0.18

    # Intimate low-angle Stray Play Camera (portrait 720x1280, lens 30mm, full-bleed wide portrait!)
    cam_data = bpy.data.cameras.new("StrayPlayCamera")
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_data.lens = CAM_LENS
    cam_obj = bpy.data.objects.new("StrayPlayCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = Vector(CAM_LOCATION)
    direction = Vector(CAM_TARGET) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    def _add_light(
        name: str,
        ltype: str,
        loc: tuple[float, float, float],
        rot_target: tuple[float, float, float] | None,
        energy: float,
        color_srgb: tuple[float, float, float],
        size: float = 0.35,
    ) -> None:
        ldata = bpy.data.lights.new(name, type=ltype)
        ldata.energy = energy
        ldata.color = srgb_to_linear(color_srgb)
        if ltype == "SUN":
            ldata.angle = math.radians(4.5)
        elif ltype == "AREA":
            ldata.size = size
        elif ltype == "POINT":
            ldata.shadow_soft_size = size
        lobj = bpy.data.objects.new(name, ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        if rot_target is not None:
            lobj.rotation_euler = (Vector(rot_target) - lobj.location).to_track_quat("-Z", "Y").to_euler()

    if room_id == "room_living_room":
        # Golden-hour Kyoto sun raking diagonally through open left shoji across tatami & cedar!
        _add_light("GoldenSun", "SUN", (-4.8, -1.6, 4.8), (0.6, 0.5, 0.0), 4.4, (1.0, 0.78, 0.52))
        # Warm glowing hanging washi pendant lamp pool
        _add_light("PendantWarm", "POINT", (0.0, 0.10, 2.38), None, 105.0, (1.0, 0.78, 0.44), size=0.30)
        # Warm stone toro lantern & golden twilight glow illuminating left courtyard bamboo & cherry blossoms!
        _add_light("ToroGlow", "POINT", (-3.02, 1.38, 0.92), None, 145.0, (1.0, 0.74, 0.34), size=0.24)
        _add_light("CourtyardSun", "AREA", (-3.25, 0.80, 3.20), (-3.10, 1.20, 0.50), 160.0, (1.0, 0.84, 0.64), size=1.8)
        # Subtle warm hallway spill behind right indigo noren
        _add_light("HallwaySpill", "POINT", (2.65, 0.80, 1.65), None, 60.0, (1.0, 0.70, 0.36), size=0.30)
        # Soft cool twilight fill from front-right so shadows keep rich blue-slate readability
        _add_light("CoolFill", "AREA", (1.4, -3.4, 2.1), (-0.4, 0.6, 0.8), 46.0, (0.64, 0.76, 0.96), size=2.6)

    elif room_id == "room_sakura_garden":
        # Moody twilight rain-kissed Kyoto courtyard: cool dusk sky + warm lantern & reflective teal water!
        _add_light("DuskKey", "SUN", (-4.2, 2.4, 5.4), (0.5, -0.4, 0.0), 2.5, (0.72, 0.82, 1.0))
        # Grazing twilight sky panel reflecting right off the glossy koi pond surface toward camera!
        _add_light("PondSkyReflect", "AREA", (-2.60, 2.85, 2.65), (-2.60, 0.60, -0.05), 220.0, (0.58, 0.86, 1.0), size=3.0)
        # Warm golden lantern glow casting rich amber reflections across the dark-teal ripples & koi!
        _add_light("PondToro", "POINT", (-3.05, 2.65, 1.02), None, 240.0, (1.0, 0.72, 0.30), size=0.28)
        # Warm hanging veranda eave lantern casting golden pool on wet cedar planks
        _add_light("VerandaLamp", "POINT", (1.45, 0.95, 2.32), None, 155.0, (1.0, 0.76, 0.38), size=0.26)
        # Warm interior shoji glow spilling out onto veranda deck
        _add_light("ShojiSpill", "AREA", (1.92, 0.25, 1.55), (-1.2, 0.25, 0.3), 78.0, (1.0, 0.78, 0.44), size=1.8)
        # Soft rim highlight on foreground deck planks
        _add_light("DeckFill", "AREA", (-0.8, -3.4, 1.9), (0.2, 0.8, 0.4), 42.0, (0.64, 0.76, 0.96), size=2.4)

    elif room_id == "room_tea_kitchen":
        # Cozy moody Tokyo/Kyoto izakaya kitchen: warm twin pendants + cool misty dusk window!
        _add_light("PendantL", "POINT", (-0.15, 1.88, 2.24), None, 130.0, (1.0, 0.74, 0.36), size=0.24)
        _add_light("PendantR", "POINT", (1.12, 1.88, 2.24), None, 130.0, (1.0, 0.76, 0.40), size=0.24)
        # Subtle ember glow under copper kettle
        _add_light("EmberGlow", "POINT", (-0.18, 1.98, 1.02), None, 20.0, (1.0, 0.40, 0.12), size=0.10)
        # Cool misty blue dusk light entering through wooden kitchen window
        _add_light("WindowDusk", "AREA", (-1.28, 2.08, 1.92), (-0.4, -0.4, 0.4), 62.0, (0.58, 0.76, 1.0), size=1.1)
        # Low warm-neutral kitchen bounce lighting cabinet doors & foreground cedar planks!
        _add_light("KitchenBounce", "AREA", (0.2, -2.6, 1.35), (0.2, 1.95, 0.55), 72.0, (0.94, 0.82, 0.70), size=2.6)

    elif room_id == "room_attic_loft":
        # Stray Clementine attic: dramatic golden-dusk shafts washing through sloped skylight + warm rafters!
        _add_light("SkylightSun", "SUN", (-5.2, -0.8, 5.2), (1.0, 0.3, 0.0), 4.0, (1.0, 0.74, 0.46))
        _add_light("SkylightWash", "AREA", (-1.15, 0.15, 2.45), (0.8, 0.2, 0.0), 105.0, (0.98, 0.78, 0.56), size=1.6)
        # Warm glowing ceramic desk lamp on back bookcase
        _add_light("DeskLamp", "POINT", (-0.18, 1.90, 1.50), None, 80.0, (1.0, 0.72, 0.32), size=0.18)
        # Warm caged industrial Edison pendant casting warm glow up onto exposed pitched rafters!
        _add_light("EdisonLamp", "POINT", (0.0, 0.15, 2.38), None, 135.0, (1.0, 0.74, 0.38), size=0.30)
        # Soft warm upward bounce illuminating pitched cedar roof planks & rafters overhead
        _add_light("RoofBounce", "AREA", (0.1, -1.6, 1.15), (0.0, 0.1, 3.45), 95.0, (0.96, 0.78, 0.60), size=2.8)
        # Cool twilight attic shadow fill
        _add_light("AtticCool", "AREA", (1.2, -3.4, 1.8), (-0.4, 0.8, 0.9), 36.0, (0.60, 0.72, 0.95), size=2.4)

    elif room_id == "room_moon_study":
        # Midnight Kyoto scholar's study: crisp silver-blue moonlight vs glowing antique brass sconce!
        _add_light("MoonBeam", "SUN", (-1.0, 4.5, 4.2), (0.2, -1.2, 0.0), 2.1, (0.60, 0.78, 1.0))
        _add_light("MoonWindowSpill", "AREA", (0.0, 1.70, 1.56), (0.0, -1.2, 0.15), 68.0, (0.58, 0.78, 1.0), size=1.05)
        # Dramatic warm amber glow from right-wall antique brass & washi sconce!
        _add_light("BrassSconce", "POINT", (1.72, 0.72, 1.72), None, 145.0, (1.0, 0.68, 0.26), size=0.20)
        # Gentle cool-warm readability fill across left recessed walnut bookshelf & scrolls
        _add_light("StudyShelfFill", "AREA", (0.4, -2.6, 1.8), (-2.1, 0.55, 1.15), 62.0, (0.72, 0.78, 0.94), size=2.4)


def render_preview(filepath: Path) -> None:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(filepath)
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Main Orchestrator
# ---------------------------------------------------------------------------
ROOM_BUILDERS = {
    "room_living_room": build_room_living_room,
    "room_sakura_garden": build_room_sakura_garden,
    "room_tea_kitchen": build_room_tea_kitchen,
    "room_attic_loft": build_room_attic_loft,
    "room_moon_study": build_room_moon_study,
}


def parse_only_filter(argv: list[str]) -> list[str]:
    if "--" not in argv:
        return list(ROOM_BUILDERS.keys())
    extra = argv[argv.index("--") + 1 :]
    if "--only" in extra:
        idx = extra.index("--only")
        targets = [t.strip() for t in extra[idx + 1].split(",") if t.strip()]
        for t in targets:
            if t not in ROOM_BUILDERS:
                raise SystemExit(f"Unknown room '{t}'. Valid: {list(ROOM_BUILDERS.keys())}")
        return targets
    return list(ROOM_BUILDERS.keys())


def main() -> None:
    targets = parse_only_filter(sys.argv)
    print(f"\n=== Building Stray-Photorealistic Japanese Rooms ({len(targets)} rooms) ===")

    with tempfile.TemporaryDirectory(prefix="pana_stray_rooms_") as tmp_str:
        tmp_dir = Path(tmp_str)
        summary = []

        for room_id in targets:
            reset_scene()
            mats = MaterialLibrary(tmp_dir)
            rb = ROOM_BUILDERS[room_id](mats)
            rb.merge_by_material()
            normalize_and_apply_transforms(rb.objects)

            tris = compute_triangle_count(rb.objects)
            glb_path = MODELS_DIR / f"{room_id}.glb"
            size_bytes = export_glb(glb_path, rb.objects)
            size_kb = size_bytes / 1024.0
            draw_calls, n_mats, n_imgs, single_sided = inspect_glb_header(glb_path)

            setup_preview_lighting_and_camera(room_id)
            png_path = PREVIEWS_DIR / f"{room_id}.png"
            render_preview(png_path)

            flags = []
            if tris > 15000:
                flags.append(f"TRIS({tris}>15000)")
            if size_bytes > 1_500_000:
                flags.append(f"SIZE({size_kb:.1f}KB>1500KB)")
            if draw_calls > 16:
                flags.append(f"DRAWS({draw_calls}>16)")
            if not single_sided:
                flags.append("NO_BACKFACE_CULL_CEILING")
            status = "OK" if not flags else "WARN:" + ",".join(flags)

            summary.append((room_id, tris, draw_calls, n_mats, n_imgs, size_kb, single_sided, status))
            print(
                f"[{status}] {room_id}: {tris:,} tris | {draw_calls} draws | {n_mats} mats | "
                f"{n_imgs} imgs | {size_kb:.1f} KB | singleSided={single_sided} | preview -> {png_path.name}"
            )

    print("\n=== Summary ===")
    for room_id, tris, draw_calls, n_mats, n_imgs, size_kb, single_sided, status in summary:
        print(
            f"  {room_id:<20} {tris:>7,} tris  {draw_calls:>2} draws  {n_mats:>2} mats  "
            f"{n_imgs:>2} imgs  {size_kb:>7.1f} KB  {status}"
        )


if __name__ == "__main__":
    main()
