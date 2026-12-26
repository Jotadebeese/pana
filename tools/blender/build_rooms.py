"""Build and export the 5 modular 3D Japanese Miniature House Diorama Rooms for Pana.

Usage:
    C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_rooms.py
    C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_rooms.py -- --only room_moon_study
"""

from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path
from typing import Iterable

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Vector

# ---------------------------------------------------------------------------
# Paths & Shared Coordinate Contract (MUST MATCH CATS & FURNITURE!)
# ---------------------------------------------------------------------------
ROOT_DIR = Path(r"C:\Users\juanb\Desktop\feline-atlas")
MODELS_DIR = ROOT_DIR / "mobile" / "assets" / "models"
PREVIEWS_DIR = ROOT_DIR / "tools" / "blender" / "previews"

FLOOR_X_MIN = -2.10
FLOOR_X_MAX = 2.10
FLOOR_Y_MIN = -1.90
FLOOR_Y_MAX = 1.90
WALL_THICK = 0.16
WALL_HEIGHT = 2.75
PLINTH_TOP = -0.026
PLINTH_BOTTOM = -0.260

# Camera framing (exact mobile portrait contract)
CAM_LOCATION = (0.0, -8.0, 5.2)
CAM_TARGET = (0.0, 0.0, 0.55)
PREVIEW_W = 720
PREVIEW_H = 1280

TEX_SIZE = 512


