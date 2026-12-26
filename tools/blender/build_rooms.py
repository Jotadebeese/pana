"""Build and export all 5 Square Enix HD-2D (Octopath Traveler x Studio Ghibli Kyoto) 3D rooms.

Crisp 128x128 native 16-bit pixel-art textures (with 4x4 Bayer ordered dithering, hue-shifted
cozy Kyoto palettes, and matching pixel-stepped tangent-space normal maps) integer-upscaled
nearest-neighbor 4x4 to 512x512 PNG with Blender 'Closest' (glTF magFilter=9728 NEAREST)
samplers on real 3D architectural geometry.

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

# Intimate low-angle HD-2D Play Camera (portrait 720x1280)
CAM_LOCATION = (0.35, -4.45, 2.05)
CAM_TARGET = (0.0, 0.35, 0.72)
CAM_LENS = 30.0
PREVIEW_W = 720
PREVIEW_H = 1280

# HD-2D Pixel-Art Grid Contract: 128x128 native art pixels -> 4x4 nearest upscale -> 512x512 PNG
PIXEL_GRID = 128
PIXEL_SCALE = 4
TEX_SIZE = PIXEL_GRID * PIXEL_SCALE  # 512

# Classic 4x4 Bayer ordered dithering threshold matrix in (0, 1)
BAYER_4X4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    + 0.5
) / 16.0


def _hex_rgb(code: str) -> tuple[float, float, float]:
    h = code.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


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


def _bayer_tile(h: int, w: int) -> np.ndarray:
    return np.tile(BAYER_4X4, ((h + 3) // 4, (w + 3) // 4))[:h, :w]


def _bayer_quantize(
    field: np.ndarray,
    palette_hex_or_rgb: list[str | tuple[float, float, float]],
    dither: float = 0.42,
) -> np.ndarray:
    """Map scalar [0..1] field onto a curated 16-bit palette using structured 4x4 Bayer dithering."""
    pal = np.array(
        [_hex_rgb(c) if isinstance(c, str) else c for c in palette_hex_or_rgb],
        dtype=np.float32,
    )
    k = len(pal)
    h, w = field.shape
    bayer = _bayer_tile(h, w)
    scaled = np.clip(field, 0.0, 1.0) * (k - 1) + (bayer - 0.5) * dither
    idx = np.clip(np.floor(scaled + 0.5).astype(np.int32), 0, k - 1)
    return pal[idx]


def _upscale_nearest(arr: np.ndarray, scale: int = PIXEL_SCALE) -> np.ndarray:
    """Exact integer nearest-neighbor upscale so every art pixel is a razor-sharp 4x4 texel block."""
    if scale <= 1:
        return arr
    return np.repeat(np.repeat(arr, scale, axis=0), scale, axis=1)


# ---------------------------------------------------------------------------
# Fast Compact PNG Writer (Pure NumPy + zlib, Adaptive Up/Sub Filter for 4x4 Pixel Blocks!)
# ---------------------------------------------------------------------------
def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _save_compact_png(
    filepath: Path,
    rgb_or_rgba: np.ndarray,
    quant_step: int = 1,
) -> None:
    """Write a crisp, ultra-compact 8-bit PNG directly from float32 [0..1] array.

    Uses PNG Up filter (2) whenever a row repeats the row above (75% of rows in 4x4 upscaled
    pixel art -> all-zero payload!) and Sub filter (1) on block-change rows (75% zero horizontally!).
    Note: NumPy array row 0 is UV v=0 (bottom), while PNG row 0 is top -> flipud.
    """
    arr_f = np.clip(rgb_or_rgba * 255.0, 0.0, 255.0)
    if quant_step > 1:
        arr_f = np.clip(np.round(arr_f / quant_step) * quant_step, 0.0, 255.0)
    arr = np.round(arr_f).astype(np.uint8)
    arr = np.flipud(arr)
    h, w, ch = arr.shape
    color_type = 6 if ch == 4 else 2

    bpp = ch
    raw_rows = bytearray()
    prev_row = None
    zero_row = bytes(w * bpp)
    for r in range(h):
        row = arr[r].reshape(-1)
        if prev_row is not None and np.array_equal(row, prev_row):
            # Up filter against identical previous row = all zeros!
            raw_rows.append(2)
            raw_rows.extend(zero_row)
        else:
            diff = np.empty_like(row)
            diff[:bpp] = row[:bpp]
            diff[bpp:] = (row[bpp:].astype(np.int16) - row[:-bpp].astype(np.int16)) & 0xFF
            raw_rows.append(1)
            raw_rows.extend(diff.tobytes())
        prev_row = row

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


def _pixel_height_to_normal(
    height_grid: np.ndarray,
    strength: float = 2.8,
    scale: int = PIXEL_SCALE,
) -> np.ndarray:
    """Compute pixel-stepped normal map natively on the 128x128 pixel grid, then nearest-upscale 4x4!"""
    nrm_grid = _height_to_normal(height_grid, strength=strength)
    return _upscale_nearest(nrm_grid, scale=scale)


def _pack_orm_pixel(
    rough_grid: np.ndarray,
    metallic: float = 0.0,
    ao_grid: np.ndarray | None = None,
    scale: int = PIXEL_SCALE,
) -> np.ndarray:
    """Pack R=AO, G=Roughness, B=Metallic on 128x128 pixel grid, then nearest-upscale 4x4."""
    g = np.clip(rough_grid, 0.04, 1.0).astype(np.float32)
    r = np.ones_like(g, dtype=np.float32) if ao_grid is None else np.broadcast_to(np.clip(ao_grid, 0.0, 1.0), g.shape).astype(np.float32)
    b = np.full_like(g, metallic, dtype=np.float32)
    return _upscale_nearest(np.stack([r, g, b], axis=-1), scale=scale)


# ---------------------------------------------------------------------------
# Handcrafted 16-Bit HD-2D Pixel-Art PBR Texture Generators (128x128 -> 512x512!)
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
    grid: int = PIXEL_GRID,
    seed: int = 201,
    planks: int = 4,
    rough_min: float = 0.44,
    rough_max: float = 0.64,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 16-bit HD-2D warm golden honey-cedar floorboards with 1-px dark-cocoa seams,
    handcrafted longitudinal pixel grain strokes, subtle wood knots & staggered end-joints!
    """
    pal = [
        _hex_rgb("#4A2916"),  # 0: crisp 1-px dark cocoa plank outline / peg
        _hex_rgb("#6D4024"),  # 1: deep cedar grain / lower bevel / subtle knot
        _hex_rgb("#885430"),  # 2: warm rich cedar mid-dark
        _hex_rgb("#A3693D"),  # 3: classic warm honey-cedar
        _hex_rgb("#BC804E"),  # 4: sunlit golden honey-cedar
        _hex_rgb("#D09762"),  # 5: crisp 1-px sunlit bevel highlight
    ]
    plank_h = grid // planks  # 32 art-pixels per plank
    rng = np.random.default_rng(seed + 109)

    broad = _tileable_noise_rect(grid, 2, 20, seed)
    mid = _tileable_noise_rect(grid, 5, 48, seed + 17)
    fine = _tileable_noise_rect(grid, 10, 80, seed + 37)
    grain_field = 0.48 * broad + 0.34 * mid + 0.18 * fine

    yy, xx = np.mgrid[0:grid, 0:grid]
    p_idx = (yy // plank_h) % planks
    p_local_y = yy % plank_h

    p_shift = np.array([-0.07, 0.06, -0.03, 0.08], dtype=np.float32)[:planks]
    if len(p_shift) < planks:
        p_shift = rng.uniform(-0.07, 0.07, size=planks).astype(np.float32)
    joint_xs = [28, 86, 52, 108]
    while len(joint_xs) < planks:
        joint_xs.append(int(rng.integers(16, grid - 16)))

    tone = np.clip(0.58 + (grain_field - 0.5) * 0.38 + p_shift[p_idx], 0.18, 0.92)

    # Rich handcrafted longitudinal 1-px pixel wood grain fibers running along each plank!
    for p in range(planks):
        y0 = p * plank_h
        for _ in range(18):
            sy = y0 + int(rng.integers(2, plank_h - 2))
            sx = int(rng.integers(0, grid))
            slen = int(rng.integers(16, 54))
            delta = -0.22 if rng.random() < 0.60 else 0.16
            for dx in range(slen):
                tone[sy, (sx + dx) % grid] = np.clip(tone[sy, (sx + dx) % grid] + delta, 0.10, 0.95)

    # Quantize main plank interiors with subtle 4x4 Bayer ordered dithering onto palette 1..5
    col_grid = _bayer_quantize(tone, pal[1:], dither=0.32)
    height_grid = np.clip(0.56 + (grain_field - 0.5) * 0.24, 0.35, 0.85)
    ao_grid = np.ones((grid, grid), dtype=np.float32)
    rough_grid = rough_min + (rough_max - rough_min) * np.clip(0.65 - (grain_field - 0.5) * 0.45, 0.0, 1.0)

    # Tasteful, subtle pixel wood grain knots (only on planks 0 & 2, soft warm brown—never harsh black dots!)
    for p in (0, 2):
        if p >= planks:
            continue
        ky = p * plank_h + int(rng.integers(9, plank_h - 9))
        kx = (joint_xs[p] + int(rng.integers(30, 66))) % grid
        for dy in range(-1, 2):
            for dx in range(-4, 5):
                d2 = (dx / 4.2) ** 2 + (dy / 1.6) ** 2
                py, px = (ky + dy) % grid, (kx + dx) % grid
                if d2 <= 0.42:
                    col_grid[py, px] = pal[1]
                    height_grid[py, px] = 0.36
                elif d2 <= 1.05:
                    col_grid[py, px] = pal[2]
                    height_grid[py, px] = 0.46

    # Crisp 1-pixel horizontal plank bevels & dark-cocoa seam outlines!
    col_grid[p_local_y == 0] = pal[0]                # 1-px crisp dark cocoa groove
    col_grid[p_local_y == 1] = pal[5]                # 1-px warm sunlit upper bevel highlight
    col_grid[p_local_y == plank_h - 1] = pal[1]      # 1-px shaded lower lip
    height_grid[p_local_y == 0] = 0.05
    height_grid[p_local_y == 1] = 0.92
    height_grid[p_local_y == plank_h - 1] = 0.40
    ao_grid[p_local_y == 0] = 0.46
    rough_grid[p_local_y == 0] = 0.88

    # Staggered 1-pixel vertical butt joints + subtle joinery peg dots!
    for p in range(planks):
        y0, y1 = p * plank_h, (p + 1) * plank_h
        jx = joint_xs[p] % grid
        jx_r = (jx + 1) % grid
        jx_l = (jx - 1) % grid
        col_grid[y0:y1, jx] = pal[0]
        col_grid[y0 + 1 : y1 - 1, jx_r] = pal[4]     # Warm honey bevel (subtle, not harsh white stripe!)
        col_grid[y0 + 1 : y1 - 1, jx_l] = pal[1]
        height_grid[y0:y1, jx] = 0.08
        height_grid[y0 + 1 : y1 - 1, jx_r] = 0.84
        ao_grid[y0:y1, jx] = 0.50
        rough_grid[y0:y1, jx] = 0.88
        for py_off in (7, plank_h - 8):
            for px_peg in ((jx - 4) % grid, (jx + 4) % grid):
                col_grid[y0 + py_off, px_peg] = pal[1]
                height_grid[y0 + py_off, px_peg] = 0.38

    col = _upscale_nearest(col_grid)
    nrm = _pixel_height_to_normal(height_grid, strength=2.8)
    orm = _pack_orm_pixel(rough_grid, metallic=0.0, ao_grid=ao_grid)
    return col, nrm, orm


def _gen_wood_timber_pbr(
    grid: int = PIXEL_GRID,
    seed: int = 233,
    rough_min: float = 0.56,
    rough_max: float = 0.76,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 16-bit architectural timber beams, posts, rafters, frames & wainscoting (NO butt joints!)."""
    pal = [
        _hex_rgb("#56341E"),  # 0: subtle cedar board groove / dark grain
        _hex_rgb("#74482B"),  # 1: rich warm chestnut grain
        _hex_rgb("#905C38"),  # 2: warm cedar timber mid
        _hex_rgb("#AB7349"),  # 3: sunlit honey-chestnut
        _hex_rgb("#C48D5E"),  # 4: warm edge highlight
    ]
    broad = _tileable_noise_rect(grid, 3, 18, seed)
    mid = _tileable_noise_rect(grid, 6, 44, seed + 19)
    fine = _tileable_noise_rect(grid, 14, 72, seed + 41)
    grain = np.clip(0.45 * broad + 0.35 * mid + 0.20 * fine, 0.0, 1.0)

    # Gentle warm timber tone quantized with 4x4 Bayer dithering
    tone = np.clip(0.54 + (grain - 0.5) * 0.56, 0.06, 0.96)
    rng = np.random.default_rng(seed + 83)
    for _ in range(36):
        sy = int(rng.integers(0, grid))
        sx = int(rng.integers(0, grid))
        slen = int(rng.integers(14, 48))
        delta = -0.18 if rng.random() < 0.58 else 0.14
        for dx in range(slen):
            tone[sy, (sx + dx) % grid] = np.clip(tone[sy, (sx + dx) % grid] + delta, 0.05, 0.96)

    col_grid = _bayer_quantize(tone, pal, dither=0.40)
    height_grid = np.clip(0.52 + (grain - 0.5) * 0.32, 0.25, 0.85)
    ao_grid = np.ones((grid, grid), dtype=np.float32)

    # Subtle fitted board seam every 32 art-pixels (looks gorgeous on ceiling slats & wainscoting!)
    for y_seam in range(0, grid, 32):
        col_grid[y_seam, :] = pal[0]
        col_grid[(y_seam + 1) % grid, :] = pal[4]
        height_grid[y_seam, :] = 0.16
        height_grid[(y_seam + 1) % grid, :] = 0.82
        ao_grid[y_seam, :] = 0.68

    rough_grid = rough_min + (rough_max - rough_min) * np.clip(1.0 - grain * 0.65, 0.0, 1.0)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=2.3), _pack_orm_pixel(rough_grid, metallic=0.0, ao_grid=ao_grid)


def _gen_tatami_pbr(grid: int = PIXEL_GRID, seed: int = 101) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sunlit warm matcha-gold 16-bit Kyoto woven igusa rush tatami with crisp pixel rush rows & stitches."""
    pal = [
        _hex_rgb("#868C4B"),  # 0: warm olive rush groove shadow
        _hex_rgb("#9DA35E"),  # 1: matcha rush mid-groove
        _hex_rgb("#B8BC74"),  # 2: sunlit warm matcha-gold tatami
        _hex_rgb("#C9CC84"),  # 3: bright golden-matcha rush top
        _hex_rgb("#DCDE9C"),  # 4: warm sunlit highlight shimmer
    ]
    yy, xx = np.mgrid[0:grid, 0:grid]
    rng = np.random.default_rng(seed)

    # 64 crisp horizontal igusa rush rows (2 art-pixels per rush: bright ridge + shaded groove!)
    rush_id = yy // 2
    is_ridge = (yy % 2) == 0
    rush_var = rng.uniform(-0.08, 0.08, size=grid // 2).astype(np.float32)[rush_id]
    macro = _fbm(grid, [(3, 0.60), (7, 0.40)], seed + 13)

    # Alternating woven warp stitch notches every 8 px horizontally, staggered by 4 px on odd rushes
    stitch = ((xx + (rush_id % 2) * 4) % 8 == 0) & is_ridge

    field = np.where(is_ridge, 0.68, 0.34) + rush_var + (macro - 0.5) * 0.24
    field = np.where(stitch, field - 0.20, field)
    col_grid = _bayer_quantize(np.clip(field, 0.0, 1.0), pal, dither=0.34)

    height_grid = np.where(is_ridge, 0.78, 0.28).astype(np.float32) + (macro - 0.5) * 0.10
    height_grid = np.where(stitch, 0.42, height_grid)
    rough_grid = np.where(is_ridge, 0.74, 0.88).astype(np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=2.8), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_heri_pbr(
    style: str = "indigo",
    grid: int = PIXEL_GRID,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 16-bit pixel-woven Japanese geometric diamond brocade tatami heri cloth border!"""
    if style == "forest":
        pal = [_hex_rgb("#1B3326"), _hex_rgb("#2A4B38"), _hex_rgb("#406E52"), _hex_rgb("#609470")]
    elif style == "midnight":
        pal = [_hex_rgb("#16213B"), _hex_rgb("#24355C"), _hex_rgb("#395082"), _hex_rgb("#5A75AD")]
    else:  # Kyoto indigo
        pal = [_hex_rgb("#1C2842"), _hex_rgb("#2A3959"), _hex_rgb("#405785"), _hex_rgb("#617BB0")]

    yy, xx = np.mgrid[0:grid, 0:grid]
    # Classic 8x8 pixel Japanese hishi (diamond) woven brocade motif
    dx = np.abs((xx % 8) - 4)
    dy = np.abs((yy % 8) - 4)
    manh = dx + dy
    weave = ((xx + yy) % 2) * 0.14
    field = np.full((grid, grid), 0.34, dtype=np.float32) + weave
    field = np.where(manh == 3, 0.72, field)
    field = np.where(manh == 0, 0.92, field)
    field = np.where(manh == 4, 0.14, field)

    col_grid = _bayer_quantize(np.clip(field, 0.0, 1.0), pal, dither=0.20)
    height_grid = np.clip(field, 0.15, 0.92)
    rough_grid = np.full((grid, grid), 0.82, dtype=np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.8), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_plaster_pbr(
    palette_hex: list[str] | None = None,
    grid: int = PIXEL_GRID,
    seed: int = 301,
    vertical_patina: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Warm creamy Kyoto washi-plaster (shikkui/juraku) with gentle 4x4 Bayer pixel dither & straw flecks!"""
    if palette_hex is None:
        palette_hex = ["#C7B490", "#D6C5A3", "#E2D3B2", "#EFE4CA", "#F8F0DC"]

    y = np.linspace(0.0, 1.0, grid, endpoint=False, dtype=np.float32)[:, None]
    trowel_a = _tileable_noise_rect(grid, 4, 7, seed)
    trowel_b = _tileable_noise_rect(grid, 9, 6, seed + 17)
    cloud = _fbm(grid, [(4, 0.55), (10, 0.45)], seed + 31)
    trowel = 0.50 * trowel_a + 0.30 * trowel_b + 0.20 * cloud

    # Gentle cozy warm-ochre baseboard warmth (v < 0.18) & soft upper corner shade (v > 0.90)
    if vertical_patina:
        base_warm = (np.clip((0.18 - y) / 0.18, 0.0, 1.0) ** 1.5) * 0.28
        top_shade = (np.clip((y - 0.88) / 0.12, 0.0, 1.0) ** 1.5) * 0.14
    else:
        base_warm = np.zeros((grid, 1), dtype=np.float32)
        top_shade = np.zeros((grid, 1), dtype=np.float32)

    field = np.clip(0.64 + (trowel - 0.5) * 0.44 - base_warm - top_shade, 0.02, 0.98)
    col_grid = _bayer_quantize(field, palette_hex, dither=0.46)

    # Subtle handcrafted 1-px juraku straw/clay flecks (adds authentic Japanese plaster warmth!)
    rng = np.random.default_rng(seed + 59)
    fleck_dark = _hex_rgb(palette_hex[0])
    fleck_light = _hex_rgb(palette_hex[-1])
    height_grid = np.clip(0.50 + (trowel - 0.5) * 0.42, 0.15, 0.90)
    for _ in range(95):
        fy = int(rng.integers(0, grid))
        fx = int(rng.integers(0, grid))
        if rng.random() < 0.65:
            col_grid[fy, fx] = fleck_dark
            height_grid[fy, fx] = 0.34
        else:
            col_grid[fy, fx] = fleck_light
            height_grid[fy, fx] = 0.78

    rough_grid = np.clip(0.84 + (0.5 - trowel) * 0.10, 0.78, 0.92)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.9), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_wet_slate_pbr(
    grid: int = PIXEL_GRID,
    seed: int = 611,
    tiles: int = 3,
    moss_amount: float = 0.22,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 16-bit Kyoto weathered granite flagstone / mossy boulder / kitchen stoneware counter!

    Maintains ~78-85% warm Kyoto weathered gray-taupe granite with tasteful moss tufts (~15-22%)
    so carved Toro lanterns & boulders read unmistakably as stone, never neon green!
    """
    if moss_amount > 0.0:
        stone_pal = ["#525858", "#6B7271", "#878E8B", "#A5ACA6", "#C2C7BF"]
    else:
        # Kitchen dark stoneware slate counter (rich cool slate, not pure black!)
        stone_pal = ["#2F363D", "#414A53", "#56616C", "#6E7B86", "#8A97A2"]
    moss_pal = ["#3D5E32", "#527B3E", "#6E9A4E", "#8BB85F"]

    rock = _fbm(grid, [(4, 0.50), (10, 0.35), (20, 0.15)], seed)
    moss_noise = _fbm(grid, [(5, 0.58), (12, 0.42)], seed + 61)
    yy, xx = np.mgrid[0:grid, 0:grid]

    grout_mask = np.zeros((grid, grid), dtype=bool)
    bevel_hi = np.zeros((grid, grid), dtype=bool)
    bevel_lo = np.zeros((grid, grid), dtype=bool)
    t_var = np.zeros((grid, grid), dtype=np.float32)

    if tiles > 0:
        step = grid // tiles
        row_i = (yy // step) % tiles
        xs = (xx + (row_i % 2) * (step // 2)) % grid
        lx = xs % step
        ly = yy % step
        grout_mask = (lx == 0) | (ly == 0)
        bevel_hi = ((lx == 1) | (ly == 1)) & (~grout_mask)
        bevel_lo = ((lx == step - 1) | (ly == step - 1)) & (~grout_mask)
        rng = np.random.default_rng(seed + 89)
        tx = (xs // step) % tiles
        ty = row_i
        t_var = rng.uniform(-0.14, 0.14, size=(tiles, tiles)).astype(np.float32)[ty, tx]

    stone_field = np.clip(0.52 + (rock - 0.5) * 0.56 + t_var, 0.04, 0.96)
    stone_field = np.where(bevel_hi, np.clip(stone_field + 0.24, 0.0, 1.0), stone_field)
    stone_field = np.where(bevel_lo, np.clip(stone_field - 0.20, 0.0, 1.0), stone_field)
    col_grid = _bayer_quantize(stone_field, stone_pal, dither=0.38)

    height_grid = np.clip(0.45 + rock * 0.35, 0.25, 0.85)
    height_grid = np.where(bevel_hi, 0.90, height_grid)
    height_grid = np.where(bevel_lo, 0.40, height_grid)
    height_grid = np.where(grout_mask, 0.05, height_grid)
    ao_grid = np.where(grout_mask, 0.48, 1.0).astype(np.float32)

    if tiles > 0:
        col_grid[grout_mask] = _hex_rgb("#39403F")

    # Tasteful pixel-clustered Kyoto moss patches clinging gently to stone crevices (~15-24% coverage!)
    moss_mask = np.zeros((grid, grid), dtype=bool)
    if moss_amount > 0.0:
        crevice = grout_mask.astype(np.float32) * 0.22 + bevel_lo.astype(np.float32) * 0.10
        thresh = 0.72 - moss_amount * 0.34
        bayer = _bayer_tile(grid, grid)
        moss_score = moss_noise + crevice + (bayer - 0.5) * 0.08
        moss_mask = moss_score > thresh
        moss_col = _bayer_quantize(np.clip((moss_noise - thresh + 0.16) * 2.4, 0.0, 1.0), moss_pal, dither=0.36)
        col_grid = np.where(moss_mask[:, :, None], moss_col, col_grid)
        height_grid = np.where(moss_mask, np.clip(height_grid + 0.10, 0.0, 0.96), height_grid)

    rough_stone = 0.42 if moss_amount == 0.0 else 0.66
    rough_grid = np.full((grid, grid), rough_stone, dtype=np.float32) + (0.5 - rock) * 0.10
    rough_grid = np.where(grout_mask | moss_mask, 0.88, rough_grid)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=3.4), _pack_orm_pixel(rough_grid, metallic=0.0, ao_grid=ao_grid)


def _gen_kitchen_tile_pbr(grid: int = PIXEL_GRID, seed: int = 641) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rich glazed sage-teal 16-bit ceramic kitchen backsplash tiles with crisp cream pixel grout & glaze glints!"""
    tile_pal = [
        _hex_rgb("#386862"),  # 0: deep kiln edge / shadow
        _hex_rgb("#4B837B"),  # 1: rich sage-teal glaze
        _hex_rgb("#609F95"),  # 2: sunlit warm sage-teal
        _hex_rgb("#7BBAB0"),  # 3: bright top/left glaze bevel
        _hex_rgb("#BCE5DA"),  # 4: crisp pixel ceramic specular glint!
    ]
    grout_rgb = _hex_rgb("#ECE2CC")  # crisp warm cream pixel grout!

    tw, th = 32, 16  # 4 cols x 8 rows in 128x128!
    yy, xx = np.mgrid[0:grid, 0:grid]
    row_i = yy // th
    xs = (xx + (row_i % 2) * (tw // 2)) % grid
    lx = xs % tw
    ly = yy % th
    tx = xs // tw
    ty = row_i

    rng = np.random.default_rng(seed)
    t_var = rng.uniform(-0.18, 0.18, size=(grid // th, grid // tw)).astype(np.float32)[ty, tx]
    glaze = _fbm(grid, [(5, 0.6), (12, 0.4)], seed + 11)

    # Subtle pillowed tile dome on pixel grid
    fx = (lx + 0.5) / tw
    fy = (ly + 0.5) / th
    pillow = np.sin(fx * math.pi) * np.sin(fy * math.pi)

    tone = np.clip(0.46 + t_var + (glaze - 0.5) * 0.28 + (pillow - 0.5) * 0.22, 0.08, 0.88)
    col_grid = _bayer_quantize(tone, tile_pal[:4], dither=0.35)
    height_grid = np.clip(0.55 + pillow * 0.35, 0.20, 0.92)

    # Crisp 1-px cream grout border
    is_grout = (lx == 0) | (ly == 0)
    # Crisp 1-px top-left bright kiln bevel & bottom-right kiln shadow (row 0 is bottom in UV, so top is ly == th - 1!)
    is_hi = ((lx == 1) | (ly == th - 1)) & (~is_grout)
    is_lo = ((lx == tw - 1) | (ly == 1)) & (~is_grout)

    col_grid[is_lo] = tile_pal[0]
    col_grid[is_hi] = tile_pal[3]
    col_grid[is_grout] = grout_rgb

    # Charming handcrafted 3-pixel L-shaped specular glint in upper-left of every glazed tile!
    is_glint = ((lx == 3) & (ly == th - 3)) | ((lx == 4) & (ly == th - 3)) | ((lx == 3) & (ly == th - 4))
    col_grid[is_glint] = tile_pal[4]

    height_grid[is_hi] = 0.86
    height_grid[is_lo] = 0.44
    height_grid[is_grout] = 0.04

    rough_grid = np.where(is_grout, 0.88, 0.22 + (0.5 - glaze) * 0.08).astype(np.float32)
    ao_grid = np.where(is_grout, 0.72, 1.0).astype(np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=3.4), _pack_orm_pixel(rough_grid, metallic=0.0, ao_grid=ao_grid)


def _gen_washi_pbr(grid: int = PIXEL_GRID, seed: int = 501) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Luminous sunlit handmade Japanese shoji rice paper with crisp 1-px mulberry kozo fibers."""
    pal = ["#EBD6AC", "#F6E6C2", "#FFF2D4", "#FFF9E8"]
    soft = _fbm(grid, [(4, 0.6), (10, 0.4)], seed)
    col_grid = _bayer_quantize(np.clip(0.55 + (soft - 0.5) * 0.55, 0.05, 0.98), pal, dither=0.42)
    height_grid = np.clip(0.50 + (soft - 0.5) * 0.22, 0.30, 0.72)

    rng = np.random.default_rng(seed + 23)
    fiber_col = _hex_rgb("#DEC496")
    for _ in range(72):
        x0 = int(rng.integers(0, grid))
        y0 = int(rng.integers(0, grid))
        dx_step = int(rng.choice([-1, 0, 1, 1]))
        dy_step = int(rng.choice([-1, 0, 1]))
        if dx_step == 0 and dy_step == 0:
            dx_step = 1
        length = int(rng.integers(3, 8))
        for s in range(length):
            px = (x0 + dx_step * s) % grid
            py = (y0 + dy_step * s) % grid
            col_grid[py, px] = fiber_col
            height_grid[py, px] = 0.78

    rough_grid = np.full((grid, grid), 0.78, dtype=np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.2), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_bamboo_fence_pbr(grid: int = PIXEL_GRID, seed: int = 701) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Warm sunlit Kyoto bamboo privacy fence (16 crisp vertical culms with node rings & palm cord lashings!)."""
    pal = [
        _hex_rgb("#4B3B20"),  # 0: crisp culm crevice outline
        _hex_rgb("#735C32"),  # 1: shaded weathered bamboo
        _hex_rgb("#997F49"),  # 2: warm golden-tan bamboo
        _hex_rgb("#B99F62"),  # 3: sunlit honey bamboo
        _hex_rgb("#D8C182"),  # 4: warm bamboo ridge highlight
        _hex_rgb("#ECE0A8"),  # 5: bright node-ring rim gleam
    ]
    culms = 16
    cw = grid // culms  # 8 art-pixels per bamboo culm -> crisp vertical stalks at BOX uv_scale=0.68!
    yy, xx = np.mgrid[0:grid, 0:grid]
    c_idx = xx // cw
    lx = xx % cw

    rng = np.random.default_rng(seed)
    c_var = rng.uniform(-0.12, 0.12, size=culms).astype(np.float32)[c_idx]
    node_ys = rng.integers(12, 44, size=culms)

    # Cylindrical shading across each 8-px culm
    fx = (lx + 0.5) / cw
    cyl = np.sin(fx * math.pi)
    weather = _fbm(grid, [(4, 0.6), (10, 0.4)], seed + 41)

    field = np.clip(0.16 + cyl * 0.68 + c_var + (weather - 0.5) * 0.16, 0.04, 0.94)
    col_grid = _bayer_quantize(field, pal[1:5], dither=0.34)
    height_grid = np.clip(cyl * 0.85, 0.05, 0.90)
    ao_grid = np.ones((grid, grid), dtype=np.float32)

    # Crisp 1-px shadow crevice between adjacent bamboo stalks
    is_gap = lx == 0
    col_grid[is_gap] = pal[0]
    height_grid[is_gap] = 0.04
    ao_grid[is_gap] = 0.44

    # Staggered crisp 2-px horizontal bamboo node rings on each culm!
    for c in range(culms):
        x0, x1 = c * cw + 1, (c + 1) * cw
        for k in range(3):
            ny = (int(node_ys[c]) + k * 42) % grid
            col_grid[ny, x0:x1] = pal[0]
            col_grid[(ny + 1) % grid, x0:x1] = pal[5]
            height_grid[ny, x0:x1] = 0.25
            height_grid[(ny + 1) % grid, x0:x1] = 0.96

    # Horizontal split-bamboo rails + black palm cord knots (authentic Kyoto kenninji-gaki!)
    cord_dark = _hex_rgb("#2C2119")
    cord_mid = _hex_rgb("#543F2F")
    for cy in (32, 96):
        for dy in (-1, 0, 1):
            ry = (cy + dy) % grid
            col_grid[ry, :] = pal[2] if dy == 0 else pal[1]
            height_grid[ry, :] = 0.92 if dy == 0 else 0.72
        for knot_x in range(4, grid, 32):
            for dy in (-2, -1, 0, 1, 2):
                for dx in (-1, 0, 1):
                    col_grid[(cy + dy) % grid, (knot_x + dx) % grid] = cord_dark if ((dx + dy) % 2 == 0) else cord_mid
                    height_grid[(cy + dy) % grid, (knot_x + dx) % grid] = 0.98

    rough_grid = np.clip(0.48 + (1.0 - cyl) * 0.24, 0.42, 0.82)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=3.6), _pack_orm_pixel(rough_grid, metallic=0.0, ao_grid=ao_grid)


def _gen_pond_water_pbr(grid: int = PIXEL_GRID, seed: int = 841) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sparkling Studio Ghibli / HD-2D turquoise-teal pixel koi pond with crisp concentric ripples & glints!"""
    pal = [
        _hex_rgb("#2B626C"),  # 0: rich deep teal pond trough
        _hex_rgb("#3B7A84"),  # 1: mid Kyoto pond teal
        _hex_rgb("#4A8C94"),  # 2: signature cozy turquoise water
        _hex_rgb("#64AAB0"),  # 3: sunlit bright turquoise
        _hex_rgb("#8BCECE"),  # 4: shimmering pixel caustic ring
        _hex_rgb("#CCF5F0"),  # 5: crisp 1-px sparkling ripple glint!
    ]
    y = np.linspace(0.0, 1.0, grid, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, grid, endpoint=False, dtype=np.float32)[None, :]

    n1 = _fbm(grid, [(4, 0.58), (9, 0.42)], seed)
    n2 = _fbm(grid, [(6, 0.55), (14, 0.45)], seed + 37)
    caustic = np.exp(-(((n1 - n2) / 0.070) ** 2))

    # Crisp pixel-art concentric water ripples (tiled seamlessly via wrap)
    ripple_h = np.zeros((grid, grid), dtype=np.float32)
    ripple_crest = np.zeros((grid, grid), dtype=bool)
    for cx, cy, rads in [
        (0.28, 0.34, (0.06, 0.12, 0.19)),
        (0.74, 0.68, (0.05, 0.11, 0.17)),
        (0.56, 0.22, (0.04, 0.10)),
    ]:
        dx = ((x - cx + 0.5) % 1.0) - 0.5
        dy = ((y - cy + 0.5) % 1.0) - 0.5
        d = np.sqrt(dx * dx + dy * dy)
        for rad in rads:
            band = np.abs(d - rad)
            ripple_h += np.exp(-((band / 0.018) ** 2)) * 0.28
            # Crisp 1-pixel bright sparkle arc along upper-left side of each ripple ring
            ripple_crest |= (band < 0.0085) & ((dx + dy) < 0.06)

    field = np.clip(0.46 + (n1 - 0.5) * 0.44 + caustic * 0.34 + ripple_h * 0.35, 0.04, 0.94)
    col_grid = _bayer_quantize(field, pal[:5], dither=0.42)
    col_grid[ripple_crest] = pal[5]

    # Tiny crisp 1-px sunlit water diamond sparkles
    rng = np.random.default_rng(seed + 111)
    for _ in range(28):
        sy = int(rng.integers(0, grid))
        sx = int(rng.integers(0, grid))
        col_grid[sy, sx] = pal[5]
        if rng.random() < 0.45:
            col_grid[sy, (sx + 1) % grid] = pal[4]

    height_grid = np.clip(0.48 + (n1 - 0.5) * 0.28 + ripple_h * 0.55, 0.05, 0.98)
    rough_grid = np.full((grid, grid), 0.12, dtype=np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.8), _pack_orm_pixel(rough_grid, metallic=0.04)


def _gen_noren_pbr(grid: int = PIXEL_GRID, seed: int = 401) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 16-bit Kyoto aizome indigo linen noren curtain with razor-sharp pixel Seigaiha wave arcs!"""
    indigo_pal = ["#172542", "#22365E", "#2F4A7D", "#43639C"]
    wave_bright = _hex_rgb("#F4ECD8")
    wave_soft = _hex_rgb("#CBD4E2")

    yy, xx = np.mgrid[0:grid, 0:grid]
    y = yy.astype(np.float32) / grid
    x = xx.astype(np.float32) / grid

    cloth = _fbm(grid, [(4, 0.6), (10, 0.4)], seed)
    slub = ((xx % 2 == 0) ^ (yy % 2 == 0)).astype(np.float32) * 0.14
    field = np.clip(0.42 + (cloth - 0.5) * 0.36 + slub, 0.05, 0.95)
    col_grid = _bayer_quantize(field, indigo_pal, dither=0.35)

    # Crisp pixel-art Seigaiha overlapping concentric wave rings on lower 40% (v < 0.40)
    cols, rows = 4, 8
    wave_val = np.zeros((grid, grid), dtype=np.int32)
    for row in range(rows - 1, -1, -1):
        cy = (row - 0.15) / rows
        if cy > 0.46:
            continue
        x_off = 0.5 / cols if (row % 2 == 1) else 0.0
        for col_i in range(-1, cols + 2):
            cx = (col_i + 0.5) / cols + x_off
            dx = (x - cx) * cols
            dy = (y - cy) * rows * 0.52
            dist = np.sqrt(dx * dx + dy * dy)
            in_disk = dist <= 0.56
            ring = (
                (np.abs(dist - 0.14) < 0.042)
                | (np.abs(dist - 0.29) < 0.042)
                | (np.abs(dist - 0.44) < 0.042)
            )
            wave_val = np.where(in_disk, np.where(ring, 2, 0), wave_val)

    in_hem = yy < int(grid * 0.40)
    col_grid = np.where((wave_val == 2)[:, :, None] & in_hem[:, :, None], wave_bright, col_grid)
    # Crisp 2-px horizontal resist-dye band & subtle trim line
    band_y = int(grid * 0.41)
    col_grid[band_y : band_y + 2, :] = wave_bright
    col_grid[band_y - 2, :] = wave_soft

    height_grid = np.clip(0.48 + slub * 0.35 + (cloth - 0.5) * 0.18, 0.25, 0.80)
    rough_grid = np.full((grid, grid), 0.84, dtype=np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.5), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_sakura_petal_pbr(grid: int = PIXEL_GRID, seed: int = 551) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vibrant cheerful 16-bit pink-and-cream cherry blossom pixel texture!"""
    pal = [
        _hex_rgb("#D56E96"),  # 0: rose blossom depth
        _hex_rgb("#EE99B9"),  # 1: classic sakura blush pink
        _hex_rgb("#FFC0D6"),  # 2: bright cheerful cherry pink
        _hex_rgb("#FFE1EC"),  # 3: sunlit pale pink-cream
        _hex_rgb("#FFF7FA"),  # 4: pure cream-white petal tip
    ]
    n = _fbm(grid, [(4, 0.50), (10, 0.35), (20, 0.15)], seed)
    col_grid = _bayer_quantize(np.clip(0.58 + (n - 0.5) * 0.72, 0.02, 0.98), pal, dither=0.45)

    # Charming 5-pixel flower highlight clusters sprinkled across the blossom texture
    rng = np.random.default_rng(seed + 19)
    for _ in range(44):
        cy = int(rng.integers(2, grid - 2))
        cx = int(rng.integers(2, grid - 2))
        col_grid[cy, cx] = _hex_rgb("#FFD86B")  # tiny golden stamen pixel!
        for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            col_grid[cy + dy, cx + dx] = pal[4]

    height_grid = np.clip(0.45 + n * 0.45, 0.15, 0.92)
    rough_grid = np.full((grid, grid), 0.62, dtype=np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.5), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_foliage_pbr(grid: int = PIXEL_GRID, seed: int = 581) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Lush sunlit Studio Ghibli 16-bit emerald & spring-lime foliage pixel texture!"""
    pal = [
        _hex_rgb("#28522E"),  # 0: deep forest leaf shade
        _hex_rgb("#3F783C"),  # 1: rich Ghibli leaf green
        _hex_rgb("#5D9E49"),  # 2: vibrant sunlit emerald
        _hex_rgb("#82BC58"),  # 3: bright spring-lime highlight
        _hex_rgb("#AED46C"),  # 4: crisp sunlit leaf tip
    ]
    n = _fbm(grid, [(4, 0.45), (10, 0.35), (20, 0.20)], seed)
    yy, xx = np.mgrid[0:grid, 0:grid]
    vein = np.sin((xx * 0.35 + yy * 0.25)) * 0.14
    col_grid = _bayer_quantize(np.clip(0.54 + (n - 0.5) * 0.65 + vein, 0.02, 0.98), pal, dither=0.42)
    height_grid = np.clip(0.45 + n * 0.38 + vein * 0.4, 0.15, 0.90)
    rough_grid = np.full((grid, grid), 0.56, dtype=np.float32)
    return _upscale_nearest(col_grid), _pixel_height_to_normal(height_grid, strength=1.8), _pack_orm_pixel(rough_grid, metallic=0.0)


def _gen_kakejiku_rgb(grid: int = PIXEL_GRID) -> np.ndarray:
    """Handcrafted 16-bit pixel-art Japanese Kakejiku sumi-e mountain, pine & coral-sun hanging scroll!"""
    img = np.zeros((grid, grid, 3), dtype=np.float32)
    yy, xx = np.mgrid[0:grid, 0:grid]

    # 1. Warm gold-sage Kyoto brocade silk mount with delicate pixel diamond pattern
    silk_a = _hex_rgb("#CBB98D")
    silk_b = _hex_rgb("#B6A377")
    silk_dot = _hex_rgb("#DFD1AA")
    img[:, :] = silk_a
    img[(xx + yy) % 4 == 0] = silk_b
    img[(xx % 8 == 0) & (yy % 8 == 0)] = silk_dot

    # 2. Inner dark-wood trim border & aged cream washi painting canvas (x in [14..114], y in [18..110])
    x0, x1, y0, y1 = 14, grid - 14, 18, grid - 18
    img[y0 - 2 : y1 + 2, x0 - 2 : x1 + 2] = _hex_rgb("#5A4736")
    img[y0 - 1 : y1 + 1, x0 - 1 : x1 + 1] = _hex_rgb("#9E8762")

    # Warm Bayer-dithered sumi-e parchment sky inside scroll
    yn = np.clip((yy.astype(np.float32) - y0) / max(1, y1 - y0), 0.0, 1.0)
    paper_pal = ["#E2D2B4", "#EFE3CA", "#F7EED8"]
    paper_bg = _bayer_quantize(0.25 + yn * 0.72, paper_pal, dither=0.40)
    img[y0:y1, x0:x1] = paper_bg[y0:y1, x0:x1]

    # 3. Glowing warm vermilion-coral morning sun disc (upper center-right)
    sx, sy, sr = 76, 86, 10
    sun_mask = ((xx - sx) ** 2 + (yy - sy) ** 2) <= sr * sr
    sun_inner = ((xx - sx + 1) ** 2 + (yy - sy - 1) ** 2) <= (sr - 3) ** 2
    img[sun_mask] = _hex_rgb("#DE5A3C")
    img[sun_inner] = _hex_rgb("#F27C52")

    # 4. Misty layered Kyoto sumi-e ink mountains (far -> mid -> near peak!)
    xn = (xx.astype(np.float32) - x0) / max(1, x1 - x0)
    m_far = y0 + 26 + 18 * np.exp(-((xn - 0.34) / 0.22) ** 2) + 14 * np.exp(-((xn - 0.78) / 0.24) ** 2)
    m_mid = y0 + 18 + 24 * np.exp(-((xn - 0.56) / 0.20) ** 2) + 8 * np.sin(xn * 11.0) * 0.4
    m_near = y0 + 10 + 16 * np.exp(-((xn - 0.22) / 0.18) ** 2) + 12 * np.exp(-((xn - 0.84) / 0.16) ** 2)

    in_canvas = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
    img[in_canvas & (yy < m_far)] = _hex_rgb("#969A96")
    # Bayer valley mist band!
    mist_band = in_canvas & (yy < m_far - 5) & (yy > m_mid) & (_bayer_tile(grid, grid) > 0.45)
    img[mist_band] = _hex_rgb("#E2D6BE")
    img[in_canvas & (yy < m_mid)] = _hex_rgb("#5B6368")
    img[in_canvas & (yy < m_near)] = _hex_rgb("#2E343C")

    # 5. Gnarled pixel sumi-e pine branch arching from left border + pixel pine needles
    branch_pts = [(16, 94), (24, 92), (32, 88), (40, 86), (48, 82), (56, 83), (62, 80)]
    for i in range(len(branch_pts) - 1):
        ax, ay = branch_pts[i]
        bx, by = branch_pts[i + 1]
        for t in np.linspace(0.0, 1.0, 12):
            px, py = int(round(ax + (bx - ax) * t)), int(round(ay + (by - ay) * t))
            img[py : py + 2, px : px + 2] = _hex_rgb("#2B2624")
    for cx, cy in [(30, 92), (44, 88), (58, 84)]:
        for dy in range(-4, 5):
            for dx in range(-7, 8):
                if (dx / 7.0) ** 2 + (dy / 3.8) ** 2 <= 1.0 and ((dx + dy) % 2 == 0 or abs(dy) <= 1):
                    img[cy + dy, cx + dx] = _hex_rgb("#35523D") if dy >= 0 else _hex_rgb("#22382B")

    # 6. Delicate vertical sumi calligraphy strokes + crisp vermilion pixel hanko seal!
    ink = _hex_rgb("#242428")
    for cx_c, y_top, y_bot in [(98, 96, 82), (98, 76, 66), (92, 94, 78)]:
        img[y_bot:y_top, cx_c : cx_c + 2] = ink
        img[y_bot + 3, cx_c - 1 : cx_c + 3] = ink
    img[24:31, 93:100] = _hex_rgb("#D63C2B")
    img[26:29, 95:98] = _hex_rgb("#F2E5C8")

    return _upscale_nearest(img)


def _gen_night_sky_rgb(grid: int = PIXEL_GRID, seed: int = 901) -> np.ndarray:
    """Crisp 16-bit pixel-art Kyoto starry midnight sky with Bayer gradient, lunar halo & mountain silhouette!"""
    pal = [
        _hex_rgb("#0E183A"),  # 0: deep zenith midnight indigo
        _hex_rgb("#162859"),  # 1: rich starry indigo
        _hex_rgb("#233D7C"),  # 2: luminous cobalt twilight
        _hex_rgb("#34559E"),  # 3: horizon moonlit indigo-blue
        _hex_rgb("#5275BC"),  # 4: soft silver-blue lunar halo
    ]
    yy, xx = np.mgrid[0:grid, 0:grid]
    y = yy.astype(np.float32) / grid
    x = xx.astype(np.float32) / grid

    # Bayer-dithered sky gradient + concentric lunar halo behind moon (around x=0.58, y=0.64)
    dist_moon = np.sqrt((x - 0.58) ** 2 + (y - 0.64) ** 2)
    halo = np.exp(-((dist_moon / 0.24) ** 2)) * 0.56
    mist = _fbm(grid, [(4, 0.6), (9, 0.4)], seed)
    field = np.clip((1.0 - y) * 0.68 + halo + (mist - 0.5) * 0.14, 0.0, 0.98)
    img = _bayer_quantize(field, pal, dither=0.44)

    # Crisp 1-px & 4-point '+' sparkle pixel stars!
    rng = np.random.default_rng(seed + 13)
    star_gold = _hex_rgb("#FFF6CE")
    star_blue = _hex_rgb("#CFE4FF")
    star_dim = _hex_rgb("#88AEE8")
    for i in range(72):
        sx = int(rng.integers(4, grid - 4))
        sy = int(rng.integers(int(grid * 0.26), grid - 4))
        if i < 14:
            # 4-point pixel sparkle star!
            img[sy, sx] = star_gold
            for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                img[sy + dy, sx + dx] = star_blue
            if i < 5:
                for dy, dx in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
                    img[sy + dy, sx + dx] = star_dim
        else:
            img[sy, sx] = star_gold if (i % 3 == 0) else (star_blue if (i % 3 == 1) else star_dim)

    # Crisp layered pixel-art Kyoto distant mountain silhouettes at bottom
    hill1 = (0.23 + 0.06 * np.sin(x * 5.2 + 0.7) + 0.025 * np.cos(x * 11.0)) * grid
    hill2 = (0.14 + 0.04 * np.sin(x * 7.5 + 2.1)) * grid
    img[yy < hill1] = _hex_rgb("#142447")
    img[yy < hill2] = _hex_rgb("#0B152D")
    return _upscale_nearest(img)


def _gen_sunset_sky_rgb(grid: int = PIXEL_GRID, seed: int = 951) -> np.ndarray:
    """Dreamy Studio Ghibli 16-bit sunset-rose, warm coral & twilight-lavender pixel sky with puffy clouds!"""
    sky_pal = [
        _hex_rgb("#353973"),  # 0: rich twilight indigo zenith
        _hex_rgb("#5D5094"),  # 1: dreamy dusk violet
        _hex_rgb("#9E5E96"),  # 2: deep twilight rose-lavender
        _hex_rgb("#DA748B"),  # 3: warm sunset rose
        _hex_rgb("#F49D7E"),  # 4: glowing coral apricot
        _hex_rgb("#FFD494"),  # 5: warm golden horizon
    ]
    yy, xx = np.mgrid[0:grid, 0:grid]
    y = yy.astype(np.float32) / grid
    x = xx.astype(np.float32) / grid

    # Note: Garden backdrop spans Z=2.1..6.2 and camera mainly sees lower-middle Z=2.4..3.8 (y in [0.08..0.45])!
    # Compress the sunset transition cleanly into y in [0.0..0.55] so rose, lavender & violet ALL shine in-frame!
    field = np.clip(1.0 - (y / 0.58) ** 0.92, 0.0, 1.0)
    img = _bayer_quantize(field, sky_pal, dither=0.46)

    # Hand-sculpted puffy pixel-art Ghibli sunset clouds sitting cleanly in the mid-sky band!
    c_noise = _fbm(grid, [(3, 0.55), (7, 0.30), (14, 0.15)], seed)
    cloud_shape = c_noise - np.abs(y - 0.26) * 1.15 + 0.05 * np.sin(x * 6.283)
    bayer = _bayer_tile(grid, grid)
    c_top = _hex_rgb("#8C629E")
    c_mid = _hex_rgb("#EE9A98")
    c_bot = _hex_rgb("#FFE1B0")

    in_cloud = (cloud_shape + (bayer - 0.5) * 0.06) > 0.45
    c_light = np.roll(cloud_shape, -3, axis=0) - cloud_shape
    img = np.where(in_cloud[:, :, None], c_mid, img)
    img = np.where((in_cloud & (c_light > 0.015))[:, :, None], c_bot, img)
    img = np.where((in_cloud & (c_light < -0.025))[:, :, None], c_top, img)

    # Delicate twinkling twilight pixel stars in the upper violet sky!
    rng = np.random.default_rng(seed + 41)
    for _ in range(36):
        sx = int(rng.integers(4, grid - 4))
        sy = int(rng.integers(int(grid * 0.32), grid - 4))
        if not in_cloud[sy, sx]:
            img[sy, sx] = _hex_rgb("#FFF4D4")
    return _upscale_nearest(img)


def _gen_day_sky_rgb(grid: int = PIXEL_GRID, seed: int = 977) -> np.ndarray:
    """Bright joyful Studio Ghibli 16-bit sky-blue & sunset-peach pixel sky with puffy cream clouds!"""
    sky_pal = [
        _hex_rgb("#2E6FB8"),  # 0: deep Ghibli azure zenith
        _hex_rgb("#4C93D6"),  # 1: bright afternoon sky blue
        _hex_rgb("#7CC0EC"),  # 2: luminous clear sky blue
        _hex_rgb("#C9E2EE"),  # 3: soft horizon sky
        _hex_rgb("#FFCAA0"),  # 4: warm golden-peach horizon
    ]
    yy, xx = np.mgrid[0:grid, 0:grid]
    y = yy.astype(np.float32) / grid
    field = np.clip((1.0 - y) ** 1.45, 0.0, 1.0)
    img = _bayer_quantize(field, sky_pal, dither=0.44)

    # Crisp discrete puffy Ghibli cumulus clouds leaving plenty of vibrant blue sky visible!
    c_noise = _fbm(grid, [(3, 0.56), (7, 0.30), (14, 0.14)], seed)
    cloud_shape = c_noise - np.abs(y - 0.48) * 0.55
    bayer = _bayer_tile(grid, grid)
    in_cloud = (cloud_shape + (bayer - 0.5) * 0.05) > 0.50
    c_shade = np.roll(cloud_shape, 3, axis=0) - cloud_shape
    img = np.where(in_cloud[:, :, None], _hex_rgb("#FFF9EE"), img)
    img = np.where((in_cloud & (c_shade < -0.020))[:, :, None], _hex_rgb("#F7D4BC"), img)
    return _upscale_nearest(img)


def _gen_props_atlas_rgb(grid: int = PIXEL_GRID) -> np.ndarray:
    """Crisp 16-bit 4x4 pixel-art prop swatch atlas (32x32 native art-pixels per cell -> 512x512!).

    Grid indices (col 0..3 left-to-right, row 0..3 bottom-to-top):
      row 0 (Books):    0=crimson leather, 1=cobalt cloth, 2=forest sage, 3=golden ochre
      row 1 (Ceramics): 4=warm parchment/cream, 5=charcoal stoneware, 6=matcha celadon, 7=warm terracotta
      row 2 (Accents):  8=warm silk mount, 9=sumi charcoal ink, 10=vibrant vermilion torii, 11=cocoa leather
      row 3 (Koi/Plum): 12=koi vibrant orange, 13=koi pearl ivory, 14=koi bright gold, 15=berry plum book
    """
    cell_palettes = [
        # Row 0: Books (3-color ramps + gold/cream spine band!)
        (["#782422", "#A83834", "#CA5449"], "#F2CF78", "book"),
        (["#223862", "#36568E", "#5276B4"], "#F2DFB4", "book"),
        (["#285034", "#3F784D", "#5E9B66"], "#F2DFB4", "book"),
        (["#92611E", "#C88E34", "#E6B254"], "#FFF0C8", "book"),
        # Row 1: Ceramics & Parchment
        (["#CBB792", "#E6D7B8", "#F7EED8"], "#FFF9EC", "ceramic"),
        (["#30373F", "#48515B", "#66717D"], "#94A0AC", "ceramic"),
        (["#477A5C", "#68A57E", "#8EC59E"], "#CBEAD2", "ceramic"),
        (["#92432A", "#C86542", "#E48662"], "#F6B494", "ceramic"),
        # Row 2: Silk, Ink, Vermilion Torii, Cocoa Book
        (["#BCA87E", "#DDD0AA", "#F0E4C4"], "#FFF6DF", "ceramic"),
        (["#17191F", "#262A32", "#3B404C"], "#585E6C", "ceramic"),
        (["#9E2816", "#D9432B", "#F26242"], "#FF8A65", "wood"),
        (["#4A2E22", "#6E4836", "#8E614B"], "#E8C882", "book"),
        # Row 3: Sparkling Pixel Koi & Berry Plum Book
        (["#D44214", "#FF6B28", "#FF9B52"], "#FFF5E4", "koi_orange"),
        (["#DDD0B6", "#F7EFE0", "#FFFFFF"], "#FF6328", "koi_pearl"),
        (["#C47E12", "#F2B226", "#FFD75E"], "#FFF5C0", "koi_gold"),
        (["#5C2A3E", "#8A435F", "#AC5D7C"], "#F2D4A0", "book"),
    ]
    img = np.zeros((grid, grid, 3), dtype=np.float32)
    cell = grid // 4  # 32 art-pixels per cell!
    noise = _fbm(grid, [(8, 0.6), (20, 0.4)], 777)
    for idx, (ramp, accent_hex, kind) in enumerate(cell_palettes):
        row = idx // 4
        col = idx % 4
        y0, y1 = row * cell, (row + 1) * cell
        x0, x1 = col * cell, (col + 1) * cell
        n = noise[y0:y1, x0:x1]
        cy, cx = np.mgrid[0:cell, 0:cell]
        accent = _hex_rgb(accent_hex)

        if kind == "book":
            # Subtle vertical book-spine rounding + crisp horizontal gold/cream pixel bands!
            curve = np.sin(((cx + 0.5) / cell) * math.pi)
            tile = _bayer_quantize(np.clip(0.22 + curve * 0.62 + (n - 0.5) * 0.22, 0.0, 1.0), ramp, dither=0.35)
            for by in (7, 8, cell - 9, cell - 8):
                tile[by, 2 : cell - 2] = accent
            tile[0:2, :] = _hex_rgb(ramp[0])
            tile[cell - 2 : cell, :] = _hex_rgb(ramp[0])
        elif kind == "wood":
            # Vibrant Japanese lacquered vermilion torii wood grain!
            grain_h = 0.5 + 0.3 * np.sin(cy * 0.9 + n * 4.0)
            tile = _bayer_quantize(np.clip(grain_h, 0.0, 1.0), ramp, dither=0.36)
            tile[cy % 8 == 0] = _hex_rgb(ramp[0])
            tile[cy % 8 == 1] = accent
        elif kind.startswith("koi"):
            # Crisp pixel koi scales + iconic kohaku blotches!
            scale_pat = ((cx + (cy % 4)) % 4 == 0).astype(np.float32) * 0.25
            tile = _bayer_quantize(np.clip(0.55 + (n - 0.5) * 0.45 + scale_pat, 0.0, 1.0), ramp, dither=0.30)
            if kind in ("koi_orange", "koi_pearl"):
                spot = (((cx - 12) ** 2 + (cy - 14) ** 2) < 34) | (((cx - 22) ** 2 + (cy - 22) ** 2) < 22)
                tile[spot] = accent
        else:
            # Hand-thrown glazed ceramic with subtle vertical sheen + kiln speckles!
            sheen = np.exp(-(((cx - 10) / 7.0) ** 2)) * 0.35
            tile = _bayer_quantize(np.clip(0.45 + (n - 0.5) * 0.35 + sheen, 0.0, 1.0), ramp, dither=0.38)
            tile[(cx == 9) & (cy >= 8) & (cy <= 22) & (cy % 2 == 0)] = accent

        img[y0:y1, x0:x1] = tile
    return _upscale_nearest(img)


def _pack_png_image(
    name: str,
    rgb: np.ndarray,
    tmp_dir: Path,
    colorspace: str = "sRGB",
    quant_step: int = 1,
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
# HD-2D Pixel-Art PBR Material Library (100% 'Closest' -> glTF magFilter=9728 NEAREST!)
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
        col_q: int = 1,
        nrm_q: int = 1,
        orm_q: int = 1,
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
        quant_step: int = 1,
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
        normal_strength: float = 0.88,
        emission_srgb: tuple[float, float, float] | None = None,
        emission_strength: float = 0.0,
        use_tex_emission: bool = False,
        backface_cull: bool = False,
        alpha: float = 1.0,
        col_q: int = 1,
        nrm_q: int = 1,
        orm_q: int = 1,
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
        tex_col.interpolation = "Closest"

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

        # Pixel-Stepped Tangent-Space Normal Map (NEAREST sampler!)
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.image = i_nrm
        tex_nrm.interpolation = "Closest"
        nrm_node = nt.nodes.new("ShaderNodeNormalMap")
        nrm_node.space = "TANGENT"
        nrm_node.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
        nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

        # Packed Pixel ORM (G=Roughness, B=Metallic, NEAREST sampler!)
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        tex_orm.image = i_orm
        tex_orm.interpolation = "Closest"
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
        roughness: float = 0.90,
        quant_step: int = 1,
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
        tex.interpolation = "Closest"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if emission_strength > 0.0:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        self._mats[name] = mat
        return mat

    # --- Curated HD-2D Studio Ghibli Kyoto Architectural Pixel-PBR Presets ---
    def floor_planks(
        self,
        name: str = "mat_cedar_floor",
        tint: tuple[float, float, float] | None = None,
        rough_min: float = 0.44,
        rough_max: float = 0.64,
        normal_strength: float = 0.92,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            "pbr_wood_planks",
            lambda: _gen_wood_planks_pbr(seed=201, planks=4, rough_min=rough_min, rough_max=rough_max),
            tint=tint,
            normal_strength=normal_strength,
        )

    def timber(
        self,
        name: str = "mat_cedar_dark",
        tint: tuple[float, float, float] | None = (0.76, 0.66, 0.58),
        normal_strength: float = 0.84,
        backface_cull: bool = False,
    ) -> bpy.types.Material:
        # Clean continuous architectural timber (zero floorboard butt-joints across beams/posts!)
        return self.pbr(
            name,
            "pbr_wood_timber",
            lambda: _gen_wood_timber_pbr(seed=233, rough_min=0.58, rough_max=0.78),
            tint=tint,
            normal_strength=normal_strength,
            backface_cull=backface_cull,
        )

    def ceiling_wood(
        self,
        name: str = "mat_ceiling_cedar",
        tint: tuple[float, float, float] = (0.72, 0.62, 0.54),
    ) -> bpy.types.Material:
        """Single-sided downward-facing pixel timber ceiling (`use_backface_culling = True`)."""
        return self.timber(name=name, tint=tint, normal_strength=0.84, backface_cull=True)

    def tatami(self) -> bpy.types.Material:
        return self.pbr(
            "mat_tatami",
            "pbr_tatami",
            lambda: _gen_tatami_pbr(seed=101),
            normal_strength=0.92,
        )

    def heri(self, name: str = "mat_heri_indigo", style: str = "indigo") -> bpy.types.Material:
        return self.pbr(
            name,
            f"pbr_heri_{style}",
            lambda: _gen_heri_pbr(style=style),
            normal_strength=0.65,
        )

    def plaster(
        self,
        name: str = "mat_plaster_wall",
        palette_hex: list[str] | None = None,
        tint: tuple[float, float, float] | None = None,
        seed: int = 301,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            f"pbr_plaster_{seed}",
            lambda: _gen_plaster_pbr(palette_hex=palette_hex, seed=seed, vertical_patina=True),
            tint=tint,
            normal_strength=0.72,
        )

    def wet_slate(
        self,
        name: str = "mat_wet_slate",
        tint: tuple[float, float, float] | None = None,
        moss_amount: float = 0.34,
        tiles: int = 3,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            f"pbr_slate_{tiles}_{int(moss_amount * 100)}",
            lambda: _gen_wet_slate_pbr(seed=611, tiles=tiles, moss_amount=moss_amount),
            tint=tint,
            normal_strength=0.98,
        )

    def kitchen_tile(self) -> bpy.types.Material:
        return self.pbr(
            "mat_kitchen_tile",
            "pbr_kitchen_tile",
            lambda: _gen_kitchen_tile_pbr(seed=641),
            normal_strength=0.96,
        )

    def shoji_washi(
        self,
        name: str = "mat_shoji_washi",
        tint: tuple[float, float, float] | None = None,
        emission: float = 0.46,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            "pbr_shoji_washi",
            lambda: _gen_washi_pbr(seed=501),
            tint=tint,
            normal_strength=0.45,
            emission_strength=emission,
            use_tex_emission=True,
        )

    def bamboo_fence(self) -> bpy.types.Material:
        return self.pbr(
            "mat_bamboo_fence",
            "pbr_bamboo_fence",
            lambda: _gen_bamboo_fence_pbr(seed=701),
            normal_strength=1.05,
        )

    def pond_water(self) -> bpy.types.Material:
        return self.pbr(
            "mat_pond_water",
            "pbr_pond_water",
            lambda: _gen_pond_water_pbr(seed=841),
            normal_strength=0.68,
            emission_strength=0.18,
            use_tex_emission=True,
            alpha=0.70,
        )

    def noren(self) -> bpy.types.Material:
        return self.pbr(
            "mat_noren_indigo",
            "pbr_noren",
            lambda: _gen_noren_pbr(seed=401),
            normal_strength=0.58,
        )

    def sakura_petal(self) -> bpy.types.Material:
        return self.pbr(
            "mat_sakura_petal",
            "pbr_sakura_petal",
            lambda: _gen_sakura_petal_pbr(seed=551),
            normal_strength=0.45,
            emission_strength=0.18,
            use_tex_emission=True,
        )

    def foliage(
        self,
        name: str = "mat_foliage_dark",
        tint: tuple[float, float, float] | None = None,
    ) -> bpy.types.Material:
        return self.pbr(
            name,
            "pbr_foliage",
            lambda: _gen_foliage_pbr(seed=581),
            tint=tint,
            normal_strength=0.55,
        )

    def kakejiku(self) -> bpy.types.Material:
        return self.unlit_tex(
            "mat_kakejiku_scroll",
            "tex_kakejiku_scroll",
            _gen_kakejiku_rgb,
            emission_strength=0.10,
            roughness=0.82,
        )

    def props_atlas(self, roughness: float = 0.56, name: str = "mat_props_atlas") -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Roughness"].default_value = roughness
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = self._get_single_image("tex_props_atlas", _gen_props_atlas_rgb)
        tex.interpolation = "Closest"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        self._mats[name] = mat
        return mat

    def dusk_sky(self, emission: float = 0.92) -> bpy.types.Material:
        return self.unlit_tex("mat_dusk_sky", "tex_sunset_sky", _gen_sunset_sky_rgb, emission_strength=emission)

    def day_sky(self, emission: float = 0.95) -> bpy.types.Material:
        return self.unlit_tex("mat_day_sky", "tex_day_sky", _gen_day_sky_rgb, emission_strength=emission)

    def night_sky(self, emission: float = 0.98) -> bpy.types.Material:
        return self.unlit_tex("mat_night_sky", "tex_night_sky", _gen_night_sky_rgb, emission_strength=emission)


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
    """Gnarled cherry tree with smooth curving weeping boughs + crisp 16-bit pixel sakura petals & leaves!"""
    m_bark = bark_mat if bark_mat is not None else mats.timber(name="mat_cherry_bark", tint=(0.48, 0.34, 0.28), normal_strength=1.05)
    m_petal = mats.sakura_petal()
    m_leaf = mats.foliage("mat_foliage_dark")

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

    # Curated <=16 materials -> <=16 draw calls! Warm Studio Ghibli Kyoto HD-2D Palette!
    m_floor = mats.floor_planks("mat_cedar_floor", tint=None, rough_min=0.44, rough_max=0.64)
    m_cedar = mats.timber("mat_cedar_dark", tint=(0.76, 0.62, 0.52), normal_strength=0.86)
    m_ceil = mats.ceiling_wood("mat_ceiling_cedar", tint=(0.74, 0.60, 0.50))
    m_plaster = mats.plaster(
        "mat_plaster_wall",
        palette_hex=["#C8B692", "#D8C7A5", "#E2D3B2", "#EFE4CA", "#F9F1DE"],
        seed=301,
    )
    m_courtyard_wall = m_plaster
    m_heri = mats.heri("mat_heri_indigo", style="indigo")
    m_washi = mats.shoji_washi("mat_shoji_washi", tint=None, emission=0.48)
    m_noren = mats.noren()
    m_slate = mats.wet_slate("mat_wet_slate", moss_amount=0.22, tiles=3)
    m_bamboo = mats.bamboo_fence()
    m_iron = mats.solid("mat_dark_iron", (0.20, 0.19, 0.21), roughness=0.44, metallic=0.80)
    m_lamp_glow = mats.solid(
        "mat_warm_lamp", (1.0, 0.92, 0.70), roughness=0.42,
        emission_srgb=(1.0, 0.84, 0.48), emission_strength=3.0,
    )
    m_kake = mats.kakejiku()
    m_atlas = mats.props_atlas(roughness=0.56)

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

    # Handcrafted 16-bit pixel-art Kakejiku sumi-e mountain & pine hanging scroll on right back bay!
    rb.box("kake_canvas", 1.16, 1.74, by0 - 0.020, by0 - 0.005, 0.88, 2.04, m_kake, uv_mode="PLANAR_XZ")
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
    rb.box("court_bamboo_L", -4.30, -4.22, -3.20, 2.55, -0.04, 1.95, m_bamboo, uv_mode="BOX", uv_scale=0.68)
    rb.box("court_bamboo_B", -4.30, lx0, 2.48, 2.56, -0.04, 1.95, m_bamboo, uv_mode="BOX", uv_scale=0.68)
    rb.box("court_fence_capL", -4.33, -4.18, -3.20, 2.58, 1.94, 2.02, m_cedar, bevel=0.006)
    rb.box("court_fence_capB", -4.33, lx0, 2.44, 2.58, 1.94, 2.02, m_cedar, bevel=0.006)
    # Mossy boulders, stepping stones & glowing Kyoto Toro lantern positioned DEAD-CENTER along Play Camera shoji sightline!
    for idx, (sx, sy, rad) in enumerate([(-2.82, 0.85, 0.22), (-2.94, 0.25, 0.21), (-2.86, -0.45, 0.23)]):
        rb.cylinder(f"c_step_{idx}", (sx, sy, -0.015), rad, rad * 0.94, 0.045, m_slate, segments=9, smooth=False)
    rb.rock("c_rock_1", (-3.65, 1.85, 0.16), (0.38, 0.34, 0.26), m_slate, subdivisions=2, deform_seed=71, smooth=False)
    rb.rock("c_rock_2", (-3.35, 0.35, 0.11), (0.28, 0.32, 0.18), m_slate, subdivisions=2, deform_seed=83, smooth=False)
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

    # Curated <=16 materials -> <=16 draw calls! Warm Studio Ghibli Kyoto Sakura Garden HD-2D Palette!
    m_engawa = mats.floor_planks("mat_engawa_cedar", tint=(1.0, 0.94, 0.88), rough_min=0.40, rough_max=0.60)
    m_yakisugi = mats.timber("mat_yakisugi", tint=(0.56, 0.46, 0.40), normal_strength=0.95)
    m_cedar = mats.timber("mat_cedar_dark", tint=(0.78, 0.64, 0.54), normal_strength=0.86)
    m_eaves = mats.ceiling_wood("mat_veranda_eaves", tint=(0.68, 0.55, 0.46))
    m_plaster = mats.plaster(
        "mat_exterior_stucco",
        palette_hex=["#B9A98D", "#CCC0A4", "#DDD1B6", "#ECE2C9", "#F7EEDC"],
        seed=307,
    )
    m_washi = mats.shoji_washi("mat_shoji_warm", tint=(1.0, 0.96, 0.88), emission=0.52)
    m_tatami = mats.tatami()
    m_heri = mats.heri("mat_heri_forest", style="forest")
    m_slate = mats.wet_slate("mat_mossy_stone", moss_amount=0.26, tiles=0)
    m_bamboo = mats.bamboo_fence()
    m_water = mats.pond_water()
    m_dusk_sky = mats.dusk_sky(emission=0.95)
    m_glow = mats.solid(
        "mat_lantern_flame", (1.0, 0.92, 0.68), roughness=0.38,
        emission_srgb=(1.0, 0.82, 0.42), emission_strength=3.4,
    )
    m_atlas = mats.props_atlas(roughness=0.42)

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

    # Organic faceted mossy Kyoto garden boulders lining the pond edge (varied natural silhouettes, NOT identical balls!)
    rng = np.random.default_rng(303)
    boulder_specs = [
        (-4.22, -2.20, 0.46, 0.32, 0.20), (-4.30, -1.05, 0.54, 0.38, 0.28),
        (-4.24, 0.20, 0.42, 0.48, 0.22), (-4.18, 1.40, 0.56, 0.42, 0.34),
        (-4.06, 2.58, 0.62, 0.46, 0.38), (-3.50, 3.45, 0.48, 0.36, 0.26),
        (-2.45, 3.55, 0.54, 0.34, 0.22), (-1.40, 3.52, 0.44, 0.38, 0.26),
        (-0.35, 3.50, 0.50, 0.32, 0.20), (0.58, 3.25, 0.36, 0.34, 0.22),
        (0.68, 2.38, 0.30, 0.34, 0.16), (-2.24, 1.82, 0.24, 0.18, 0.12),
        (-2.26, 0.28, 0.20, 0.24, 0.10), (-1.08, 2.02, 0.28, 0.16, 0.11),
        (-2.85, -1.78, 0.38, 0.24, 0.14), (-3.62, -2.75, 0.44, 0.30, 0.20),
    ]
    for idx, (rx, ry, sx, sy, sz) in enumerate(boulder_specs):
        rb.rock(
            f"pond_boulder_{idx}", (rx, ry, -0.06 + sz * 0.32), (sx, sy, sz),
            m_slate, subdivisions=2, deform_seed=400 + idx * 17, deform_amp=0.30,
            rot_euler=(0.0, 0.0, float(rng.uniform(0, math.pi))), smooth=False,
        )

    # Lush 16-bit pixel notched lily pads + delicate pink-and-cream lotus blossoms!
    m_foliage = mats.foliage("mat_foliage_dark")
    m_petal_lotus = mats.sakura_petal()
    bm_lilies = bmesh.new()
    bm_lotus = bmesh.new()
    lily_specs = [
        (-2.95, 0.55, 0.22, 0.4), (-3.28, 0.22, 0.17, 1.8), (-2.80, -0.55, 0.20, 2.5),
        (-2.75, 1.85, 0.23, 0.9), (-1.65, 2.68, 0.24, 1.3), (-1.30, 2.45, 0.17, 3.1),
        (-0.28, 2.75, 0.21, 2.1), (-3.45, 1.45, 0.19, 0.2),
    ]
    for l_idx, (lx, ly, rad, ang) in enumerate(lily_specs):
        segs = 14
        # Slightly cupped 2-ring flat pad with V-notch
        c_v = bm_lilies.verts.new((lx, ly, -0.034))
        mid_ring, out_ring = [], []
        for s in range(segs):
            a = ang + 0.30 + (2.0 * math.pi - 0.48) * (s / (segs - 1))
            mid_ring.append(bm_lilies.verts.new((lx + math.cos(a) * rad * 0.62, ly + math.sin(a) * rad * 0.62, -0.035)))
            out_ring.append(bm_lilies.verts.new((lx + math.cos(a) * rad, ly + math.sin(a) * rad, -0.030)))
        for s in range(segs - 1):
            bm_lilies.faces.new((c_v, mid_ring[s], mid_ring[s + 1]))
            bm_lilies.faces.new((mid_ring[s], out_ring[s], out_ring[s + 1], mid_ring[s + 1]))
        if l_idx in (0, 4):
            _add_sakura_blossom_to_bm(bm_lotus, Vector((lx, ly, -0.015)), Vector((0.0, -0.25, 1.0)), 0.082, rng)
            _add_sakura_blossom_to_bm(bm_lotus, Vector((lx, ly, -0.002)), Vector((0.0, -0.15, 1.0)), 0.056, rng)
    rb._finalize_bm(bm_lilies, "lily_pads", m_foliage, uv_mode="BOX", uv_scale=2.2, smooth=False, recalc_normals=False)
    rb._finalize_bm(bm_lotus, "pond_lotus", m_petal_lotus, uv_mode="BOX", uv_scale=4.0, smooth=False, recalc_normals=False)

    # Vibrant Pixel Koi Fish gliding brightly just below the sparkling turquoise water!
    koi_specs = [
        ((-2.92, -0.15, -0.062), 0.72, 1.32, 12, 13),
        ((-3.15, 1.20, -0.064), -0.55, 1.24, 13, 12),
        ((-0.88, 2.65, -0.062), 0.18, 1.34, 12, 13),
        ((-2.05, 2.75, -0.062), 2.60, 1.22, 14, 13),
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

    # 3. Authentic Charred-Cedar (Yakisugi) & Warm Kyoto Bamboo Courtyard Fence (crisp vertical culms!)
    rb.box("fence_bamboo_B", -4.60, 2.35, 3.68, 3.76, -0.05, 1.85, m_bamboo, uv_mode="BOX", uv_scale=0.68)
    rb.box("fence_yaki_B_low", -4.60, 2.35, 3.62, 3.70, -0.10, 0.55, m_yakisugi, uv_scale=0.65)
    rb.box("fence_cap_B", -4.64, 2.38, 3.60, 3.80, 1.84, 1.94, m_yakisugi, bevel=0.008)
    for bpx in (-4.45, -3.20, -1.95, -0.70, 0.55, 1.80):
        rb.box(f"fence_post_B_{bpx:+.1f}", bpx - 0.05, bpx + 0.05, 3.60, 3.78, -0.10, 2.02, m_yakisugi, bevel=0.006)
    rb.box("fence_bamboo_L", -4.64, -4.56, FLOOR_FRONT_Y, 3.75, -0.05, 1.85, m_bamboo, uv_mode="BOX", uv_scale=0.68)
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
            ([(-3.00, 2.62, 2.52), (-2.05, 2.68, 2.92), (-1.05, 2.62, 2.92), (-0.15, 2.48, 2.68)], [0.062, 0.044, 0.028, 0.016]),
            ([(-2.35, 2.65, 2.75), (-1.45, 2.50, 2.78), (-0.65, 2.45, 2.52)], [0.044, 0.030, 0.016]),
            ([(-3.35, 2.78, 2.20), (-2.65, 2.35, 2.66), (-1.90, 1.88, 2.68)], [0.052, 0.036, 0.020]),
        ],
        prefix="garden_sakura_L",
        seed=212,
        blossoms_per_twig=9,
        leaves_per_twig=4,
        blossom_radius=0.082,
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
        blossoms_per_twig=9,
        leaves_per_twig=4,
        blossom_radius=0.074,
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

    # Curated <=14 materials -> <=14 draw calls! Cozy Warm Ghibli Kyoto Tea Kitchen HD-2D Palette!
    m_floor = mats.floor_planks("mat_kitchen_floor", tint=(0.98, 0.90, 0.82), rough_min=0.42, rough_max=0.60)
    m_cedar = mats.timber("mat_cedar_dark", tint=(0.76, 0.62, 0.52), normal_strength=0.86)
    m_wainscot = mats.timber("mat_cedar_wainscot", tint=(0.94, 0.84, 0.74), normal_strength=0.88)
    m_ceil = mats.ceiling_wood("mat_ceiling_cedar", tint=(0.70, 0.58, 0.48))
    m_plaster = mats.plaster(
        "mat_kitchen_plaster",
        palette_hex=["#CDBB98", "#DDCCA8", "#EAE0C3", "#F4EAD2", "#FBF4E2"],
        seed=311,
    )
    m_tile = mats.kitchen_tile()
    m_slate = mats.wet_slate("mat_slate_counter", moss_amount=0.0, tiles=0)
    m_washi = mats.shoji_washi("mat_frosted_glass", tint=(1.0, 0.98, 0.92), emission=0.45)
    m_copper = mats.solid("mat_aged_copper", (0.90, 0.50, 0.27), roughness=0.24, metallic=0.88)
    m_iron = mats.solid("mat_cast_iron", (0.28, 0.24, 0.22), roughness=0.38, metallic=0.82)
    m_bulb = mats.solid(
        "mat_pendant_glow", (1.0, 0.92, 0.66), roughness=0.25,
        emission_srgb=(1.0, 0.82, 0.42), emission_strength=3.8,
    )
    m_foliage = mats.foliage("mat_dusk_foliage")
    m_dusk = mats.dusk_sky(emission=0.88)
    m_atlas = mats.props_atlas(roughness=0.34)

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

    # Curated <=10 materials -> <=10 draw calls! Sunlit Golden-Amber Studio Ghibli Attic Loft HD-2D!
    m_floor = mats.floor_planks("mat_walnut_floor", tint=(1.0, 0.95, 0.86), rough_min=0.44, rough_max=0.62)
    m_cedar = mats.timber("mat_attic_beam", tint=(0.84, 0.70, 0.56), normal_strength=0.86)
    m_wain = mats.timber("mat_attic_wainscot", tint=(0.98, 0.88, 0.76), normal_strength=0.86)
    m_roof_cull = mats.ceiling_wood("mat_attic_roof_cull", tint=(0.92, 0.78, 0.64))
    m_plaster = mats.plaster(
        "mat_attic_plaster",
        palette_hex=["#CEBD9B", "#DFCFAF", "#EDE0C4", "#F6ECD5", "#FCF5E5"],
        seed=317,
    )
    m_iron = mats.solid("mat_industrial_iron", (0.21, 0.22, 0.25), roughness=0.48, metallic=0.80)
    m_lamp_glow = mats.solid(
        "mat_desk_lamp_glow", (1.0, 0.92, 0.66), roughness=0.30,
        emission_srgb=(1.0, 0.82, 0.42), emission_strength=3.4,
    )
    m_dusk = mats.day_sky(emission=0.96)
    m_vine = mats.foliage("mat_ivy_leaf", tint=(1.0, 1.0, 0.94))
    m_atlas = mats.props_atlas(roughness=0.54)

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

    def _inward_slope_panel(name: str, p0: Vector, sdir: Vector, snrm: Vector, s0: float, s1: float, y0: float, y1: float, mat: bpy.types.Material, flip_wind: bool = False, uv_mode: str = "BOX") -> None:
        q0 = p0 + sdir * s0 + Vector((0.0, y0, 0.0))
        q1 = p0 + sdir * s1 + Vector((0.0, y0, 0.0))
        q2 = p0 + sdir * s1 + Vector((0.0, y1, 0.0))
        q3 = p0 + sdir * s0 + Vector((0.0, y1, 0.0))
        # Ensure normal aligns with snrm (strictly downward -Z!)
        cand_n = (q1 - q0).cross(q3 - q0)
        pts = (q0, q1, q2, q3) if cand_n.dot(snrm) > 0 else (q0, q3, q2, q1)
        rb.single_sided_quad(name, tuple(tuple(p) for p in pts), mat, uv_mode=uv_mode, uv_scale=0.52)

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
    # Glowing sunlit blue-and-peach sky panel tucked cleanly behind skylight (single-sided inward!)
    sky_back_p0 = lp0 - l_nrm * 0.12
    _inward_slope_panel("skylight_sky", sky_back_p0, l_dir, l_nrm, sky_s0 - 0.04, sky_s1 + 0.04, sky_y0 - 0.04, sky_y1 + 0.04, m_dusk, uv_mode="PLANAR_YZ")
    m_dusk.use_backface_culling = True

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

    # Curated <=13 materials -> <=13 draw calls! Dreamy Midnight-Indigo HD-2D Scholar's Study!
    m_walnut_floor = mats.floor_planks("mat_mahogany_floor", tint=(0.66, 0.52, 0.48), rough_min=0.44, rough_max=0.62)
    m_walnut = mats.timber("mat_walnut_trim", tint=(0.56, 0.44, 0.40), normal_strength=0.88)
    m_ceil = mats.ceiling_wood("mat_study_ceiling", tint=(0.50, 0.40, 0.38))
    m_plaster = mats.plaster(
        "mat_study_plaster",
        palette_hex=["#A8977D", "#BCAA8C", "#CFC0A2", "#E1D3B6", "#EFE4CA"],
        seed=323,
    )
    m_heri = mats.heri("mat_heri_midnight", style="midnight")
    m_washi = mats.shoji_washi("mat_moon_washi", tint=(0.88, 0.92, 1.0), emission=0.38)
    m_night_sky = mats.night_sky(emission=1.02)
    m_moon = mats.solid(
        "mat_crescent_moon", (1.0, 0.95, 0.72), roughness=0.20,
        emission_srgb=(1.0, 0.90, 0.56), emission_strength=3.8,
    )
    m_bamboo_sil = mats.foliage("mat_moon_bamboo", tint=(0.24, 0.36, 0.46))
    m_brass = mats.solid("mat_antique_brass", (0.88, 0.66, 0.26), roughness=0.26, metallic=0.86)
    m_sconce_glow = mats.solid(
        "mat_sconce_amber", (1.0, 0.88, 0.54), roughness=0.24,
        emission_srgb=(1.0, 0.76, 0.30), emission_strength=4.2,
    )
    m_atlas = mats.props_atlas(roughness=0.56)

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


def inspect_glb_header(filepath: Path) -> tuple[int, int, int, list[str], list[int], bool]:
    """Return (draw_calls, unique_materials, packed_images, single_sided_mats, mag_filters, all_nearest)."""
    data = filepath.read_bytes()
    json_len = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    draw_calls = sum(len(m.get("primitives", [])) for m in gltf.get("meshes", []))
    mats = gltf.get("materials", [])
    n_mats = len(mats)
    n_imgs = len(gltf.get("images", []))
    single_sided = [m.get("name", "?") for m in mats if not m.get("doubleSided", False)]
    samplers = gltf.get("samplers", [])
    mag_filters = [s.get("magFilter", -1) for s in samplers]
    all_nearest = bool(samplers) and all(mf == 9728 for mf in mag_filters)
    return draw_calls, n_mats, n_imgs, single_sided, mag_filters, all_nearest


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
    """Configure full-bleed low-angle HD-2D Play Camera & warm Studio Ghibli x Octopath lighting."""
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

    world = bpy.data.worlds.new("GhibliHD2DWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")

    # Warm, joyful, luminous Studio Ghibli HD-2D ambient balance (with rich Octopath 3D shadow contrast!)
    if room_id == "room_moon_study":
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.12, 0.18, 0.36)), 1.0)
        bg.inputs["Strength"].default_value = 0.22
        scene.view_settings.exposure = 0.24
    elif room_id == "room_sakura_garden":
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.52, 0.40, 0.54)), 1.0)
        bg.inputs["Strength"].default_value = 0.44
        scene.view_settings.exposure = 0.18
    elif room_id == "room_attic_loft":
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.52, 0.48, 0.46)), 1.0)
        bg.inputs["Strength"].default_value = 0.42
        scene.view_settings.exposure = 0.18
    else:
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.44, 0.40, 0.38)), 1.0)
        bg.inputs["Strength"].default_value = 0.36
        scene.view_settings.exposure = 0.20

    # Intimate low-angle HD-2D Play Camera (portrait 720x1280, lens 30mm, full-bleed wide portrait!)
    cam_data = bpy.data.cameras.new("HD2DPlayCamera")
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_data.lens = CAM_LENS
    cam_obj = bpy.data.objects.new("HD2DPlayCamera", cam_data)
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
            ldata.angle = math.radians(4.0)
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
        # Golden afternoon Kyoto sun raking diagonally through open left shoji across matcha tatami & honey-cedar!
        _add_light("GoldenSun", "SUN", (-4.8, -1.6, 4.8), (0.6, 0.5, 0.0), 5.4, (1.0, 0.85, 0.60))
        # Warm glowing hanging washi pendant lamp pool
        _add_light("PendantWarm", "POINT", (0.0, 0.10, 2.38), None, 125.0, (1.0, 0.82, 0.50), size=0.32)
        # Soft warm ceiling bounce so handcrafted pixel rafters stay cozy with rich depth!
        _add_light("CeilingBounce", "AREA", (0.0, -1.4, 0.85), (0.0, 0.2, 3.35), 58.0, (1.0, 0.86, 0.68), size=2.8)
        # Warm stone toro lantern & sunlit courtyard bounce making pink sakura & bamboo sing!
        _add_light("ToroGlow", "POINT", (-3.02, 1.38, 0.92), None, 155.0, (1.0, 0.78, 0.40), size=0.26)
        _add_light("CourtyardSun", "AREA", (-3.25, 0.80, 3.20), (-3.10, 1.20, 0.50), 210.0, (1.0, 0.90, 0.76), size=2.0)
        # Subtle warm hallway spill behind right indigo noren
        _add_light("HallwaySpill", "POINT", (2.65, 0.80, 1.65), None, 72.0, (1.0, 0.78, 0.46), size=0.30)
        # Gentle cool-lavender Ghibli shadow fill from front-right (placed behind camera so zero floor cutoff!)
        _add_light("SoftFill", "AREA", (1.2, -4.1, 2.0), (-0.3, 0.6, 0.7), 44.0, (0.78, 0.84, 1.0), size=2.8)

    elif room_id == "room_sakura_garden":
        # Joyful Ghibli sunset-rose Kyoto garden: warm peach-gold sun + sparkling turquoise pond + lantern!
        _add_light("SunsetKey", "SUN", (-4.2, 2.4, 5.2), (0.5, -0.4, 0.0), 3.6, (1.0, 0.82, 0.68))
        # Luminous turquoise-sky bounce illuminating the sparkling koi pond, orange koi & green lily pads!
        _add_light("PondSkyLight", "AREA", (-2.75, 2.20, 2.85), (-2.60, 0.60, -0.05), 240.0, (0.74, 0.96, 1.0), size=3.2)
        # Warm golden lantern glow casting rich amber reflections across the turquoise pixel ripples!
        _add_light("PondToro", "POINT", (-3.05, 2.65, 1.02), None, 210.0, (1.0, 0.76, 0.36), size=0.28)
        # Warm hanging veranda eave lantern + subtle bounce warming the veranda rafters with rich depth!
        _add_light("VerandaLamp", "POINT", (1.45, 0.95, 2.32), None, 165.0, (1.0, 0.80, 0.44), size=0.28)
        _add_light("EavesBounce", "AREA", (0.2, -1.2, 0.95), (0.2, 0.4, 3.35), 55.0, (1.0, 0.82, 0.62), size=2.8)
        # Warm interior shoji glow spilling out onto honey-cedar veranda planks
        _add_light("ShojiSpill", "AREA", (1.92, 0.25, 1.55), (-1.2, 0.25, 0.3), 100.0, (1.0, 0.84, 0.56), size=2.0)
        # Warm-rose dusk fill illuminating vermilion torii gate, foreground deck & sakura boughs!
        _add_light("ToriiSunset", "AREA", (-0.4, -4.1, 2.0), (0.3, 2.6, 1.2), 82.0, (1.0, 0.86, 0.80), size=2.8)

    elif room_id == "room_tea_kitchen":
        # Cozy warm Kyoto tea kitchen: twin glowing golden pendants + sunlit window + seamless floor bounce!
        _add_light("PendantL", "POINT", (-0.15, 1.76, 2.22), None, 130.0, (1.0, 0.80, 0.44), size=0.28)
        _add_light("PendantR", "POINT", (1.12, 1.76, 2.22), None, 130.0, (1.0, 0.82, 0.48), size=0.28)
        # Cozy hearth ember glow under gleaming copper kettle
        _add_light("EmberGlow", "POINT", (-0.18, 1.98, 1.02), None, 26.0, (1.0, 0.48, 0.16), size=0.12)
        # Warm golden-sunset & sky breeze pouring through wooden kitchen window
        _add_light("WindowLight", "AREA", (-1.28, 2.08, 1.92), (-0.4, -0.4, 0.4), 100.0, (1.0, 0.86, 0.72), size=1.2)
        # Seamless warm kitchen bounce positioned near camera so entire floor is warmly lit (zero cutoff line!)
        _add_light("KitchenBounce", "AREA", (0.2, -4.1, 1.85), (0.2, 1.4, 0.55), 105.0, (1.0, 0.88, 0.72), size=3.0)
        # Gentle upward bounce illuminating the pixel timber ceiling & beams with rich shadow depth!
        _add_light("CeilingBounce", "AREA", (0.0, -1.4, 0.95), (0.0, 0.4, 3.35), 62.0, (1.0, 0.84, 0.64), size=2.8)

    elif room_id == "room_attic_loft":
        # Sunlit Studio Ghibli golden-amber attic: warm afternoon sunbeams streaming through blue skylight!
        _add_light("SkylightSun", "SUN", (-5.2, -0.8, 5.2), (1.0, 0.3, 0.0), 5.4, (1.0, 0.85, 0.58))
        _add_light("SkylightWash", "AREA", (-1.15, 0.15, 2.45), (0.8, 0.2, 0.0), 125.0, (0.94, 0.92, 0.88), size=1.8)
        # Warm glowing ceramic desk lamp on back bookcase
        _add_light("DeskLamp", "POINT", (-0.18, 1.90, 1.50), None, 105.0, (1.0, 0.78, 0.40), size=0.22)
        # Warm caged Edison pendant casting golden glow onto pitched amber rafters!
        _add_light("EdisonLamp", "POINT", (0.0, 0.15, 2.38), None, 135.0, (1.0, 0.80, 0.44), size=0.32)
        # Gentle warm upward bounce illuminating pitched honey-amber roof boards cleanly (zero flat wash!)
        _add_light("RoofBounce", "AREA", (0.0, -1.4, 1.05), (0.0, 0.1, 3.55), 68.0, (1.0, 0.86, 0.68), size=2.8)
        # Soft bright fill from behind camera illuminating bookcase & trailing green ivy
        _add_light("AtticFill", "AREA", (0.6, -4.1, 1.8), (-0.2, 1.4, 0.8), 48.0, (0.90, 0.92, 1.0), size=2.6)

    elif room_id == "room_moon_study":
        # Dreamy Kyoto midnight scholar's study: luminous silver-indigo moonlight vs warm glowing golden sconce!
        _add_light("MoonBeam", "SUN", (-1.0, 4.5, 4.2), (0.2, -1.2, 0.0), 2.8, (0.58, 0.74, 1.0))
        _add_light("MoonWindowSpill", "AREA", (0.0, 1.70, 1.56), (0.0, -1.2, 0.15), 115.0, (0.54, 0.74, 1.0), size=1.15)
        # Dramatic warm golden-amber lantern glow radiating from right-wall antique brass sconce!
        _add_light("BrassSconce", "POINT", (1.70, 0.72, 1.72), None, 220.0, (1.0, 0.70, 0.26), size=0.22)
        # Cool moonlit-indigo fill across left recessed walnut bookcase & scrolls (keeps magical midnight mood!)
        _add_light("StudyShelfFill", "AREA", (0.4, -3.9, 1.85), (-2.1, 0.55, 1.15), 58.0, (0.62, 0.74, 1.0), size=2.6)
        _add_light("StudyCeilingBounce", "AREA", (0.2, -1.4, 0.90), (0.0, 0.2, 3.35), 42.0, (0.68, 0.70, 0.88), size=2.6)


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
    print(f"\n=== Building Square Enix HD-2D Pixel-Art 3D Japanese Rooms ({len(targets)} rooms) ===")

    with tempfile.TemporaryDirectory(prefix="pana_hd2d_rooms_") as tmp_str:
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
            draw_calls, n_mats, n_imgs, single_sided, mag_filters, all_nearest = inspect_glb_header(glb_path)

            setup_preview_lighting_and_camera(room_id)
            png_path = PREVIEWS_DIR / f"{room_id}.png"
            render_preview(png_path)

            flags = []
            if tris > 14000:
                flags.append(f"TRIS({tris}>14000)")
            if size_bytes > 1_400_000:
                flags.append(f"SIZE({size_kb:.1f}KB>1400KB)")
            if draw_calls > 16:
                flags.append(f"DRAWS({draw_calls}>16)")
            if not single_sided:
                flags.append("NO_BACKFACE_CULL_CEILING")
            if not all_nearest:
                flags.append(f"NOT_NEAREST({mag_filters})")
            status = "OK" if not flags else "WARN:" + ",".join(flags)

            summary.append((room_id, tris, draw_calls, n_mats, n_imgs, size_kb, single_sided, mag_filters, status))
            print(
                f"[{status}] {room_id}: {tris:,} tris | {draw_calls} draws | {n_mats} mats | "
                f"{n_imgs} imgs | {size_kb:.1f} KB | magFilters={mag_filters} | singleSided={single_sided} | preview -> {png_path.name}"
            )

    print("\n=== Summary ===")
    for room_id, tris, draw_calls, n_mats, n_imgs, size_kb, single_sided, mag_filters, status in summary:
        print(
            f"  {room_id:<20} {tris:>7,} tris  {draw_calls:>2} draws  {n_mats:>2} mats  "
            f"{n_imgs:>2} imgs  {size_kb:>7.1f} KB  mag={mag_filters}  {status}"
        )


if __name__ == "__main__":
    main()