def srgb_to_linear(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert intuitive sRGB [0..1] color to Blender linear RGB for Principled BSDF."""
    out = []
    for c in rgb:
        c = max(0.0, min(1.0, c))
        if c <= 0.04045:
            out.append(c / 12.92)
        else:
            out.append(((c + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2])


# ---------------------------------------------------------------------------
# Procedural Seamless 512x512 PBR Texture Generator (NumPy 2.3.4)
# ---------------------------------------------------------------------------
def _tileable_noise_rect(
    size: int, gx: int, gy: int, seed: int
) -> np.ndarray:
    """Anisotropic bilinear-smoothed periodic 2D value noise in [0, 1] that tiles seamlessly."""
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


def _gen_tatami_rgb(size: int = TEX_SIZE, seed: int = 101) -> np.ndarray:
    """Sunlit Japanese woven igusa rush tatami mat (crisp horizontal reeds + warm sage-straw tone)."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    reeds = 92
    reed_phase = y * reeds * 2.0 * math.pi
    reed_ridge = 0.5 + 0.5 * np.sin(reed_phase)

    rng = np.random.default_rng(seed)
    reed_idx = np.floor(y[:, 0] * reeds).astype(np.int32) % reeds
    reed_tone = rng.uniform(-0.055, 0.055, size=reeds).astype(np.float32)[reed_idx][:, None]

    # Woven vertical warp stitches alternating per reed
    warp_phase = (x * 46.0 + (reed_idx[:, None] % 2) * 0.5) * 2.0 * math.pi
    warp = 0.5 + 0.5 * np.cos(warp_phase)
    weave = 0.58 * reed_ridge + 0.42 * (reed_ridge * (0.62 + 0.38 * warp))

    macro = _fbm(size, [(4, 0.5), (12, 0.35), (28, 0.15)], seed + 7)
    fine = _tileable_noise(size, 64, seed + 19)

    # Rich warm Kyoto sage-straw palette (#C2BD7E center)
    base_r = np.float32(0.755)
    base_g = np.float32(0.742)
    base_b = np.float32(0.470)

    shade = (weave - 0.5) * 0.18 + (macro - 0.5) * 0.09 + reed_tone + (fine - 0.5) * 0.045
    r = np.clip(base_r + shade * 1.02, 0.0, 1.0)
    g = np.clip(base_g + shade * 1.00 + (macro - 0.5) * 0.03, 0.0, 1.0)
    b = np.clip(base_b + shade * 0.68, 0.0, 1.0)
    return np.stack([r, g, b], axis=-1)


def _gen_wood_rgb(
    light_rgb: tuple[float, float, float],
    dark_rgb: tuple[float, float, float],
    size: int = TEX_SIZE,
    seed: int = 201,
) -> np.ndarray:
    """Clean, authentic straight-fiber architectural wood grain (zero zebra waves!)."""
    # Anisotropic noise stretched 8-12x along X (the grain direction) so fibers run straight & organic!
    broad = _tileable_noise_rect(size, 3, 18, seed)
    mid = _tileable_noise_rect(size, 6, 48, seed + 17)
    fine = _tileable_noise_rect(size, 12, 128, seed + 37)
    pores = _tileable_noise_rect(size, 24, 192, seed + 59)
    # Gentle macro tonal sweep across boards
    sweep = _tileable_noise_rect(size, 2, 6, seed + 83)

    # Combine smoothly with subtle natural grain line contrast
    t = 0.34 * broad + 0.30 * mid + 0.20 * fine + 0.10 * pores + 0.06 * sweep
    # Subtle fine dark grain streaks (soft S-curve contrast without periodic stripes)
    streak = np.clip((mid - 0.38) * 1.7, 0.0, 1.0)
    t = np.clip(0.68 * t + 0.32 * streak, 0.0, 1.0)

    lr, lg, lb = light_rgb
    dr, dg, db = dark_rgb
    r = dr + (lr - dr) * t
    g = dg + (lg - dg) * t
    b = db + (lb - db) * t
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_wainscot_rgb(
    light_rgb: tuple[float, float, float],
    dark_rgb: tuple[float, float, float],
    size: int = TEX_SIZE,
    seed: int = 265,
    slats: int = 8,
) -> np.ndarray:
    """Vertical tongue-and-groove timber wainscoting with crisp slat grooves & vertical wood fibers."""
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    # Vertical wood fibers (stretched along Y!)
    broad = _tileable_noise_rect(size, 18, 3, seed)
    mid = _tileable_noise_rect(size, 48, 6, seed + 17)
    fine = _tileable_noise_rect(size, 128, 12, seed + 37)
    t = np.clip(0.42 * broad + 0.34 * mid + 0.24 * fine, 0.0, 1.0)

    # Per-slat warm tone variation
    rng = np.random.default_rng(seed + 91)
    s_idx = np.floor(x[0, :] * slats).astype(np.int32) % slats
    s_var = rng.uniform(-0.12, 0.12, size=slats).astype(np.float32)[s_idx][None, :]
    t = np.clip(t + s_var, 0.0, 1.0)

    # Crisp dark bevel grooves between vertical slats + slight edge highlight
    fx = (x * slats) % 1.0
    groove = (fx < 0.045) | (fx > 0.955)
    bevel_hi = (fx >= 0.045) & (fx < 0.095)
    t = np.where(bevel_hi, np.clip(t + 0.14, 0.0, 1.0), t)
    t = np.where(groove, t * 0.16, t)

    lr, lg, lb = light_rgb
    dr, dg, db = dark_rgb
    r = dr + (lr - dr) * t
    g = dg + (lg - dg) * t
    b = db + (lb - db) * t
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_plaster_rgb(
    base_rgb: tuple[float, float, float] = (0.945, 0.898, 0.790),
    size: int = TEX_SIZE,
    seed: int = 301,
) -> np.ndarray:
    """Warm Kyoto juraku sand-plaster wall with subtle trowel clouding and ochre mineral flecks."""
    cloud = _fbm(size, [(4, 0.50), (10, 0.30), (24, 0.20)], seed)
    sand = _tileable_noise(size, 128, seed + 17)
    rng = np.random.default_rng(seed + 41)
    flecks = (rng.random((size, size), dtype=np.float32) > 0.986).astype(np.float32)
    delta = (cloud - 0.5) * 0.095 + (sand - 0.5) * 0.050 - flecks * 0.095

    r = np.clip(base_rgb[0] + delta * 1.02, 0.0, 1.0)
    g = np.clip(base_rgb[1] + delta * 0.96, 0.0, 1.0)
    b = np.clip(base_rgb[2] + delta * 0.82, 0.0, 1.0)
    return np.stack([r, g, b], axis=-1)


def _gen_noren_seigaiha_rgb(size: int = TEX_SIZE, seed: int = 401) -> np.ndarray:
    """Deep Kyoto aizome indigo linen curtain with crisp traditional Seigaiha wave resist pattern."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    weave_x = np.sin(x * 160.0 * 2.0 * math.pi) * 0.014
    weave_y = np.sin(y * 160.0 * 2.0 * math.pi) * 0.014
    cloth = _fbm(size, [(6, 0.6), (24, 0.4)], seed)

    # Rich deep traditional indigo
    r = np.full((size, size), 0.115, dtype=np.float32) + (cloth - 0.5) * 0.035 + weave_x
    g = np.full((size, size), 0.195, dtype=np.float32) + (cloth - 0.5) * 0.045 + weave_y
    b = np.full((size, size), 0.355, dtype=np.float32) + (cloth - 0.5) * 0.055 + weave_x

    # Overlapping Seigaiha wave arcs on lower half (v in [0.0, 0.48])
    cols = 5.0
    rows = 10.0
    wave_mask = np.zeros((size, size), dtype=np.float32)
    for row in range(int(rows) - 1, -1, -1):
        cy = (row - 0.15) / rows
        if cy > 0.52:
            continue
        x_off = 0.5 / cols if (row % 2 == 1) else 0.0
        for col in range(-1, int(cols) + 2):
            cx = (col + 0.5) / cols + x_off
            dx = (x - cx) * cols
            dy = (y - cy) * rows * 0.52
            dist = np.sqrt(dx * dx + dy * dy)
            in_disk = dist <= 0.56
            ring_val = np.zeros_like(dist)
            for rad in (0.14, 0.27, 0.40, 0.52):
                ring_val = np.maximum(ring_val, np.exp(-((dist - rad) / 0.028) ** 2))
            wave_mask = np.where(in_disk, ring_val, wave_mask)

    band = np.clip((0.47 - y) / 0.035, 0.0, 1.0)
    w = wave_mask * band * 0.88
    border = np.exp(-((y - 0.478) / 0.005) ** 2) * 0.65
    w = np.clip(w + border, 0.0, 0.92)

    r = r * (1.0 - w) + 0.84 * w
    g = g * (1.0 - w) + 0.89 * w
    b = b * (1.0 - w) + 0.95 * w
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_washi_rgb(size: int = TEX_SIZE, seed: int = 501) -> np.ndarray:
    """Delicate warm handmade mulberry washi paper for shoji screens."""
    soft = _fbm(size, [(4, 0.55), (12, 0.30), (32, 0.15)], seed)
    fine = _tileable_noise(size, 96, seed + 11)
    rng = np.random.default_rng(seed + 23)
    fibers = np.zeros((size, size), dtype=np.float32)
    for _ in range(180):
        x0 = rng.integers(0, size)
        y0 = rng.integers(0, size)
        ang = rng.uniform(0, math.pi * 2)
        length = rng.integers(10, 34)
        for s in range(length):
            px = int(x0 + math.cos(ang) * s) % size
            py = int(y0 + math.sin(ang) * s) % size
            fibers[py, px] = 1.0

    r = np.clip(0.985 + (soft - 0.5) * 0.040 + (fine - 0.5) * 0.02 - fibers * 0.03, 0.0, 1.0)
    g = np.clip(0.952 + (soft - 0.5) * 0.045 + (fine - 0.5) * 0.02 - fibers * 0.035, 0.0, 1.0)
    b = np.clip(0.865 + (soft - 0.5) * 0.055 + (fine - 0.5) * 0.02 - fibers * 0.045, 0.0, 1.0)
    return np.stack([r, g, b], axis=-1)


def _gen_terracotta_tile_rgb(size: int = TEX_SIZE, seed: int = 601) -> np.ndarray:
    """Handmade glazed Japanese terracotta kitchen tiles with floral stamp & warm cream grout."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    tiles = 4
    fx = (x * tiles) % 1.0
    fy = (y * tiles) % 1.0
    tx = np.floor(x * tiles).astype(np.int32) % tiles
    ty = np.floor(y * tiles).astype(np.int32) % tiles

    rng = np.random.default_rng(seed)
    tile_var = rng.uniform(-0.06, 0.06, size=(tiles, tiles)).astype(np.float32)
    tv = tile_var[ty, tx]

    glaze = _fbm(size, [(6, 0.5), (18, 0.35), (48, 0.15)], seed + 7)
    checker = ((tx + ty) % 2).astype(np.float32)
    # Rich cozy Japanese terracotta & warm apricot-ochre glaze!
    r = 0.78 + checker * 0.06 + tv + (glaze - 0.5) * 0.08
    g = 0.39 + checker * 0.09 + tv * 0.7 + (glaze - 0.5) * 0.06
    b = 0.24 + checker * 0.05 + tv * 0.4 + (glaze - 0.5) * 0.04

    # Crisp geometric 4-petal Japanese tile stamp
    dx = fx - 0.5
    dy = fy - 0.5
    dist = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    petal = 0.24 + 0.06 * np.cos(ang * 4.0)
    stamp = np.exp(-((dist - petal) / 0.025) ** 2) * 0.52
    center_dot = np.exp(-(dist / 0.055) ** 2) * 0.42
    motif = np.clip(stamp + center_dot, 0.0, 0.65)
    r = r * (1.0 - motif) + 0.96 * motif
    g = g * (1.0 - motif) + 0.84 * motif
    b = b * (1.0 - motif) + 0.66 * motif

    grout = (fx < 0.042) | (fx > 0.958) | (fy < 0.042) | (fy > 0.958)
    r = np.where(grout, 0.90, r)
    g = np.where(grout, 0.83, g)
    b = np.where(grout, 0.73, b)
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_bamboo_fence_rgb(size: int = TEX_SIZE, seed: int = 701) -> np.ndarray:
    """Traditional vertical golden-tan bamboo privacy fence with nodes & shadow crevices."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    culms = 14
    fx = (x * culms) % 1.0
    c_idx = np.floor(x[0, :] * culms).astype(np.int32) % culms
    rng = np.random.default_rng(seed)
    c_var = rng.uniform(-0.07, 0.07, size=culms).astype(np.float32)[c_idx]
    node_off = rng.uniform(0.0, 1.0, size=culms).astype(np.float32)[c_idx]

    cyl = np.power(np.clip(np.sin(fx * math.pi), 0.05, 1.0), 0.55)
    ny = (y * 3.0 + node_off[None, :]) % 1.0
    node_band = np.exp(-((ny - 0.5) / 0.024) ** 2)

    grain = _fbm(size, [(8, 0.5), (32, 0.5)], seed + 19)
    crevice = (fx < 0.065) | (fx > 0.935)

    r = (0.82 + c_var[None, :] + (grain - 0.5) * 0.06) * (0.48 + 0.55 * cyl) - node_band * 0.15
    g = (0.70 + c_var[None, :] * 0.85 + (grain - 0.5) * 0.06) * (0.48 + 0.55 * cyl) - node_band * 0.15
    b = (0.42 + c_var[None, :] * 0.55 + (grain - 0.5) * 0.05) * (0.45 + 0.55 * cyl) - node_band * 0.11

    r = np.where(crevice, 0.24, r)
    g = np.where(crevice, 0.19, g)
    b = np.where(crevice, 0.11, b)
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_stone_moss_rgb(size: int = TEX_SIZE, seed: int = 801) -> np.ndarray:
    """Weathered Japanese garden granite mottled with rich sage-emerald moss."""
    base = _fbm(size, [(4, 0.45), (12, 0.30), (32, 0.15), (64, 0.10)], seed)
    moss_noise = _fbm(size, [(5, 0.6), (14, 0.4)], seed + 29)
    moss = np.clip((moss_noise - 0.52) / 0.20, 0.0, 1.0) * 0.78

    sr = 0.46 + (base - 0.5) * 0.22
    sg = 0.46 + (base - 0.5) * 0.21
    sb = 0.43 + (base - 0.5) * 0.19

    mr = 0.30 + (base - 0.5) * 0.10
    mg = 0.48 + (base - 0.5) * 0.12
    mb = 0.22 + (base - 0.5) * 0.08

    r = sr * (1.0 - moss) + mr * moss
    g = sg * (1.0 - moss) + mg * moss
    b = sb * (1.0 - moss) + mb * moss
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_pond_water_rgb(size: int = TEX_SIZE, seed: int = 841) -> np.ndarray:
    """Luminous aqua-turquoise Japanese Koi Pond water with subtle sunlit caustic ripples."""
    n1 = _fbm(size, [(5, 0.5), (14, 0.35), (32, 0.15)], seed)
    n2 = _fbm(size, [(7, 0.5), (18, 0.35), (40, 0.15)], seed + 37)
    # Soft caustic web where |n1 - n2| is small
    caustic = np.exp(-(((n1 - n2) / 0.055) ** 2)) * 0.45
    depth = _fbm(size, [(3, 0.7), (8, 0.3)], seed + 71)

    r = 0.16 + (depth - 0.5) * 0.08 + caustic * 0.42
    g = 0.61 + (depth - 0.5) * 0.12 + caustic * 0.32
    b = 0.64 + (depth - 0.5) * 0.12 + caustic * 0.28
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_night_sky_rgb(size: int = TEX_SIZE, seed: int = 901) -> np.ndarray:
    """Deep Kyoto midnight indigo sky with crisp twinkling stars & misty mountain silhouettes."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    r = 0.040 + (1.0 - y) * 0.095
    g = 0.090 + (1.0 - y) * 0.175
    b = 0.235 + (1.0 - y) * 0.285

    mist = _fbm(size, [(4, 0.6), (10, 0.4)], seed)
    r = r + (mist - 0.5) * 0.04
    g = g + (mist - 0.5) * 0.06
    b = b + (mist - 0.5) * 0.10

    rng = np.random.default_rng(seed + 13)
    for _ in range(130):
        sx = rng.uniform(0.06, 0.94)
        sy = rng.uniform(0.26, 0.94)
        rad = rng.uniform(0.003, 0.0075)
        bright = rng.uniform(0.65, 1.0)
        d2 = (x - sx) ** 2 + (y - sy) ** 2
        glow = np.exp(-d2 / (rad * rad)) * bright
        r = np.maximum(r, np.minimum(1.0, r + glow * 0.96))
        g = np.maximum(g, np.minimum(1.0, g + glow * 0.97))
        b = np.maximum(b, np.minimum(1.0, b + glow * 1.00))

    # Distant misty Kyoto hills near bottom
    hill1 = 0.22 + 0.055 * np.sin(x * 5.2 + 0.7) + 0.025 * np.cos(x * 11.0)
    hill2 = 0.14 + 0.040 * np.sin(x * 7.5 + 2.1)
    m1 = y < hill1
    m2 = y < hill2
    r = np.where(m1, 0.075, r)
    g = np.where(m1, 0.170, g)
    b = np.where(m1, 0.265, b)
    r = np.where(m2, 0.048, r)
    g = np.where(m2, 0.125, g)
    b = np.where(m2, 0.195, b)
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_day_sky_rgb(size: int = TEX_SIZE, seed: int = 951) -> np.ndarray:
    """Vibrant sunlit cerulean Japanese anime sky with soft fluffy cream-white clouds."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    r = 0.28 + (1.0 - y) * 0.34
    g = 0.64 + (1.0 - y) * 0.24
    b = 0.92 + (1.0 - y) * 0.06

    c_noise = _fbm(size, [(3, 0.55), (8, 0.30), (20, 0.15)], seed)
    cloud = np.clip((c_noise - 0.50) / 0.14, 0.0, 1.0)
    r = r * (1.0 - cloud) + 0.99 * cloud
    g = g * (1.0 - cloud) + 0.98 * cloud
    b = b * (1.0 - cloud) + 0.95 * cloud
    return np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)


def _gen_gravel_rgb(size: int = TEX_SIZE, seed: int = 871) -> np.ndarray:
    """Raked Zen garden pale gravel with delicate curved wave ridges."""
    y = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    rake = 0.5 + 0.5 * np.sin((x * 24.0 + 0.35 * np.sin(y * 6.0 * math.pi)) * 2.0 * math.pi)
    pebble = _tileable_noise(size, 96, seed)
    macro = _fbm(size, [(6, 0.6), (18, 0.4)], seed + 7)
    v = 0.78 + (rake - 0.5) * 0.10 + (pebble - 0.5) * 0.11 + (macro - 0.5) * 0.05
    return np.stack([np.clip(v * 0.99, 0.0, 1.0), np.clip(v * 0.96, 0.0, 1.0), np.clip(v * 0.88, 0.0, 1.0)], axis=-1)


def _pack_rgb_image(name: str, rgb: np.ndarray, tmp_dir: Path) -> bpy.types.Image:
    """Pack float32 sRGB array as crisp high-quality JPEG inside Blender for compact GLBs."""
    h, w, _ = rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = rgb

    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(rgba.ravel())

    jpg_path = tmp_dir / f"{name}.jpg"
    scene = bpy.context.scene
    old_fmt = scene.render.image_settings.file_format
    old_qual = scene.render.image_settings.quality
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 88
    img.save_render(str(jpg_path), scene=scene)
    scene.render.image_settings.file_format = old_fmt
    scene.render.image_settings.quality = old_qual

    bpy.data.images.remove(img)
    packed = bpy.data.images.load(str(jpg_path))
    packed.name = name
    packed.colorspace_settings.name = "sRGB"
    packed.pack()
    return packed


# ---------------------------------------------------------------------------
# Material Library Helper (All solid colors auto-converted sRGB -> Linear!)
# ---------------------------------------------------------------------------
class MaterialLibrary:
    def __init__(self, tmp_dir: Path):
        self.tmp_dir = tmp_dir
        self._mats: dict[str, bpy.types.Material] = {}
        self._imgs: dict[str, bpy.types.Image] = {}

    def image(self, key: str, generator) -> bpy.types.Image:
        if key not in self._imgs:
            self._imgs[key] = _pack_rgb_image(key, generator(), self.tmp_dir)
        return self._imgs[key]

    def solid(
        self,
        name: str,
        srgb_color: tuple[float, float, float],
        roughness: float = 0.72,
        metallic: float = 0.0,
        emission_srgb: tuple[float, float, float] | None = None,
        emission_strength: float = 0.0,
        alpha: float = 1.0,
    ) -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(srgb_color), 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Alpha"].default_value = alpha
        if emission_srgb is not None and emission_strength > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*srgb_to_linear(emission_srgb), 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        self._mats[name] = mat
        return mat

    def textured(
        self,
        name: str,
        img_key: str,
        generator,
        roughness: float = 0.75,
        metallic: float = 0.0,
        emission_strength: float = 0.0,
        uv_scale: tuple[float, float] = (1.0, 1.0),
        uv_rot_deg: float = 0.0,
        tint: tuple[float, float, float] | None = None,
        alpha: float = 1.0,
    ) -> bpy.types.Material:
        if name in self._mats:
            return self._mats[name]
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Alpha"].default_value = alpha

        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], 1.0)
        mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(uv_rot_deg))

        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = self.image(img_key, generator)

        nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], tex_node.inputs["Vector"])

        color_out = tex_node.outputs["Color"]
        if tint is not None:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (*srgb_to_linear(tint), 1.0)
            nt.links.new(color_out, mix.inputs[6])
            color_out = mix.outputs[2]

        nt.links.new(color_out, bsdf.inputs["Base Color"])
        if emission_strength > 0.0:
            nt.links.new(color_out, bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = emission_strength

        self._mats[name] = mat
        return mat

    # --- Shared Curated Materials ---
    def tatami(self, rotated: bool = False) -> bpy.types.Material:
        key = "mat_tatami_v" if rotated else "mat_tatami_h"
        return self.textured(
            key,
            "tex_tatami_rush",
            _gen_tatami_rgb,
            roughness=0.86,
            uv_scale=(1.5, 1.5),
            uv_rot_deg=90.0 if rotated else 0.0,
            tint=(0.96, 0.98, 0.94) if rotated else None,
        )

    def heri(self, dark_indigo: bool = True) -> bpy.types.Material:
        if dark_indigo:
            return self.solid("mat_heri_indigo", (0.15, 0.23, 0.35), roughness=0.84)
        return self.solid("mat_heri_forest", (0.18, 0.34, 0.24), roughness=0.84)

    def hinoki(
        self,
        scale: float = 0.85,
        rot_deg: float = 0.0,
        tint: tuple[float, float, float] | None = None,
        name_suffix: str = "",
    ) -> bpy.types.Material:
        return self.textured(
            f"mat_hinoki{name_suffix}",
            "tex_wood_hinoki",
            lambda: _gen_wood_rgb((0.80, 0.58, 0.34), (0.61, 0.40, 0.20), seed=201),
            roughness=0.54,
            uv_scale=(scale, scale),
            uv_rot_deg=rot_deg,
            tint=tint,
        )

    def cedar_beam(self, rot_deg: float = 0.0, name_suffix: str = "") -> bpy.types.Material:
        return self.textured(
            f"mat_cedar_beam{name_suffix}",
            "tex_wood_cedar_beam",
            lambda: _gen_wood_rgb((0.55, 0.36, 0.21), (0.37, 0.22, 0.12), seed=215),
            roughness=0.58,
            uv_scale=(0.85, 0.85),
            uv_rot_deg=rot_deg,
        )

    def oak_floor(
        self,
        rot_deg: float = 90.0,
        name_suffix: str = "",
        tint: tuple[float, float, float] | None = None,
    ) -> bpy.types.Material:
        return self.textured(
            f"mat_oak_floor{name_suffix}",
            "tex_wood_oak",
            lambda: _gen_wood_rgb((0.78, 0.52, 0.27), (0.56, 0.34, 0.16), seed=229),
            roughness=0.46,
            uv_scale=(0.75, 0.75),
            uv_rot_deg=rot_deg,
            tint=tint,
        )

    def pine_wood(
        self,
        rot_deg: float = 0.0,
        name_suffix: str = "",
        tint: tuple[float, float, float] | None = None,
    ) -> bpy.types.Material:
        return self.textured(
            f"mat_pine_wood{name_suffix}",
            "tex_wood_pine",
            lambda: _gen_wood_rgb((0.83, 0.62, 0.36), (0.63, 0.43, 0.22), seed=243),
            roughness=0.50,
            uv_scale=(0.80, 0.80),
            uv_rot_deg=rot_deg,
            tint=tint,
        )

    def wainscot(self, variant: str = "oak") -> bpy.types.Material:
        if variant == "pine":
            return self.textured(
                "mat_wainscot_pine",
                "tex_wainscot_pine",
                lambda: _gen_wainscot_rgb((0.76, 0.54, 0.30), (0.54, 0.35, 0.17), seed=265, slats=8),
                roughness=0.56,
                uv_scale=(1.0, 1.0),
            )
        return self.textured(
            "mat_wainscot_oak",
            "tex_wainscot_oak",
            lambda: _gen_wainscot_rgb((0.66, 0.44, 0.24), (0.45, 0.28, 0.14), seed=271, slats=8),
            roughness=0.56,
            uv_scale=(1.0, 1.0),
        )

    def walnut(self, name_suffix: str = "") -> bpy.types.Material:
        return self.textured(
            f"mat_walnut{name_suffix}",
            "tex_wood_walnut",
            lambda: _gen_wood_rgb((0.38, 0.25, 0.16), (0.22, 0.13, 0.08), seed=259),
            roughness=0.50,
            uv_scale=(0.85, 0.85),
        )

    def plinth(self) -> bpy.types.Material:
        return self.textured(
            "mat_plinth_cedar",
            "tex_wood_plinth",
            lambda: _gen_wood_rgb((0.26, 0.17, 0.11), (0.16, 0.10, 0.06), seed=277),
            roughness=0.56,
            uv_scale=(0.65, 0.65),
        )

    def plaster(self, warm: bool = True) -> bpy.types.Material:
        if warm:
            return self.textured(
                "mat_juraku_plaster",
                "tex_juraku_plaster",
                lambda: _gen_plaster_rgb((0.945, 0.896, 0.785), seed=301),
                roughness=0.88,
                uv_scale=(1.2, 1.2),
            )
        return self.textured(
            "mat_study_plaster",
            "tex_study_plaster",
            lambda: _gen_plaster_rgb((0.865, 0.805, 0.688), seed=317),
            roughness=0.88,
            uv_scale=(1.2, 1.2),
        )

    def shoji_washi(self, emission: float = 0.30) -> bpy.types.Material:
        return self.textured(
            f"mat_shoji_washi_{int(emission * 100)}",
            "tex_shoji_washi",
            _gen_washi_rgb,
            roughness=0.82,
            emission_strength=emission,
            uv_scale=(1.0, 1.0),
        )

    def noren_seigaiha(self) -> bpy.types.Material:
        return self.textured(
            "mat_noren_seigaiha",
            "tex_noren_seigaiha",
            _gen_noren_seigaiha_rgb,
            roughness=0.88,
            uv_scale=(1.0, 1.0),
        )

    def terracotta_tile(self) -> bpy.types.Material:
        return self.textured(
            "mat_terracotta_tile",
            "tex_terracotta_tile",
            _gen_terracotta_tile_rgb,
            roughness=0.36,
            uv_scale=(1.8, 1.8),
        )

    def bamboo_fence(self) -> bpy.types.Material:
        return self.textured(
            "mat_bamboo_fence",
            "tex_bamboo_fence",
            _gen_bamboo_fence_rgb,
            roughness=0.60,
            uv_scale=(1.5, 1.0),
        )

    def stone_moss(self) -> bpy.types.Material:
        return self.textured(
            "mat_stone_moss",
            "tex_stone_moss",
            _gen_stone_moss_rgb,
            roughness=0.84,
            uv_scale=(1.2, 1.2),
        )

    def zen_gravel(self) -> bpy.types.Material:
        return self.textured(
            "mat_zen_gravel",
            "tex_zen_gravel",
            _gen_gravel_rgb,
            roughness=0.92,
            uv_scale=(1.6, 1.6),
        )

    def pond_water(self) -> bpy.types.Material:
        mat = self.textured(
            "mat_pond_water",
            "tex_pond_water",
            _gen_pond_water_rgb,
            roughness=0.06,
            emission_strength=0.22,
            uv_scale=(0.90, 0.90),
            alpha=0.78,
        )
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        return mat

    def night_sky(self) -> bpy.types.Material:
        return self.textured(
            "mat_night_sky",
            "tex_night_sky",
            _gen_night_sky_rgb,
            roughness=1.0,
            emission_strength=1.05,
            uv_scale=(1.0, 1.0),
        )

    def day_sky(self, emission: float = 0.95) -> bpy.types.Material:
        return self.textured(
            f"mat_day_sky_{int(emission * 100)}",
            "tex_day_sky",
            _gen_day_sky_rgb,
            roughness=1.0,
            emission_strength=emission,
            uv_scale=(1.0, 1.0),
        )


# ---------------------------------------------------------------------------
# Clean BMesh Geometry Builder (Zero Z-Fighting, Auto World-Space Box UVs)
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
        uv_scale: float = 1.0,
        smooth: bool = False,
    ) -> bpy.types.Object:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        uv_layer = bm.loops.layers.uv.verify()

        if uv_mode == "BOX":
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
                    loop[uv_layer].uv = (u, v)
        elif uv_mode == "PLANAR_XZ":
            xs = [v.co.x for v in bm.verts]
            zs = [v.co.z for v in bm.verts]
            x0, x1 = min(xs), max(xs)
            z0, z1 = min(zs), max(zs)
            dx = max(x1 - x0, 1e-5)
            dz = max(z1 - z0, 1e-5)
            for face in bm.faces:
                for loop in face.loops:
                    loop[uv_layer].uv = ((loop.vert.co.x - x0) / dx, (loop.vert.co.z - z0) / dz)
        elif uv_mode == "PLANAR_YZ":
            ys = [v.co.y for v in bm.verts]
            zs = [v.co.z for v in bm.verts]
            y0, y1 = min(ys), max(ys)
            z0, z1 = min(zs), max(zs)
            dy = max(y1 - y0, 1e-5)
            dz = max(z1 - z0, 1e-5)
            for face in bm.faces:
                for loop in face.loops:
                    loop[uv_layer].uv = ((loop.vert.co.y - y0) / dy, (loop.vert.co.z - z0) / dz)
        elif uv_mode == "PLANAR_XY":
            xs = [v.co.x for v in bm.verts]
            ys = [v.co.y for v in bm.verts]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            dx = max(x1 - x0, 1e-5)
            dy = max(y1 - y0, 1e-5)
            for face in bm.faces:
                for loop in face.loops:
                    loop[uv_layer].uv = ((loop.vert.co.x - x0) / dx, (loop.vert.co.y - y0) / dy)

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
        uv_scale: float = 0.75,
        rot_euler: tuple[float, float, float] | None = None,
        pivot: tuple[float, float, float] | None = None,
    ) -> bpy.types.Object:
        sx = abs(x1 - x0)
        sy = abs(y1 - y0)
        sz = abs(z1 - z0)
        cx = 0.5 * (x0 + x1)
        cy = 0.5 * (y0 + y1)
        cz = 0.5 * (z0 + z1)

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        if bevel > 0.0:
            max_bev = min(sx, sy, sz) * 0.35
            bmesh.ops.bevel(
                bm,
                geom=list(bm.edges),
                offset=min(bevel, max_bev),
                segments=bevel_segs,
                affect="EDGES",
                clamp_overlap=True,
            )
        bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
        if rot_euler is not None:
            p = Vector(pivot if pivot is not None else (cx, cy, cz))
            bmesh.ops.translate(bm, vec=-p, verts=bm.verts)
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
            bmesh.ops.translate(bm, vec=p, verts=bm.verts)
        return self._finalize_bm(bm, name, mat, uv_mode=uv_mode, uv_scale=uv_scale)

    def cylinder(
        self,
        name: str,
        center: tuple[float, float, float],
        radius1: float,
        radius2: float,
        depth: float,
        mat: bpy.types.Material,
        segments: int = 16,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        smooth: bool = True,
        uv_scale: float = 1.0,
        cap_ends: bool = True,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm,
            cap_ends=cap_ends,
            cap_tris=False,
            segments=segments,
            radius1=radius1,
            radius2=radius2,
            depth=depth,
        )
        if rot_euler != (0.0, 0.0, 0.0):
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
        bmesh.ops.translate(bm, vec=center, verts=bm.verts)
        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=uv_scale, smooth=smooth)

    def icosphere(
        self,
        name: str,
        center: tuple[float, float, float],
        scale: tuple[float, float, float],
        mat: bpy.types.Material,
        subdivisions: int = 2,
        deform_seed: int | None = None,
        deform_amp: float = 0.0,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        smooth: bool = True,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=1.0)
        if deform_seed is not None and deform_amp > 0.0:
            rng = np.random.default_rng(deform_seed)
            dirs = rng.normal(size=(5, 3))
            dirs /= np.linalg.norm(dirs, axis=1, keepdims=True) + 1e-6
            phases = rng.uniform(0, math.pi * 2, size=5)
            freqs = rng.uniform(1.8, 3.4, size=5)
            for v in bm.verts:
                p = np.array([v.co.x, v.co.y, v.co.z], dtype=np.float64)
                disp = 0.0
                for k in range(5):
                    disp += math.sin(float(np.dot(p, dirs[k])) * freqs[k] + phases[k])
                v.co *= 1.0 + (disp / 5.0) * deform_amp
        bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
        if rot_euler != (0.0, 0.0, 0.0):
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
        bmesh.ops.translate(bm, vec=center, verts=bm.verts)
        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=1.2, smooth=smooth)

    def tube(
        self,
        name: str,
        points: list[tuple[float, float, float]],
        radii: list[float],
        mat: bpy.types.Material,
        segments: int = 10,
        cap_ends: bool = True,
        smooth: bool = True,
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
            r0 = rings[i]
            r1 = rings[i + 1]
            for s in range(segments):
                sn = (s + 1) % segments
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))

        if cap_ends and len(rings) >= 2:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])

        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=1.5, smooth=smooth)

    def lathe(
        self,
        name: str,
        profile_rz: list[tuple[float, float]],
        center_xy: tuple[float, float],
        z_offset: float,
        mat: bpy.types.Material,
        segments: int = 20,
        smooth: bool = True,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        cx, cy = center_xy
        rings: list[list[bmesh.types.BMVert]] = []
        for r, z in profile_rz:
            if r <= 1e-5:
                v = bm.verts.new((cx, cy, z + z_offset))
                rings.append([v])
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

        return self._finalize_bm(bm, name, mat, uv_mode="BOX", uv_scale=2.0, smooth=smooth)


# ---------------------------------------------------------------------------
# Shared Architectural Prefabs (Plinth, Tatami Grid, Wood Floor, Toro, Sakura)
# ---------------------------------------------------------------------------
def build_plinth(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
) -> None:
    """Collectible dark-cedar architectural diorama base slab below Z=-0.026."""
    m_plinth = mats.plinth()
    rb.box(
        "plinth_main",
        x0, x1, y0, y1,
        PLINTH_BOTTOM + 0.05, PLINTH_TOP,
        m_plinth,
        bevel=0.018,
        bevel_segs=2,
        uv_scale=0.5,
    )
    rb.box(
        "plinth_foot",
        x0 + 0.06, x1 - 0.06, y0 + 0.06, y1 - 0.06,
        PLINTH_BOTTOM, PLINTH_BOTTOM + 0.052,
        m_plinth,
        bevel=0.010,
        uv_scale=0.5,
    )


def build_tatami_floor(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    apron_mat_x: bpy.types.Material,
    apron_mat_y: bpy.types.Material,
    dark_indigo_heri: bool = True,
) -> None:
    """Exact Z=0.0 interior floor: grain-aligned perimeter wood apron + 6-mat tatami grid."""
    m_t_h = mats.tatami(rotated=False)
    m_t_v = mats.tatami(rotated=True)
    m_heri = mats.heri(dark_indigo=dark_indigo_heri)

    ax0, ax1 = -1.78, 1.78
    ay0, ay1 = -1.60, 1.60
    z0, z1 = -0.025, 0.000

    # 4 disjoint perimeter wood apron slabs with wood grain running lengthwise along each border!
    rb.box("apron_left", FLOOR_X_MIN, ax0, FLOOR_Y_MIN, FLOOR_Y_MAX, z0, z1, apron_mat_y, bevel=0.003, uv_scale=0.65)
    rb.box("apron_right", ax1, FLOOR_X_MAX, FLOOR_Y_MIN, FLOOR_Y_MAX, z0, z1, apron_mat_y, bevel=0.003, uv_scale=0.65)
    rb.box("apron_front", ax0, ax1, FLOOR_Y_MIN, ay0, z0, z1, apron_mat_x, bevel=0.003, uv_scale=0.65)
    rb.box("apron_back", ax0, ax1, ay1, FLOOR_Y_MAX, z0, z1, apron_mat_x, bevel=0.003, uv_scale=0.65)

    mats_spec = [
        ("tatami_left", -1.78, -0.89, -1.60, 1.60, True, ("L", "R")),
        ("tatami_right", 0.89, 1.78, -1.60, 1.60, True, ("L", "R")),
        ("tatami_back", -0.89, 0.89, 0.80, 1.60, False, ("B", "T")),
        ("tatami_front", -0.89, 0.89, -1.60, -0.80, False, ("B", "T")),
        ("tatami_mid_l", -0.89, 0.00, -0.80, 0.80, True, ("L", "R")),
        ("tatami_mid_r", 0.00, 0.89, -0.80, 0.80, True, ("L", "R")),
    ]

    heri_w = 0.036
    seam_gap = 0.0025

    for name, mx0, mx1, my0, my1, rot, edges in mats_spec:
        ix0 = mx0 + (heri_w if "L" in edges else seam_gap)
        ix1 = mx1 - (heri_w if "R" in edges else seam_gap)
        iy0 = my0 + (heri_w if "B" in edges else seam_gap)
        iy1 = my1 - (heri_w if "T" in edges else seam_gap)

        rb.box(
            name,
            ix0, ix1, iy0, iy1,
            z0, 0.000,
            m_t_v if rot else m_t_h,
            bevel=0.0025,
            uv_scale=0.90,
        )

        hz1 = -0.0012
        if "L" in edges:
            rb.box(f"{name}_hL", mx0 + seam_gap, ix0, my0 + seam_gap, my1 - seam_gap, z0, hz1, m_heri)
        if "R" in edges:
            rb.box(f"{name}_hR", ix1, mx1 - seam_gap, my0 + seam_gap, my1 - seam_gap, z0, hz1, m_heri)
        if "B" in edges:
            rb.box(f"{name}_hB", ix0, ix1, my0 + seam_gap, iy0, z0, hz1, m_heri)
        if "T" in edges:
            rb.box(f"{name}_hT", ix0, ix1, iy1, my1 - seam_gap, z0, hz1, m_heri)

    rb.box("tatami_subbed", ax0, ax1, ay0, ay1, -0.025, -0.012, mats.solid("mat_groove", (0.14, 0.12, 0.10), roughness=0.95))


def build_plank_floor(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    plank_mats: list[bpy.types.Material],
    direction: str = "Y",
    plank_width: float = 0.28,
    seed: int = 11,
) -> None:
    """Individual chamfered wooden floorboards flush at Z=0.0 with staggered butt joints."""
    rng = np.random.default_rng(seed)
    gap = 0.005
    z0, z1 = -0.025, 0.000
    rb.box(
        f"subfloor_{seed}",
        x0, x1, y0, y1,
        -0.025, -0.011,
        mats.solid("mat_plank_groove", (0.20, 0.12, 0.07), roughness=0.92),
    )

    if direction == "Y":
        count = max(1, int(round((x1 - x0) / plank_width)))
        pw = (x1 - x0) / count
        for i in range(count):
            px0 = x0 + i * pw + gap * 0.5
            px1 = x0 + (i + 1) * pw - gap * 0.5
            split_y = y0 + (y1 - y0) * float(rng.uniform(0.28, 0.72))
            m1 = plank_mats[(i + int(rng.integers(0, len(plank_mats)))) % len(plank_mats)]
            m2 = plank_mats[(i + 1 + int(rng.integers(0, len(plank_mats)))) % len(plank_mats)]
            rb.box(f"plank_{i}_a", px0, px1, y0 + gap * 0.5, split_y - gap * 0.5, z0, z1, m1, bevel=0.003, uv_scale=0.65)
            rb.box(f"plank_{i}_b", px0, px1, split_y + gap * 0.5, y1 - gap * 0.5, z0, z1, m2, bevel=0.003, uv_scale=0.65)
    else:
        count = max(1, int(round((y1 - y0) / plank_width)))
        pw = (y1 - y0) / count
        for i in range(count):
            py0 = y0 + i * pw + gap * 0.5
            py1 = y0 + (i + 1) * pw - gap * 0.5
            split_x = x0 + (x1 - x0) * float(rng.uniform(0.26, 0.74))
            m1 = plank_mats[(i + int(rng.integers(0, len(plank_mats)))) % len(plank_mats)]
            m2 = plank_mats[(i + 1 + int(rng.integers(0, len(plank_mats)))) % len(plank_mats)]
            rb.box(f"plank_{i}_a", x0 + gap * 0.5, split_x - gap * 0.5, py0, py1, z0, z1, m1, bevel=0.003, uv_scale=0.65)
            rb.box(f"plank_{i}_b", split_x + gap * 0.5, x1 - gap * 0.5, py0, py1, z0, z1, m2, bevel=0.003, uv_scale=0.65)


def build_stone_lantern(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    cx: float,
    cy: float,
    z_base: float,
    scale: float = 1.0,
) -> None:
    """Sculpted Japanese stone Toro garden lantern with glowing warm amber firebox."""
    m_stone = mats.stone_moss()
    m_glow = mats.solid(
        "mat_toro_glow",
        (1.0, 0.88, 0.56),
        roughness=0.45,
        emission_srgb=(1.0, 0.82, 0.42),
        emission_strength=2.6,
    )
    s = scale
    rb.cylinder("toro_base1", (cx, cy, z_base + 0.04 * s), 0.20 * s, 0.17 * s, 0.08 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_base2", (cx, cy, z_base + 0.11 * s), 0.15 * s, 0.11 * s, 0.06 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_shaft", (cx, cy, z_base + 0.34 * s), 0.068 * s, 0.060 * s, 0.40 * s, m_stone, segments=10, smooth=True)
    rb.cylinder("toro_platform", (cx, cy, z_base + 0.58 * s), 0.10 * s, 0.175 * s, 0.085 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_firebox", (cx, cy, z_base + 0.72 * s), 0.095 * s, 0.095 * s, 0.19 * s, m_glow, segments=6, smooth=False)
    for k in range(6):
        ang = k * math.pi / 3.0
        px = cx + math.cos(ang) * 0.118 * s
        py = cy + math.sin(ang) * 0.118 * s
        rb.cylinder(f"toro_strut_{k}", (px, py, z_base + 0.72 * s), 0.017 * s, 0.017 * s, 0.21 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_roof_bot", (cx, cy, z_base + 0.86 * s), 0.27 * s, 0.19 * s, 0.085 * s, m_stone, segments=6, smooth=False)
    rb.cylinder("toro_roof_top", (cx, cy, z_base + 0.94 * s), 0.19 * s, 0.055 * s, 0.085 * s, m_stone, segments=6, smooth=False)
    rb.icosphere("toro_finial", (cx, cy, z_base + 1.02 * s), (0.048 * s, 0.048 * s, 0.062 * s), m_stone, subdivisions=1)


def build_sakura_tree(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    trunk_pts: list[tuple[float, float, float]],
    trunk_radii: list[float],
    branches: list[tuple[list[tuple[float, float, float]], list[float]]],
    clusters: list[tuple[tuple[float, float, float], float]],
    prefix: str = "sakura",
    seed: int = 42,
) -> None:
    """Sculpted gnarled cherry bark tree with painterly multi-scale pink Sakura blossom clusters."""
    m_bark = mats.textured(
        "mat_sakura_bark",
        "tex_sakura_bark",
        lambda: _gen_wood_rgb((0.32, 0.21, 0.17), (0.18, 0.11, 0.09), seed=289),
        roughness=0.84,
        uv_scale=(1.2, 1.2),
    )
    # Lush cherry blossom pink palette (auto sRGB->Linear so NEVER chalky white!)
    m_deep = mats.solid("mat_sakura_deep", (0.86, 0.45, 0.60), roughness=0.80)
    m_mid = mats.solid("mat_sakura_mid", (0.95, 0.63, 0.75), roughness=0.76)
    m_light = mats.solid("mat_sakura_light", (0.98, 0.78, 0.86), roughness=0.74)
    m_blush = mats.solid("mat_sakura_blush", (0.99, 0.87, 0.91), roughness=0.72)

    rb.tube(f"{prefix}_trunk", trunk_pts, trunk_radii, m_bark, segments=9)
    for idx, (b_pts, b_rad) in enumerate(branches):
        rb.tube(f"{prefix}_branch_{idx}", b_pts, b_rad, m_bark, segments=7)

    rng = np.random.default_rng(seed)
    # Build each canopy cluster from 5 varied organic floret tufts (darker pink underside, bright blush crown!)
    for idx, (center, rad) in enumerate(clusters):
        cx, cy, cz = center
        # Shaded lower-back deeper pink tuft for rich painterly depth
        rb.icosphere(
            f"{prefix}_base_{idx}",
            (cx, cy + rad * 0.08, cz - rad * 0.18),
            (rad * 0.82, rad * 0.76, rad * 0.54),
            m_deep,
            subdivisions=2,
            deform_seed=seed + idx * 17,
            deform_amp=0.26,
        )
        # 4 organic surrounding medium/small blossom puffs in mid, light, and blush pinks
        offsets = [
            (-0.42, -0.18, 0.10, 0.62, m_mid),
            (0.42, -0.10, 0.14, 0.58, m_light),
            (0.05, 0.34, 0.22, 0.56, m_mid),
            (-0.12, -0.35, 0.26, 0.48, m_blush),
        ]
        for s_i, (ox, oy, oz, sf, m_col) in enumerate(offsets):
            jitter = rng.uniform(-0.08, 0.08, size=3) * rad
            rb.icosphere(
                f"{prefix}_tuft_{idx}_{s_i}",
                (cx + ox * rad + float(jitter[0]), cy + oy * rad + float(jitter[1]), cz + oz * rad + float(jitter[2])),
                (rad * sf * 1.08, rad * sf * 0.96, rad * sf * 0.74),
                m_col,
                subdivisions=2,
                deform_seed=seed + idx * 31 + s_i * 11,
                deform_amp=0.18,
            )


def build_stepped_side_wall(
    rb: RoomBuilder,
    mats: MaterialLibrary,
    side: str,
    wall_mat: bpy.types.Material,
    beam_mat: bpy.types.Material,
    step_y: float = -0.35,
    low_h: float = 1.55,
    full_h: float = WALL_HEIGHT,
    wainscot_mat: bpy.types.Material | None = None,
    wainscot_h: float = 0.0,
) -> None:
    """Clean solid side wall stepping smoothly down toward the front edge for open diorama viewing."""
    if side == "R":
        x_in, x_out = FLOOR_X_MAX, FLOOR_X_MAX + WALL_THICK
        protrude_x0, protrude_x1 = x_in - 0.032, x_out + 0.015
        w_x0, w_x1 = x_in - 0.026, x_in + 0.010
    else:
        x_in, x_out = FLOOR_X_MIN, FLOOR_X_MIN - WALL_THICK
        protrude_x0, protrude_x1 = x_out - 0.015, x_in + 0.032
        w_x0, w_x1 = x_in - 0.010, x_in + 0.026

    wx0 = min(x_in, x_out)
    wx1 = max(x_in, x_out)

    rb.box(f"wall_{side}_back", wx0, wx1, step_y, FLOOR_Y_MAX + WALL_THICK, 0.0, full_h, wall_mat, uv_scale=0.55)
    rb.box(f"wall_{side}_front", wx0, wx1, FLOOR_Y_MIN, step_y, 0.0, low_h, wall_mat, uv_scale=0.55)

    if wainscot_mat is not None and wainscot_h > 0.0:
        rb.box(f"wainscot_{side}", w_x0, w_x1, FLOOR_Y_MIN + 0.02, FLOOR_Y_MAX - 0.02, 0.02, wainscot_h, wainscot_mat, bevel=0.004, uv_scale=0.85)
        rb.box(f"chairrail_{side}", protrude_x0, protrude_x1, FLOOR_Y_MIN - 0.01, FLOOR_Y_MAX + 0.01, wainscot_h, wainscot_h + 0.045, beam_mat, bevel=0.006)

    rb.box(f"base_{side}", protrude_x0, protrude_x1, FLOOR_Y_MIN, FLOOR_Y_MAX, 0.0, 0.09, beam_mat, bevel=0.005)
    rb.box(f"post_{side}_front", protrude_x0, protrude_x1, FLOOR_Y_MIN - 0.02, FLOOR_Y_MIN + 0.09, 0.0, low_h + 0.04, beam_mat, bevel=0.007)
    rb.box(f"post_{side}_step", protrude_x0, protrude_x1, step_y - 0.055, step_y + 0.055, 0.0, full_h + 0.05, beam_mat, bevel=0.007)
    rb.box(f"post_{side}_back", protrude_x0, protrude_x1, FLOOR_Y_MAX - 0.05, FLOOR_Y_MAX + WALL_THICK + 0.02, 0.0, full_h + 0.05, beam_mat, bevel=0.007)
    rb.box(f"cap_{side}_low", protrude_x0, protrude_x1, FLOOR_Y_MIN - 0.02, step_y + 0.03, low_h, low_h + 0.065, beam_mat, bevel=0.008)
    rb.box(f"cap_{side}_high", protrude_x0, protrude_x1, step_y - 0.04, FLOOR_Y_MAX + WALL_THICK + 0.02, full_h, full_h + 0.085, beam_mat, bevel=0.008)
    rb.box(f"rail_{side}_mid", protrude_x0, protrude_x1, step_y + 0.04, FLOOR_Y_MAX, 2.12, 2.20, beam_mat, bevel=0.005)


def build_shoji_panel(
    rb: RoomBuilder,
    mats: MaterialLibrary,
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
    kick_h: float = 0.34,
) -> None:
    frame_t = 0.042
    stile_w = 0.055
    rb.box(f"{name}_stile0", x_center - frame_t / 2, x_center + frame_t / 2, y0, y0 + stile_w, z0, z1, wood_mat, bevel=0.004)
    rb.box(f"{name}_stile1", x_center - frame_t / 2, x_center + frame_t / 2, y1 - stile_w, y1, z0, z1, wood_mat, bevel=0.004)
    rb.box(f"{name}_top", x_center - frame_t / 2, x_center + frame_t / 2, y0 + stile_w, y1 - stile_w, z1 - 0.06, z1, wood_mat, bevel=0.004)
    rb.box(f"{name}_kick", x_center - frame_t / 2, x_center + frame_t / 2, y0 + stile_w, y1 - stile_w, z0, z0 + kick_h, wood_mat, bevel=0.004)

    iy0, iy1 = y0 + stile_w, y1 - stile_w
    iz0, iz1 = z0 + kick_h, z1 - 0.06
    rb.box(f"{name}_washi", x_center - 0.006, x_center + 0.006, iy0, iy1, iz0, iz1, washi_mat, uv_mode="PLANAR_YZ")

    muntin_t = 0.022
    muntin_w = 0.018
    for c in range(1, cols):
        yc = iy0 + (iy1 - iy0) * (c / cols)
        rb.box(f"{name}_mv_{c}", x_center - muntin_t / 2, x_center + muntin_t / 2, yc - muntin_w / 2, yc + muntin_w / 2, iz0, iz1, wood_mat)
    for r in range(1, rows):
        zc = iz0 + (iz1 - iz0) * (r / rows)
        rb.box(f"{name}_mh_{r}", x_center - muntin_t / 2, x_center + muntin_t / 2, iy0, iy1, zc - muntin_w / 2, zc + muntin_w / 2, wood_mat)


# ---------------------------------------------------------------------------
# ROOM 1: Kyoto Living Room (`room_living_room.glb`)
# ---------------------------------------------------------------------------
def build_room_living_room(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_living_room")

    m_plaster = mats.plaster(warm=True)
    m_tokonoma_bg = mats.textured(
        "mat_tokonoma_plaster",
        "tex_juraku_plaster",
        lambda: _gen_plaster_rgb((0.945, 0.896, 0.785), seed=301),
        roughness=0.88,
        uv_scale=(1.2, 1.2),
        tint=(0.95, 0.91, 0.85),
    )
    m_hinoki_x = mats.hinoki(scale=0.75, rot_deg=0.0, name_suffix="_x")
    m_hinoki_y = mats.hinoki(scale=0.75, rot_deg=90.0, name_suffix="_y")
    m_cedar = mats.cedar_beam()
    m_washi = mats.shoji_washi(emission=0.32)
    m_bamboo = mats.bamboo_fence()
    m_stone = mats.stone_moss()
    m_gravel = mats.zen_gravel()
    m_noren = mats.noren_seigaiha()
    m_moss_bed = mats.solid("mat_moss_patch", (0.34, 0.52, 0.25), roughness=0.88)

    # 1. Diorama Plinth Base
    build_plinth(rb, mats, -3.20, 2.66, -2.06, 2.22)

    # 2. Exact Z=0.0 Interior Tatami + Grain-Aligned Hinoki Apron Floor
    build_tatami_floor(rb, mats, m_hinoki_x, m_hinoki_y, dark_indigo_heri=True)

    # 3. Back Wall (Y = +1.90..+2.06) with Recessed Tokonoma Bay + Memento Shelf at Y=+1.82, Z=1.35!
    # Build back wall with subtle 0.04m recessed tokonoma niche in center bay (X ∈ [-0.82, +0.82], Z ∈ [0.0, 2.16])!
    by0, by1 = FLOOR_Y_MAX, FLOOR_Y_MAX + WALL_THICK
    rb.box("back_wall_L", FLOOR_X_MIN - WALL_THICK, -0.82, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("back_wall_R", 0.82, FLOOR_X_MAX + WALL_THICK, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("back_wall_topC", -0.82, 0.82, by0, by1, 2.14, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    # Recessed Tokonoma back panel (Y = +1.94..+2.06) for authentic Japanese architectural depth!
    rb.box("tokonoma_panel", -0.82, 0.82, by0 + 0.04, by1, 0.0, 2.14, m_tokonoma_bg, uv_scale=0.55)
    rb.box("tokonoma_dado", -0.80, 0.80, by0 - 0.015, by0 + 0.045, 0.0, 0.095, m_cedar, bevel=0.005)

    # Cedar posts, baseboard, tie beam, crown beam
    rb.box("back_base_L", FLOOR_X_MIN, -0.82, by0 - 0.032, by0 + 0.02, 0.0, 0.095, m_cedar, bevel=0.005)
    rb.box("back_base_R", 0.82, FLOOR_X_MAX, by0 - 0.032, by0 + 0.02, 0.0, 0.095, m_cedar, bevel=0.005)
    rb.box("back_nageshi", FLOOR_X_MIN - 0.04, FLOOR_X_MAX + 0.04, by0 - 0.044, by0 + 0.05, 2.12, 2.21, m_cedar, bevel=0.006)
    rb.box("back_crown", FLOOR_X_MIN - WALL_THICK - 0.02, FLOOR_X_MAX + WALL_THICK + 0.02, by0 - 0.052, by1 + 0.02, WALL_HEIGHT, WALL_HEIGHT + 0.095, m_cedar, bevel=0.008)
    for px in (-2.08, -0.82, 0.82, 2.08):
        rb.box(f"back_post_{px:+.2f}", px - 0.055, px + 0.055, by0 - 0.046, by0 + 0.05, 0.0, WALL_HEIGHT + 0.03, m_cedar, bevel=0.007)

    # Decorative kumiko transom lattice (ranma) in all 3 upper bays above nageshi
    for kx in (-1.45, -0.41, 0.0, 0.41, 1.45):
        rb.box(f"ranma_v_{kx:+.2f}", kx - 0.014, kx + 0.014, by0 - 0.028, by0 + 0.01, 2.21, WALL_HEIGHT, m_cedar)
    rb.box("ranma_h", FLOOR_X_MIN + 0.06, FLOOR_X_MAX - 0.06, by0 - 0.028, by0 + 0.01, 2.46, 2.488, m_cedar)

    # Recessed Tokonoma Memento Shelf — TOP SURFACE EXACTLY AT Z = 1.350, spans Y ∈ [+1.71, +1.94] (Y=+1.82 squarely centered!)
    rb.box("tokonoma_shelf", -0.66, 0.66, 1.71, by0 + 0.045, 1.292, 1.350, m_cedar, bevel=0.008, uv_scale=0.9)
    for bx in (-0.48, 0.48):
        rb.box(f"shelf_corbel_v_{bx:+.2f}", bx - 0.028, bx + 0.028, 1.84, by0 + 0.045, 1.12, 1.292, m_cedar, bevel=0.004)
        rb.box(f"shelf_corbel_a_{bx:+.2f}", bx - 0.024, bx + 0.024, 1.74, 1.88, 1.21, 1.292, m_cedar, bevel=0.004)

    # Subtle decorative Japanese hanging scroll (kakejiku) framed neatly in the right back bay (X ∈ [+1.15, +1.75])
    m_scroll_silk = mats.solid("mat_kakejiku_silk", (0.86, 0.80, 0.66), roughness=0.84)
    m_scroll_paper = mats.solid("mat_kakejiku_art", (0.96, 0.93, 0.85), roughness=0.86)
    m_scroll_ink = mats.solid("mat_kakejiku_ink", (0.20, 0.24, 0.28), roughness=0.85)
    m_scroll_seal = mats.solid("mat_kakejiku_seal", (0.76, 0.22, 0.18), roughness=0.72)
    rb.box("kake_silk", 1.18, 1.74, by0 - 0.018, by0 - 0.005, 0.86, 1.96, m_scroll_silk)
    rb.box("kake_art", 1.24, 1.68, by0 - 0.024, by0 - 0.014, 1.00, 1.82, m_scroll_paper)
    # Minimalist sumi-e ink mountain brush stroke & red hanko seal on scroll
    rb.icosphere("kake_mtn1", (1.40, by0 - 0.025, 1.20), (0.14, 0.006, 0.10), m_scroll_ink, subdivisions=1)
    rb.icosphere("kake_mtn2", (1.54, by0 - 0.025, 1.16), (0.11, 0.006, 0.07), m_scroll_ink, subdivisions=1)
    rb.box("kake_seal", 1.56, 1.61, by0 - 0.028, by0 - 0.020, 1.05, 1.10, m_scroll_seal)
    rb.cylinder("kake_rod_t", (1.46, by0 - 0.018, 1.97), 0.014, 0.014, 0.62, m_cedar, segments=8, rot_euler=(0.0, math.pi / 2, 0.0))
    rb.cylinder("kake_rod_b", (1.46, by0 - 0.018, 0.85), 0.018, 0.018, 0.64, m_cedar, segments=8, rot_euler=(0.0, math.pi / 2, 0.0))

    # Subtle exposed roof rafter accents along back cornice
    for rx in (-1.45, -0.72, 0.0, 0.72, 1.45):
        rb.box(f"back_rafter_{rx:+.2f}", rx - 0.038, rx + 0.038, by0 - 0.42, by1 + 0.04, WALL_HEIGHT + 0.03, WALL_HEIGHT + 0.11, m_cedar, bevel=0.005)
    rb.box("back_rafter_fascia", FLOOR_X_MIN - WALL_THICK, FLOOR_X_MAX + WALL_THICK, by0 - 0.44, by0 - 0.36, WALL_HEIGHT + 0.01, WALL_HEIGHT + 0.09, m_cedar, bevel=0.005)

    # 4. Left Wall (X = -2.10..-2.26) — Cutaway Sliding Wooden Shoji Doors + Ranma Transom
    lx0, lx1 = FLOOR_X_MIN - WALL_THICK, FLOOR_X_MIN
    rb.box("left_jamb_front", lx0 - 0.01, lx1 + 0.03, FLOOR_Y_MIN, -1.66, 0.0, WALL_HEIGHT + 0.04, m_cedar, bevel=0.007)
    rb.box("left_jamb_back", lx0 - 0.01, lx1 + 0.03, 1.66, by1, 0.0, WALL_HEIGHT + 0.04, m_cedar, bevel=0.007)
    rb.box("left_lintel", lx0 - 0.015, lx1 + 0.035, FLOOR_Y_MIN - 0.02, by1 + 0.02, 2.12, 2.22, m_cedar, bevel=0.006)
    rb.box("left_crown", lx0 - 0.02, lx1 + 0.04, FLOOR_Y_MIN - 0.02, by1 + 0.02, WALL_HEIGHT, WALL_HEIGHT + 0.095, m_cedar, bevel=0.008)
    rb.box("left_track", lx0, lx1, -1.66, 1.66, -0.025, 0.000, m_cedar, bevel=0.002)

    rb.box("left_transom_washi", lx0 + 0.072, lx0 + 0.088, -1.66, 1.66, 2.22, WALL_HEIGHT, m_washi, uv_mode="PLANAR_YZ")
    for ty in np.linspace(-1.40, 1.40, 9):
        rb.box(f"left_tr_v_{ty:+.2f}", lx0 + 0.055, lx0 + 0.105, float(ty) - 0.012, float(ty) + 0.012, 2.22, WALL_HEIGHT, m_cedar)
    rb.box("left_tr_h", lx0 + 0.055, lx0 + 0.105, -1.66, 1.66, 2.47, 2.495, m_cedar)

    build_shoji_panel(rb, mats, "shoji_back", lx0 + 0.105, 0.72, 1.66, 0.002, 2.118, m_cedar, m_washi, cols=3, rows=5)
    build_shoji_panel(rb, mats, "shoji_front", lx0 + 0.052, -1.66, -1.12, 0.002, 2.118, m_cedar, m_washi, cols=2, rows=5)

    # 5. Attached Mini 3D Zen Garden Patio (X ∈ [-3.08, -2.10], Y ∈ [-1.78, +1.90])
    # All patio ground layers sit cleanly ABOVE PLINTH_TOP (-0.026) and BELOW floor Z=0.0 -> zero coplanarity!
    rb.box("patio_engawa", -2.42, lx0, -1.72, 1.90, -0.025, -0.006, m_hinoki_y, bevel=0.004, uv_scale=0.8)
    rb.box("patio_gravel", -3.08, -2.42, -1.78, 1.90, -0.025, -0.016, m_gravel, uv_scale=0.95)
    rb.box("patio_curb_left", -3.14, -3.04, -1.84, 1.96, -0.025, 0.055, m_stone, bevel=0.012)
    rb.box("patio_curb_front", -3.14, -2.18, -1.84, -1.74, -0.025, 0.045, m_stone, bevel=0.010)

    rb.box("patio_fence", -3.08, lx0, 1.88, 1.96, -0.024, 1.48, m_bamboo, uv_mode="PLANAR_XZ")
    rb.box("patio_fence_cap", -3.12, lx0 + 0.02, 1.85, 2.00, 1.46, 1.54, m_cedar, bevel=0.006)
    rb.box("patio_fence_post", -3.12, -3.02, 1.84, 2.00, -0.024, 1.56, m_cedar, bevel=0.006)

    rb.icosphere("patio_moss_1", (-2.80, 1.18, -0.012), (0.30, 0.42, 0.055), m_moss_bed, subdivisions=2, deform_seed=12, deform_amp=0.14)
    rb.icosphere("patio_moss_2", (-2.84, -0.25, -0.012), (0.28, 0.48, 0.055), m_moss_bed, subdivisions=2, deform_seed=18, deform_amp=0.14)
    for idx, (sx, sy, rx) in enumerate([(-2.62, 0.25, 0.16), (-2.68, -0.22, 0.15), (-2.60, -0.84, 0.17)]):
        rb.cylinder(f"patio_step_{idx}", (sx, sy, -0.006), rx, rx * 0.94, 0.032, m_stone, segments=9, smooth=False)
    rb.icosphere("zen_rock_1", (-2.86, 0.48, 0.06), (0.18, 0.22, 0.15), m_stone, subdivisions=2, deform_seed=71, deform_amp=0.22)
    rb.icosphere("zen_rock_2", (-2.72, -1.25, 0.04), (0.19, 0.15, 0.11), m_stone, subdivisions=2, deform_seed=79, deform_amp=0.20)
    rb.icosphere("zen_rock_3", (-2.94, -1.05, 0.02), (0.12, 0.14, 0.09), m_stone, subdivisions=1, deform_seed=83, deform_amp=0.18)

    build_stone_lantern(rb, mats, cx=-2.78, cy=1.22, z_base=-0.016, scale=0.88)

    # Sculpted Blooming 3D Pink Sakura Cherry Tree — positioned cleanly inside 9:16 frame & arching ABOVE left crown!
    build_sakura_tree(
        rb,
        mats,
        trunk_pts=[
            (-2.82, 0.12, -0.04),
            (-2.80, 0.22, 0.65),
            (-2.74, 0.42, 1.38),
            (-2.65, 0.65, 2.15),
            (-2.52, 0.95, 2.86),
        ],
        trunk_radii=[0.11, 0.092, 0.076, 0.062, 0.044],
        branches=[
            (
                [(-2.70, 0.52, 1.85), (-2.66, -0.02, 2.48), (-2.55, -0.45, 2.82)],
                [0.052, 0.038, 0.022],
            ),
            (
                [(-2.62, 0.72, 2.38), (-2.28, 1.15, 2.95), (-1.85, 1.42, 3.16)],
                [0.048, 0.034, 0.020],
            ),
            (
                [(-2.58, 0.85, 2.66), (-2.12, 0.65, 3.04), (-1.68, 0.55, 3.15)],
                [0.044, 0.030, 0.018],
            ),
        ],
        clusters=[
            ((-2.62, -0.42, 2.95), 0.34),
            ((-2.68, 0.28, 3.04), 0.38),
            ((-2.48, 0.95, 3.18), 0.42),
            ((-1.95, 1.35, 3.26), 0.38),
            ((-1.72, 0.58, 3.22), 0.34),
            ((-2.82, 1.38, 2.92), 0.34),
        ],
        prefix="kyoto_sakura",
        seed=108,
    )
    # A few fallen pink Sakura petals on the patio stones
    m_petal = mats.solid("mat_kyoto_petal", (0.97, 0.68, 0.79), roughness=0.65)
    for idx, (px, py) in enumerate([(-2.58, 0.18), (-2.65, -0.35), (-2.75, 0.72), (-2.52, -0.78), (-2.30, 0.05)]):
        rb.icosphere(f"kyoto_petal_{idx}", (px, py, -0.008 if px > -2.42 else -0.044), (0.026, 0.018, 0.004), m_petal, subdivisions=1, rot_euler=(0.0, 0.0, idx * 0.9))

    # 6. Right Wall (X = +2.10..+2.26) with Indigo Seigaiha Noren Split Doorway + Recessed Hallway Alcove!
    rx0, rx1 = FLOOR_X_MAX, FLOOR_X_MAX + WALL_THICK
    door_y0, door_y1, door_h = 0.18, 1.48, 2.06
    step_y, low_h = -0.35, 1.55

    rb.box("right_wall_front", rx0, rx1, FLOOR_Y_MIN, step_y, 0.0, low_h, m_plaster, uv_scale=0.55)
    rb.box("right_wall_mid", rx0, rx1, step_y, door_y0, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("right_wall_back", rx0, rx1, door_y1, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("right_wall_header", rx0, rx1, door_y0, door_y1, door_h, WALL_HEIGHT, m_plaster, uv_scale=0.55)

    rb.box("right_base_f", rx0 - 0.03, rx1 + 0.01, FLOOR_Y_MIN, door_y0, 0.0, 0.09, m_cedar, bevel=0.005)
    rb.box("right_base_b", rx0 - 0.03, rx1 + 0.01, door_y1, FLOOR_Y_MAX, 0.0, 0.09, m_cedar, bevel=0.005)
    rb.box("right_post_front", rx0 - 0.032, rx1 + 0.015, FLOOR_Y_MIN - 0.02, FLOOR_Y_MIN + 0.09, 0.0, low_h + 0.04, m_cedar, bevel=0.007)
    rb.box("right_post_step", rx0 - 0.032, rx1 + 0.015, step_y - 0.05, step_y + 0.05, 0.0, WALL_HEIGHT + 0.04, m_cedar, bevel=0.007)
    rb.box("right_jamb_0", rx0 - 0.035, rx1 + 0.02, door_y0 - 0.05, door_y0 + 0.03, 0.0, door_h + 0.06, m_cedar, bevel=0.006)
    rb.box("right_jamb_1", rx0 - 0.035, rx1 + 0.02, door_y1 - 0.03, door_y1 + 0.05, 0.0, door_h + 0.06, m_cedar, bevel=0.006)
    rb.box("right_door_lintel", rx0 - 0.04, rx1 + 0.02, step_y, FLOOR_Y_MAX + 0.02, door_h, door_h + 0.09, m_cedar, bevel=0.006)
    rb.box("right_cap_low", rx0 - 0.032, rx1 + 0.015, FLOOR_Y_MIN - 0.02, step_y + 0.03, low_h, low_h + 0.065, m_cedar, bevel=0.008)
    rb.box("right_cap_high", rx0 - 0.035, rx1 + 0.02, step_y - 0.04, by1 + 0.02, WALL_HEIGHT, WALL_HEIGHT + 0.09, m_cedar, bevel=0.008)

    # Recessed hallway alcove behind noren
    rb.box("hallway_floor", rx0, 2.56, door_y0 - 0.04, door_y1 + 0.04, -0.025, 0.000, m_hinoki_x, uv_scale=0.8)
    rb.box("hallway_back", 2.48, 2.58, door_y0 - 0.04, door_y1 + 0.04, 0.0, door_h + 0.08, m_plaster, uv_scale=0.6)
    rb.box("hallway_side0", rx1, 2.58, door_y0 - 0.08, door_y0, 0.0, door_h + 0.08, m_cedar)
    rb.box("hallway_side1", rx1, 2.58, door_y1, door_y1 + 0.08, 0.0, door_h + 0.08, m_cedar)
    rb.box("hallway_ceil", rx1, 2.58, door_y0 - 0.08, door_y1 + 0.08, door_h + 0.04, door_h + 0.14, m_cedar)

    m_rod = mats.solid("mat_bamboo_rod", (0.78, 0.63, 0.34), roughness=0.45)
    rb.cylinder("noren_rod", (rx0 - 0.02, 0.5 * (door_y0 + door_y1), door_h - 0.05), 0.016, 0.016, (door_y1 - door_y0) + 0.10, m_rod, segments=10, rot_euler=(math.pi / 2, 0.0, 0.0))

    mid_y = 0.5 * (door_y0 + door_y1)
    for p_idx, (py0, py1) in enumerate([(door_y0 + 0.045, mid_y - 0.024), (mid_y + 0.024, door_y1 - 0.045)]):
        bm = bmesh.new()
        ny, nz = 10, 10
        z_bot, z_top = 1.04, door_h - 0.06
        thick = 0.012
        front_grid, back_grid = [], []
        for iz in range(nz + 1):
            vz = iz / nz
            zz = z_bot + (z_top - z_bot) * vz
            frow, brow = [], []
            for iy in range(ny + 1):
                vy = iy / ny
                yy = py0 + (py1 - py0) * vy
                ripple = math.sin(vy * math.pi * 2.0 + p_idx * 1.1) * 0.018 * (1.0 - vz * 0.85) - (1.0 - vz) * 0.016
                xx = rx0 - 0.022 + ripple
                frow.append(bm.verts.new((xx - thick * 0.5, yy, zz)))
                brow.append(bm.verts.new((xx + thick * 0.5, yy, zz)))
            front_grid.append(frow)
            back_grid.append(brow)

        for iz in range(nz):
            for iy in range(ny):
                bm.faces.new((front_grid[iz][iy], front_grid[iz][iy + 1], front_grid[iz + 1][iy + 1], front_grid[iz + 1][iy]))
                bm.faces.new((back_grid[iz][iy + 1], back_grid[iz][iy], back_grid[iz + 1][iy], back_grid[iz + 1][iy + 1]))
        for iz in range(nz):
            bm.faces.new((back_grid[iz][0], front_grid[iz][0], front_grid[iz + 1][0], back_grid[iz + 1][0]))
            bm.faces.new((front_grid[iz][ny], back_grid[iz][ny], back_grid[iz + 1][ny], front_grid[iz + 1][ny]))
        for iy in range(ny):
            bm.faces.new((back_grid[0][iy], back_grid[0][iy + 1], front_grid[0][iy + 1], front_grid[0][iy]))
            bm.faces.new((front_grid[nz][iy], front_grid[nz][iy + 1], back_grid[nz][iy + 1], back_grid[nz][iy]))
        rb._finalize_bm(bm, f"noren_panel_{p_idx}", m_noren, uv_mode="PLANAR_YZ", smooth=True)

        m_tab = mats.solid("mat_noren_tab", (0.12, 0.20, 0.35), roughness=0.88)
        for ty in (py0 + 0.07, 0.5 * (py0 + py1), py1 - 0.07):
            rb.box(f"noren_tab_{p_idx}_{ty:.2f}", rx0 - 0.04, rx0 + 0.00, ty - 0.022, ty + 0.022, door_h - 0.08, door_h - 0.025, m_tab)

    return rb


# ---------------------------------------------------------------------------
# ROOM 2: Sakura Garden Veranda (`room_sakura_garden.glb`)
# ---------------------------------------------------------------------------
def build_room_sakura_garden(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_sakura_garden")

    m_hinoki = mats.hinoki(scale=0.72, rot_deg=0.0)
    m_hinoki_warm = mats.hinoki(scale=0.72, rot_deg=0.0, tint=(0.94, 0.89, 0.83), name_suffix="_w")
    m_hinoki_lt = mats.hinoki(scale=0.72, rot_deg=0.0, tint=(1.04, 1.00, 0.96), name_suffix="_lt")
    m_cedar = mats.cedar_beam()
    m_plaster = mats.plaster(warm=True)
    m_washi = mats.shoji_washi(emission=0.30)
    m_bamboo = mats.bamboo_fence()
    m_stone = mats.stone_moss()
    m_moss = mats.solid("mat_garden_moss", (0.33, 0.52, 0.24), roughness=0.88)
    m_roof_tile = mats.solid("mat_kawara_tile", (0.21, 0.25, 0.31), roughness=0.52)
    m_torii = mats.solid("mat_torii_vermilion", (0.78, 0.28, 0.16), roughness=0.50)
    m_pond_bed = mats.solid("mat_pond_pebble_bed", (0.13, 0.42, 0.46), roughness=0.85)
    m_water = mats.pond_water()

    # 1. Diorama Plinth Base — carved cleanly LOWER beneath the L-shaped Koi Pond so the pond is a TRUE recessed water basin!
    m_plinth = mats.plinth()
    # Continuous lower architectural base & foot below Z = -0.155
    rb.box("plinth_lower_base", -3.22, 2.38, -2.06, 2.86, PLINTH_BOTTOM + 0.05, -0.152, m_plinth, bevel=0.016, bevel_segs=2, uv_scale=0.5)
    rb.box("plinth_foot", -3.16, 2.32, -2.00, 2.80, PLINTH_BOTTOM, PLINTH_BOTTOM + 0.054, m_plinth, bevel=0.010, uv_scale=0.5)
    # Upper plinth blocks ONLY outside the L-shaped Koi Pond cutout (so NOTHING blocks the turquoise pond!)
    rb.box("plinth_up_deck", -2.12, 2.38, -2.06, 1.92, -0.155, PLINTH_TOP, m_plinth, bevel=0.008, uv_scale=0.5)
    rb.box("plinth_up_frontL", -3.22, -2.12, -2.06, -0.98, -0.155, PLINTH_TOP, m_plinth, bevel=0.008, uv_scale=0.5)
    rb.box("plinth_up_rimL", -3.22, -2.96, -0.98, 2.86, -0.155, PLINTH_TOP, m_plinth, bevel=0.008, uv_scale=0.5)
    rb.box("plinth_up_rimB", -2.96, 0.38, 2.48, 2.86, -0.155, PLINTH_TOP, m_plinth, bevel=0.008, uv_scale=0.5)
    rb.box("plinth_up_backR", 0.38, 2.38, 1.92, 2.86, -0.155, PLINTH_TOP, m_plinth, bevel=0.008, uv_scale=0.5)

    # 2. Exact Z=0.0 Interior Walkable Floor (100% open & flat across [-1.95..+1.95] x [-1.75..+1.70]!)
    build_plank_floor(
        rb,
        mats,
        FLOOR_X_MIN, 1.24,
        FLOOR_Y_MIN, FLOOR_Y_MAX,
        [m_hinoki, m_hinoki_warm, m_hinoki_lt],
        direction="X",
        plank_width=0.25,
        seed=22,
    )
    rb.box("engawa_divider", 1.24, 1.32, FLOOR_Y_MIN, FLOOR_Y_MAX, -0.025, 0.000, m_cedar, bevel=0.003)
    m_t_v = mats.tatami(rotated=True)
    m_heri = mats.heri(dark_indigo=False)
    for idx, (ty0, ty1) in enumerate([(-1.90, 0.0), (0.0, 1.90)]):
        rb.box(f"veranda_tatami_{idx}", 1.356, 2.064, ty0 + 0.004, ty1 - 0.004, -0.025, 0.000, m_t_v, bevel=0.0025, uv_scale=0.9)
        rb.box(f"veranda_heriL_{idx}", 1.322, 1.356, ty0 + 0.004, ty1 - 0.004, -0.025, -0.0012, m_heri)
        rb.box(f"veranda_heriR_{idx}", 2.064, 2.098, ty0 + 0.004, ty1 - 0.004, -0.025, -0.0012, m_heri)

    rb.box("deck_trim_left", -2.14, -2.098, FLOOR_Y_MIN, FLOOR_Y_MAX + 0.04, -0.15, -0.004, m_cedar, bevel=0.005)
    rb.box("deck_trim_back", -2.14, 2.10, FLOOR_Y_MAX, FLOOR_Y_MAX + 0.045, -0.15, -0.004, m_cedar, bevel=0.005)

    # 3. Built-in 3D Koi Pond Terrace — REAL RECESSED AQUA-TEAL WATER BASIN (ZERO plinth occlusion!)
    # Mossy garden ground sits cleanly ABOVE PLINTH_TOP (-0.025..-0.012) ONLY around the outside of the pond!
    rb.box("garden_moss_frontL", -3.14, -2.12, -1.94, -0.98, -0.025, -0.012, m_moss)
    rb.box("garden_moss_edgeL", -3.14, -2.96, -0.98, 2.74, -0.025, -0.012, m_moss)
    rb.box("garden_moss_edgeB", -2.96, 0.42, 2.48, 2.74, -0.025, -0.012, m_moss)
    rb.box("garden_moss_backR", 0.36, 2.26, 1.92, 2.74, -0.025, -0.012, m_moss)

    # Recessed teal Koi Pond pebble floor at Z = -0.152..-0.132 (cleanly visible through translucent water!)
    rb.box("pond_bed_left", -2.98, -2.12, -1.00, 2.50, -0.152, -0.132, m_pond_bed)
    rb.box("pond_bed_back", -2.14, 0.38, 1.92, 2.50, -0.152, -0.132, m_pond_bed)

    # Shimmering Luminous Aqua-Turquoise Water Plane cleanly spanning the recessed basin at Z = -0.044..-0.032!
    rb.box("pond_water_left", -2.96, -2.13, -0.98, 2.48, -0.044, -0.032, m_water, uv_scale=0.75)
    rb.box("pond_water_back", -2.13, 0.36, 1.93, 2.48, -0.044, -0.032, m_water, uv_scale=0.75)

    # Smooth submerged river pebbles resting on the visible turquoise pond floor
    rng = np.random.default_rng(303)
    pebble_mats = [
        mats.solid("mat_peb_warm", (0.58, 0.62, 0.58), roughness=0.70),
        mats.solid("mat_peb_slate", (0.28, 0.50, 0.54), roughness=0.65),
        mats.solid("mat_peb_ochre", (0.64, 0.55, 0.42), roughness=0.72),
    ]
    for i in range(18):
        if i < 10:
            px = float(rng.uniform(-2.86, -2.26))
            py = float(rng.uniform(-0.85, 2.30))
        else:
            px = float(rng.uniform(-2.12, 0.22))
            py = float(rng.uniform(2.02, 2.38))
        rb.icosphere(
            f"pond_pebble_{i}",
            (px, py, -0.118),
            (float(rng.uniform(0.055, 0.095)), float(rng.uniform(0.045, 0.085)), 0.028),
            pebble_mats[i % 3],
            subdivisions=1,
        )

    # Sculpted natural mossy stone rim encircling the Koi Pond
    rim_stones = [
        (-3.00, -0.95, 0.18, 0.16, 0.11),
        (-3.02, -0.56, 0.16, 0.21, 0.12),
        (-3.04, -0.16, 0.19, 0.22, 0.14),
        (-3.02, 0.28, 0.16, 0.20, 0.13),
        (-3.04, 0.72, 0.18, 0.22, 0.15),
        (-3.02, 1.16, 0.17, 0.20, 0.14),
        (-3.00, 1.60, 0.20, 0.24, 0.16),
        (-2.96, 2.06, 0.22, 0.22, 0.17),
        (-2.72, -1.04, 0.19, 0.15, 0.10),
        (-2.40, -1.02, 0.18, 0.14, 0.09),
        (-2.20, -0.82, 0.12, 0.16, 0.08),
        (-2.55, 2.50, 0.22, 0.18, 0.15),
        (-2.05, 2.54, 0.24, 0.17, 0.14),
        (-1.55, 2.54, 0.22, 0.18, 0.15),
        (-1.05, 2.54, 0.20, 0.16, 0.13),
        (-0.55, 2.54, 0.23, 0.18, 0.15),
        (-0.05, 2.52, 0.21, 0.17, 0.14),
        (0.40, 2.36, 0.18, 0.20, 0.13),
        (0.42, 2.04, 0.17, 0.16, 0.11),
        (-2.18, 0.15, 0.10, 0.14, 0.07),
        (-2.18, 1.15, 0.11, 0.15, 0.08),
        (-1.20, 1.96, 0.15, 0.09, 0.07),
        (-0.35, 1.96, 0.16, 0.10, 0.08),
    ]
    for idx, (rx, ry, sx, sy, sz) in enumerate(rim_stones):
        rb.icosphere(
            f"pond_rock_{idx}",
            (rx, ry, -0.025 + sz * 0.25),
            (sx, sy, sz),
            m_stone,
            subdivisions=2,
            deform_seed=400 + idx * 13,
            deform_amp=0.20,
            rot_euler=(0.0, 0.0, float(rng.uniform(0, math.pi))),
        )

    for idx, (sx, sy) in enumerate([(-2.62, -1.35), (-2.42, -1.64), (-2.82, -1.68)]):
        rb.cylinder(f"garden_step_{idx}", (sx, sy, -0.002), 0.17, 0.16, 0.036, m_stone, segments=9, smooth=False)

    # Floating Lush Emerald Lily Pads + Vivid Pink Lotus Blossoms!
    m_lily = mats.solid("mat_lily_pad", (0.20, 0.56, 0.24), roughness=0.52)
    m_lily2 = mats.solid("mat_lily_pad_2", (0.28, 0.64, 0.28), roughness=0.52)
    lily_specs = [
        (-2.55, 0.62, 0.17, 0.3),
        (-2.72, 0.38, 0.13, 1.4),
        (-2.48, 1.62, 0.16, 2.2),
        (-1.45, 2.22, 0.18, 0.8),
        (-1.16, 2.14, 0.13, 2.6),
        (-0.18, 2.24, 0.16, 1.9),
    ]
    for idx, (lx, ly, rad, ang) in enumerate(lily_specs):
        bm = bmesh.new()
        segs = 14
        center_v = bm.verts.new((lx, ly, -0.026))
        ring = []
        for s in range(segs):
            a = ang + 0.35 + (2.0 * math.pi - 0.55) * (s / (segs - 1))
            ring.append(bm.verts.new((lx + math.cos(a) * rad, ly + math.sin(a) * rad, -0.029)))
        for s in range(segs - 1):
            bm.faces.new((center_v, ring[s], ring[s + 1]))
        ret = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
        ext_v = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, vec=(0.0, 0.0, -0.008), verts=ext_v)
        rb._finalize_bm(bm, f"lily_pad_{idx}", m_lily if idx % 2 == 0 else m_lily2, smooth=False)

    m_lotus = mats.solid("mat_lotus_pink", (0.94, 0.44, 0.64), roughness=0.50)
    m_lotus_in = mats.solid("mat_lotus_cream", (0.99, 0.78, 0.86), roughness=0.48)
    m_stamen = mats.solid("mat_lotus_gold", (0.98, 0.78, 0.18), roughness=0.50)
    for lx_c, ly_c in [(-1.45, 2.22), (-2.55, 0.62)]:
        for ring_i, (n_pet, tilt, p_len, mat_p) in enumerate([(8, 0.55, 0.082, m_lotus), (6, 0.95, 0.060, m_lotus_in)]):
            for k in range(n_pet):
                a = (2.0 * math.pi * k) / n_pet + ring_i * 0.35
                px = lx_c + math.cos(a) * (p_len * 0.65)
                py = ly_c + math.sin(a) * (p_len * 0.65)
                rb.icosphere(
                    f"lotus_{lx_c:.1f}_{ring_i}_{k}",
                    (px, py, -0.002 + ring_i * 0.016),
                    (p_len * 0.64, p_len * 0.34, p_len * 0.26),
                    mat_p,
                    subdivisions=1,
                    rot_euler=(0.0, -tilt, a),
                )
        rb.icosphere(f"lotus_core_{lx_c:.1f}", (lx_c, ly_c, 0.010), (0.030, 0.030, 0.024), m_stamen, subdivisions=1)

    # Vivid Sculpted 3D Orange, White & Gold Koi Fish swimming in the aqua pond!
    m_koi_orange = mats.solid("mat_koi_orange", (0.95, 0.34, 0.12), roughness=0.25)
    m_koi_white = mats.solid("mat_koi_white", (0.98, 0.96, 0.92), roughness=0.25)
    m_koi_gold = mats.solid("mat_koi_gold", (0.96, 0.70, 0.14), roughness=0.24)

    koi_specs = [
        ((-2.56, -0.18, -0.022), 0.85, 1.15, m_koi_orange, m_koi_white),
        ((-2.62, 1.22, -0.022), -0.60, 1.05, m_koi_white, m_koi_orange),
        ((-0.72, 2.22, -0.022), 0.18, 1.18, m_koi_orange, m_koi_white),
        ((-1.95, 2.18, -0.022), 2.55, 1.02, m_koi_gold, m_koi_white),
    ]
    for idx, (pos, yaw, sc, m_body, m_spot) in enumerate(koi_specs):
        kx, ky, kz = pos
        cy, sy = math.cos(yaw), math.sin(yaw)

        def _kpt(lx: float, ly: float, lz: float) -> tuple[float, float, float]:
            return (kx + (lx * cy - ly * sy) * sc, ky + (lx * sy + ly * cy) * sc, kz + lz * sc)

        body_pts = [_kpt(0.12, 0.0, 0.0), _kpt(0.05, 0.015, 0.004), _kpt(-0.04, 0.006, 0.002), _kpt(-0.12, -0.018, 0.0), _kpt(-0.17, -0.032, 0.0)]
        body_rad = [0.020 * sc, 0.038 * sc, 0.032 * sc, 0.016 * sc, 0.006 * sc]
        rb.tube(f"koi_body_{idx}", body_pts, body_rad, m_body, segments=8)
        rb.icosphere(f"koi_patch_{idx}", _kpt(0.03, 0.012, 0.024), (0.048 * sc, 0.028 * sc, 0.015 * sc), m_spot, subdivisions=1, rot_euler=(0.0, 0.0, yaw))
        rb.icosphere(f"koi_tail_{idx}", _kpt(-0.195, -0.038, 0.0), (0.046 * sc, 0.032 * sc, 0.006 * sc), m_spot, subdivisions=1, rot_euler=(0.0, 0.0, yaw - 0.35))
        rb.icosphere(f"koi_finL_{idx}", _kpt(0.04, 0.044, -0.004), (0.028 * sc, 0.020 * sc, 0.005 * sc), m_spot, subdivisions=1, rot_euler=(0.0, 0.0, yaw + 0.6))
        rb.icosphere(f"koi_finR_{idx}", _kpt(0.04, -0.028, -0.004), (0.028 * sc, 0.020 * sc, 0.005 * sc), m_spot, subdivisions=1, rot_euler=(0.0, 0.0, yaw - 0.6))

    # Fallen floating pink Sakura petals on aqua water
    m_petal = mats.solid("mat_fallen_petal", (0.98, 0.72, 0.82), roughness=0.62)
    for i in range(16):
        px = float(rng.uniform(-2.85, 0.25))
        py = float(rng.uniform(-0.75, 2.38))
        if px > -2.18 and py < 1.98:
            continue
        rb.icosphere(f"petal_{i}", (px, py, -0.032), (0.028, 0.020, 0.004), m_petal, subdivisions=1, rot_euler=(0.0, 0.0, float(rng.uniform(0, math.pi))))

    # 4. Crisp Golden-Tan Bamboo Privacy Fence Along Back & Outer-Left Garden Perimeter!
    # Clean open-air sky above the bamboo fence (zero floating grey bar!) so Torii, lantern & Sakura boughs shine!
    rb.box("garden_bamboo_back", -3.14, 2.22, 2.58, 2.66, -0.04, 1.48, m_bamboo, uv_mode="PLANAR_XZ")
    rb.box("garden_bamboo_cap", -3.18, 2.26, 2.54, 2.70, 1.46, 1.54, m_cedar, bevel=0.008)
    for bpx in (-3.10, -1.96, -0.82, 0.30, 1.42, 2.18):
        rb.cylinder(f"bamboo_post_{bpx:+.2f}", (bpx, 2.62, 0.76), 0.046, 0.046, 1.62, m_cedar, segments=8)
        rb.cylinder(f"bamboo_post_cap_{bpx:+.2f}", (bpx, 2.62, 1.58), 0.056, 0.036, 0.04, m_cedar, segments=8)
    for bz in (0.38, 0.96):
        rb.cylinder(f"bamboo_bar_{bz:.2f}", (-0.46, 2.56, bz), 0.022, 0.022, 5.34, m_cedar, segments=8, rot_euler=(0.0, math.pi / 2, 0.0))

    # Low wooden bamboo rail framing the back-left corner edge behind the stone lantern
    rb.box("garden_bamboo_sideL", -3.16, -3.08, 1.45, 2.64, -0.04, 1.48, m_bamboo, uv_mode="PLANAR_YZ")
    rb.box("garden_bamboo_sideL_cap", -3.20, -3.04, 1.42, 2.68, 1.46, 1.54, m_cedar, bevel=0.008)
    rb.cylinder("bamboo_post_sideL", (-3.12, 1.46, 0.76), 0.046, 0.046, 1.62, m_cedar, segments=8)

    # 5. Miniature Vermilion-Cedar Torii Gate Accent on Back-Right Garden Path (strictly Y > +2.05!)
    tx0, tx1, ty_c = 0.88, 1.84, 2.28
    rb.cylinder("torii_col_L", (tx0, ty_c, 0.84), 0.056, 0.048, 1.76, m_torii, segments=10)
    rb.cylinder("torii_col_R", (tx1, ty_c, 0.84), 0.056, 0.048, 1.76, m_torii, segments=10)
    rb.cylinder("torii_base_L", (tx0, ty_c, 0.08), 0.072, 0.062, 0.24, m_roof_tile, segments=10)
    rb.cylinder("torii_base_R", (tx1, ty_c, 0.08), 0.072, 0.062, 0.24, m_roof_tile, segments=10)
    rb.box("torii_nuki", tx0 - 0.18, tx1 + 0.18, ty_c - 0.038, ty_c + 0.038, 1.40, 1.49, m_torii, bevel=0.005)
    rb.box("torii_kasagi", tx0 - 0.28, tx1 + 0.28, ty_c - 0.068, ty_c + 0.068, 1.68, 1.79, m_torii, bevel=0.008)
    rb.box("torii_cap", tx0 - 0.30, tx1 + 0.30, ty_c - 0.076, ty_c + 0.076, 1.78, 1.85, m_roof_tile, bevel=0.006)
    rb.box("torii_gaku", 0.5 * (tx0 + tx1) - 0.06, 0.5 * (tx0 + tx1) + 0.06, ty_c - 0.045, ty_c + 0.045, 1.48, 1.69, m_roof_tile, bevel=0.004)
    for idx, (sx, sy) in enumerate([(1.35, 2.08), (1.36, 2.38)]):
        rb.cylinder(f"torii_step_{idx}", (sx, sy, -0.002), 0.17, 0.16, 0.036, m_stone, segments=9, smooth=False)

    # 6. Mossy Stone Toro Lantern beside Koi Pond
    build_stone_lantern(rb, mats, cx=-2.78, cy=2.12, z_base=-0.012, scale=0.95)

    # Lush sculpted emerald fern / garden shrub tufts
    m_fern = mats.solid("mat_garden_fern", (0.20, 0.45, 0.18), roughness=0.80)
    m_fern_lt = mats.solid("mat_garden_fern_lt", (0.31, 0.58, 0.23), roughness=0.78)
    for idx, (fx, fy, fz, sc) in enumerate([
        (-2.96, -1.25, 0.06, 0.24),
        (-2.98, 1.68, 0.12, 0.26),
        (-2.22, 2.42, 0.14, 0.26),
        (0.55, 2.36, 0.12, 0.25),
        (1.96, 2.32, 0.10, 0.24),
    ]):
        for b in range(5):
            a = b * 1.25 + idx * 0.7
            rb.icosphere(
                f"fern_{idx}_{b}",
                (fx + math.cos(a) * sc * 0.45, fy + math.sin(a) * sc * 0.45, fz + (b % 2) * 0.04),
                (sc * 0.80, sc * 0.36, sc * 0.24),
                m_fern if b % 2 == 0 else m_fern_lt,
                subdivisions=1,
                rot_euler=(0.0, -0.35, a),
            )

    # 7. Painterly Overarching Pink Sakura Cherry Trees — BOTH left & right canopies solidly rooted on curving boughs!
    build_sakura_tree(
        rb,
        mats,
        trunk_pts=[
            (-2.92, 2.36, -0.04),
            (-2.86, 2.28, 0.72),
            (-2.74, 2.18, 1.48),
            (-2.50, 2.04, 2.14),
            (-1.92, 1.98, 2.66),
        ],
        trunk_radii=[0.14, 0.12, 0.10, 0.078, 0.050],
        branches=[
            (
                [(-2.66, 2.10, 1.82), (-2.52, 1.38, 2.34), (-2.38, 0.68, 2.58)],
                [0.062, 0.044, 0.024],
            ),
            (
                [(-2.42, 2.02, 2.22), (-1.52, 2.12, 2.70), (-0.58, 2.18, 2.86)],
                [0.056, 0.040, 0.022],
            ),
            (
                [(-2.74, 2.16, 1.60), (-2.86, 1.60, 2.08), (-2.80, 1.05, 2.32)],
                [0.048, 0.032, 0.018],
            ),
        ],
        clusters=[
            ((-2.78, 2.26, 2.56), 0.44),
            ((-2.10, 2.08, 2.80), 0.46),
            ((-1.28, 2.18, 2.90), 0.44),
            ((-0.55, 2.18, 2.90), 0.38),
            ((-2.50, 1.38, 2.56), 0.40),
            ((-2.42, 0.66, 2.62), 0.36),
            ((-2.82, 1.04, 2.36), 0.34),
        ],
        prefix="garden_sakura_L",
        seed=212,
    )
    # Companion curving Sakura tree tucked cleanly behind back-right corner arching over the Torii gate!
    build_sakura_tree(
        rb,
        mats,
        trunk_pts=[
            (2.04, 2.46, -0.04),
            (2.02, 2.44, 0.85),
            (1.94, 2.42, 1.72),
            (1.68, 2.36, 2.34),
            (1.12, 2.34, 2.64),
        ],
        trunk_radii=[0.10, 0.088, 0.072, 0.054, 0.034],
        branches=[
            (
                [(1.82, 2.40, 2.05), (1.35, 2.22, 2.46), (0.78, 2.26, 2.68)],
                [0.046, 0.034, 0.020],
            ),
            (
                [(1.92, 2.40, 1.85), (2.06, 2.05, 2.38), (2.04, 1.62, 2.58)],
                [0.044, 0.030, 0.018],
            ),
        ],
        clusters=[
            ((1.82, 2.36, 2.56), 0.40),
            ((1.24, 2.32, 2.74), 0.42),
            ((0.76, 2.28, 2.72), 0.34),
            ((2.02, 1.66, 2.66), 0.34),
        ],
        prefix="garden_sakura_R",
        seed=254,
    )

    # 8. Right-Side House Veranda Wall (stepped down nicely toward front, with glowing shoji window!)
    rx0, rx1 = FLOOR_X_MAX, FLOOR_X_MAX + WALL_THICK
    build_stepped_side_wall(rb, mats, "R", m_plaster, m_cedar, step_y=-0.35, low_h=1.48, full_h=2.55)
    rb.box("veranda_shoji_frame", rx0 - 0.045, rx0 + 0.01, 0.15, 1.55, 0.65, 2.05, m_cedar, bevel=0.006)
    rb.box("veranda_shoji_paper", rx0 - 0.050, rx0 - 0.036, 0.21, 1.49, 0.71, 1.99, m_washi, uv_mode="PLANAR_YZ")
    for vy in (0.53, 0.85, 1.17):
        rb.box(f"v_shoji_v_{vy:.2f}", rx0 - 0.056, rx0 - 0.032, vy - 0.012, vy + 0.012, 0.71, 1.99, m_cedar)
    for vz in (1.03, 1.35, 1.67):
        rb.box(f"v_shoji_h_{vz:.2f}", rx0 - 0.056, rx0 - 0.032, 0.21, 1.49, vz - 0.012, vz + 0.012, m_cedar)

    return rb


# ---------------------------------------------------------------------------
# ROOM 3: Tea Kitchen (`room_tea_kitchen.glb`)
# ---------------------------------------------------------------------------
def build_room_tea_kitchen(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_tea_kitchen")

    # Grain rotated 90° so fibers run cleanly LENGTHWISE along Y-direction planks!
    m_oak1 = mats.oak_floor(rot_deg=90.0)
    m_oak2 = mats.oak_floor(rot_deg=90.0, name_suffix="_b", tint=(0.93, 0.88, 0.82))
    m_oak3 = mats.oak_floor(rot_deg=90.0, name_suffix="_c", tint=(1.04, 1.00, 0.96))
    m_oak_h = mats.oak_floor(rot_deg=0.0, name_suffix="_h")
    m_cedar = mats.cedar_beam()
    m_wainscot = mats.wainscot("oak")
    m_plaster = mats.plaster(warm=True)
    m_tile = mats.terracotta_tile()
    m_sky = mats.day_sky(emission=0.95)
    m_stone = mats.stone_moss()

    # 1. Diorama Plinth Base
    build_plinth(rb, mats, -2.42, 2.42, -2.06, 2.38)

    # 2. Exact Z=0.0 Honey-Oak Plank Flooring (grain runs cleanly along plank length!)
    build_plank_floor(
        rb,
        mats,
        FLOOR_X_MIN, FLOOR_X_MAX,
        FLOOR_Y_MIN, FLOOR_Y_MAX,
        [m_oak1, m_oak2, m_oak3],
        direction="Y",
        plank_width=0.26,
        seed=33,
    )

    # 3. Back Wall Built Cleanly Around Sunlit Window (X ∈ [-1.76, -0.82], Z ∈ [1.40, 2.36])
    wx0, wx1, wz0, wz1 = -1.76, -0.82, 1.40, 2.36
    by0, by1 = FLOOR_Y_MAX, FLOOR_Y_MAX + WALL_THICK

    rb.box("k_back_left", FLOOR_X_MIN - WALL_THICK, wx0, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("k_back_win_bot", wx0, wx1, by0, by1, 0.0, wz0, m_plaster, uv_scale=0.55)
    rb.box("k_back_win_top", wx0, wx1, by0, by1, wz1, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("k_back_right", wx1, FLOOR_X_MAX + WALL_THICK, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)

    # Vertical tongue-and-groove timber wainscoting + stone curb along back-left
    rb.box("k_stone_curb", FLOOR_X_MIN, -0.50, by0 - 0.04, by0 + 0.02, 0.0, 0.09, m_stone, bevel=0.008)
    rb.box("k_wain_back_l", FLOOR_X_MIN + 0.02, -0.50, by0 - 0.026, by0 + 0.01, 0.09, 0.90, m_wainscot, bevel=0.004, uv_scale=0.85)

    # CRISP SQUARE Terracotta Patterned Tile Backsplash (world-space BOX UVs so tiles are PERFECT SQUARES!)
    rb.box("k_tile_backsplash", FLOOR_X_MIN + 0.02, FLOOR_X_MAX - 0.02, by0 - 0.028, by0 + 0.01, 0.90, 1.36, m_tile, uv_mode="BOX", uv_scale=1.18)
    rb.box("k_tile_trim_b", FLOOR_X_MIN, FLOOR_X_MAX, by0 - 0.04, by0 + 0.01, 0.88, 0.92, m_cedar, bevel=0.004)
    rb.box("k_tile_trim_t", FLOOR_X_MIN, FLOOR_X_MAX, by0 - 0.04, by0 + 0.01, 1.35, 1.39, m_cedar, bevel=0.004)

    for px in (-2.08, -0.62, 2.08):
        rb.box(f"k_post_{px:+.2f}", px - 0.055, px + 0.055, by0 - 0.05, by0 + 0.02, 0.0, WALL_HEIGHT + 0.04, m_cedar, bevel=0.007)
    rb.box("k_back_crown", FLOOR_X_MIN - WALL_THICK - 0.02, FLOOR_X_MAX + WALL_THICK + 0.02, by0 - 0.05, by1 + 0.02, WALL_HEIGHT, WALL_HEIGHT + 0.095, m_cedar, bevel=0.008)
    rb.box("k_back_rail_hi", FLOOR_X_MIN, FLOOR_X_MAX, by0 - 0.04, by0 + 0.01, 2.48, 2.55, m_cedar, bevel=0.005)

    # 4. Sunlit Wooden Lattice Window + Lush Green Bamboo Outside!
    rb.box("win_sill", wx0 - 0.05, wx1 + 0.05, by0 - 0.06, by1 + 0.04, wz0 - 0.04, wz0 + 0.02, m_cedar, bevel=0.006)
    rb.box("win_head", wx0 - 0.05, wx1 + 0.05, by0 - 0.04, by1 + 0.04, wz1 - 0.02, wz1 + 0.04, m_cedar, bevel=0.006)
    rb.box("win_jamb_L", wx0 - 0.04, wx0 + 0.025, by0 - 0.04, by1 + 0.04, wz0, wz1, m_cedar, bevel=0.005)
    rb.box("win_jamb_R", wx1 - 0.025, wx1 + 0.04, by0 - 0.04, by1 + 0.04, wz0, wz1, m_cedar, bevel=0.005)
    sash_x1 = -1.25
    rb.box("sash_stile_R", sash_x1 - 0.03, sash_x1, by0 + 0.04, by0 + 0.08, wz0 + 0.02, wz1 - 0.02, m_cedar)
    rb.box("sash_washi", wx0 + 0.025, sash_x1 - 0.025, by0 + 0.055, by0 + 0.065, wz0 + 0.02, wz1 - 0.02, mats.shoji_washi(emission=0.45), uv_mode="PLANAR_XZ")
    for vx in (-1.58, -1.42):
        rb.box(f"sash_mv_{vx:.2f}", vx - 0.01, vx + 0.01, by0 + 0.045, by0 + 0.075, wz0 + 0.02, wz1 - 0.02, m_cedar)
    for vz in (1.64, 1.88, 2.12):
        rb.box(f"sash_mh_{vz:.2f}", wx0 + 0.025, sash_x1, by0 + 0.045, by0 + 0.075, vz - 0.01, vz + 0.01, m_cedar)

    rb.box("win_sky_box", wx0 - 0.06, wx1 + 0.06, by1 + 0.14, by1 + 0.18, wz0 - 0.04, wz1 + 0.04, m_sky, uv_mode="PLANAR_XZ")
    rb.box("win_box_top", wx0 - 0.06, wx1 + 0.06, by1, by1 + 0.18, wz1 + 0.02, wz1 + 0.06, m_cedar)
    rb.box("win_box_bot", wx0 - 0.06, wx1 + 0.06, by1, by1 + 0.18, wz0 - 0.06, wz0 - 0.02, m_cedar)
    rb.box("win_box_L", wx0 - 0.08, wx0 - 0.04, by1, by1 + 0.18, wz0 - 0.06, wz1 + 0.06, m_cedar)
    rb.box("win_box_R", wx1 + 0.04, wx1 + 0.08, by1, by1 + 0.18, wz0 - 0.06, wz1 + 0.06, m_cedar)

    m_bamb_stalk = mats.solid("mat_bamboo_fresh", (0.32, 0.62, 0.24), roughness=0.48)
    m_bamb_leaf = mats.solid("mat_bamboo_leaf", (0.40, 0.72, 0.26), roughness=0.52)
    for b_idx, (bx, lean) in enumerate([(-1.04, 0.07), (-0.90, -0.05)]):
        rb.cylinder(f"win_bamboo_{b_idx}", (bx, by1 + 0.08, 1.88), 0.020, 0.018, 0.94, m_bamb_stalk, segments=8, rot_euler=(0.0, lean, 0.0))
        for lz in (1.58, 1.80, 2.02, 2.22):
            for side_s in (-1, 1):
                rb.icosphere(
                    f"win_bleaf_{b_idx}_{lz:.2f}_{side_s}",
                    (bx + side_s * 0.082, by1 + 0.075, lz),
                    (0.095, 0.014, 0.026),
                    m_bamb_leaf,
                    subdivisions=1,
                    rot_euler=(0.0, side_s * 0.42, 0.0),
                )

    # 5. Traditional Tiled Kitchen Hearth Counter along Back Wall (strictly Y >= +1.66 -> walkable center 100% clear!)
    cx0, cx1 = -0.50, 1.92
    cy0, cy1 = 1.66, by0 + 0.01
    rb.box("hearth_body", cx0, cx1, cy0 + 0.02, cy1, 0.0, 0.80, m_wainscot, bevel=0.005, uv_scale=0.9)
    m_iron = mats.solid("mat_cast_iron", (0.14, 0.13, 0.13), roughness=0.42, metallic=0.82)
    for d_idx in range(4):
        dx0 = cx0 + 0.06 + d_idx * 0.58
        dx1 = dx0 + 0.50
        rb.box(f"cab_door_{d_idx}", dx0, dx1, cy0 + 0.006, cy0 + 0.025, 0.10, 0.72, m_cedar, bevel=0.004)
        rb.cylinder(f"cab_pull_{d_idx}", (0.5 * (dx0 + dx1), cy0, 0.48), 0.022, 0.022, 0.018, m_iron, segments=10, rot_euler=(math.pi / 2, 0.0, 0.0))
    rb.box("hearth_top_frame", cx0 - 0.03, cx1 + 0.03, cy0 - 0.015, cy1, 0.80, 0.865, m_cedar, bevel=0.008)
    rb.box("hearth_top_tiles", cx0 + 0.03, cx1 - 0.03, cy0 + 0.025, cy1 - 0.02, 0.862, 0.870, m_tile, uv_mode="BOX", uv_scale=1.2)

    # Traditional Iron Charcoal Brazier Trivet (Irori ring) on left of counter
    kx, ky, kz = -0.10, 1.78, 0.870
    rb.cylinder("hearth_brazier", (kx, ky, kz + 0.020), 0.145, 0.155, 0.040, m_iron, segments=16)
    m_ember = mats.solid("mat_ember", (0.96, 0.30, 0.08), roughness=0.55, emission_srgb=(1.0, 0.34, 0.06), emission_strength=2.2)
    rb.cylinder("hearth_ember", (kx, ky, kz + 0.038), 0.090, 0.090, 0.010, m_ember, segments=12)

    # 6. Heroic Gleaming Sculpted Copper Tea Kettle (Yakan)!
    m_copper = mats.solid("mat_copper_kettle", (0.86, 0.42, 0.20), roughness=0.22, metallic=0.88)
    m_copper_dk = mats.solid("mat_copper_knob", (0.28, 0.16, 0.10), roughness=0.52)
    ks = 1.20  # generous miniature hero scale so it shines from portrait camera!
    kettle_profile = [
        (0.0, 0.0),
        (0.098 * ks, 0.0),
        (0.122 * ks, 0.044 * ks),
        (0.118 * ks, 0.108 * ks),
        (0.084 * ks, 0.154 * ks),
        (0.060 * ks, 0.166 * ks),
        (0.066 * ks, 0.176 * ks),
        (0.048 * ks, 0.194 * ks),
        (0.014 * ks, 0.205 * ks),
        (0.0, 0.208 * ks),
    ]
    rb.lathe("copper_kettle_body", kettle_profile, (kx, ky), kz + 0.040, m_copper, segments=20)
    rb.icosphere("copper_kettle_knob", (kx, ky, kz + 0.040 + 0.220 * ks), (0.020 * ks, 0.020 * ks, 0.016 * ks), m_copper_dk, subdivisions=1)
    rb.tube(
        "copper_kettle_spout",
        [(kx + 0.098 * ks, ky, kz + 0.040 + 0.105 * ks), (kx + 0.150 * ks, ky, kz + 0.040 + 0.140 * ks), (kx + 0.180 * ks, ky, kz + 0.040 + 0.195 * ks)],
        [0.024 * ks, 0.018 * ks, 0.013 * ks],
        m_copper,
        segments=8,
    )
    rb.tube(
        "copper_kettle_handle",
        [
            (kx - 0.094 * ks, ky, kz + 0.040 + 0.148 * ks),
            (kx - 0.084 * ks, ky, kz + 0.040 + 0.260 * ks),
            (kx, ky, kz + 0.040 + 0.300 * ks),
            (kx + 0.084 * ks, ky, kz + 0.040 + 0.260 * ks),
            (kx + 0.094 * ks, ky, kz + 0.040 + 0.148 * ks),
        ],
        [0.011 * ks, 0.011 * ks, 0.014 * ks, 0.011 * ks, 0.011 * ks],
        m_iron,
        segments=8,
    )

    # 7. Rich Glazed Ceramic Matcha Bowls & Wooden Tea Canister Jars!
    m_cer_cream = mats.solid("mat_ceramic_cream", (0.94, 0.89, 0.78), roughness=0.28)
    m_cer_matcha = mats.solid("mat_ceramic_matcha", (0.36, 0.54, 0.31), roughness=0.30)
    m_cer_persim = mats.solid("mat_ceramic_persim", (0.78, 0.32, 0.20), roughness=0.28)
    m_cer_indigo = mats.solid("mat_ceramic_indigo", (0.20, 0.32, 0.50), roughness=0.28)

    def _add_bowl(bname: str, bx: float, by: float, bz: float, m_bowl: bpy.types.Material, sc: float = 1.0) -> None:
        prof = [(0.0, 0.0), (0.040 * sc, 0.0), (0.046 * sc, 0.014 * sc), (0.074 * sc, 0.048 * sc), (0.078 * sc, 0.080 * sc), (0.070 * sc, 0.080 * sc), (0.058 * sc, 0.024 * sc), (0.0, 0.020 * sc)]
        rb.lathe(bname, prof, (bx, by), bz, m_bowl, segments=16)

    def _add_canister(cname: str, cx_c: float, cy_c: float, cz_c: float, rad: float, h: float, m_body: bpy.types.Material, m_lid: bpy.types.Material) -> None:
        rb.cylinder(f"{cname}_b", (cx_c, cy_c, cz_c + h * 0.5), rad, rad, h, m_body, segments=14)
        rb.cylinder(f"{cname}_l", (cx_c, cy_c, cz_c + h + 0.015), rad * 1.06, rad * 0.96, 0.030, m_lid, segments=14)
        rb.icosphere(f"{cname}_k", (cx_c, cy_c, cz_c + h + 0.036), (rad * 0.28, rad * 0.28, 0.015), m_lid, subdivisions=1)

    _add_bowl("bowl_stack_1", 0.50, 1.78, kz, m_cer_cream, 1.12)
    _add_bowl("bowl_stack_2", 0.50, 1.78, kz + 0.062, m_cer_matcha, 1.04)
    _add_bowl("bowl_stack_3", 0.50, 1.78, kz + 0.120, m_cer_persim, 0.95)
    _add_bowl("bowl_solo", 0.72, 1.77, kz, m_cer_indigo, 1.00)

    _add_canister("jar_c1", 1.10, 1.78, kz, 0.062, 0.17, m_oak_h, m_cedar)
    _add_canister("jar_c2", 1.28, 1.78, kz, 0.058, 0.15, m_cer_matcha, m_cedar)
    _add_canister("jar_c3", 1.46, 1.78, kz, 0.056, 0.19, m_cer_persim, m_cedar)
    _add_canister("jar_c4", 1.65, 1.78, kz, 0.060, 0.14, m_cer_indigo, m_cedar)

    # 8. Two Floating Timber Wall Shelves + Peg Rail with Hanging Copper Pan, Wooden Ladle & Dried Herbs!
    for s_idx, (sx0, sx1, sz) in enumerate([(0.68, 1.84, 1.62), (0.68, 1.84, 2.08)]):
        rb.box(f"k_shelf_{s_idx}", sx0, sx1, 1.71, by0 + 0.01, sz - 0.036, sz, m_cedar, bevel=0.005)
        for bx in (sx0 + 0.14, sx1 - 0.14):
            rb.box(f"k_shelf_br_{s_idx}_{bx:.2f}", bx - 0.02, bx + 0.02, 1.78, by0 + 0.01, sz - 0.12, sz - 0.036, m_cedar)

    _add_canister("jar_s1", 1.26, 1.80, 2.08, 0.052, 0.15, m_cer_persim, m_oak_h)
    _add_canister("jar_s2", 1.44, 1.80, 2.08, 0.052, 0.16, m_cer_matcha, m_oak_h)
    _add_canister("jar_s3", 1.62, 1.80, 2.08, 0.050, 0.13, m_oak_h, m_cedar)
    _add_bowl("shelf_bowl_1", 0.90, 1.80, 2.08, m_cer_cream, 0.94)
    _add_bowl("shelf_bowl_2", 1.07, 1.80, 2.08, m_cer_indigo, 0.86)

    _add_bowl("shelf_bowl_3", 0.94, 1.80, 1.62, m_cer_persim, 0.98)
    _add_bowl("shelf_bowl_4", 0.94, 1.80, 1.62 + 0.056, m_cer_cream, 0.90)
    _add_canister("jar_s4", 1.32, 1.80, 1.62, 0.050, 0.13, m_cer_cream, m_cedar)
    _add_canister("jar_s5", 1.50, 1.80, 1.62, 0.050, 0.14, m_cer_indigo, m_cedar)
    _add_canister("jar_s6", 1.68, 1.80, 1.62, 0.052, 0.12, m_oak_h, m_cedar)

    rb.box("peg_rail", -0.42, 0.42, by0 - 0.035, by0 + 0.01, 2.08, 2.16, m_cedar, bevel=0.004)
    for px in (-0.28, -0.02, 0.24):
        rb.cylinder(f"peg_{px:+.2f}", (px, by0 - 0.05, 2.12), 0.012, 0.010, 0.05, m_oak_h, segments=8, rot_euler=(math.pi / 2, 0.0, 0.0))
    rb.cylinder("ladle_handle", (-0.02, by0 - 0.06, 1.94), 0.011, 0.014, 0.34, m_oak_h, segments=8)
    rb.icosphere("ladle_cup", (-0.02, by0 - 0.065, 1.74), (0.060, 0.034, 0.070), m_oak_h, subdivisions=2)
    rb.cylinder("mini_pan_h", (-0.28, by0 - 0.06, 2.02), 0.010, 0.010, 0.18, m_iron, segments=8)
    rb.cylinder("mini_pan", (-0.28, by0 - 0.06, 1.83), 0.100, 0.092, 0.038, m_copper, segments=16, rot_euler=(math.pi / 2, 0.0, 0.0))
    m_herb = mats.solid("mat_dried_herb", (0.76, 0.60, 0.26), roughness=0.86)
    for k in range(5):
        rb.cylinder(f"herb_stem_{k}", (0.24 + (k - 2) * 0.019, by0 - 0.06, 1.92), 0.013, 0.028, 0.33, m_herb, segments=6, rot_euler=(0.0, (k - 2) * 0.09, 0.0))

    # 9. Stepped Left & Right Walls with Matching Vertical Beadboard Wainscoting
    build_stepped_side_wall(rb, mats, "L", m_plaster, m_cedar, step_y=-0.45, low_h=1.55, full_h=WALL_HEIGHT, wainscot_mat=m_wainscot, wainscot_h=0.90)
    build_stepped_side_wall(rb, mats, "R", m_plaster, m_cedar, step_y=-0.45, low_h=1.55, full_h=WALL_HEIGHT, wainscot_mat=m_wainscot, wainscot_h=0.90)

    return rb


# ---------------------------------------------------------------------------
# ROOM 4: Attic Loft (`room_attic_loft.glb`)
# ---------------------------------------------------------------------------
def build_room_attic_loft(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_attic_loft")

    m_pine1 = mats.pine_wood(rot_deg=0.0)
    m_pine2 = mats.pine_wood(rot_deg=0.0, name_suffix="_b", tint=(0.94, 0.89, 0.82))
    m_pine3 = mats.pine_wood(rot_deg=0.0, name_suffix="_c", tint=(1.04, 1.00, 0.95))
    m_wain = mats.wainscot("pine")
    m_beam = mats.cedar_beam()
    m_plaster = mats.plaster(warm=True)
    m_sky = mats.day_sky(emission=1.05)
    m_terracotta = mats.solid("mat_terracotta_pot", (0.78, 0.36, 0.21), roughness=0.68)
    m_vine = mats.solid("mat_vine_leaf", (0.20, 0.54, 0.22), roughness=0.62)
    m_vine_lt = mats.solid("mat_vine_leaf_lt", (0.32, 0.68, 0.28), roughness=0.60)
    m_iron = mats.solid("mat_loft_iron", (0.16, 0.15, 0.14), roughness=0.48, metallic=0.78)
    m_lamp_glow = mats.solid("mat_loft_lamp", (1.0, 0.90, 0.62), roughness=0.25, emission_srgb=(1.0, 0.84, 0.45), emission_strength=3.0)

    # 1. Diorama Plinth Base
    build_plinth(rb, mats, -2.42, 2.42, -2.06, 2.24)

    # 2. Exact Z=0.0 Honey-Pine Wide Floorboards (straight pine fibers along X!)
    build_plank_floor(
        rb,
        mats,
        FLOOR_X_MIN, FLOOR_X_MAX,
        FLOOR_Y_MIN, FLOOR_Y_MAX,
        [m_pine1, m_pine2, m_pine3],
        direction="X",
        plank_width=0.30,
        seed=44,
    )

    # 3. Exact Clean A-Frame Attic Geometry!
    # Symmetrical pitched A-frame roof profile:
    #   Left eave:  (-2.22, Z = 1.48) -> Peak: (0.0, Z = 3.16)
    #   Right eave: (+2.22, Z = 1.48) -> Peak: (0.0, Z = 3.16)
    # Wait: slope angle = atan2(3.16 - 1.48, 2.22) = atan2(1.68, 2.22) = 37.1°!
    # Look how AWESOME 37.1° is:
    #   1. ZERO protruding corner wall behind the roof because the back gable follows this EXACT symmetric A-frame!
    #   2. The angled skylight on the left roof tilts at 37.1°, pointing its glowing blue sky & fluffy clouds RIGHT toward the portrait camera!
    #   3. Right roof is cutaway near the front (only back structural rafter & collar beam!) so the right interior & window stay wide open!
    by0, by1 = FLOOR_Y_MAX, FLOOR_Y_MAX + WALL_THICK
    eave_x = 2.22
    eave_z = 1.48
    peak_z = 3.16

    def roof_z_at(x: float) -> float:
        return peak_z - (peak_z - eave_z) * (abs(x) / eave_x)

    # Back Gable Wall built cleanly around Gable Window (X ∈ [+0.48, +1.28], Z ∈ [1.46, 2.12])!
    # Check roof height at x = +1.28: 3.16 - 1.68 * (1.28 / 2.22) = 2.19m -> cleanly ABOVE gwz1 = 2.10!
    gwx0, gwx1, gwz0, gwz1 = 0.44, 1.24, 1.46, 2.08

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
        rb._finalize_bm(bm, pname, mat, uv_scale=0.55)

    # Partition the exact symmetric pentagonal A-frame back wall cleanly around the gable window (ZERO overlap!):
    # Part 1: Left half from X=-2.22 to X=gwx0 (+0.44), peaking at (0.0, 3.16)!
    _extrude_xz_poly(
        "loft_back_left_gable",
        [(-eave_x, 0.0), (gwx0, 0.0), (gwx0, roof_z_at(gwx0)), (0.0, peak_z), (-eave_x, eave_z)],
        by0, by1, m_plaster,
    )
    # Part 2: Below gable window (gwx0..gwx1, 0..gwz0)
    rb.box("loft_back_win_bot", gwx0, gwx1, by0, by1, 0.0, gwz0, m_plaster, uv_scale=0.55)
    # Part 3: Above gable window up to exact right roofline
    _extrude_xz_poly(
        "loft_back_win_top",
        [(gwx0, gwz1), (gwx1, gwz1), (gwx1, roof_z_at(gwx1)), (gwx0, roof_z_at(gwx0))],
        by0, by1, m_plaster,
    )
    # Part 4: Far right slope from X=gwx1 to X=+2.22
    _extrude_xz_poly(
        "loft_back_right_gable",
        [(gwx1, 0.0), (eave_x, 0.0), (eave_x, eave_z), (gwx1, roof_z_at(gwx1))],
        by0, by1, m_plaster,
    )

    # Lower wainscoting & timber framing on back wall
    rb.box("loft_wain_R", 0.34, FLOOR_X_MAX - 0.02, by0 - 0.026, by0 + 0.01, 0.04, 1.02, m_wain, bevel=0.004, uv_scale=0.85)
    rb.box("loft_wain_L", FLOOR_X_MIN + 0.02, -1.64, by0 - 0.026, by0 + 0.01, 0.04, 1.02, m_wain, bevel=0.004, uv_scale=0.85)
    rb.box("loft_chairrail", FLOOR_X_MIN, FLOOR_X_MAX, by0 - 0.042, by0 + 0.01, 1.02, 1.07, m_beam, bevel=0.006)
    rb.box("loft_post_mid", 0.28, 0.39, by0 - 0.05, by0 + 0.02, 0.0, roof_z_at(0.34) - 0.04, m_beam, bevel=0.007)
    rb.box("loft_post_R", FLOOR_X_MAX - 0.05, FLOOR_X_MAX + 0.06, by0 - 0.05, by0 + 0.02, 0.0, eave_z + 0.06, m_beam, bevel=0.007)
    rb.box("loft_post_L", FLOOR_X_MIN - 0.06, FLOOR_X_MIN + 0.05, by0 - 0.05, by0 + 0.02, 0.0, eave_z + 0.06, m_beam, bevel=0.007)

    # 4. Left Knee Wall + Slanted Left Attic Roof with BIG Bright Angled Skylight!
    lx0, lx1 = FLOOR_X_MIN - WALL_THICK, FLOOR_X_MIN
    rb.box("loft_left_knee", lx0, lx1, FLOOR_Y_MIN, by1, 0.0, eave_z, m_plaster, uv_scale=0.55)
    rb.box("loft_left_wain", lx1 - 0.01, lx1 + 0.026, FLOOR_Y_MIN + 0.02, FLOOR_Y_MAX - 0.02, 0.04, 1.02, m_wain, bevel=0.004, uv_scale=0.85)
    rb.box("loft_left_base", lx0 - 0.015, lx1 + 0.032, FLOOR_Y_MIN, FLOOR_Y_MAX, 0.0, 0.09, m_beam, bevel=0.005)
    rb.box("loft_left_rail", lx0 - 0.015, lx1 + 0.038, FLOOR_Y_MIN - 0.01, by1 + 0.01, eave_z - 0.05, eave_z + 0.03, m_beam, bevel=0.006)
    rb.box("loft_left_post_f", lx0 - 0.015, lx1 + 0.035, FLOOR_Y_MIN - 0.02, FLOOR_Y_MIN + 0.09, 0.0, eave_z + 0.03, m_beam, bevel=0.007)
    rb.box("loft_left_post_m", lx0 - 0.015, lx1 + 0.035, -0.58, -0.47, 0.0, eave_z + 0.03, m_beam, bevel=0.007)

    # Exact slanted left roof basis aligned to (-eave_x, eave_z) -> (0.0, peak_z)!
    slope_p0 = Vector((-eave_x, 0.0, eave_z))
    slope_p1 = Vector((0.0, 0.0, peak_z))
    slope_vec = slope_p1 - slope_p0
    slope_len = slope_vec.length  # ~2.78m
    slope_dir = slope_vec.normalized()
    slope_nrm = Vector((slope_dir.z, 0.0, -slope_dir.x)).normalized()  # inward into room!

    def _slope_box(
        sname: str,
        s0: float,
        s1: float,
        y0: float,
        y1: float,
        n0: float,
        n1: float,
        mat: bpy.types.Material,
        bevel: float = 0.0,
        uv_mode: str = "BOX",
    ) -> None:
        bm = bmesh.new()
        corners = []
        for ss in (s0, s1):
            for yy in (y0, y1):
                for nn in (n0, n1):
                    p = slope_p0 + slope_dir * ss + Vector((0.0, yy, 0.0)) + slope_nrm * nn
                    corners.append(bm.verts.new(p))
        for f in [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]:
            bm.faces.new([corners[i] for i in f])
        if bevel > 0.0:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        rb._finalize_bm(bm, sname, mat, uv_mode=uv_mode, uv_scale=0.65)

    # Slanted roof spans Y ∈ [-0.52, +2.06], s ∈ [0.0, 2.32] (stops neatly just below the ridge beam!)
    # Large angled skylight centered prominently at Y ∈ [-0.14, +1.50], s ∈ [0.34, 1.92]!
    roof_s_max = 2.40
    sky_y0, sky_y1 = -0.14, 1.50
    sky_s0, sky_s1 = 0.34, 1.92
    _slope_box("roof_front_strip", 0.0, roof_s_max, -0.52, sky_y0, -0.12, 0.0, m_pine2, bevel=0.005)
    _slope_box("roof_back_strip", 0.0, roof_s_max, sky_y1, by1, -0.12, 0.0, m_pine2, bevel=0.005)
    _slope_box("roof_low_strip", 0.0, sky_s0, sky_y0, sky_y1, -0.12, 0.0, m_pine2, bevel=0.005)
    _slope_box("roof_high_strip", sky_s1, roof_s_max, sky_y0, sky_y1, -0.12, 0.0, m_pine2, bevel=0.005)

    # Chunky exposed A-frame timber rafters on the left slope
    for r_idx, ry in enumerate([-0.50, -0.15, 0.68, 1.51, 1.95]):
        _slope_box(f"attic_rafter_L_{r_idx}", -0.06, slope_len + 0.04, ry - 0.048, ry + 0.048, -0.02, 0.11, m_beam, bevel=0.007)

    # Right-side paired A-frame gable rafters (cleanly connecting Ridge Peak (0, 3.16) all the way to Right Eave (+2.22, 1.48)!)
    r_p0 = Vector((eave_x, 0.0, eave_z))
    r_p1 = Vector((0.0, 0.0, peak_z))
    r_dir = (r_p1 - r_p0).normalized()
    r_nrm = Vector((-r_dir.z, 0.0, -r_dir.x)).normalized()  # inward into room (-X, -Z)

    def _r_slope_box(sname: str, s0: float, s1: float, y0: float, y1: float, n0: float, n1: float, mat: bpy.types.Material, bevel: float = 0.006) -> None:
        bm = bmesh.new()
        corners = []
        for ss in (s0, s1):
            for yy in (y0, y1):
                for nn in (n0, n1):
                    p = r_p0 + r_dir * ss + Vector((0.0, yy, 0.0)) + r_nrm * nn
                    corners.append(bm.verts.new(p))
        for f in [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]:
            bm.faces.new([corners[i] for i in f])
        if bevel > 0.0:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        rb._finalize_bm(bm, sname, mat, uv_scale=0.65)

    # Back full right rafter + mid cutaway right truss rafter!
    _r_slope_box("attic_rafter_R_back", -0.06, slope_len + 0.04, by0 - 0.10, by1 + 0.02, -0.04, 0.11, m_beam)
    _r_slope_box("attic_rafter_R_mid", 0.55, slope_len + 0.04, 1.38, 1.49, -0.02, 0.10, m_beam)
    # Ridge beam, collar tie beams, and king post!
    rb.box("attic_ridge_beam", -0.065, 0.065, -0.52, by1 + 0.04, peak_z - 0.14, peak_z + 0.05, m_beam, bevel=0.008)
    rb.box("attic_collar_back", -1.16, 1.16, by0 - 0.07, by0 + 0.02, 2.34, 2.45, m_beam, bevel=0.006)
    rb.box("attic_collar_mid", -1.06, 1.06, 1.38, 1.49, 2.38, 2.49, m_beam, bevel=0.007)
    rb.box("attic_king_post_m", -0.05, 0.05, 1.39, 1.48, 2.48, peak_z - 0.10, m_beam, bevel=0.005)
    rb.box("attic_king_post_b", -0.05, 0.05, by0 - 0.06, by0 + 0.02, 2.44, peak_z - 0.10, m_beam, bevel=0.005)

    # Large Angled Skylight Frame, Muntins & Glowing Cerulean-Sky Daylight Panel!
    _slope_box("skylight_frame_bot", sky_s0 - 0.05, sky_s0 + 0.04, sky_y0 - 0.04, sky_y1 + 0.04, -0.14, 0.05, m_beam, bevel=0.006)
    _slope_box("skylight_frame_top", sky_s1 - 0.04, sky_s1 + 0.05, sky_y0 - 0.04, sky_y1 + 0.04, -0.14, 0.05, m_beam, bevel=0.006)
    _slope_box("skylight_frame_y0", sky_s0, sky_s1, sky_y0 - 0.04, sky_y0 + 0.04, -0.14, 0.05, m_beam, bevel=0.006)
    _slope_box("skylight_frame_y1", sky_s0, sky_s1, sky_y1 - 0.04, sky_y1 + 0.04, -0.14, 0.05, m_beam, bevel=0.006)
    mid_s = 0.5 * (sky_s0 + sky_s1)
    _slope_box("skylight_muntin_s", mid_s - 0.022, mid_s + 0.022, sky_y0 + 0.04, sky_y1 - 0.04, -0.06, 0.025, m_beam)
    for my in (sky_y0 + (sky_y1 - sky_y0) / 3.0, sky_y0 + 2.0 * (sky_y1 - sky_y0) / 3.0):
        _slope_box(f"skylight_muntin_y_{my:.2f}", sky_s0 + 0.04, sky_s1 - 0.04, my - 0.022, my + 0.022, -0.06, 0.025, m_beam)
    _slope_box("skylight_glass_sky", sky_s0 + 0.03, sky_s1 - 0.03, sky_y0 + 0.03, sky_y1 - 0.03, -0.10, -0.06, m_sky, uv_mode="PLANAR_YZ")

    # 5. Back Gable Window + Lush Potted Terracotta Trailing Green Vine!
    rb.box("gwin_sill", gwx0 - 0.08, gwx1 + 0.08, by0 - 0.14, by1 + 0.03, gwz0 - 0.05, gwz0 + 0.02, m_beam, bevel=0.006)
    rb.box("gwin_head", gwx0 - 0.06, gwx1 + 0.06, by0 - 0.05, by1 + 0.03, gwz1 - 0.02, gwz1 + 0.05, m_beam, bevel=0.006)
    rb.box("gwin_L", gwx0 - 0.05, gwx0 + 0.02, by0 - 0.05, by1 + 0.03, gwz0, gwz1, m_beam, bevel=0.005)
    rb.box("gwin_R", gwx1 - 0.02, gwx1 + 0.05, by0 - 0.05, by1 + 0.03, gwz0, gwz1, m_beam, bevel=0.005)
    rb.box("gwin_mv", 0.5 * (gwx0 + gwx1) - 0.015, 0.5 * (gwx0 + gwx1) + 0.015, by0 + 0.03, by0 + 0.06, gwz0, gwz1, m_beam)
    rb.box("gwin_mh", gwx0, gwx1, by0 + 0.03, by0 + 0.06, 0.5 * (gwz0 + gwz1) - 0.015, 0.5 * (gwz0 + gwz1) + 0.015, m_beam)
    rb.box("gwin_sky", gwx0 + 0.01, gwx1 - 0.01, by1 - 0.04, by1 - 0.01, gwz0 + 0.01, gwz1 - 0.01, m_sky, uv_mode="PLANAR_XZ")

    px_v, py_v, pz_v = 1.04, by0 - 0.075, gwz0 + 0.02
    pot_prof = [(0.0, 0.0), (0.052, 0.0), (0.074, 0.12), (0.080, 0.126), (0.080, 0.144), (0.065, 0.144), (0.056, 0.115), (0.0, 0.115)]
    rb.lathe("vine_pot", pot_prof, (px_v, py_v), pz_v, m_terracotta, segments=14)
    for k in range(6):
        a = k * 1.05
        rb.icosphere(f"vine_crown_{k}", (px_v + math.cos(a) * 0.050, py_v + math.sin(a) * 0.040, pz_v + 0.158), (0.052, 0.042, 0.036), m_vine if k % 2 == 0 else m_vine_lt, subdivisions=1)
    vine_paths = [
        [(px_v - 0.03, py_v - 0.04, pz_v + 0.13), (px_v - 0.09, py_v - 0.05, pz_v - 0.08), (px_v - 0.04, py_v - 0.04, pz_v - 0.32), (px_v - 0.10, py_v - 0.03, pz_v - 0.54)],
        [(px_v + 0.02, py_v - 0.05, pz_v + 0.13), (px_v + 0.06, py_v - 0.05, pz_v - 0.12), (px_v + 0.01, py_v - 0.04, pz_v - 0.40), (px_v + 0.07, py_v - 0.03, pz_v - 0.65)],
        [(px_v + 0.06, py_v - 0.03, pz_v + 0.12), (px_v + 0.14, py_v - 0.04, pz_v - 0.06), (px_v + 0.11, py_v - 0.03, pz_v - 0.30)],
        [(px_v - 0.06, py_v - 0.02, pz_v + 0.12), (px_v - 0.14, py_v - 0.03, pz_v - 0.04), (px_v - 0.16, py_v - 0.02, pz_v - 0.24)],
    ]
    for v_idx, vpts in enumerate(vine_paths):
        rb.tube(f"vine_stem_{v_idx}", vpts, [0.007] * len(vpts), m_vine, segments=5)
        for s_i in range(len(vpts) - 1):
            p0, p1 = Vector(vpts[s_i]), Vector(vpts[s_i + 1])
            for frac in (0.35, 0.78):
                lp = p0.lerp(p1, frac)
                for side_l in (-1, 1):
                    rb.icosphere(
                        f"vine_lf_{v_idx}_{s_i}_{int(frac*10)}_{side_l}",
                        (lp.x + side_l * 0.030, lp.y - 0.008, lp.z),
                        (0.036, 0.014, 0.028),
                        m_vine_lt if (s_i + side_l) % 2 == 0 else m_vine,
                        subdivisions=1,
                        rot_euler=(0.2, side_l * 0.45, 0.0),
                    )

    # Hanging Warm Iron-and-Washi Attic Lantern suspended from collar beam!
    lx_l, ly_l = 0.0, 1.44
    rb.cylinder("loft_lamp_chain", (lx_l, ly_l, 2.26), 0.008, 0.008, 0.24, m_iron, segments=6)
    rb.cylinder("loft_lamp_cap", (lx_l, ly_l, 2.13), 0.115, 0.045, 0.060, m_iron, segments=4, smooth=False, rot_euler=(0.0, 0.0, math.pi / 4))
    rb.box("loft_lamp_core", lx_l - 0.072, lx_l + 0.072, ly_l - 0.072, ly_l + 0.072, 1.92, 2.10, m_lamp_glow)
    rb.box("loft_lamp_bot", lx_l - 0.095, lx_l + 0.095, ly_l - 0.095, ly_l + 0.095, 1.89, 1.92, m_iron)
    for cx_s in (-0.078, 0.078):
        for cy_s in (-0.078, 0.078):
            rb.box(f"loft_lamp_bar_{cx_s:+.2f}_{cy_s:+.2f}", lx_l + cx_s - 0.009, lx_l + cx_s + 0.009, ly_l + cy_s - 0.009, ly_l + cy_s + 0.009, 1.91, 2.11, m_iron)

    # 6. Cozy Built-in Cedar Wall Cubbies with Rich Colorful Stacked Books (Y >= +1.68 -> floor center clear!)
    cbx0, cbx1 = -1.62, 0.28
    cby0, cby1 = 1.68, by0 + 0.01
    cbz0, cbz1 = 0.02, 1.04
    rb.box("cubby_top", cbx0 - 0.03, cbx1 + 0.03, cby0 - 0.02, cby1, cbz1 - 0.04, cbz1 + 0.02, m_beam, bevel=0.007)
    rb.box("cubby_bot", cbx0, cbx1, cby0, cby1, 0.0, 0.09, m_beam, bevel=0.004)
    rb.box("cubby_mid", cbx0 + 0.03, cbx1 - 0.03, cby0 + 0.01, cby1, 0.52, 0.56, m_pine1, bevel=0.004)
    for dx in (cbx0, cbx0 + 0.62, cbx0 + 1.24, cbx1 - 0.04):
        rb.box(f"cubby_div_{dx:+.2f}", dx, dx + 0.04, cby0, cby1, 0.08, cbz1 - 0.03, m_beam, bevel=0.004)
    rb.box("cubby_back", cbx0 + 0.02, cbx1 - 0.02, cby1 - 0.025, cby1, 0.08, cbz1 - 0.02, m_pine2)

    book_mats = [
        mats.solid("mat_bk_terra", (0.76, 0.28, 0.20), roughness=0.68),
        mats.solid("mat_bk_sage", (0.28, 0.50, 0.32), roughness=0.68),
        mats.solid("mat_bk_navy", (0.18, 0.29, 0.48), roughness=0.68),
        mats.solid("mat_bk_ochre", (0.84, 0.60, 0.18), roughness=0.68),
        mats.solid("mat_bk_cream", (0.90, 0.84, 0.70), roughness=0.72),
        mats.solid("mat_bk_plum", (0.48, 0.22, 0.34), roughness=0.68),
    ]
    rng_b = np.random.default_rng(505)
    cur_x = cbx0 + 0.07
    for i in range(8):
        bw = float(rng_b.uniform(0.038, 0.056))
        bh = float(rng_b.uniform(0.25, 0.34))
        rb.box(f"bk_ul_{i}", cur_x, cur_x + bw, cby0 + 0.03, cby1 - 0.03, 0.56, 0.56 + bh, book_mats[i % len(book_mats)], bevel=0.003)
        cur_x += bw + 0.006
    cur_z = 0.56
    for i in range(4):
        bh = 0.048
        bw = 0.28 - i * 0.015
        rb.box(f"bk_uc_{i}", cbx0 + 0.70, cbx0 + 0.70 + bw, cby0 + 0.03, cby1 - 0.03, cur_z, cur_z + bh, book_mats[(i + 2) % len(book_mats)], bevel=0.003)
        cur_z += bh + 0.002
    cur_x = cbx0 + 1.32
    for i in range(6):
        bw = 0.048
        bh = float(rng_b.uniform(0.25, 0.33))
        rb.box(f"bk_ur_{i}", cur_x, cur_x + bw, cby0 + 0.03, cby1 - 0.03, 0.56, 0.56 + bh, book_mats[(i + 3) % len(book_mats)], bevel=0.003)
        cur_x += bw + 0.007
    for bay, start_x in enumerate([cbx0 + 0.08, cbx0 + 0.70, cbx0 + 1.32]):
        if bay == 1:
            rb.box("cubby_basket", start_x, start_x + 0.44, cby0 + 0.02, cby1 - 0.03, 0.09, 0.36, m_pine1, bevel=0.014)
        else:
            cx_b = start_x
            for j in range(6):
                bw = 0.052
                bh = float(rng_b.uniform(0.26, 0.36))
                rb.box(f"bk_lo_{bay}_{j}", cx_b, cx_b + bw, cby0 + 0.03, cby1 - 0.03, 0.09, 0.09 + bh, book_mats[(bay * 3 + j) % len(book_mats)], bevel=0.003)
                cx_b += bw + 0.007
    rb.box("top_bk_1", -1.42, -1.08, cby0 + 0.01, cby1 - 0.03, cbz1 + 0.02, cbz1 + 0.072, book_mats[2], bevel=0.003)
    rb.box("top_bk_2", -1.39, -1.11, cby0 + 0.02, cby1 - 0.04, cbz1 + 0.073, cbz1 + 0.118, book_mats[0], bevel=0.003)
    rb.cylinder("top_pot", (-0.14, 1.79, cbz1 + 0.08), 0.055, 0.072, 0.12, m_terracotta, segments=12)
    for k in range(5):
        a = k * 1.25
        rb.icosphere(f"top_plant_{k}", (-0.14 + math.cos(a) * 0.052, 1.79 + math.sin(a) * 0.042, cbz1 + 0.165), (0.052, 0.038, 0.036), m_vine if k % 2 == 0 else m_vine_lt, subdivisions=1)

    # 7. Clean Knee-Height Right Wall matching the symmetric A-frame eave (Z = 1.48!)
    rx0, rx1 = FLOOR_X_MAX, FLOOR_X_MAX + WALL_THICK
    rb.box("loft_right_knee", rx0, rx1, FLOOR_Y_MIN, by1, 0.0, eave_z, m_plaster, uv_scale=0.55)
    rb.box("loft_right_wain", rx0 - 0.026, rx0 + 0.01, FLOOR_Y_MIN + 0.02, FLOOR_Y_MAX - 0.02, 0.04, 1.02, m_wain, bevel=0.004, uv_scale=0.85)
    rb.box("loft_right_base", rx0 - 0.032, rx1 + 0.015, FLOOR_Y_MIN, FLOOR_Y_MAX, 0.0, 0.09, m_beam, bevel=0.005)
    rb.box("loft_right_cap", rx0 - 0.038, rx1 + 0.02, FLOOR_Y_MIN - 0.02, by1 + 0.02, eave_z - 0.05, eave_z + 0.04, m_beam, bevel=0.008)
    rb.box("loft_right_post_f", rx0 - 0.035, rx1 + 0.015, FLOOR_Y_MIN - 0.02, FLOOR_Y_MIN + 0.09, 0.0, eave_z + 0.04, m_beam, bevel=0.007)
    rb.box("loft_right_post_m", rx0 - 0.035, rx1 + 0.015, 0.10, 0.21, 0.0, eave_z + 0.04, m_beam, bevel=0.007)

    return rb


# ---------------------------------------------------------------------------
# ROOM 5: Moonlit Study (`room_moon_study.glb`)
# ---------------------------------------------------------------------------
def build_room_moon_study(mats: MaterialLibrary) -> RoomBuilder:
    rb = RoomBuilder("room_moon_study")

    m_walnut = mats.walnut()
    m_walnut_y = mats.textured(
        "mat_walnut_y",
        "tex_wood_walnut",
        lambda: _gen_wood_rgb((0.38, 0.25, 0.16), (0.22, 0.13, 0.08), seed=259),
        roughness=0.50,
        uv_scale=(0.85, 0.85),
        uv_rot_deg=90.0,
    )
    m_plaster = mats.plaster(warm=False)
    m_washi = mats.shoji_washi(emission=0.18)
    m_night_sky = mats.night_sky()
    m_moon = mats.solid("mat_crescent_moon", (1.0, 0.96, 0.78), roughness=0.22, emission_srgb=(1.0, 0.94, 0.70), emission_strength=3.2)
    m_bamboo_sil = mats.solid("mat_bamboo_silhouette", (0.07, 0.24, 0.27), roughness=0.72)
    m_brass = mats.solid("mat_aged_brass", (0.80, 0.58, 0.22), roughness=0.26, metallic=0.88)
    m_sconce_glow = mats.solid("mat_sconce_glow", (1.0, 0.84, 0.45), roughness=0.22, emission_srgb=(1.0, 0.76, 0.30), emission_strength=3.6)

    # 1. Diorama Plinth Base
    build_plinth(rb, mats, -2.52, 2.42, -2.06, 2.46)

    # 2. Exact Z=0.0 Serene Tatami + Deep Walnut Floor Border
    build_tatami_floor(rb, mats, m_walnut, m_walnut_y, dark_indigo_heri=True)

    # 3. Back Wall with Exact Circular Cutout for Iconic Japanese MARUMADO Moon Window!
    by0, by1 = FLOOR_Y_MAX, FLOOR_Y_MAX + WALL_THICK
    rb.box("study_back_L", FLOOR_X_MIN - WALL_THICK, -0.92, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("study_back_R", 0.92, FLOOR_X_MAX + WALL_THICK, by0, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)

    cx_m, cz_m, rad_m = 0.0, 1.50, 0.74
    bm_m = bmesh.new()
    segs = 36
    inner_f, inner_b, outer_f, outer_b = [], [], [], []
    x_lo, x_hi, z_lo, z_hi = -0.92, 0.92, 0.0, WALL_HEIGHT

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

        inner_f.append(bm_m.verts.new((ix, by0, iz)))
        inner_b.append(bm_m.verts.new((ix, by1, iz)))
        outer_f.append(bm_m.verts.new((ox, by0, oz)))
        outer_b.append(bm_m.verts.new((ox, by1, oz)))

    for s in range(segs):
        sn = (s + 1) % segs
        bm_m.faces.new((inner_f[s], outer_f[s], outer_f[sn], inner_f[sn]))
        bm_m.faces.new((outer_b[s], inner_b[s], inner_b[sn], outer_b[sn]))
        bm_m.faces.new((inner_b[s], inner_f[s], inner_f[sn], inner_b[sn]))
        bm_m.faces.new((outer_f[s], outer_b[s], outer_b[sn], outer_f[sn]))
    rb._finalize_bm(bm_m, "study_back_marumado_wall", m_plaster, uv_scale=0.55)

    # Deep Walnut Timber Framing on Back Wall
    rb.box("study_back_base", FLOOR_X_MIN, FLOOR_X_MAX, by0 - 0.032, by0 + 0.015, 0.0, 0.095, m_walnut, bevel=0.005)
    rb.box("study_back_rail_lo", FLOOR_X_MIN, -0.92, by0 - 0.032, by0 + 0.015, 0.72, 0.79, m_walnut, bevel=0.005)
    rb.box("study_back_rail_loR", 0.92, FLOOR_X_MAX, by0 - 0.032, by0 + 0.015, 0.72, 0.79, m_walnut, bevel=0.005)
    rb.box("study_back_rail_hi", FLOOR_X_MIN - 0.02, FLOOR_X_MAX + 0.02, by0 - 0.040, by0 + 0.015, 2.34, 2.42, m_walnut, bevel=0.006)
    rb.box("study_back_crown", FLOOR_X_MIN - WALL_THICK - 0.02, FLOOR_X_MAX + WALL_THICK + 0.02, by0 - 0.055, by1 + 0.02, WALL_HEIGHT, WALL_HEIGHT + 0.10, m_walnut, bevel=0.008)
    for px in (-2.08, -0.92, 0.92, 2.08):
        rb.box(f"study_post_{px:+.2f}", px - 0.058, px + 0.058, by0 - 0.05, by0 + 0.02, 0.0, WALL_HEIGHT + 0.04, m_walnut, bevel=0.007)

    for rx in (-1.45, -0.48, 0.48, 1.45):
        rb.box(f"study_ceil_beam_{rx:+.2f}", rx - 0.048, rx + 0.048, FLOOR_Y_MAX - 0.45, by1 + 0.02, WALL_HEIGHT + 0.02, WALL_HEIGHT + 0.12, m_walnut, bevel=0.006)
    rb.box("study_ceil_fascia", FLOOR_X_MIN - WALL_THICK, FLOOR_X_MAX + WALL_THICK, FLOOR_Y_MAX - 0.48, FLOOR_Y_MAX - 0.39, WALL_HEIGHT + 0.01, WALL_HEIGHT + 0.11, m_walnut, bevel=0.006)

    # 4. Sculpted Deep Walnut Marumado Ring + Open Side Kumiko Shoji + HOLLOW Sky Sleeve + Crescent Moon + Bamboo!
    bm_ring = bmesh.new()
    r_in, r_out = rad_m - 0.02, rad_m + 0.075
    ry0, ry1 = by0 - 0.055, by1 + 0.055
    r_segs = 36
    v_inf, v_inb, v_outf, v_outb = [], [], [], []
    for s in range(r_segs):
        ang = (2.0 * math.pi * s) / r_segs
        ca, sa = math.cos(ang), math.sin(ang)
        v_inf.append(bm_ring.verts.new((cx_m + ca * r_in, ry0, cz_m + sa * r_in)))
        v_inb.append(bm_ring.verts.new((cx_m + ca * r_in, ry1, cz_m + sa * r_in)))
        v_outf.append(bm_ring.verts.new((cx_m + ca * r_out, ry0, cz_m + sa * r_out)))
        v_outb.append(bm_ring.verts.new((cx_m + ca * r_out, ry1, cz_m + sa * r_out)))
    for s in range(r_segs):
        sn = (s + 1) % r_segs
        bm_ring.faces.new((v_inf[s], v_outf[s], v_outf[sn], v_inf[sn]))
        bm_ring.faces.new((v_outb[s], v_inb[s], v_inb[sn], v_outb[sn]))
        bm_ring.faces.new((v_inb[s], v_inf[s], v_inf[sn], v_inb[sn]))
        bm_ring.faces.new((v_outf[s], v_outb[s], v_outb[sn], v_outf[sn]))
    bmesh.ops.bevel(bm_ring, geom=list(bm_ring.edges), offset=0.008, segments=1, affect="EDGES", clamp_overlap=True)
    rb._finalize_bm(bm_ring, "marumado_ring", m_walnut, uv_scale=1.2, smooth=True)

    # Half-open side kumiko shoji panels leaving wide 0.88m central opening for moon & bamboo!
    for side_s, name_s in [(-1, "L"), (1, "R")]:
        x_edge = side_s * 0.44
        max_dz = math.sqrt(max(0.01, (r_in - 0.01) ** 2 - x_edge ** 2))
        rb.box(f"maru_stile_{name_s}", x_edge - 0.016, x_edge + 0.016, by0 + 0.03, by0 + 0.068, cz_m - max_dz, cz_m + max_dz, m_walnut)
        bm_wp = bmesh.new()
        arc_pts = []
        n_arc = 12
        a_start = math.asin(-max_dz / (r_in + 0.01))
        a_end = math.asin(max_dz / (r_in + 0.01))
        for k in range(n_arc + 1):
            a = a_start + (a_end - a_start) * (k / n_arc)
            arc_pts.append((side_s * math.cos(a) * (r_in + 0.01), cz_m + math.sin(a) * (r_in + 0.01)))
        v_f = [bm_wp.verts.new((px, by0 + 0.044, pz)) for px, pz in arc_pts]
        v_b = [bm_wp.verts.new((px, by0 + 0.054, pz)) for px, pz in arc_pts]
        bm_wp.faces.new(v_f if side_s > 0 else list(reversed(v_f)))
        bm_wp.faces.new(list(reversed(v_b)) if side_s > 0 else v_b)
        rb._finalize_bm(bm_wp, f"maru_washi_{name_s}", m_washi, uv_mode="PLANAR_XZ")
        for dz_bar in (-0.36, -0.18, 0.0, 0.18, 0.36):
            if abs(dz_bar) < max_dz - 0.03:
                x_arc = side_s * math.sqrt(max(0.01, r_in ** 2 - dz_bar ** 2))
                rb.box(f"maru_hb_{name_s}_{dz_bar:+.2f}", min(x_edge, x_arc), max(x_edge, x_arc), by0 + 0.036, by0 + 0.064, cz_m + dz_bar - 0.011, cz_m + dz_bar + 0.011, m_walnut)
        xv = side_s * 0.59
        dzv = math.sqrt(max(0.01, r_in ** 2 - xv ** 2))
        rb.box(f"maru_vb_{name_s}", xv - 0.011, xv + 0.011, by0 + 0.036, by0 + 0.064, cz_m - dzv, cz_m + dzv, m_walnut)

    # HOLLOW tubular walnut shadow-box sleeve behind Marumado window (OPEN front -> zero obstruction!)
    sky_y = by1 + 0.24
    bm_sleeve = bmesh.new()
    s_in, s_out = r_in + 0.01, r_out
    sy0, sy1 = by1 - 0.01, sky_y + 0.04
    sv_if, sv_ib, sv_of, sv_ob = [], [], [], []
    for s in range(r_segs):
        ang = (2.0 * math.pi * s) / r_segs
        ca, sa = math.cos(ang), math.sin(ang)
        sv_if.append(bm_sleeve.verts.new((cx_m + ca * s_in, sy0, cz_m + sa * s_in)))
        sv_ib.append(bm_sleeve.verts.new((cx_m + ca * s_in, sy1, cz_m + sa * s_in)))
        sv_of.append(bm_sleeve.verts.new((cx_m + ca * s_out, sy0, cz_m + sa * s_out)))
        sv_ob.append(bm_sleeve.verts.new((cx_m + ca * s_out, sy1, cz_m + sa * s_out)))
    for s in range(r_segs):
        sn = (s + 1) % r_segs
        bm_sleeve.faces.new((sv_if[s], sv_of[s], sv_of[sn], sv_if[sn]))
        bm_sleeve.faces.new((sv_ob[s], sv_ib[s], sv_ib[sn], sv_ob[sn]))
        bm_sleeve.faces.new((sv_ib[s], sv_if[s], sv_if[sn], sv_ib[sn]))
        bm_sleeve.faces.new((sv_of[s], sv_ob[s], sv_ob[sn], sv_of[sn]))
    # Solid back cap ONLY at the very rear (sy1) so the back of the diorama is neat!
    bm_sleeve.faces.new(list(reversed(sv_ob)))
    rb._finalize_bm(bm_sleeve, "maru_sky_sleeve", m_walnut, smooth=True)

    # Starry Midnight Indigo Sky Disk facing directly into the room (-Y)!
    bm_sky = bmesh.new()
    s_verts = []
    for s in range(32):
        ang = (2.0 * math.pi * s) / 32
        s_verts.append(bm_sky.verts.new((cx_m + math.cos(ang) * (s_in + 0.01), sky_y - 0.015, cz_m + math.sin(ang) * (s_in + 0.01))))
    bm_sky.faces.new(list(reversed(s_verts)))
    ret = bmesh.ops.extrude_face_region(bm_sky, geom=list(bm_sky.faces))
    bmesh.ops.translate(bm_sky, vec=(0.0, 0.025, 0.0), verts=[g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)])
    rb._finalize_bm(bm_sky, "maru_night_sky", m_night_sky, uv_mode="PLANAR_XZ")

    # Luminous Sculpted 3D Golden-Cream Crescent Moon inside the Moon Window!
    mx_c, my_c, mz_c = 0.14, sky_y - 0.085, 1.72
    bm_moon = bmesh.new()
    r_outer = 0.21
    n_m = 22
    outer_pts, inner_pts = [], []
    ang0, ang1 = math.radians(-128), math.radians(102)
    for k in range(n_m + 1):
        t = k / n_m
        a = ang0 + (ang1 - ang0) * t
        ox = math.cos(a) * r_outer
        oz = math.sin(a) * r_outer
        outer_pts.append((ox, oz))
        pinch = math.sin(t * math.pi)
        ix = ox - math.cos(a) * (0.115 * pinch)
        iz = oz - math.sin(a) * (0.115 * pinch)
        inner_pts.append((ix, iz))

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

    # Silhouetted 3D Bamboo Stalks & Graceful Leaves silhouetted against the midnight sky!
    bamboo_y = sky_y - 0.135
    stalk_specs = [
        [(-0.36, bamboo_y, 0.84), (-0.28, bamboo_y, 1.24), (-0.18, bamboo_y, 1.62)],
        [(-0.20, bamboo_y + 0.02, 0.82), (-0.12, bamboo_y + 0.02, 1.18), (-0.04, bamboo_y + 0.02, 1.48)],
        [(0.34, bamboo_y + 0.01, 0.84), (0.26, bamboo_y + 0.01, 1.18), (0.18, bamboo_y + 0.01, 1.44)],
    ]
    for s_idx, spts in enumerate(stalk_specs):
        rb.tube(f"moon_bamboo_{s_idx}", spts, [0.017, 0.014, 0.010], m_bamboo_sil, segments=6)
        for p_idx, pt in enumerate(spts[1:]):
            for side_l in (-1, 1):
                for angle_off in (0.35, 0.72):
                    rb.icosphere(
                        f"moon_bleaf_{s_idx}_{p_idx}_{side_l}_{int(angle_off*10)}",
                        (pt[0] + side_l * 0.072, pt[1], pt[2] + 0.02),
                        (0.085, 0.010, 0.018),
                        m_bamboo_sil,
                        subdivisions=1,
                        rot_euler=(0.0, side_l * angle_off, 0.0),
                    )

    # 5. Left Wall with Recessed Tall Walnut Bookcase Filled with Jewel-Toned Books & Tied Scrolls!
    lx0, lx1 = FLOOR_X_MIN - WALL_THICK, FLOOR_X_MIN
    bk_y0, bk_y1 = -0.15, 1.45
    bk_z0, bk_z1 = 0.04, 2.28
    step_y_l, low_h_l = -0.50, 1.55

    rb.box("study_left_front", lx0, lx1, FLOOR_Y_MIN, step_y_l, 0.0, low_h_l, m_plaster, uv_scale=0.55)
    rb.box("study_left_mid", lx0, lx1, step_y_l, bk_y0, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("study_left_back", lx0, lx1, bk_y1, by1, 0.0, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("study_left_top", lx0, lx1, bk_y0, bk_y1, bk_z1, WALL_HEIGHT, m_plaster, uv_scale=0.55)
    rb.box("bookcase_backing", -2.36, -2.26, bk_y0 - 0.06, bk_y1 + 0.06, 0.0, bk_z1 + 0.08, m_walnut, bevel=0.005)

    rb.box("study_left_base_f", lx0 - 0.015, lx1 + 0.032, FLOOR_Y_MIN, bk_y0, 0.0, 0.09, m_walnut, bevel=0.005)
    rb.box("study_left_post_f", lx0 - 0.015, lx1 + 0.032, FLOOR_Y_MIN - 0.02, FLOOR_Y_MIN + 0.09, 0.0, low_h_l + 0.04, m_walnut, bevel=0.007)
    rb.box("study_left_post_s", lx0 - 0.015, lx1 + 0.035, step_y_l - 0.05, step_y_l + 0.05, 0.0, WALL_HEIGHT + 0.04, m_walnut, bevel=0.007)
    rb.box("study_left_cap_lo", lx0 - 0.015, lx1 + 0.032, FLOOR_Y_MIN - 0.02, step_y_l + 0.03, low_h_l, low_h_l + 0.065, m_walnut, bevel=0.008)
    rb.box("study_left_cap_hi", lx0 - 0.015, lx1 + 0.040, step_y_l - 0.04, by1 + 0.02, WALL_HEIGHT, WALL_HEIGHT + 0.095, m_walnut, bevel=0.008)

    # Front lip strictly at X = -1.96 (walkable center X >= -1.95 100% clear!)
    rb.box("bc_side_f", -2.26, -1.96, bk_y0 - 0.04, bk_y0 + 0.04, 0.0, bk_z1 + 0.05, m_walnut, bevel=0.005)
    rb.box("bc_side_b", -2.26, -1.96, bk_y1 - 0.04, bk_y1 + 0.04, 0.0, bk_z1 + 0.05, m_walnut, bevel=0.005)
    rb.box("bc_center_div", -2.26, -1.98, 0.63, 0.67, 0.08, bk_z1, m_walnut, bevel=0.004)
    rb.box("bc_crown", -2.28, -1.94, bk_y0 - 0.06, bk_y1 + 0.06, bk_z1, bk_z1 + 0.07, m_walnut, bevel=0.007)
    rb.box("bc_plinth", -2.26, -1.96, bk_y0, bk_y1, 0.0, 0.12, m_walnut, bevel=0.004)

    shelf_zs = [0.12, 0.54, 0.96, 1.38, 1.80]
    for sz in shelf_zs[1:]:
        rb.box(f"bc_shelf_{sz:.2f}", -2.26, -1.97, bk_y0 + 0.03, bk_y1 - 0.03, sz - 0.032, sz, m_walnut, bevel=0.004)

    sbook_mats = [
        mats.solid("mat_sbk_crimson", (0.72, 0.20, 0.18), roughness=0.64),
        mats.solid("mat_sbk_indigo", (0.18, 0.30, 0.54), roughness=0.64),
        mats.solid("mat_sbk_forest", (0.20, 0.46, 0.30), roughness=0.64),
        mats.solid("mat_sbk_ochre", (0.84, 0.62, 0.20), roughness=0.64),
        mats.solid("mat_sbk_tan", (0.74, 0.58, 0.40), roughness=0.68),
        mats.solid("mat_sbk_plum", (0.48, 0.22, 0.38), roughness=0.64),
    ]
    m_scroll = mats.solid("mat_scroll_paper", (0.94, 0.88, 0.74), roughness=0.78)
    m_scroll_tie = mats.solid("mat_scroll_tie", (0.74, 0.20, 0.16), roughness=0.72)
    rng_s = np.random.default_rng(606)

    for s_idx, sz in enumerate(shelf_zs):
        for bay, (by_a, by_b) in enumerate([(-0.08, 0.59), (0.70, 1.37)]):
            if (s_idx in (1, 3)) and bay == 1:
                scroll_coords = [
                    (by_a + 0.14, sz + 0.044),
                    (by_a + 0.25, sz + 0.044),
                    (by_a + 0.36, sz + 0.044),
                    (by_a + 0.195, sz + 0.128),
                    (by_a + 0.305, sz + 0.128),
                    (by_a + 0.25, sz + 0.210),
                ]
                for sc_i, (sy_c, sz_c) in enumerate(scroll_coords):
                    rb.cylinder(f"scroll_{s_idx}_{sc_i}", (-2.11, sy_c, sz_c), 0.042, 0.042, 0.24, m_scroll, segments=10, rot_euler=(0.0, math.pi / 2, 0.0))
                    rb.cylinder(f"scroll_tie_{s_idx}_{sc_i}", (-2.11, sy_c, sz_c), 0.044, 0.044, 0.026, m_scroll_tie, segments=10, rot_euler=(0.0, math.pi / 2, 0.0))
            else:
                cy_b = by_a + 0.02
                k_i = 0
                while cy_b < by_b - 0.07:
                    bw = float(rng_s.uniform(0.044, 0.068))
                    bh = float(rng_s.uniform(0.24, 0.34))
                    tilt = -0.14 if (cy_b + bw > by_b - 0.10 and k_i > 3) else 0.0
                    rb.box(
                        f"sbk_{s_idx}_{bay}_{k_i}",
                        -2.23, -1.98,
                        cy_b, cy_b + bw,
                        sz, sz + bh,
                        sbook_mats[(s_idx * 5 + bay * 3 + k_i) % len(sbook_mats)],
                        bevel=0.003,
                        rot_euler=(tilt, 0.0, 0.0) if tilt != 0.0 else None,
                    )
                    cy_b += bw + 0.008
                    k_i += 1

    # 6. Stepped Right Wall with Warm Glowing Antique Brass Wall Lantern Sconce!
    build_stepped_side_wall(rb, mats, "R", m_plaster, m_walnut, step_y=-0.35, low_h=1.55, full_h=WALL_HEIGHT)

    sx, sy, sz = FLOOR_X_MAX - 0.01, 0.55, 1.80
    rb.cylinder("sconce_plate", (sx, sy, sz), 0.068, 0.075, 0.032, m_brass, segments=12, rot_euler=(0.0, math.pi / 2, 0.0))
    rb.tube(
        "sconce_arm",
        [(sx, sy, sz), (sx - 0.09, sy, sz + 0.05), (sx - 0.19, sy, sz + 0.13), (sx - 0.27, sy, sz + 0.09), (sx - 0.27, sy, sz + 0.02)],
        [0.016, 0.014, 0.013, 0.012, 0.010],
        m_brass,
        segments=8,
    )
    lx_s = sx - 0.27
    rb.cylinder("sconce_roof_top", (lx_s, sy, sz - 0.01), 0.13, 0.028, 0.080, m_brass, segments=6, smooth=False)
    rb.cylinder("sconce_glass", (lx_s, sy, sz - 0.15), 0.074, 0.092, 0.22, m_sconce_glow, segments=6, smooth=False)
    rb.cylinder("sconce_base", (lx_s, sy, sz - 0.275), 0.035, 0.082, 0.048, m_brass, segments=6, smooth=False)
    rb.icosphere("sconce_finial", (lx_s, sy, sz - 0.312), (0.022, 0.022, 0.030), m_brass, subdivisions=1)
    for k in range(6):
        ang = k * math.pi / 3.0
        rb.cylinder(f"sconce_strut_{k}", (lx_s + math.cos(ang) * 0.088, sy + math.sin(ang) * 0.088, sz - 0.15), 0.008, 0.010, 0.23, m_brass, segments=6)

    return rb


# ---------------------------------------------------------------------------
# Scene Cleanup, Export, Stats, and EEVEE Preview Rendering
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
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = PREVIEW_W
    scene.render.resolution_y = PREVIEW_H
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"

    is_night = room_id == "room_moon_study"

    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if is_night:
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.12, 0.17, 0.29)), 1.0)
        bg.inputs["Strength"].default_value = 0.65
        scene.view_settings.exposure = 0.28
    else:
        # Warm Pana washi cream backdrop matching AtlasColors.appBg (#F6ECD7)!
        bg.inputs["Color"].default_value = (*srgb_to_linear((0.94, 0.89, 0.80)), 1.0)
        bg.inputs["Strength"].default_value = 0.72
        scene.view_settings.exposure = 0.05

    cam_data = bpy.data.cameras.new("PreviewCamera")
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_data.lens = 45.5 if room_id in ("room_living_room", "room_sakura_garden") else 51.0
    cam_obj = bpy.data.objects.new("PreviewCamera", cam_data)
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
        size: float = 2.0,
    ) -> None:
        ldata = bpy.data.lights.new(name, type=ltype)
        ldata.energy = energy
        ldata.color = srgb_to_linear(color_srgb)
        if ltype == "SUN":
            ldata.angle = math.radians(7.0)
        elif ltype == "AREA":
            ldata.size = size
        elif ltype == "POINT":
            ldata.shadow_soft_size = size
        lobj = bpy.data.objects.new(name, ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        if rot_target is not None:
            lobj.rotation_euler = (Vector(rot_target) - lobj.location).to_track_quat("-Z", "Y").to_euler()

    if is_night:
        # Silvery-blue moonlight streaming across from the Marumado window & upper-left
        _add_light("MoonKey", "SUN", (-2.2, 4.2, 5.5), (0.2, -0.5, 0.0), 1.6, (0.68, 0.82, 1.0))
        _add_light("TwilightFill", "AREA", (-3.5, -5.5, 3.8), (0.0, 0.4, 0.8), 115.0, (0.65, 0.77, 0.98), size=4.5)
        # Warm golden amber pool right inside the brass right-wall lantern sconce!
        _add_light("SconceWarm", "POINT", (1.66, 0.55, 1.64), None, 75.0, (1.0, 0.76, 0.36), size=0.22)
        # Gentle moonlight spill from the circular window onto the tatami floor
        _add_light("WindowMoonSpill", "POINT", (0.0, 1.65, 1.48), None, 38.0, (0.72, 0.86, 1.0), size=0.35)
    else:
        # Warm golden-hour Japanese morning sun casting crisp cozy shadows!
        _add_light("SunKey", "SUN", (-4.8, -3.2, 7.0), (0.4, 0.5, 0.0), 3.3, (1.0, 0.94, 0.84))
        _add_light("SkyFill", "AREA", (4.5, -5.2, 4.4), (0.0, 0.3, 0.8), 165.0, (0.90, 0.94, 1.0), size=5.0)
        _add_light("WarmBounce", "AREA", (0.0, -5.5, 1.4), (0.0, 1.2, 1.1), 85.0, (1.0, 0.92, 0.80), size=4.5)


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
    print(f"\n=== Building Pana 3D Miniature Rooms ({len(targets)} rooms) ===")

    with tempfile.TemporaryDirectory(prefix="pana_rooms_tex_") as tmp_str:
        tmp_dir = Path(tmp_str)
        summary = []

        for room_id in targets:
            reset_scene()
            mats = MaterialLibrary(tmp_dir)
            rb = ROOM_BUILDERS[room_id](mats)
            normalize_and_apply_transforms(rb.objects)

            tris = compute_triangle_count(rb.objects)
            glb_path = MODELS_DIR / f"{room_id}.glb"
            size_bytes = export_glb(glb_path, rb.objects)
            size_kb = size_bytes / 1024.0

            setup_preview_lighting_and_camera(room_id)
            png_path = PREVIEWS_DIR / f"{room_id}.png"
            render_preview(png_path)

            status = "OK"
            if tris > 18000:
                status = f"WARN_TRIS({tris}>18000)"
            if size_bytes > 1_500_000:
                status += f" WARN_SIZE({size_kb:.1f}KB>1500KB)"

            summary.append((room_id, tris, size_kb, status))
            print(f"[{status}] {room_id}: {tris:,} tris | {size_kb:.1f} KB | preview -> {png_path.name}")

    print("\n=== Summary ===")
    for room_id, tris, size_kb, status in summary:
        print(f"  {room_id:<20} {tris:>7,} tris   {size_kb:>7.1f} KB   {status}")


if __name__ == "__main__":
    main()
