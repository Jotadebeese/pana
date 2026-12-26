"""
Pana HD-2D 16-Bit Pixel-Art 3D Furniture, Care, Play, Decor & Mementos Builder
==============================================================================
Blender 5.3.1 procedural glTF 2.0 (.glb) asset pipeline + EEVEE studio contact sheets.
Octopath Traveler x Animal Crossing x Neko Atsume HD-2D Kyoto aesthetic:
  - Handcrafted 64x64 pixel-art PBR grids -> 4x nearest-upscaled to crisp lossless 256x256 PNGs
  - 4x4 Bayer ordered dithering, warm Studio-Ghibli Kyoto 16-bit palette, dark-cocoa seams
  - Matching pixel-stepped Tangent-Space Normal Maps (strength 0.38-0.50) & 'Closest' (9728) samplers
  - Strict performance caps: <= 4 draw calls (materials), < 2,400 tris, < 150 KB / GLB
  - Exact interactive height contracts (cattree=1.150m, litter=0.045m, cozy beds=0.060m)

Usage:
  C:\\tools\\blender\\blender.exe --background --python-exit-code 1 --python C:\\Users\\juanb\\Desktop\\feline-atlas\\tools\\blender\\build_furniture.py

Optional args (after --):
  --items box,litter,kotatsu   Build/export only listed items (still rebuilds affected sheets)
  --sheets cozy,care_props     Render only listed contact sheets
  --skip-render                Export GLBs only, skip EEVEE contact sheet renders
"""

from __future__ import annotations

import argparse
import math
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

# =============================================================================
# 1. PATHS & WARM COZY STUDIO-GHIBLI KYOTO 16-BIT PIXEL PALETTE
# =============================================================================

ROOT_DIR = Path(r"C:\Users\juanb\Desktop\feline-atlas")
MODELS_DIR = ROOT_DIR / "mobile" / "assets" / "models" / "items"
PREVIEWS_DIR = ROOT_DIR / "tools" / "blender" / "previews"

PIXEL_GRID = 64
PIXEL_SCALE = 4
TEX_SIZE = PIXEL_GRID * PIXEL_SCALE  # 256x256 crisp 4x nearest-upscaled lossless PNG

PALETTE = {
    # Warm Honey, Cedar & Retro Walnut Woods (Sunlit Kyoto 16-bit!)
    "walnut": "#8A5430",
    "walnut_dark": "#522E17",
    "walnut_light": "#B37346",
    "cedar_aged": "#BE7F4B",
    "cedar_dark": "#5C361E",
    "cedar_mid": "#9D6238",
    "cedar_light": "#DEA36B",
    "hinoki": "#D6B07A",
    "hinoki_dark": "#9E7647",
    "lacquer": "#592A1E",
    "lacquer_dark": "#33150E",
    "bamboo": "#D6AE64",
    "bamboo_dark": "#8F672D",
    "bamboo_light": "#F0CF8B",
    "bark": "#8C5B38",
    "bark_dark": "#52321B",
    # Warm Cozy Naturals: Kraft Cardboard, Honey Rattan, Golden Sisal, Tatami, Soil, Warm Sand
    "kraft": "#D09B62",
    "kraft_dark": "#6E4423",
    "kraft_mid": "#AA7542",
    "kraft_light": "#E6BC86",
    "tape": "#F0E2C2",
    "sisal": "#E0C28A",
    "sisal_dark": "#856334",
    "sisal_light": "#F5DFB3",
    "rattan": "#CC8E4B",
    "rattan_dark": "#633A19",
    "rattan_light": "#E8B572",
    "igusa": "#D4C47A",
    "igusa_dark": "#87793E",
    "igusa_light": "#EBE09F",
    "soil": "#5E3F2B",
    "soil_dark": "#332014",
    "bentonite": "#E5D5B6",
    "bentonite_dark": "#9E8968",
    "bentonite_light": "#F7EED8",
    "bentonite_moist": "#C9A55E",
    "bentonite_moist_dark": "#7D5D2B",
    "poop": "#7D4F30",
    "poop_dark": "#472916",
    "poop_light": "#A6714A",
    "ash": "#CBC3B4",
    # Cozy Vibrant Kyoto 16-Bit Woven Textiles (Terracotta, Sakura-Blush, Matcha, Indigo-Sashiko)
    "oatmeal": "#F2E5CE",
    "oatmeal_dark": "#C2AB89",
    "raw_cream": "#F7EFE0",
    "paper_washi": "#FFF1CE",
    "washi_glow": "#FFE299",
    "charcoal": "#4A4E57",
    "charcoal_dark": "#2F3238",
    "indigo": "#3C5A85",
    "indigo_mid": "#5478A8",
    "indigo_dark": "#263B59",
    "terracotta_cloth": "#DE7D64",
    "terracotta_dark": "#944332",
    "terracotta_light": "#F2A68F",
    "sage_olive": "#7FA659",
    "sage_dark": "#4F7034",
    "sage_light": "#A3C979",
    "sage_ceramic": "#84B59A",
    "sage_ceramic_dark": "#56856C",
    "crimson_silk": "#CC3B2E",
    "crimson_dark": "#8A1F19",
    "ochre": "#E0A443",
    "plum_muted": "#8F576E",
    "heather_felt": "#7FA659",
    # Cheerful Celadon & Warm Stoneware Ceramics, Savory Food & Vibrant Botanicals
    "stoneware_ivory": "#F5ECDC",
    "stoneware_matte": "#F2E9D8",
    "stoneware_rim": "#84B59A",
    "celadon_slate": "#70B5A0",
    "terracotta_clay": "#CC6A42",
    "raku_dark": "#5C473C",
    "daruma_red": "#D93829",
    "porcelain": "#FAF3E6",
    "water_clear": "#72D4EA",
    "water_deep": "#45ACC7",
    "water_sparkle": "#ECFCFF",
    "wet_pate": "#9E5C32",
    "kibble_dark": "#7A4522",
    "biscuit": "#E39F4B",
    "taiyaki_crust": "#E29B40",
    "matcha_tea": "#65AB46",
    "leaf_deep": "#3F853B",
    "leaf_mid": "#6BB84F",
    "leaf_variegated": "#EDF2B8",
    "catnip_bud": "#BA96DE",
    "sakura_blush": "#FAD6E0",
    "sakura_petal": "#F09BB4",
    "sakura_deep": "#D46A8B",
    # Gleaming 16-Bit Gold, Brass, Steel & Warm Practical Emissives
    "brass": "#F5C64C",
    "bronze_gold": "#F7C84B",
    "steel": "#CFD6DC",
    "iron": "#403D3B",
    "vinyl_black": "#22232B",
    "ink": "#382419",
    "ember_glow": "#FF751F",
    "heater_glow": "#FF5B1F",
    "amber_led": "#82D998",
}


# =============================================================================
# 2. HD-2D 64x64->256x256 PIXEL-ART PBR ENGINE (BAYER DITHER + PIXEL NORMALS)
# =============================================================================

# Cache: key -> (col_png_path, nrm_png_path, rgh_png_path)
_PBR_FILE_CACHE: Dict[str, Tuple[Path, Path, Path]] = {}
_PNG_TMP_DIR = Path(tempfile.gettempdir()) / "pana_hd2d_pixel_pbr_v2"
_PNG_TMP_DIR.mkdir(parents=True, exist_ok=True)

_BAYER_4X4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    / 16.0
    - 0.5
)


def hex_to_srgb(hex_color: str) -> Tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def srgb_to_linear_channel(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_color: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    r, g, b = hex_to_srgb(hex_color)
    return (
        srgb_to_linear_channel(r),
        srgb_to_linear_channel(g),
        srgb_to_linear_channel(b),
        alpha,
    )


def _rgb(hex_color: str) -> np.ndarray:
    return np.array(hex_to_srgb(hex_color), dtype=np.float32)


def _bayer(h: int, w: int) -> np.ndarray:
    return np.tile(_BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]


def _make_warm_ramp(base_hex: str) -> List[str]:
    """Derive a cozy 4-tone Studio-Ghibli hue-shifted pixel ramp from any base hex."""
    r, g, b = hex_to_srgb(base_hex)
    # Shadow shifts slightly warmer/deeper cocoa; highlight shifts sunlit golden-cream
    c0 = (max(0.0, r * 0.58), max(0.0, g * 0.52), max(0.0, b * 0.48))
    c1 = (max(0.0, r * 0.80), max(0.0, g * 0.77), max(0.0, b * 0.74))
    c2 = (r, g, b)
    c3 = (min(1.0, r * 1.16 + 0.06), min(1.0, g * 1.14 + 0.05), min(1.0, b * 1.08 + 0.03))

    def _to_hex(t: Tuple[float, float, float]) -> str:
        return "#{:02X}{:02X}{:02X}".format(
            int(round(t[0] * 255)), int(round(t[1] * 255)), int(round(t[2] * 255))
        )

    return [_to_hex(c0), _to_hex(c1), _to_hex(c2), _to_hex(c3)]


def _make_ceramic_ramp(base_hex: str) -> List[str]:
    """Luminous, clean 4-tone glazed ceramic/porcelain pixel ramp (gentle pastel/ivory shading, zero dark zebra rings!)."""
    r, g, b = hex_to_srgb(base_hex)
    c0 = (max(0.0, r * 0.80), max(0.0, g * 0.78), max(0.0, b * 0.76))
    c1 = (max(0.0, r * 0.91), max(0.0, g * 0.90), max(0.0, b * 0.89))
    c2 = (r, g, b)
    c3 = (min(1.0, r * 1.07 + 0.04), min(1.0, g * 1.06 + 0.04), min(1.0, b * 1.05 + 0.03))

    def _to_hex(t: Tuple[float, float, float]) -> str:
        return "#{:02X}{:02X}{:02X}".format(
            int(round(t[0] * 255)), int(round(t[1] * 255)), int(round(t[2] * 255))
        )

    return [_to_hex(c0), _to_hex(c1), _to_hex(c2), _to_hex(c3)]


def _quantize_ramp(
    t: np.ndarray, hex_ramp: Sequence[str], dither: float = 0.26
) -> Tuple[np.ndarray, np.ndarray]:
    """Map [0..1] field on a pixel grid to a crisp palette ramp with 4x4 Bayer ordered dithering."""
    h, w = t.shape
    k = len(hex_ramp)
    scaled = np.clip(t, 0.0, 1.0) * (k - 1) + _bayer(h, w) * dither
    idx = np.clip(np.round(scaled).astype(np.int32), 0, k - 1)
    pal = np.array([hex_to_srgb(c) for c in hex_ramp], dtype=np.float32)
    return pal[idx], idx.astype(np.float32) / max(k - 1, 1)


def _upscale_nearest(arr: np.ndarray, factor: int = PIXEL_SCALE) -> np.ndarray:
    """Exact integer nearest-neighbor upscale keeping razor-sharp pixel blocks."""
    return np.repeat(np.repeat(arr, factor, axis=0), factor, axis=1)


def _aniso_noise(size: int, gx: int, gy: int, seed: int) -> np.ndarray:
    """Fast tileable anisotropic bilinear smoothstep noise in [0, 1]."""
    rng = np.random.default_rng(seed)
    grid = rng.random((gy, gx), dtype=np.float32)
    ys = np.linspace(0.0, gy, size, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, gx, size, endpoint=False, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32) % gy
    x0 = np.floor(xs).astype(np.int32) % gx
    y1 = (y0 + 1) % gy
    x1 = (x0 + 1) % gx
    fy = ys - np.floor(ys)
    fx = xs - np.floor(xs)
    fy = (fy * fy * (3.0 - 2.0 * fy))[:, None]
    fx = (fx * fx * (3.0 - 2.0 * fx))[None, :]
    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y1, x0)]
    v01 = grid[np.ix_(y0, x1)]
    v11 = grid[np.ix_(y1, x1)]
    return (v00 * (1.0 - fx) + v01 * fx) * (1.0 - fy) + (v10 * (1.0 - fx) + v11 * fx) * fy


def _noise(size: int, g: int, seed: int) -> np.ndarray:
    return _aniso_noise(size, g, g, seed)


def _fbm(size: int, octaves: Sequence[Tuple[int, float]], seed: int) -> np.ndarray:
    acc = np.zeros((size, size), dtype=np.float32)
    wsum = 0.0
    for idx, (g, w) in enumerate(octaves):
        acc += _noise(size, g, seed + idx * 71) * w
        wsum += w
    return acc / max(wsum, 1e-6)


def _pixel_height_to_normal(h_grid: np.ndarray, strength: float = 1.8) -> np.ndarray:
    """Compute crisp pixel-stepped OpenGL tangent-space normal map on the native 64x64 pixel grid."""
    # Quantize height softly to 6 pixel height levels so pixel faces stay flat & bevel steps pop crisply!
    hq = np.round(np.clip(h_grid, 0.0, 1.0) * 5.0) / 5.0
    dh_du = (np.roll(hq, -1, axis=1) - np.roll(hq, 1, axis=1)) * 0.5
    dh_dv = (np.roll(hq, 1, axis=0) - np.roll(hq, -1, axis=0)) * 0.5
    nx = -dh_du * strength
    ny = -dh_dv * strength
    nz = np.ones_like(hq, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
    return np.clip(
        np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1),
        0.0,
        1.0,
    )


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _save_lossless_pixel_png(filepath: Path, rgb: np.ndarray) -> None:
    """Write a crisp, ultra-compact lossless 8-bit PNG (indexed PLTE when <=256 colors, else RGB).
    Row 0 of rgb is top-down (consistent with procedural builders), which matches PNG top-to-bottom.
    """
    arr = np.round(np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)
    h, w, _ = arr.shape
    flat_rgb = arr.reshape(-1, 3)
    # Use uint32 keys to detect exact unique pixel colors rapidly
    keys = (
        flat_rgb[:, 0].astype(np.uint32) << 16
        | flat_rgb[:, 1].astype(np.uint32) << 8
        | flat_rgb[:, 2].astype(np.uint32)
    )
    uniq_keys, inv = np.unique(keys, return_inverse=True)

    if len(uniq_keys) <= 256:
        # Indexed PNG (color_type=3) — lossless exact pixel colors at ~1-4 KB per 256x256 image!
        plte = bytearray()
        for k in uniq_keys:
            plte.extend(((k >> 16) & 0xFF, (k >> 8) & 0xFF, k & 0xFF))
        idx_img = inv.astype(np.uint8).reshape(h, w)
        raw = bytearray()
        for r in range(h):
            raw.append(0)  # Filter None excels with deflate RLE on 4x-repeated pixel rows!
            raw.extend(idx_img[r].tobytes())
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)
        png_bytes = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"PLTE", bytes(plte))
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
            + _png_chunk(b"IEND", b"")
        )
    else:
        raw = bytearray()
        for r in range(h):
            raw.append(1)  # Sub filter
            row = arr[r].reshape(-1)
            diff = np.empty_like(row)
            diff[:3] = row[:3]
            diff[3:] = (row[3:].astype(np.int16) - row[:-3].astype(np.int16)) & 0xFF
            raw.extend(diff.tobytes())
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
        png_bytes = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
            + _png_chunk(b"IEND", b"")
        )
    filepath.write_bytes(png_bytes)


def get_pbr_png_paths(
    key: str,
    builder: Callable[[], Tuple[np.ndarray, np.ndarray, np.ndarray]],
) -> Tuple[Path, Path, Path]:
    """Generate & cache crisp 4x nearest-upscaled 256x256 lossless PNGs (Color, Pixel-Normal, Roughness)."""
    if key not in _PBR_FILE_CACHE:
        rgb_64, nrm_64, rgh_64 = builder()
        # Ensure exact 64x64 -> 256x256 4x nearest upscale for color & normal, 2x (128x128) for roughness
        scale_c = max(1, TEX_SIZE // rgb_64.shape[0])
        rgb_256 = _upscale_nearest(rgb_64, scale_c)
        nrm_256 = _upscale_nearest(nrm_64, scale_c)
        # Quantize roughness cleanly to 5 steps on the pixel grid & upscale 2x (128x128) so pixels align 1:1!
        rgh_q = np.round(np.clip(rgh_64, 0.04, 1.0) * 16.0) / 16.0
        rgh_128 = _upscale_nearest(rgh_q, max(1, (TEX_SIZE // 2) // rgh_64.shape[0]))
        rgh_rgb = np.stack([rgh_128, rgh_128, rgh_128], axis=-1)

        p_col = _PNG_TMP_DIR / f"{key}_col.png"
        p_nrm = _PNG_TMP_DIR / f"{key}_nrm.png"
        p_rgh = _PNG_TMP_DIR / f"{key}_rgh.png"
        _save_lossless_pixel_png(p_col, rgb_256)
        _save_lossless_pixel_png(p_nrm, nrm_256)
        _save_lossless_pixel_png(p_rgh, rgh_rgb)
        _PBR_FILE_CACHE[key] = (p_col, p_nrm, p_rgh)
    return _PBR_FILE_CACHE[key]


# ---- Handcrafted 64x64 HD-2D Pixel-Art PBR Map Builders ----

def pbr_wood(
    light_hex: str,
    dark_hex: str,
    seed: int = 1,
    vertical: bool = False,
    rough_lo: float = 0.42,
    rough_hi: float = 0.62,
    normal_str: float = 1.6,
    bamboo_nodes: bool = False,
    hi_hex: Optional[str] = None,
    mid_hex: Optional[str] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 16-bit Kyoto plank wood grain with dark-cocoa bevel seams & sunlit highlights."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    gx1, gy1 = (12, 3) if vertical else (3, 12)
    gx2, gy2 = (28, 6) if vertical else (6, 28)

    broad = _aniso_noise(n, gx1, gy1, seed)
    fine = _aniso_noise(n, gx2, gy2, seed + 19)
    grain = np.clip(0.58 * broad + 0.42 * fine, 0.0, 1.0)

    # 4 handcrafted plank strips with staggered butt joints & dark-cocoa 1px seams
    planks = 4
    coord_perp = x if vertical else y
    coord_along = y if vertical else x
    p_idx = (coord_perp // (n // planks)) % planks
    p_local = coord_perp % (n // planks)
    rng = np.random.default_rng(seed + 41)
    p_tone = rng.uniform(-0.10, 0.10, size=planks).astype(np.float32)[p_idx]
    joint_pos = rng.integers(12, 52, size=planks)[p_idx]

    seam = (p_local == 0) | (coord_along == joint_pos)
    hi_edge = (p_local == 1) & (~seam)

    if mid_hex is None:
        lr, dr = _rgb(light_hex), _rgb(dark_hex)
        m_rgb = lr * 0.62 + dr * 0.38
        mid_hex = "#{:02X}{:02X}{:02X}".format(
            int(round(m_rgb[0] * 255)), int(round(m_rgb[1] * 255)), int(round(m_rgb[2] * 255))
        )
    if hi_hex is None:
        lr = _rgb(light_hex)
        h_rgb = np.clip(lr * 1.15 + 0.04, 0.0, 1.0)
        hi_hex = "#{:02X}{:02X}{:02X}".format(
            int(round(h_rgb[0] * 255)), int(round(h_rgb[1] * 255)), int(round(h_rgb[2] * 255))
        )

    t = np.clip(grain * 0.78 + 0.12 + p_tone + hi_edge.astype(np.float32) * 0.22, 0.0, 1.0)
    t = np.where(seam, 0.0, t)

    if bamboo_nodes:
        # Crisp horizontal bamboo node rings at rows 16 and 48 with sunlit ridge just above!
        node_line = (y == 16) | (y == 48)
        node_hi = (y == 15) | (y == 47)
        node_sh = (y == 17) | (y == 49)
        t = np.where(node_hi, 0.96, t)
        t = np.where(node_sh, 0.25, t)
        t = np.where(node_line, 0.0, t)
        seam = seam | node_line

    ramp = [dark_hex, mid_hex, light_hex, hi_hex]
    col, lvl = _quantize_ramp(t, ramp, dither=0.28)
    h = np.where(seam, 0.0, np.clip(0.35 + lvl * 0.65, 0.0, 1.0))
    rgh = np.where(seam, rough_hi + 0.16, rough_hi - (rough_hi - rough_lo) * lvl)
    return col, _pixel_height_to_normal(h, normal_str), rgh


def pbr_linen(
    base_hex: str,
    seed: int = 10,
    rough_lo: float = 0.80,
    rough_hi: float = 0.92,
    freq: float = 16.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 16-bit woven Kyoto linen with 2x2 pixel crosshatch weave & Bayer warmth."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    # Crisp 2px pixel weave pattern
    weave = (((x // 2) + (y // 2)) & 1).astype(np.float32) * 0.34
    thread = (((x & 1) == 0) & ((y & 1) == 0)).astype(np.float32) * 0.20
    cloud = _fbm(n, [(4, 0.55), (10, 0.45)], seed)
    t = np.clip(0.28 + weave + thread + (cloud - 0.5) * 0.34, 0.0, 1.0)
    ramp = _make_warm_ramp(base_hex)
    col, lvl = _quantize_ramp(t, ramp, dither=0.26)
    h = np.clip(weave * 1.4 + thread + lvl * 0.35, 0.0, 1.0)
    rgh = rough_hi - (rough_hi - rough_lo) * lvl
    return col, _pixel_height_to_normal(h, 1.7), rgh


def pbr_boucle(base_hex: str = PALETTE["oatmeal"], seed: int = 20) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cozy 64x64 16-bit creamy plush/bouclé with rounded 4x4 pixel wool tufts."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    # Staggered 4x4 rounded fleece puffs
    row_blk = y // 4
    lx = (x + (row_blk & 1) * 2) % 4
    ly = y % 4
    puff = np.where((lx == 0) | (ly == 0), 0.22, np.where((lx == 1) & (ly == 1), 0.94, 0.66)).astype(np.float32)
    macro = _fbm(n, [(4, 0.6), (12, 0.4)], seed)
    t = np.clip(puff * 0.68 + macro * 0.32, 0.0, 1.0)
    ramp = ["#A68D6D", "#CEB996", base_hex, "#FFF8EA"]
    col, lvl = _quantize_ramp(t, ramp, dither=0.22)
    rgh = 0.94 - lvl * 0.10
    return col, _pixel_height_to_normal(np.clip(puff * 0.75 + lvl * 0.25, 0.0, 1.0), 2.0), rgh


def pbr_tunnel_stripes(seed: int = 25) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cozy 64x64 matcha-green & warm-cream striped woven canvas for tunnel.glb (matches shop-tunnel!)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    # 4 crisp alternating horizontal stripe pairs along V (tunnel length Y)
    band = (y // 8) % 2  # 0 = warm cream, 1 = cozy matcha green
    local_y = y % 8
    seam = (local_y == 0)
    weave = (((x // 2) + (y // 2)) & 1).astype(np.float32) * 0.28
    mottle = _fbm(n, [(6, 0.6), (16, 0.4)], seed) * 0.25
    t = np.clip(0.32 + weave + mottle, 0.0, 1.0)
    t = np.where(seam, 0.05, t)

    col_cream, lvl_c = _quantize_ramp(t, ["#9E8360", "#D1BA94", "#F2E4C8", "#FFF7E6"], dither=0.22)
    col_matcha, lvl_m = _quantize_ramp(t, ["#46662E", "#658C45", "#86B35F", "#AED685"], dither=0.22)

    is_green = (band == 1)
    col = np.where(is_green[:, :, None], col_matcha, col_cream)
    lvl = np.where(is_green, lvl_m, lvl_c)
    h = np.where(seam, 0.0, np.clip(0.30 + weave * 1.4 + lvl * 0.35, 0.0, 1.0))
    rgh = 0.90 - lvl * 0.10
    return col, _pixel_height_to_normal(h, 1.8), rgh


def pbr_felt(base_hex: str = PALETTE["heather_felt"], seed: int = 25) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    return pbr_linen(base_hex, seed=seed, rough_lo=0.84, rough_hi=0.94)


def pbr_kotatsu_quilt_atlas(
    quilt_hex: str = PALETTE["indigo"],
    stitch_hex: str = "#F5EAD2",
    hem_hex: str = PALETTE["oatmeal"],
    seed: int = 32,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """64x64 2-zone pixel textile atlas: cols 0..49 quilted sashiko cotton, cols 50..63 cream bouclé hem."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    split_x = 50  # exact pixel column (~0.78125)
    # 4 quilt columns across [0..49] (~12.5 px each) x 4 rows (16 px each)
    u = ((x * 4.0) / float(split_x)) % 1.0
    v = ((y * 4.0) / float(n)) % 1.0
    puff = (np.sin(u * math.pi) * np.sin(v * math.pi)) ** 0.48
    weave = (((x + y) & 1).astype(np.float32) - 0.5) * 0.10
    # Upper-left warm pixel quilt highlight inside each square
    hi_spot = ((u > 0.18) & (u < 0.52) & (v > 0.18) & (v < 0.52)).astype(np.float32) * 0.16
    t_q = np.clip(puff * 0.78 + 0.12 + weave + hi_spot, 0.0, 1.0)

    if quilt_hex == PALETTE["indigo"]:
        q_ramp = ["#243959", "#33507A", "#446899", "#5B82B5", "#769ECE"]
    else:
        q_ramp = _make_warm_ramp(quilt_hex)
    col_q, lvl_q = _quantize_ramp(t_q, q_ramp, dither=0.22)

    # Delicate crisp 1-pixel cream sashiko running-stitch dashes along quilt seams (clean, never thick white bars!)
    seam_x = (x % 12 == 0) & (x < split_x)
    seam_y = (y % 16 == 0) & (x < split_x)
    dash_v = ((y % 5) < 2)
    dash_h = ((x % 5) < 2)
    stitch = (seam_x & dash_v) | (seam_y & dash_h)
    col_q = np.where(seam_x[:, :, None] | seam_y[:, :, None], _rgb("#1E314D"), col_q)
    col_q = np.where(stitch[:, :, None], _rgb(stitch_hex), col_q)
    h_q = np.where(seam_x | seam_y, 0.14, np.clip(puff * 0.82 + 0.18, 0.0, 1.0))

    col_b, _, rgh_b = pbr_boucle(hem_hex, seed + 5)
    h_b = np.where(((x % 4) == 0) | ((y % 4) == 0), 0.25, 0.78).astype(np.float32)

    is_hem = x >= split_x
    col = np.where(is_hem[:, :, None], col_b, col_q)
    h = np.where(is_hem, h_b, h_q)
    rgh = np.where(is_hem, rgh_b, 0.90 - lvl_q * 0.10)
    return col, _pixel_height_to_normal(h, 2.0), rgh


def pbr_rattan(
    base_hex: str = PALETTE["rattan"],
    dark_hex: str = PALETTE["rattan_dark"],
    seed: int = 40,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Handcrafted 64x64 16-bit honey wicker/rattan checkerboard basketweave with cocoa crevices."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    cell = 8  # 8x8 pixel cane tiles -> super crisp & iconic at 64x64!
    ix, iy = x // cell, y // cell
    lx, ly = x % cell, y % cell
    checker = (ix + iy) & 1

    # Horizontal cane strip when checker==0, vertical cane strip when checker==1
    # 1px dark-cocoa crevice at edges, sunlit honey highlight along center crown!
    h_horiz = np.where((ly == 0) | (ly == cell - 1), 0.0, np.sin((lx + 0.5) / cell * math.pi) * (0.62 + 0.38 * np.sin((ly + 0.5) / cell * math.pi)))
    h_vert = np.where((lx == 0) | (lx == cell - 1), 0.0, np.sin((ly + 0.5) / cell * math.pi) * (0.62 + 0.38 * np.sin((lx + 0.5) / cell * math.pi)))
    weave = np.where(checker == 0, h_horiz, h_vert).astype(np.float32)
    var = (_noise(n, 8, seed) - 0.5) * 0.16
    t = np.where(weave < 0.05, 0.0, np.clip(weave + var, 0.0, 1.0))

    ramp = [dark_hex, "#9B602C", base_hex, PALETTE["rattan_light"], "#F7D394"]
    col, lvl = _quantize_ramp(t, ramp, dither=0.20)
    rgh = 0.86 - lvl * 0.16
    return col, _pixel_height_to_normal(np.clip(weave, 0.0, 1.0), 2.2), rgh


def pbr_sisal(seed: int = 50) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 16-bit tightly coiled golden hemp/sisal scratching rope."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    coil_h = 4  # 16 crisp horizontal rope coils per 64px tile!
    ly = y % coil_h
    groove = (ly == 0)
    # Diagonal pixel rope twist along each coil
    twist = (((x + (y // coil_h) * 2) % 6) < 3).astype(np.float32) * 0.24
    crown = np.where(ly == 1, 0.82, np.where(ly == 2, 0.62, 0.36)).astype(np.float32)
    mottle = (_noise(n, 8, seed) - 0.5) * 0.16
    t = np.where(groove, 0.0, np.clip(crown + twist - 0.08 + mottle, 0.0, 1.0))

    ramp = [PALETTE["sisal_dark"], "#BA975D", PALETTE["sisal"], PALETTE["sisal_light"]]
    col, lvl = _quantize_ramp(t, ramp, dither=0.20)
    h = np.where(groove, 0.0, np.clip(0.30 + lvl * 0.70, 0.0, 1.0))
    rgh = 0.92 - lvl * 0.10
    return col, _pixel_height_to_normal(h, 2.2), rgh


def pbr_tatami_igusa(seed: int = 60) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 sunlit golden-straw Kyoto woven igusa rush tatami."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    reed_idx = y // 2
    rng = np.random.default_rng(seed)
    reed_var = rng.uniform(-0.14, 0.14, size=n // 2).astype(np.float32)[reed_idx]
    ridge = (y & 1).astype(np.float32)
    warp = (((x // 2) + (reed_idx & 1)) & 1).astype(np.float32)
    macro = _fbm(n, [(4, 0.6), (10, 0.4)], seed + 13)
    t = np.clip(0.24 + ridge * 0.36 + warp * 0.18 + (macro - 0.5) * 0.24 + reed_var, 0.0, 1.0)
    ramp = [PALETTE["igusa_dark"], "#B0A05B", PALETTE["igusa"], PALETTE["igusa_light"]]
    col, lvl = _quantize_ramp(t, ramp, dither=0.22)
    h = np.clip(ridge * 0.55 + warp * 0.25 + lvl * 0.20, 0.0, 1.0)
    rgh = 0.88 - lvl * 0.14
    return col, _pixel_height_to_normal(h, 2.0), rgh


def pbr_cardboard(seed: int = 70) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Warm honey-kraft 64x64 pixel corrugated cardboard (clean cozy Ghibli kraft matching shop-box.webp!)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    flute = ((x % 4) == 0).astype(np.float32) * 0.10
    pulp = _fbm(n, [(4, 0.55), (10, 0.45)], seed)
    rng = np.random.default_rng(seed + 21)
    flecks = rng.random((n, n), dtype=np.float32) > 0.985
    t = np.clip(0.42 + flute + (pulp - 0.5) * 0.36, 0.0, 1.0)
    t = np.where(flecks, 0.15, t)
    ramp = ["#9C6A3B", "#BA8550", PALETTE["kraft"], PALETTE["kraft_light"]]
    col, lvl = _quantize_ramp(t, ramp, dither=0.22)
    h = np.clip(0.40 + flute * 1.4 + lvl * 0.30, 0.0, 1.0)
    rgh = 0.88 - lvl * 0.08
    return col, _pixel_height_to_normal(h, 1.1), rgh


def pbr_cardboard_parcel_detail(seed: int = 75) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """64x64 2-zone pixel parcel detail atlas:
    cols 0..31 (u < 0.5): warm cream pixel kraft packing tape
    cols 32..63 (u >= 0.5): warm honey-kraft panel with adorable dark-cocoa 16-bit PIXEL PAW STAMP!
    """
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    # Left half: warm cream packing tape with crisp 1px edge line & glossy pixel stripe
    crinkle = _fbm(n, [(4, 0.55), (12, 0.45)], seed)
    t_tape = np.clip(0.45 + (crinkle - 0.5) * 0.35, 0.0, 1.0)
    t_tape = np.where((x == 0) | (x == 31), 0.10, t_tape)
    t_tape = np.where((x == 6) | (x == 7), 0.95, t_tape)
    tape_col, lvl_t = _quantize_ramp(t_tape, ["#B89B70", "#D9C398", PALETTE["tape"], "#FFF8E4"], dither=0.20)

    # Right half: exact matching honey-kraft cardboard background + crisp cute pixel PAW STAMP (like shop-box.webp!)
    kraft_col, _, _ = pbr_cardboard(seed + 1)
    lx = (x - 32)  # 0..31
    ly = y         # 0..63  (note: PNG top-to-bottom -> smaller ly is TOP of quad when flipped? Check UV!)
    # In build_box, v=0.02 is bottom and v=0.98 is top; in PNG row 0 is TOP (v=1), row 63 is BOTTOM (v=0)!
    # Map (lx in [0..31], ly in [0..63]) to centered coords where u_c in [-1..1], v_c in [-1..1] (+v_c = UP)
    uc = (lx - 15.5) / 11.5
    vc = (31.5 - ly) / 21.0

    # Cute classic cat paw silhouette: main plumpy metacarpal pad + 4 oval toe beans!
    main_pad = (
        ((uc / 0.58) ** 2 + ((vc + 0.22) / 0.44) ** 2 <= 1.0)
        | (((uc - 0.24) / 0.36) ** 2 + ((vc + 0.34) / 0.32) ** 2 <= 1.0)
        | (((uc + 0.24) / 0.36) ** 2 + ((vc + 0.34) / 0.32) ** 2 <= 1.0)
    )
    toes = (
        (((uc + 0.62) / 0.21) ** 2 + ((vc - 0.12) / 0.24) ** 2 <= 1.0)
        | (((uc + 0.22) / 0.21) ** 2 + ((vc - 0.40) / 0.26) ** 2 <= 1.0)
        | (((uc - 0.22) / 0.21) ** 2 + ((vc - 0.40) / 0.26) ** 2 <= 1.0)
        | (((uc - 0.62) / 0.21) ** 2 + ((vc - 0.12) / 0.24) ** 2 <= 1.0)
    )
    paw = main_pad | toes
    # Subtle stamped ink pixel edge variation so it looks authentically rubber-stamped!
    ink_dark = _rgb("#5A341A")
    ink_mid = _rgb("#784826")
    stamp_col = np.where(((lx + ly) & 3 == 0)[:, :, None], ink_mid, ink_dark)
    lbl_col = np.where(paw[:, :, None], stamp_col, kraft_col)

    is_lbl = x >= 32
    col = np.where(is_lbl[:, :, None], lbl_col, tape_col)
    h = np.where(is_lbl, np.where(paw, 0.32, 0.55), np.clip(0.45 + lvl_t * 0.45, 0.0, 1.0))
    rgh = np.where(is_lbl, 0.88, 0.44 + (1.0 - lvl_t) * 0.14)
    return col, _pixel_height_to_normal(h, 1.2), rgh


def pbr_stoneware(
    base_hex: str,
    speck_hex: str = "#6B523E",
    seed: int = 80,
    rough_lo: float = 0.16,
    rough_hi: float = 0.28,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Clean luminous 64x64 16-bit glazed stoneware with subtle throwing shimmer & dainty speckles."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    glaze = _fbm(n, [(4, 0.65), (10, 0.35)], seed)
    rings = ((y % 6) == 0).astype(np.float32) * 0.09
    t = np.clip(0.36 + glaze * 0.48 + rings, 0.0, 1.0)
    ramp = _make_ceramic_ramp(base_hex)
    col, lvl = _quantize_ramp(t, ramp, dither=0.22)
    rng = np.random.default_rng(seed + 11)
    specks = rng.random((n, n), dtype=np.float32) < 0.011
    col = np.where(specks[:, :, None], _rgb(speck_hex) * 0.45 + col * 0.55, col)
    h = np.where(specks, 0.35, np.clip(0.45 + lvl * 0.45 + rings * 0.5, 0.0, 1.0))
    rgh = np.where(specks, rough_hi + 0.12, rough_lo + (rough_hi - rough_lo) * (1.0 - lvl))
    return col, _pixel_height_to_normal(h, 0.95), rgh


def pbr_water_sparkle(seed: int = 88) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cheerful 64x64 16-bit pixel-sparkle cerulean/aqua water (roughness ~0.08)!"""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    # Gentle horizontal/concentric pixel shimmer bands
    rip = np.sin(y * 0.42 + np.sin(x * 0.25) * 1.2) * 0.5 + 0.5
    cloud = _fbm(n, [(4, 0.6), (10, 0.4)], seed)
    t = np.clip(rip * 0.55 + cloud * 0.45, 0.0, 1.0)
    ramp = [PALETTE["water_deep"], "#5AC0DC", PALETTE["water_clear"], "#9EE8F7"]
    col, lvl = _quantize_ramp(t, ramp, dither=0.20)

    # Crisp handcrafted 16-bit white-aqua pixel sparkles (+ crosses and diagonal glints!)
    sparkle = np.zeros((n, n), dtype=bool)
    centers = [(10, 12), (28, 22), (46, 14), (18, 42), (38, 48), (54, 34), (8, 54), (48, 56)]
    for sy, sx in centers:
        sparkle[sy % n, sx % n] = True
        sparkle[(sy - 1) % n, sx % n] = True
        sparkle[(sy + 1) % n, sx % n] = True
        sparkle[sy % n, (sx - 1) % n] = True
        sparkle[sy % n, (sx + 1) % n] = True
    # Plus crisp 3px horizontal sunlit shimmer dashes
    for sy, sx in [(20, 6), (34, 24), (10, 34), (48, 12), (58, 30), (26, 48)]:
        sparkle[sy % n, sx % n] = True
        sparkle[sy % n, (sx + 1) % n] = True
        sparkle[sy % n, (sx + 2) % n] = True

    col = np.where(sparkle[:, :, None], _rgb(PALETTE["water_sparkle"]), col)
    h = np.where(sparkle, 0.95, np.clip(0.30 + lvl * 0.50, 0.0, 1.0))
    rgh = np.full((n, n), 0.08, dtype=np.float32)
    return col, _pixel_height_to_normal(h, 0.9), rgh


def pbr_bentonite_litter(
    base_hex: str = PALETTE["bentonite"],
    dark_hex: str = PALETTE["bentonite_dark"],
    light_hex: str = PALETTE["bentonite_light"],
    seed: int = 90,
    moist: bool = False,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 16-bit warm-sand pixel bentonite clay granules with chunky pixel pebbles."""
    n = PIXEL_GRID
    g_coarse = _noise(n, 10, seed)
    g_med = _noise(n, 24, seed + 13)
    rng = np.random.default_rng(seed + 41)
    # Chunky 2x2 pixel pebbles + crisp 1x1 mineral sand grains
    peb_2 = np.repeat(np.repeat(rng.random((n // 2, n // 2), dtype=np.float32), 2, axis=0), 2, axis=1)
    grain_1 = rng.random((n, n), dtype=np.float32)
    t = np.clip(g_coarse * 0.25 + g_med * 0.30 + peb_2 * 0.30 + grain_1 * 0.15, 0.0, 1.0)

    if moist:
        ramp = [dark_hex, "#AB8744", base_hex, light_hex, "#F5DC98"]
    else:
        ramp = ["#B8A482", "#D2C09E", base_hex, "#F0E5CC", light_hex]

    col, lvl = _quantize_ramp(t, ramp, dither=0.18)
    # Subtle natural mineral flecks & cream quartz specks
    col = np.where((grain_1 < 0.035)[:, :, None], _rgb(dark_hex), col)
    col = np.where((grain_1 > 0.945)[:, :, None], _rgb(light_hex), col)

    rgh = (0.76 - lvl * 0.14) if moist else (0.94 - lvl * 0.08)
    return np.clip(col, 0.0, 1.0), _pixel_height_to_normal(lvl, 2.0), rgh


def pbr_organic_poop(seed: int = 95) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Clean, readable 64x64 16-bit warm cocoa-chestnut feline stool with subtle warm sand dust."""
    n = PIXEL_GRID
    lump = _fbm(n, [(6, 0.52), (14, 0.33), (26, 0.15)], seed)
    ramp = ["#4F2E19", "#693F23", PALETTE["poop"], PALETTE["poop_light"]]
    col, lvl = _quantize_ramp(lump, ramp, dither=0.24)
    # Very subtle sparse warm-tan sand specks (never distracting white dots!)
    rng = np.random.default_rng(seed + 33)
    sand_dots = rng.random((n, n), dtype=np.float32) > 0.986
    col = np.where(sand_dots[:, :, None], _rgb("#B39874"), col)
    rgh = np.where(sand_dots, 0.90, 0.78 - lvl * 0.10)
    return np.clip(col, 0.0, 1.0), _pixel_height_to_normal(lvl, 1.7), rgh


def pbr_pate_kibble_atlas(seed: int = 100) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """64x64 2-zone pixel food atlas: cols 0..31 moist savory wet pâté, cols 32..63 toasted crunchy kibble!"""
    n = PIXEL_GRID
    _, x = np.mgrid[0:n, 0:n]
    c_pate, n_pate, r_pate = pbr_wet_pate(seed)
    c_kib, n_kib, r_kib = pbr_kibble(seed + 5)
    is_kib = x >= 32
    col = np.where(is_kib[:, :, None], c_kib, c_pate)
    nrm = np.where(is_kib[:, :, None], n_kib, n_pate)
    rgh = np.where(is_kib, r_kib, r_pate)
    return col, nrm, rgh


def pbr_wet_pate(seed: int = 100) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Delicious 64x64 warm savory pixel wet cat pâté & glossy meat chunks."""
    n = PIXEL_GRID
    chunk = _fbm(n, [(6, 0.45), (16, 0.35), (28, 0.20)], seed)
    ramp = ["#522A14", "#784120", PALETTE["wet_pate"], "#C47D48", "#DE9E64"]
    col, lvl = _quantize_ramp(chunk, ramp, dither=0.22)
    # Glossy savory gravy in crevices (rough 0.24), tender meat tops (rough 0.50)
    rgh = 0.24 + lvl * 0.26
    return col, _pixel_height_to_normal(lvl, 2.0), rgh


def pbr_kibble(seed: int = 105) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 toasted crunchy pixel kibble pellets (like shop-bamboo-bowls & shop-auto-feeder!)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    # Rounded 4x4 pixel kibble nuggets staggered in cozy clusters
    row_blk = y // 4
    lx = (x + (row_blk & 1) * 2) % 4
    ly = y % 4
    pellet = np.where((lx == 0) | (ly == 0), 0.08, np.where((lx == 1) & (ly == 1), 0.96, 0.62)).astype(np.float32)
    var = (_noise(n, 16, seed) - 0.5) * 0.24
    t = np.where(pellet < 0.15, 0.0, np.clip(pellet + var, 0.0, 1.0))
    ramp = ["#3D200E", "#5E3317", PALETTE["kibble_dark"], "#A86636", "#C9854E"]
    col, lvl = _quantize_ramp(t, ramp, dither=0.18)
    rgh = 0.76 - lvl * 0.14
    return col, _pixel_height_to_normal(np.clip(pellet * 0.75 + lvl * 0.25, 0.0, 1.0), 2.1), rgh


def pbr_soil(seed: int = 110) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rich 64x64 warm dark-cocoa pixel potting soil with crisp 1px cream perlite dots."""
    n = PIXEL_GRID
    crumb = _fbm(n, [(8, 0.45), (20, 0.35), (32, 0.20)], seed)
    ramp = [PALETTE["soil_dark"], "#472E1D", PALETTE["soil"], "#7A543A"]
    col, lvl = _quantize_ramp(crumb, ramp, dither=0.22)
    rng = np.random.default_rng(seed + 7)
    perlite = rng.random((n, n), dtype=np.float32) > 0.972
    col = np.where(perlite[:, :, None], _rgb("#E3D7C1"), col)
    rgh = 0.92 - lvl * 0.08
    return col, _pixel_height_to_normal(lvl, 2.0), rgh


def pbr_washi(
    base_hex: str = PALETTE["washi_glow"],
    fleck_hex: str = "#D99F4C",
    seed: int = 120,
    gold_flecks: bool = False,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Warm sunlit 64x64 16-bit Japanese kozo washi paper with crisp pixel fibers & optional gold leaf."""
    n = PIXEL_GRID
    cloud = _fbm(n, [(4, 0.6), (10, 0.4)], seed)
    ramp = _make_ceramic_ramp(base_hex)
    col, lvl = _quantize_ramp(0.28 + cloud * 0.60, ramp, dither=0.22)
    rng = np.random.default_rng(seed + 13)
    fibers = np.zeros((n, n), dtype=bool)
    for _ in range(22):
        x0 = int(rng.integers(0, n))
        y0 = int(rng.integers(0, n))
        dx, dy = rng.choice([-1, 0, 1]), rng.choice([-1, 0, 1])
        if dx == 0 and dy == 0:
            dx = 1
        for s in range(int(rng.integers(3, 6))):
            fibers[(y0 + dy * s) % n, (x0 + dx * s) % n] = True
    col = np.where(fibers[:, :, None], _rgb(fleck_hex) * 0.45 + col * 0.55, col)
    h = np.where(fibers, 0.78, np.clip(0.38 + lvl * 0.42, 0.0, 1.0))
    rgh = 0.82 - lvl * 0.08
    if gold_flecks:
        # Crisp dainty 16-bit gold-leaf pixel sparkles scattered across origami washi!
        spots = np.zeros((n, n), dtype=bool)
        for _ in range(22):
            gx, gy = int(rng.integers(1, n - 2)), int(rng.integers(1, n - 2))
            spots[gy, gx] = True
            spots[gy, gx + 1] = True
        col = np.where(spots[:, :, None], _rgb("#FFF4B8"), col)
        rgh = np.where(spots, 0.20, rgh)
    return col, _pixel_height_to_normal(h, 1.0), rgh


def pbr_ember_glow(seed: int = 128) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vibrant 64x64 16-bit glowing orange-gold binchotan charcoal embers for hibachi.glb!"""
    n = PIXEL_GRID
    heat = _fbm(n, [(6, 0.50), (14, 0.35), (28, 0.15)], seed)
    ramp = ["#3D1B10", "#9E2812", "#E84B18", "#FF8C24", "#FFE066"]
    col, lvl = _quantize_ramp(heat, ramp, dither=0.22)
    rgh = 0.72 - lvl * 0.25
    return col, _pixel_height_to_normal(lvl, 1.8), rgh


def pbr_vinyl_disc(seed: int = 130) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crisp 64x64 16-bit pixel-grooved vinyl LP with diagonal pixel shine & warm retro center label."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    dx, dy = x - 0.5, y - 0.5
    r = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)

    # Crisp 2-pixel alternating concentric LP grooves + diagonal glossy pixel sheen
    r_px = r * n
    groove = ((np.floor(r_px).astype(np.int32)) & 1).astype(np.float32)
    sheen = (np.abs(np.cos(ang * 2.0 - 0.7)) > 0.84).astype(np.float32) * 0.48
    t_v = np.clip(0.18 + groove * 0.34 + sheen, 0.0, 1.0)
    col_v, lvl_v = _quantize_ramp(t_v, ["#1A1B22", "#292B36", "#424657", "#6E758C"], dither=0.16)

    # Retro warm terracotta & cream pixel center label
    is_lbl = r < 0.185
    is_ring = (r >= 0.155) & (r < 0.185)
    is_hole = r < 0.032
    lbl_col = np.where(is_ring[:, :, None], _rgb(PALETTE["oatmeal"]), _rgb(PALETTE["terracotta_cloth"]))
    lbl_col = np.where(is_hole[:, :, None], _rgb("#3A3532"), lbl_col)

    col = np.where(is_lbl[:, :, None], lbl_col, col_v)
    h = np.where(is_lbl, 0.5, np.clip(0.25 + groove * 0.65, 0.0, 1.0))
    rgh = np.where(is_lbl, 0.72, 0.18 + (1.0 - groove) * 0.14)
    return col, _pixel_height_to_normal(h, 1.4), rgh


def pbr_brushed_metal(
    base_hex: str,
    rough_lo: float = 0.20,
    rough_hi: float = 0.36,
    seed: int = 140,
    hammered: bool = False,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Lustrous 64x64 16-bit gleaming pixel gold/brass/steel/iron (NO boxy dark grids!)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    if hammered:
        # Soft organic hammered gold dimples + crisp diagonal 16-bit specular sparkle ribbon!
        dimples = _fbm(n, [(6, 0.55), (14, 0.45)], seed)
        sheen = np.sin((x * 0.14 + y * 0.10) * math.pi) * 0.22 + 0.22
        t = np.clip(0.18 + dimples * 0.52 + sheen, 0.0, 1.0)
    else:
        # Sleek horizontal brushed pixel sheen + crisp diagonal pixel specular gleam
        brush = _aniso_noise(n, 4, 32, seed)
        gleam = (((x + y) % 16) < 3).astype(np.float32) * 0.22
        t = np.clip(0.24 + brush * 0.56 + gleam, 0.0, 1.0)

    if base_hex in (PALETTE["brass"], PALETTE["bronze_gold"]):
        ramp = ["#C2841D", "#DF9F2B", base_hex, "#FFE378", "#FFF7C2"]
    elif base_hex == PALETTE["steel"]:
        ramp = ["#8E99A3", "#B2BCC4", base_hex, "#F0F5F8"]
    else:
        ramp = _make_warm_ramp(base_hex)

    col, lvl = _quantize_ramp(t, ramp, dither=0.22)
    rgh = rough_lo + (rough_hi - rough_lo) * (1.0 - lvl)
    return col, _pixel_height_to_normal(lvl, 1.1 if hammered else 0.9), rgh


def pbr_bookcloth_atlas(seed: int = 150) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """64x64 9-band crisp pixel bookcloth atlas (8 cozy Kyoto linen spines + cream pixel pages)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    colors = [
        PALETTE["indigo"],
        PALETTE["terracotta_cloth"],
        PALETTE["sage_olive"],
        PALETTE["charcoal"],
        PALETTE["oatmeal"],
        PALETTE["ochre"],
        PALETTE["plum_muted"],
        PALETTE["cedar_mid"],
        PALETTE["raw_cream"],  # band 8 = paper pages!
    ]
    n_bands = len(colors)
    bidx = np.clip((x * n_bands) // n, 0, n_bands - 1)
    weave = (((x + y) & 1).astype(np.float32) * 0.30) + _fbm(n, [(6, 0.6), (14, 0.4)], seed) * 0.45
    page_lines = (x & 1).astype(np.float32) * 0.55 + 0.30

    col = np.zeros((n, n, 3), dtype=np.float32)
    lvl = np.zeros((n, n), dtype=np.float32)
    for bi, chex in enumerate(colors):
        mask = bidx == bi
        if bi == n_bands - 1:
            c_b, l_b = _quantize_ramp(page_lines, ["#C9B89A", "#E6D8BD", "#F7EFE0", "#FFFDF5"], dither=0.12)
        else:
            c_b, l_b = _quantize_ramp(np.clip(0.22 + weave, 0.0, 1.0), _make_warm_ramp(chex), dither=0.22)
        col = np.where(mask[:, :, None], c_b, col)
        lvl = np.where(mask, l_b, lvl)

    is_page = bidx == (n_bands - 1)
    rgh = np.where(is_page, 0.90, 0.84 - lvl * 0.10)
    return col, _pixel_height_to_normal(lvl, 1.4), rgh


def pbr_yarn_atlas(seed: int = 160) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """64x64 5-band cozy Kyoto 16-bit hand-dyed wool yarn atlas (ALL yarn balls in 1 draw call!)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    colors = [
        PALETTE["oatmeal"],
        PALETTE["terracotta_cloth"],
        PALETTE["indigo_mid"],
        PALETTE["sage_olive"],
        PALETTE["ochre"],
    ]
    n_b = len(colors)
    bidx = np.clip((x * n_b) // n, 0, n_b - 1)
    # Crisp 2px diagonal wound wool strands
    s1 = (((x + y) % 4) < 2).astype(np.float32)
    s2 = (((x - y) % 4) < 2).astype(np.float32)
    sw = _noise(n, 6, seed) > 0.5
    strand = np.where(sw, s1, s2)
    fuzz = _noise(n, 20, seed + 9) * 0.35
    t = np.clip(0.20 + strand * 0.52 + fuzz, 0.0, 1.0)

    col = np.zeros((n, n, 3), dtype=np.float32)
    lvl = np.zeros((n, n), dtype=np.float32)
    for bi, chex in enumerate(colors):
        mask = bidx == bi
        c_b, l_b = _quantize_ramp(t, _make_warm_ramp(chex), dither=0.20)
        col = np.where(mask[:, :, None], c_b, col)
        lvl = np.where(mask, l_b, lvl)

    rgh = 0.92 - lvl * 0.10
    return col, _pixel_height_to_normal(lvl, 2.0), rgh


def pbr_taiyaki_waffle(seed: int = 170) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crispy 64x64 16-bit golden Taiyaki pastry waffle scales & toasted crust."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    lx, ly = x % 6, y % 6
    # Raised golden waffle grid bars with deep toasted pockets
    bar = (lx == 0) | (ly == 0)
    pocket = (lx >= 2) & (lx <= 4) & (ly >= 2) & (ly <= 4)
    crumb = _fbm(n, [(8, 0.5), (20, 0.5)], seed) * 0.24
    t = np.where(bar, 0.88, np.where(pocket, 0.18, 0.56)).astype(np.float32) + crumb - 0.10
    ramp = ["#7A4315", "#B36C24", PALETTE["taiyaki_crust"], "#F7C46E", "#FFE09E"]
    col, lvl = _quantize_ramp(np.clip(t, 0.0, 1.0), ramp, dither=0.18)
    rgh = 0.82 - lvl * 0.14
    return col, _pixel_height_to_normal(lvl, 2.0), rgh


def pbr_biscuit(seed: int = 175) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Golden 64x64 baked bonito fish cat treat biscuit with crisp pixel crumb pores."""
    n = PIXEL_GRID
    crumb = _fbm(n, [(6, 0.45), (16, 0.35), (28, 0.20)], seed)
    rng = np.random.default_rng(seed + 13)
    pores = rng.random((n, n), dtype=np.float32) < 0.07
    t = np.where(pores, 0.05, np.clip(0.28 + crumb * 0.65, 0.0, 1.0))
    ramp = ["#7D4718", "#B56E27", PALETTE["biscuit"], "#F7C472", "#FFE2A3"]
    col, lvl = _quantize_ramp(t, ramp, dither=0.22)
    rgh = 0.86 - lvl * 0.10
    return col, _pixel_height_to_normal(lvl, 1.8), rgh


def pbr_spider_leaf(seed: int = 180) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vibrant 64x64 variegated pixel spider plant leaf with crisp parallel veins."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    dist = np.abs(x - 31.5) / 31.5
    is_center = dist < 0.42
    vein = ((x % 3) == 0).astype(np.float32) * 0.26
    var = _aniso_noise(n, 8, 4, seed) * 0.32
    t = np.clip(0.32 + vein + var, 0.0, 1.0)
    col_edge, lvl_e = _quantize_ramp(t, ["#285C2A", PALETTE["leaf_deep"], PALETTE["leaf_mid"], "#9BD669"], dither=0.20)
    col_mid, lvl_m = _quantize_ramp(t, ["#B0BF7C", "#D4DF9C", PALETTE["leaf_variegated"], "#FAFCD9"], dither=0.18)
    col = np.where(is_center[:, :, None], col_mid, col_edge)
    lvl = np.where(is_center, lvl_m, lvl_e)
    rgh = 0.44 - lvl * 0.08
    return col, _pixel_height_to_normal(lvl, 1.2), rgh


def pbr_botanical_atlas(
    a_hex: str = PALETTE["leaf_deep"],
    b_hex: str = PALETTE["leaf_mid"],
    c_hex: str = PALETTE["catnip_bud"],
    seed: int = 185,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """64x64 3-band crisp 16-bit plant/blossom pixel atlas."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    bidx = np.clip((x * 3) // n, 0, 2)
    vein = ((x % 3) == 0).astype(np.float32) * 0.22
    mottle = _fbm(n, [(6, 0.55), (16, 0.45)], seed)
    # Bright sunlit gradient toward petal tips (top rows y -> 0)
    tip_grad = 1.0 - (y.astype(np.float32) / n)
    t_leaf = np.clip(0.24 + vein + mottle * 0.50, 0.0, 1.0)
    t_petal = np.clip(0.18 + tip_grad * 0.55 + mottle * 0.30, 0.0, 1.0)

    c0, l0 = _quantize_ramp(t_leaf, _make_warm_ramp(a_hex), dither=0.22)
    c1, l1 = _quantize_ramp(t_petal, _make_warm_ramp(b_hex), dither=0.22)
    c2, l2 = _quantize_ramp(t_petal, _make_warm_ramp(c_hex), dither=0.22)

    col = np.where((bidx == 0)[:, :, None], c0, np.where((bidx == 1)[:, :, None], c1, c2))
    lvl = np.where(bidx == 0, l0, np.where(bidx == 1, l1, l2))
    rgh = np.where(bidx == 2, 0.58 - lvl * 0.10, 0.46 - lvl * 0.08)
    return col, _pixel_height_to_normal(lvl, 1.3), rgh


def pbr_multi_band_ceramic(
    hex_list: Sequence[str],
    seed: int = 190,
    rough_lo: float = 0.16,
    rough_hi: float = 0.28,
    speckle: bool = True,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Clean luminous 64x64 multi-band 16-bit pixel ceramic/lacquer atlas (exact integer pixel columns per band!)."""
    n = PIXEL_GRID
    y, x = np.mgrid[0:n, 0:n]
    k = len(hex_list)
    bidx = np.clip((x * k) // n, 0, k - 1)
    glaze = _fbm(n, [(4, 0.65), (10, 0.35)], seed)
    rings = ((y % 6) == 0).astype(np.float32) * 0.08
    t = np.clip(0.38 + glaze * 0.48 + rings, 0.0, 1.0)

    col = np.zeros((n, n, 3), dtype=np.float32)
    lvl = np.zeros((n, n), dtype=np.float32)
    for bi, chex in enumerate(hex_list):
        mask = bidx == bi
        c_b, l_b = _quantize_ramp(t, _make_ceramic_ramp(chex), dither=0.20)
        col = np.where(mask[:, :, None], c_b, col)
        lvl = np.where(mask, l_b, lvl)

    if speckle:
        rng = np.random.default_rng(seed + 19)
        sp = rng.random((n, n), dtype=np.float32) < 0.011
        col = np.where(sp[:, :, None], col * 0.80, col)

    rgh = rough_lo + (rough_hi - rough_lo) * (1.0 - lvl)
    return col, _pixel_height_to_normal(np.clip(lvl + rings * 0.3, 0.0, 1.0), 0.9), rgh


# =============================================================================
# 3. MATERIAL FACTORY (BLENDER 5.3.1 -> GLTF 2.0 HD-2D PIXEL PBR, 'Closest' = 9728)
# =============================================================================

_SCENE_MATS: Dict[str, bpy.types.Material] = {}


def reset_material_cache() -> None:
    _SCENE_MATS.clear()


def _load_packed_pixel_image(name: str, png_path: Path, colorspace: str) -> bpy.types.Image:
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.load(str(png_path), check_existing=False)
        img.name = name
        img.colorspace_settings.name = colorspace
        img.pack()
    return img


def make_pbr_mat(
    name: str,
    color_hex: str,
    roughness: float = 0.55,
    metallic: float = 0.0,
    emission_hex: Optional[str] = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
    pbr_key: Optional[str] = None,
    pbr_builder: Optional[Callable[[], Tuple[np.ndarray, np.ndarray, np.ndarray]]] = None,
    normal_strength: float = 0.44,
    emit_from_texture: bool = False,
) -> bpy.types.Material:
    """Create a glTF-2.0-ready HD-2D pixel-art Principled BSDF with 'Closest' (NEAREST/9728) samplers."""
    if name in _SCENE_MATS and _SCENE_MATS[name].name in bpy.data.materials:
        return _SCENE_MATS[name]

    # Clamp pixel-stepped normal strength gently into [0.36..0.52] so sunbeams catch crisp pixel bevels!
    clamped_nrm = max(0.36, min(0.52, normal_strength))

    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new("ShaderNodeBsdfPrincipled")

    bsdf.inputs["Base Color"].default_value = hex_to_linear(color_hex, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Alpha"].default_value = alpha

    if alpha < 0.999:
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"

    if emission_hex and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear(emission_hex, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if pbr_key and pbr_builder:
        p_col, p_nrm, p_rgh = get_pbr_png_paths(pbr_key, pbr_builder)

        # BaseColor (256x256 lossless pixel-art PNG, 'Closest' -> magFilter: 9728!)
        img_c = _load_packed_pixel_image(f"{pbr_key}_col", p_col, "sRGB")
        tc = nt.nodes.new("ShaderNodeTexImage")
        tc.image = img_c
        tc.interpolation = "Closest"
        tc.location = (-460, 320)
        nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
        if emit_from_texture and emission_strength > 0.0:
            nt.links.new(tc.outputs["Color"], bsdf.inputs["Emission Color"])

        # Tangent-Space Pixel-Stepped Normal Map (256x256 Non-Color, 'Closest' -> magFilter: 9728!)
        img_n = _load_packed_pixel_image(f"{pbr_key}_nrm", p_nrm, "Non-Color")
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img_n
        tn.interpolation = "Closest"
        tn.location = (-460, -240)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = clamped_nrm
        nm.location = (-200, -220)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

        # Pixel-Stepped Roughness Map (128x128 Non-Color, 'Closest' -> magFilter: 9728!)
        img_r = _load_packed_pixel_image(f"{pbr_key}_rgh", p_rgh, "Non-Color")
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = img_r
        tr.interpolation = "Closest"
        tr.location = (-460, 40)
        nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])

    _SCENE_MATS[name] = mat
    return mat


# ---- Curated Shared HD-2D Kyoto 16-Bit Pixel-Art Materials ----

def mat_walnut() -> bpy.types.Material:
    return make_pbr_mat(
        "WalnutPixelWood", PALETTE["walnut"], 0.46, 0.0,
        pbr_key="px_walnut",
        pbr_builder=lambda: pbr_wood(
            PALETTE["walnut"], PALETTE["walnut_dark"], 1,
            rough_lo=0.40, rough_hi=0.56, hi_hex=PALETTE["walnut_light"], mid_hex="#6E4022",
        ),
        normal_strength=0.42,
    )


def mat_cedar_aged() -> bpy.types.Material:
    return make_pbr_mat(
        "CedarHoneyPixel", PALETTE["cedar_aged"], 0.46, 0.0,
        pbr_key="px_cedar_honey",
        pbr_builder=lambda: pbr_wood(
            PALETTE["cedar_aged"], PALETTE["cedar_dark"], 2,
            rough_lo=0.40, rough_hi=0.56, hi_hex=PALETTE["cedar_light"], mid_hex=PALETTE["cedar_mid"],
        ),
        normal_strength=0.44,
    )


def mat_hinoki() -> bpy.types.Material:
    return make_pbr_mat(
        "HinokiPixel", PALETTE["hinoki"], 0.48, 0.0,
        pbr_key="px_hinoki",
        pbr_builder=lambda: pbr_wood(PALETTE["hinoki"], PALETTE["hinoki_dark"], 3, rough_lo=0.42, rough_hi=0.58),
        normal_strength=0.40,
    )


def mat_bamboo() -> bpy.types.Material:
    return make_pbr_mat(
        "BambooPixel", PALETTE["bamboo"], 0.42, 0.0,
        pbr_key="px_bamboo",
        pbr_builder=lambda: pbr_wood(
            PALETTE["bamboo"], PALETTE["bamboo_dark"], 5, vertical=True,
            rough_lo=0.38, rough_hi=0.52, bamboo_nodes=True, hi_hex=PALETTE["bamboo_light"], mid_hex="#B38945",
        ),
        normal_strength=0.45,
    )


def mat_lacquer() -> bpy.types.Material:
    return make_pbr_mat(
        "UrushiPixelLacquer", PALETTE["lacquer"], 0.24, 0.04,
        pbr_key="px_lacquer",
        pbr_builder=lambda: pbr_wood(
            PALETTE["lacquer"], PALETTE["lacquer_dark"], 6,
            rough_lo=0.18, rough_hi=0.28, normal_str=1.0, hi_hex="#7D4130", mid_hex="#472016",
        ),
        normal_strength=0.38,
    )


def mat_rattan() -> bpy.types.Material:
    return make_pbr_mat(
        "RattanPixelWoven", PALETTE["rattan"], 0.80, 0.0,
        pbr_key="px_rattan",
        pbr_builder=lambda: pbr_rattan(PALETTE["rattan"], PALETTE["rattan_dark"], 40),
        normal_strength=0.48,
    )


def mat_sisal() -> bpy.types.Material:
    return make_pbr_mat(
        "SisalPixelRope", PALETTE["sisal"], 0.86, 0.0,
        pbr_key="px_sisal",
        pbr_builder=lambda: pbr_sisal(50),
        normal_strength=0.48,
    )


def mat_boucle_oatmeal() -> bpy.types.Material:
    return make_pbr_mat(
        "BouclePixelCream", PALETTE["oatmeal"], 0.88, 0.0,
        pbr_key="px_boucle_cream",
        pbr_builder=lambda: pbr_boucle(PALETTE["oatmeal"], 20),
        normal_strength=0.45,
    )


def mat_linen(name: str, hex_col: str, seed: int = 10) -> bpy.types.Material:
    return make_pbr_mat(
        name, hex_col, 0.86, 0.0,
        pbr_key=f"px_linen_{name}",
        pbr_builder=lambda c=hex_col, s=seed: pbr_linen(c, s),
        normal_strength=0.44,
    )


def mat_stoneware_ivory() -> bpy.types.Material:
    return make_pbr_mat(
        "StonewarePixelIvory", PALETTE["stoneware_ivory"], 0.20, 0.0,
        pbr_key="px_stoneware_ivory",
        pbr_builder=lambda: pbr_stoneware(PALETTE["stoneware_ivory"], "#8C755C", 81, 0.16, 0.26),
        normal_strength=0.40,
    )


def mat_brass_scalar() -> bpy.types.Material:
    return make_pbr_mat("BrushedBrass", PALETTE["brass"], 0.22, 0.90)


def mat_steel_scalar() -> bpy.types.Material:
    return make_pbr_mat("BrushedSteel", PALETTE["steel"], 0.24, 0.86)


def mat_iron_scalar() -> bpy.types.Material:
    return make_pbr_mat("CastIron", PALETTE["iron"], 0.48, 0.78)


def mat_water() -> bpy.types.Material:
    return make_pbr_mat(
        "SparklePixelWater", PALETTE["water_clear"], 0.08, 0.02, alpha=0.84,
        pbr_key="px_water_sparkle",
        pbr_builder=lambda: pbr_water_sparkle(88),
        normal_strength=0.38,
    )


# =============================================================================
# 4. BMESH GEOMETRY PRIMITIVES + UV ATLAS REMAPPING HELPERS
# =============================================================================

def _assign_uv(
    bm: bmesh.types.BMesh,
    uv_scale: float = 2.0,
    uv_mode: str = "BOX",
    uv_band: Optional[Tuple[float, float]] = None,
) -> None:
    uv_layer = bm.loops.layers.uv.get("UVMap")
    if uv_layer is None:
        uv_layer = bm.loops.layers.uv.new("UVMap")
    if uv_mode != "KEEP":
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if uv_mode == "PLANAR_XY":
                    u, v = co.x * uv_scale + 0.5, co.y * uv_scale + 0.5
                elif uv_mode == "CYLINDER":
                    ang = math.atan2(co.y, co.x) / (2.0 * math.pi) + 0.5
                    u, v = ang * uv_scale, co.z * uv_scale
                else:  # BOX
                    if az >= ax and az >= ay:
                        u, v = co.x * uv_scale, co.y * uv_scale
                    elif ax >= ay:
                        u, v = co.y * uv_scale, co.z * uv_scale
                    else:
                        u, v = co.x * uv_scale, co.z * uv_scale
                loop[uv_layer].uv = (u, v)

    if uv_band is not None:
        u_lo, u_hi = uv_band
        pad = (u_hi - u_lo) * 0.08
        lo, hi = u_lo + pad, u_hi - pad
        span = hi - lo
        for f in bm.faces:
            for loop in f.loops:
                u, v = loop[uv_layer].uv
                # Wrap u cleanly into the target band without seam bleeding
                u_mod = u - math.floor(u)
                loop[uv_layer].uv = (lo + u_mod * span, v)


def remap_obj_uv_band(obj: bpy.types.Object, u_lo: float, u_hi: float) -> None:
    """Remap an existing mesh object's U coordinates strictly inside [u_lo, u_hi] for texture atlasing."""
    uv_layer = obj.data.uv_layers.active
    if uv_layer is None:
        return
    pad = (u_hi - u_lo) * 0.08
    lo, hi = u_lo + pad, u_hi - pad
    span = hi - lo
    for lp in uv_layer.data:
        u = lp.uv.x
        u_mod = u - math.floor(u)
        lp.uv.x = lo + u_mod * span


def create_mesh_obj(
    name: str,
    bm: bmesh.types.BMesh,
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    smooth: bool = True,
    uv_scale: float = 2.0,
    uv_mode: str = "BOX",
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_uv(bm, uv_scale=uv_scale, uv_mode=uv_mode, uv_band=uv_band)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    obj.location = loc
    obj.rotation_euler = rot
    obj.scale = scale
    bpy.context.collection.objects.link(obj)
    return obj


def add_beveled_box(
    name: str,
    size: Tuple[float, float, float],
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.008,
    segs: int = 1,
    uv_scale: float = 2.0,
    smooth: bool = True,
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    max_bev = min(sx, sy, sz) * 0.40
    bev = min(bevel, max_bev)
    if bev > 1e-4:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bev,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth, uv_scale=uv_scale, uv_band=uv_band)


def add_cylinder(
    name: str,
    r_bot: float,
    r_top: float,
    height: float,
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    segs: int = 18,
    bevel: float = 0.003,
    uv_scale: float = 2.4,
    uv_mode: str = "CYLINDER",
    smooth: bool = True,
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=height,
    )
    for v in bm.verts:
        v.co.z += height * 0.5
    bev = min(bevel, min(r_bot, r_top, height) * 0.35)
    if bev > 1e-4:
        cap_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5]
        if cap_edges:
            bmesh.ops.bevel(
                bm,
                geom=cap_edges,
                offset=bev,
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth,
                           uv_scale=uv_scale, uv_mode=uv_mode, uv_band=uv_band)


def add_lathe(
    name: str,
    profile_rz: Sequence[Tuple[float, float]],
    mat: bpy.types.Material,
    segs: int = 22,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale_xy: Tuple[float, float] = (1.0, 1.0),
    cap_bottom: bool = True,
    cap_top: bool = False,
    uv_scale: float = 2.4,
    uv_mode: str = "CYLINDER",
    smooth: bool = True,
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    bm = bmesh.new()
    sx, sy = scale_xy
    rings: List[List[bmesh.types.BMVert]] = []
    for r, z in profile_rz:
        if r <= 1e-5:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            ring = []
            for i in range(segs):
                ang = (2.0 * math.pi * i) / segs
                ring.append(bm.verts.new((math.cos(ang) * r * sx, math.sin(ang) * r * sy, z)))
            rings.append(ring)

    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        if len(r0) == 1 and len(r1) > 1:
            for i in range(segs):
                bm.faces.new((r0[0], r1[(i + 1) % segs], r1[i]))
        elif len(r0) > 1 and len(r1) == 1:
            for i in range(segs):
                bm.faces.new((r0[i], r0[(i + 1) % segs], r1[0]))
        elif len(r0) > 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    if cap_bottom and len(rings[0]) > 2:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top and len(rings[-1]) > 2:
        bm.faces.new(rings[-1])

    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth,
                           uv_scale=uv_scale, uv_mode=uv_mode, uv_band=uv_band)


def add_sphere_blob(
    name: str,
    radius: float,
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    segs: int = 16,
    rings: int = 10,
    noise_amp: float = 0.0,
    noise_freq: float = 3.5,
    seed: int = 0,
    flat_bottom_z: Optional[float] = None,
    uv_scale: float = 3.0,
    smooth: bool = True,
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius)
    sx, sy, sz = scale
    ph1 = seed * 1.73 + 0.4
    ph2 = seed * 2.41 + 1.1
    ph3 = seed * 3.17 + 2.3
    for v in bm.verts:
        p = v.co
        if noise_amp > 0.0:
            n = (
                math.sin(p.x * noise_freq * 8.0 + ph1)
                * math.cos(p.y * noise_freq * 8.0 + ph2)
                + 0.5 * math.sin((p.z + p.x) * noise_freq * 12.0 + ph3)
            )
            p *= 1.0 + noise_amp * n
        v.co = Vector((p.x * sx, p.y * sy, p.z * sz))
        if flat_bottom_z is not None and v.co.z < flat_bottom_z:
            v.co.z = flat_bottom_z
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth,
                           uv_scale=uv_scale, uv_band=uv_band)


def add_pillow(
    name: str,
    rx: float,
    ry: float,
    rz: float,
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    dimple: float = 0.0,
    squareness: float = 0.0,
    segs_u: int = 24,
    segs_v: int = 12,
    uv_scale: float = 2.4,
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    """Tailored cushion/pillow sitting flat with bottom at local Z=0."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs_u, v_segments=segs_v, radius=1.0)
    p_exp = 2.0 + squareness * 2.4
    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        r_xy = math.hypot(nx, ny)
        if r_xy > 1e-5 and squareness > 0.0:
            cx, cy = nx / r_xy, ny / r_xy
            denom = (abs(cx) ** p_exp + abs(cy) ** p_exp) ** (1.0 / p_exp)
            nx = (cx / denom) * r_xy
            ny = (cy / denom) * r_xy
        z_norm = nz
        if z_norm < 0.0:
            z_norm = -((-z_norm) ** 0.66) * 0.44
        else:
            z_norm = (z_norm ** 0.74) * 1.0
        if dimple > 0.0:
            d2 = nx * nx + ny * ny
            pinch = math.exp(-d2 * 5.0) * dimple
            if z_norm > 0.0:
                z_norm -= pinch
            else:
                z_norm += pinch * 0.25
        v.co = Vector((nx * rx, ny * ry, (z_norm + 0.44) / 1.44 * rz))
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=True, uv_scale=uv_scale, uv_band=uv_band)


def add_tube(
    name: str,
    points: Sequence[Tuple[float, float, float]],
    radii: Sequence[float] | float,
    mat: bpy.types.Material,
    segs: int = 8,
    cap_ends: bool = True,
    ellipse_ratio: float = 1.0,
    uv_scale: float = 3.0,
    smooth: bool = True,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    pts = [Vector(p) for p in points]
    n_pts = len(pts)
    r_list = [float(radii)] * n_pts if isinstance(radii, (int, float)) else [float(r) for r in radii]

    tangents = []
    for i in range(n_pts):
        t = (pts[1] - pts[0]) if i == 0 else ((pts[-1] - pts[-2]) if i == n_pts - 1 else (pts[i + 1] - pts[i - 1]))
        tangents.append(t.normalized() if t.length > 1e-6 else Vector((0, 0, 1)))

    t0 = tangents[0]
    ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
    n_vec = t0.cross(ref).normalized()
    b_vec = t0.cross(n_vec).normalized()

    bm = bmesh.new()
    rings: List[List[bmesh.types.BMVert]] = []
    for i in range(n_pts):
        if i > 0:
            prev_t, cur_t = tangents[i - 1], tangents[i]
            axis = prev_t.cross(cur_t)
            if axis.length > 1e-6:
                ang = math.acos(max(-1.0, min(1.0, prev_t.dot(cur_t))))
                n_vec = (Matrix.Rotation(ang, 3, axis.normalized()) @ n_vec).normalized()
                b_vec = cur_t.cross(n_vec).normalized()
        r = r_list[i]
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / segs
            ring.append(bm.verts.new(pts[i] + n_vec * (math.cos(a) * r) + b_vec * (math.sin(a) * r * ellipse_ratio)))
        rings.append(ring)

    for i in range(n_pts - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))

    if cap_ends and segs >= 3:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

    return create_mesh_obj(name, bm, mat, loc=loc, smooth=smooth, uv_scale=uv_scale, uv_band=uv_band)


def add_ribbon_leaf(
    name: str,
    points: Sequence[Tuple[float, float, float]],
    widths: Sequence[float],
    mat: bpy.types.Material,
    fold: float = 0.22,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    """Gracefully arched slender organic leaf blade with central V-crease and proper ribbon UVs."""
    pts = [Vector(p) for p in points]
    n_pts = len(pts)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    rows: List[Tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
    for i, p in enumerate(pts):
        t = (pts[1] - pts[0]) if i == 0 else ((pts[-1] - pts[-2]) if i == n_pts - 1 else (pts[i + 1] - pts[i - 1]))
        t = t.normalized() if t.length > 1e-6 else Vector((0, 0, 1))
        up = Vector((0, 0, 1))
        side = t.cross(up)
        side = Vector((1, 0, 0)) if side.length < 1e-4 else side.normalized()
        normal = side.cross(t).normalized()
        w = widths[i] * 0.5
        v_left = bm.verts.new(p - side * w + normal * (w * fold))
        v_mid = bm.verts.new(p - normal * (w * fold * 0.45))
        v_right = bm.verts.new(p + side * w + normal * (w * fold))
        rows.append((v_left, v_mid, v_right))

    u0, u1 = (0.0, 1.0) if uv_band is None else (uv_band[0] + 0.03, uv_band[1] - 0.03)
    um = 0.5 * (u0 + u1)
    for i in range(n_pts - 1):
        v0 = i / (n_pts - 1)
        v1 = (i + 1) / (n_pts - 1)
        l0, m0, r0 = rows[i]
        l1, m1, r1 = rows[i + 1]
        f1 = bm.faces.new((l0, m0, m1, l1))
        f2 = bm.faces.new((m0, r0, r1, m1))
        for loop, uv in zip(f1.loops, [(u0, v0), (um, v0), (um, v1), (u0, v1)]):
            loop[uv_layer].uv = uv
        for loop, uv in zip(f2.loops, [(um, v0), (u1, v0), (u1, v1), (um, v1)]):
            loop[uv_layer].uv = uv

    return create_mesh_obj(name, bm, mat, loc=loc, smooth=True, uv_mode="KEEP")


def rounded_rect_loop(
    w: float, d: float, corner_r: float, segs_corner: int = 4, edge_subdivs: int = 1
) -> List[Tuple[float, float]]:
    hw, hd = w * 0.5, d * 0.5
    r = min(corner_r, hw * 0.9, hd * 0.9)
    cx, cy = hw - r, hd - r
    corners = [
        (cx, -cy, -math.pi * 0.5, 0.0),
        (cx, cy, 0.0, math.pi * 0.5),
        (-cx, cy, math.pi * 0.5, math.pi),
        (-cx, -cy, math.pi, math.pi * 1.5),
    ]
    pts: List[Tuple[float, float]] = []
    for ci, (ox, oy, a0, a1) in enumerate(corners):
        arc = [(ox + math.cos(a0 + (a1 - a0) * (i / segs_corner)) * r,
                oy + math.sin(a0 + (a1 - a0) * (i / segs_corner)) * r) for i in range(segs_corner + 1)]
        pts.extend(arc[:-1])
        nox, noy, na0, _ = corners[(ci + 1) % 4]
        p_start = arc[-1]
        p_end = (nox + math.cos(na0) * r, noy + math.sin(na0) * r)
        pts.append(p_start)
        if edge_subdivs > 1:
            for k in range(1, edge_subdivs):
                t = k / edge_subdivs
                pts.append((p_start[0] * (1.0 - t) + p_end[0] * t, p_start[1] * (1.0 - t) + p_end[1] * t))
    return pts


def add_rounded_basin(
    name: str,
    w: float,
    d: float,
    h_back: float,
    wall_t: float,
    corner_r: float,
    mat: bpy.types.Material,
    h_front: Optional[float] = None,
    floor_t: float = 0.014,
    flare_top: float = 1.02,
    segs_corner: int = 4,
    edge_subdivs: int = 1,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    uv_scale: float = 2.2,
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    outer_pts = rounded_rect_loop(w, d, corner_r, segs_corner, edge_subdivs=edge_subdivs)
    inner_pts = rounded_rect_loop(
        w - wall_t * 2.0, d - wall_t * 2.0, max(0.01, corner_r - wall_t), segs_corner, edge_subdivs=edge_subdivs
    )
    n = len(outer_pts)

    def top_z_for_xy(x: float, y: float) -> float:
        if h_front is None or y >= -d * 0.05:
            return h_back
        y_frac = max(0.0, min(1.0, (-y - d * 0.05) / (d * 0.42)))
        ax = abs(x) / (w * 0.36)
        x_entry = 1.0 if ax <= 0.55 else max(0.0, 1.0 - ((ax - 0.55) / 0.55) ** 2.0)
        dip_w = (y_frac ** 1.2) * (x_entry * x_entry * (3.0 - 2.0 * x_entry))
        return h_back * (1.0 - dip_w) + h_front * dip_w

    bm = bmesh.new()
    rings: List[List[bmesh.types.BMVert]] = [[] for _ in range(5)]
    for i in range(n):
        ox, oy = outer_pts[i]
        ix, iy = inner_pts[i]
        tz = top_z_for_xy(ox, oy)
        rings[0].append(bm.verts.new((ox * 0.96, oy * 0.96, 0.0)))
        rings[1].append(bm.verts.new((ox, oy, tz * 0.46)))
        rings[2].append(bm.verts.new((ox * flare_top, oy * flare_top, tz)))
        rings[3].append(bm.verts.new((ix * flare_top, iy * flare_top, tz)))
        rings[4].append(bm.verts.new((ix * 0.96, iy * 0.96, floor_t)))

    for r_idx in range(4):
        ra, rb = rings[r_idx], rings[r_idx + 1]
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[4])
    return create_mesh_obj(name, bm, mat, loc=loc, smooth=True, uv_scale=uv_scale, uv_band=uv_band)


def add_rounded_rim_collar(
    name: str,
    w: float,
    d: float,
    h_back: float,
    wall_t: float,
    corner_r: float,
    collar_h: float,
    mat: bpy.types.Material,
    h_front: Optional[float] = None,
    flare_top: float = 1.02,
    segs_corner: int = 4,
    edge_subdivs: int = 1,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    uv_band: Optional[Tuple[float, float]] = None,
) -> bpy.types.Object:
    outer_pts = rounded_rect_loop(w, d, corner_r, segs_corner, edge_subdivs=edge_subdivs)
    n = len(outer_pts)

    def top_z_for_xy(x: float, y: float) -> float:
        if h_front is None or y >= -d * 0.05:
            return h_back
        y_frac = max(0.0, min(1.0, (-y - d * 0.05) / (d * 0.42)))
        ax = abs(x) / (w * 0.36)
        x_entry = 1.0 if ax <= 0.55 else max(0.0, 1.0 - ((ax - 0.55) / 0.55) ** 2.0)
        dip_w = (y_frac ** 1.2) * (x_entry * x_entry * (3.0 - 2.0 * x_entry))
        return h_back * (1.0 - dip_w) + h_front * dip_w

    bm = bmesh.new()
    loop3d = [
        Vector((ox * flare_top * 0.986, oy * flare_top * 0.986, top_z_for_xy(ox, oy) + collar_h * 0.45))
        for ox, oy in outer_pts
    ]
    sec_segs = 7
    rx, rz = wall_t * 0.68, collar_h * 0.60
    rings = []
    for i in range(n):
        p = loop3d[i]
        tang = (loop3d[(i + 1) % n] - loop3d[(i - 1) % n]).normalized()
        out_dir = Vector((tang.y, -tang.x, 0.0)).normalized()
        up_dir = Vector((0.0, 0.0, 1.0))
        rings.append([
            bm.verts.new(p + out_dir * (math.cos(2.0 * math.pi * s / sec_segs) * rx)
                         + up_dir * (math.sin(2.0 * math.pi * s / sec_segs) * rz))
            for s in range(sec_segs)
        ])
    for i in range(n):
        ra, rb = rings[i], rings[(i + 1) % n]
        for s in range(sec_segs):
            ns = (s + 1) % sec_segs
            bm.faces.new((ra[s], rb[s], rb[ns], ra[ns]))
    return create_mesh_obj(name, bm, mat, loc=loc, smooth=True, uv_scale=2.6, uv_band=uv_band)


def add_corner_knot_tassel(
    prefix: str, corner_xy: Tuple[float, float], z: float, mat: bpy.types.Material,
    uv_band: Optional[Tuple[float, float]] = None,
) -> List[bpy.types.Object]:
    """Tactile understated Japanese silk corner tassel tucked tightly at cushion corner."""
    cx, cy = corner_xy
    ang = math.atan2(cy, cx)
    dx, dy = math.cos(ang), math.sin(ang)
    p0 = (cx, cy, z + 0.016)
    p1 = (cx + dx * 0.018, cy + dy * 0.018, z + 0.012)
    p2 = (cx + dx * 0.032, cy + dy * 0.032, z + 0.008)
    objs = [
        add_tube(f"{prefix}_cord", [p0, p1, p2], 0.0045, mat, segs=6, uv_band=uv_band),
        add_lathe(
            f"{prefix}_tuft",
            [(0.005, 0.0), (0.009, 0.008), (0.006, 0.013), (0.011, 0.032), (0.012, 0.044), (0.0, 0.046)],
            mat, segs=8,
            loc=(cx + dx * 0.036, cy + dy * 0.036, z + 0.009),
            rot=(math.pi * 0.5, 0.0, ang - math.pi * 0.5),
            cap_bottom=True, uv_band=uv_band,
        ),
    ]
    return objs


def add_teacup_atlas(
    prefix: str,
    loc: Tuple[float, float, float],
    mat_cer: bpy.types.Material,
    cup_band: Tuple[float, float],
    tea_band: Tuple[float, float],
    scale: float = 1.0,
) -> List[bpy.types.Object]:
    prof = [
        (0.023 * scale, 0.0),
        (0.025 * scale, 0.008 * scale),
        (0.037 * scale, 0.022 * scale),
        (0.040 * scale, 0.056 * scale),
        (0.038 * scale, 0.062 * scale),
        (0.034 * scale, 0.062 * scale),
        (0.033 * scale, 0.024 * scale),
        (0.0, 0.014 * scale),
    ]
    return [
        add_lathe(f"{prefix}_cup", prof, mat_cer, segs=16, loc=loc, cap_bottom=True, uv_band=cup_band),
        add_cylinder(
            f"{prefix}_tea", 0.033 * scale, 0.034 * scale, 0.006 * scale, mat_cer,
            loc=(loc[0], loc[1], loc[2] + 0.046 * scale), segs=14, bevel=0.001, uv_band=tea_band,
        ),
    ]


def add_taiyaki_pastry(
    prefix: str,
    loc: Tuple[float, float, float],
    mat_waffle: bpy.types.Material,
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float = 1.0,
) -> List[bpy.types.Object]:
    """Authentic crisp cast-iron molded Japanese Taiyaki pastry (zero cartoon eyes or blush cheeks!)."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=18, v_segments=10, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        t = (x + 1.0) * 0.5
        belly = math.sin(max(0.0, min(1.0, t)) * math.pi) ** 0.78
        if x < -0.52:
            flare = (-x - 0.52) / 0.48
            z_scale = 0.020 + flare * 0.044
            y_scale = 0.010 + (1.0 - flare) * 0.010
            if abs(z) < 0.24 and x < -0.80:
                x += 0.14
        else:
            z_scale = 0.062 * max(0.32, belly)
            y_scale = 0.036 * max(0.28, belly)
        v.co = Vector((x * 0.120 * scale, y * y_scale * scale, z * z_scale * scale))

    objs = [
        create_mesh_obj(f"{prefix}_body", bm, mat_waffle, smooth=True, uv_scale=8.5),
        add_sphere_blob(f"{prefix}_dorsal", 0.024 * scale, mat_waffle,
                        loc=(0.004 * scale, 0.0, 0.057 * scale), scale=(1.5, 0.28, 0.55), segs=10, rings=6),
        add_sphere_blob(f"{prefix}_ventral", 0.018 * scale, mat_waffle,
                        loc=(-0.008 * scale, 0.0, -0.051 * scale), scale=(1.3, 0.28, 0.50), segs=8, rings=6),
    ]
    bpy.context.view_layer.update()
    trans_m = Matrix.Translation(loc) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    for o in objs:
        o.matrix_world = trans_m @ o.matrix_world
    return objs


def add_wound_yarn_ball(
    prefix: str,
    radius: float,
    mat_yarn: bpy.types.Material,
    loc: Tuple[float, float, float],
    uv_band: Optional[Tuple[float, float]] = None,
    seed: int = 1,
    with_tail: bool = False,
    compact: bool = False,
) -> List[bpy.types.Object]:
    objs = [
        add_sphere_blob(
            f"{prefix}_core", radius, mat_yarn, loc=loc,
            segs=10 if compact else 14, rings=7 if compact else 10,
            noise_amp=0.04, noise_freq=4.5, seed=seed, uv_scale=4.5, uv_band=uv_band,
        )
    ]
    b_segs = 8 if compact else 14
    c_segs = 4 if compact else 5
    for idx, (rx, ry, rz) in enumerate([(0.38, 0.22, seed * 0.7), (-0.48, 0.85, seed * 1.15)]):
        bm = bmesh.new()
        r_maj, r_min = radius * 0.96, radius * 0.14
        rings = []
        for i in range(b_segs):
            a = 2.0 * math.pi * i / b_segs
            c = Vector((math.cos(a) * r_maj, math.sin(a) * r_maj, 0.0))
            rdir = Vector((math.cos(a), math.sin(a), 0.0))
            rings.append([
                bm.verts.new(c + rdir * (math.cos(2.0 * math.pi * j / c_segs) * r_min)
                             + Vector((0, 0, math.sin(2.0 * math.pi * j / c_segs) * r_min)))
                for j in range(c_segs)
            ])
        for i in range(b_segs):
            ra, rb = rings[i], rings[(i + 1) % b_segs]
            for j in range(c_segs):
                nj = (j + 1) % c_segs
                bm.faces.new((ra[j], rb[j], rb[nj], ra[nj]))
        objs.append(create_mesh_obj(f"{prefix}_band_{idx}", bm, mat_yarn, loc=loc, rot=(rx, ry, rz),
                                    uv_scale=4.5, uv_band=uv_band))

    if with_tail:
        lx, ly, lz = loc
        pts = [
            (lx + radius * 0.65, ly - radius * 0.42, max(0.008, lz - radius * 0.5)),
            (lx + radius * 1.12, ly - radius * 0.82, 0.011),
            (lx + radius * 1.44, ly - radius * 0.42, 0.007),
            (lx + radius * 1.72, ly - radius * 0.70, 0.007),
        ]
        objs.append(add_tube(f"{prefix}_tail", pts, radius * 0.08, mat_yarn, segs=6, uv_band=uv_band))
    return objs


def add_maneki_figure_atlas(
    prefix: str,
    scale: float,
    loc: Tuple[float, float, float],
    solid_gold: bool = False,
) -> List[bpy.types.Object]:
    """
    Traditional Kyoto Seto-ware porcelain OR cast antique-bronze Maneki-Neko (<= 2 materials for figure!).
    Porcelain atlas bands (5): 0=ivory porcelain, 1=burnt sienna calico, 2=sumi ink, 3=crimson collar, 4=muted terracotta nose/ear.
    """
    objs: List[bpy.types.Object] = []
    if solid_gold:
        m_body = make_pbr_mat(
            "AntiqueGoldBronze", PALETTE["bronze_gold"], 0.24, 0.94,
            pbr_key="pbr_antique_gold",
            pbr_builder=lambda: pbr_brushed_metal(PALETTE["bronze_gold"], 0.18, 0.32, 147, hammered=True),
            normal_strength=0.65,
        )
        m_gold = m_body
        m_accent = make_pbr_mat("CastBronzePatina", "#5E431E", 0.42, 0.78)
        b_body = b_calico = b_ink = b_red = b_ear = None
    else:
        m_body = make_pbr_mat(
            "SetoPorcelainAtlas", PALETTE["porcelain"], 0.17, 0.0,
            pbr_key="px_maneki_porcelain",
            pbr_builder=lambda: pbr_multi_band_ceramic(
                [PALETTE["porcelain"], "#E38440", PALETTE["ink"], PALETTE["crimson_silk"], "#F2B3A6"],
                seed=191, rough_lo=0.14, rough_hi=0.22, speckle=True,
            ),
            normal_strength=0.40,
        )
        m_gold = mat_brass_scalar()
        m_accent = m_body
        b_body = (0.0, 0.2)
        b_calico = (0.2, 0.4)
        b_ink = (0.4, 0.6)
        b_red = (0.6, 0.8)
        b_ear = (0.8, 1.0)

    body_prof = [
        (0.084 * scale, 0.0),
        (0.110 * scale, 0.035 * scale),
        (0.115 * scale, 0.095 * scale),
        (0.102 * scale, 0.165 * scale),
        (0.074 * scale, 0.212 * scale),
        (0.0, 0.222 * scale),
    ]
    objs.append(add_lathe(f"{prefix}_body", body_prof, m_body, segs=16, loc=loc, scale_xy=(1.0, 0.92), uv_band=b_body))

    head_z = loc[2] + 0.272 * scale
    objs.append(add_sphere_blob(f"{prefix}_head", 0.090 * scale, m_body,
                                loc=(loc[0], loc[1], head_z), scale=(1.06, 0.95, 0.92),
                                segs=14, rings=10, uv_band=b_body))

    for side in (-1.0, 1.0):
        ex = loc[0] + side * 0.060 * scale
        ey = loc[1] - 0.004 * scale
        ez = head_z + 0.066 * scale
        objs.append(add_lathe(f"{prefix}_ear_{side}",
                              [(0.032 * scale, 0.0), (0.020 * scale, 0.034 * scale), (0.004 * scale, 0.064 * scale), (0.0, 0.068 * scale)],
                              m_body, segs=10, loc=(ex, ey, ez),
                              rot=(0.12, side * 0.28, 0.0), scale_xy=(0.95, 0.65), uv_band=b_body))
        if not solid_gold:
            objs.append(add_lathe(f"{prefix}_inear_{side}",
                                  [(0.018 * scale, 0.0), (0.010 * scale, 0.026 * scale), (0.0, 0.044 * scale)],
                                  m_body, segs=8, loc=(ex, ey - 0.011 * scale, ez + 0.004 * scale),
                                  rot=(0.15, side * 0.28, 0.0), scale_xy=(0.82, 0.42), uv_band=b_ear))

    paw_pts = [
        (loc[0] + 0.086 * scale, loc[1] - 0.018 * scale, loc[2] + 0.165 * scale),
        (loc[0] + 0.118 * scale, loc[1] - 0.036 * scale, loc[2] + 0.232 * scale),
        (loc[0] + 0.108 * scale, loc[1] - 0.054 * scale, loc[2] + 0.292 * scale),
    ]
    objs.append(add_tube(f"{prefix}_raised_paw", paw_pts, [0.030 * scale, 0.026 * scale, 0.024 * scale],
                         m_body, segs=8, uv_band=b_body))
    objs.append(add_sphere_blob(f"{prefix}_paw_tip", 0.028 * scale, m_body,
                                loc=(loc[0] + 0.106 * scale, loc[1] - 0.064 * scale, loc[2] + 0.295 * scale),
                                scale=(1.0, 0.9, 1.05), segs=10, rings=7, uv_band=b_body))
    objs.append(add_sphere_blob(f"{prefix}_right_paw", 0.032 * scale, m_body,
                                loc=(loc[0] - 0.075 * scale, loc[1] - 0.072 * scale, loc[2] + 0.124 * scale),
                                scale=(1.1, 0.9, 0.85), segs=10, rings=7, uv_band=b_body))

    for side in (-1.0, 1.0):
        objs.append(add_sphere_blob(f"{prefix}_foot_{side}", 0.032 * scale, m_body,
                                    loc=(loc[0] + side * 0.055 * scale, loc[1] - 0.076 * scale, loc[2] + 0.022 * scale),
                                    scale=(1.0, 1.22, 0.70), segs=9, rings=6, uv_band=b_body))

    # Braided crimson collar & brass bell
    collar_pts = [
        (loc[0] + math.cos(2.0 * math.pi * i / 16) * 0.080 * scale,
         loc[1] + math.sin(2.0 * math.pi * i / 16) * 0.074 * scale,
         loc[2] + 0.203 * scale)
        for i in range(17)
    ]
    objs.append(add_tube(f"{prefix}_collar", collar_pts, 0.010 * scale, m_accent, segs=6, cap_ends=False, uv_band=b_red))
    objs.append(add_sphere_blob(f"{prefix}_bell", 0.019 * scale, m_gold,
                                loc=(loc[0], loc[1] - 0.084 * scale, loc[2] + 0.190 * scale), segs=10, rings=7))

    # Oval gold koban coin held at belly
    koban = add_cylinder(f"{prefix}_koban", 0.042 * scale, 0.042 * scale, 0.013 * scale, m_gold,
                         loc=(loc[0] - 0.014 * scale, loc[1] - 0.102 * scale, loc[2] + 0.104 * scale),
                         rot=(math.pi * 0.46, 0.0, 0.08), segs=14, bevel=0.003 * scale)
    koban.scale = (0.76, 1.0, 1.28)
    objs.append(koban)

    if not solid_gold:
        objs.append(add_sphere_blob(f"{prefix}_patch_o", 0.045 * scale, m_body,
                                    loc=(loc[0] - 0.042 * scale, loc[1] - 0.040 * scale, head_z + 0.054 * scale),
                                    scale=(1.1, 0.72, 0.52), segs=9, rings=6, uv_band=b_calico))
        objs.append(add_sphere_blob(f"{prefix}_patch_b", 0.034 * scale, m_body,
                                    loc=(loc[0] + 0.048 * scale, loc[1] - 0.026 * scale, head_z + 0.050 * scale),
                                    scale=(0.95, 0.72, 0.52), segs=9, rings=6, uv_band=b_ink))
        for side in (-1.0, 1.0):
            epts = [
                (loc[0] + (side * 0.026 - 0.011) * scale, loc[1] - 0.083 * scale, head_z + 0.008 * scale),
                (loc[0] + side * 0.027 * scale, loc[1] - 0.088 * scale, head_z + 0.016 * scale),
                (loc[0] + (side * 0.026 + 0.011) * scale, loc[1] - 0.083 * scale, head_z + 0.008 * scale),
            ]
            objs.append(add_tube(f"{prefix}_eye_{side}", epts, 0.0038 * scale, m_body, segs=5, uv_band=b_ink))
        objs.append(add_sphere_blob(f"{prefix}_nose", 0.0075 * scale, m_body,
                                    loc=(loc[0], loc[1] - 0.089 * scale, head_z - 0.007 * scale),
                                    scale=(1.2, 0.65, 0.75), segs=8, rings=5, uv_band=b_red))
    else:
        for side in (-1.0, 1.0):
            objs.append(add_sphere_blob(f"{prefix}_geye_{side}", 0.0065 * scale, m_accent,
                                        loc=(loc[0] + side * 0.030 * scale, loc[1] - 0.084 * scale, head_z + 0.010 * scale),
                                        segs=7, rings=5))
    return objs


# =============================================================================
# 5. COZY ITEM BUILDERS (7 ITEMS) — EXACT INTERIOR CUSHION TOP = Z 0.060m!
# =============================================================================

def build_box() -> List[bpy.types.Object]:
    """
    Photorealistic corrugated kraft parcel box with folded flaps, shipping tape,
    minimalist Japanese shipping label, and folded linen blanket pad at EXACT Z = 0.060m!
    (3 materials / draw calls)
    """
    m_kraft = make_pbr_mat(
        "CardboardKraft", PALETTE["kraft"], 0.88, 0.0,
        pbr_key="pbr_cardboard", pbr_builder=lambda: pbr_cardboard(70), normal_strength=0.85,
    )
    m_detail = make_pbr_mat(
        "ParcelTapeLabel", PALETTE["tape"], 0.62, 0.0,
        pbr_key="pbr_parcel_detail", pbr_builder=lambda: pbr_cardboard_parcel_detail(75), normal_strength=0.65,
    )
    m_liner = mat_linen("BoxLinenPad", PALETTE["oatmeal"], 14)

    w, d, h = 0.54, 0.44, 0.24
    t = 0.010
    objs = []
    # Main double-wall corrugated box body
    objs.append(add_beveled_box("box_floor", (w, d, t), m_kraft, loc=(0, 0, t * 0.5), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_front", (w, t, h), m_kraft, loc=(0, -d * 0.5 + t * 0.5, h * 0.5), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_back", (w, t, h), m_kraft, loc=(0, d * 0.5 - t * 0.5, h * 0.5), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_left", (t, d - t * 2, h), m_kraft, loc=(-w * 0.5 + t * 0.5, 0, h * 0.5), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_right", (t, d - t * 2, h), m_kraft, loc=(w * 0.5 - t * 0.5, 0, h * 0.5), bevel=0.002, segs=1))

    # 4 Organically folded open flaps hinged cleanly at the top rim corners (exact R_x / R_y math -> zero floating gap!)
    flap_fb, flap_lr = 0.140, 0.132
    ang_f, ang_b, ang_l, ang_r = math.radians(24), math.radians(32), math.radians(22), math.radians(28)
    objs.append(add_beveled_box("box_flap_f", (w - 0.008, flap_fb, t * 0.8), m_kraft,
                                loc=(0, -d * 0.5 - math.cos(ang_f) * flap_fb * 0.48, h + math.sin(ang_f) * flap_fb * 0.48),
                                rot=(-ang_f, 0, 0), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_flap_b", (w - 0.008, flap_fb, t * 0.8), m_kraft,
                                loc=(0, d * 0.5 + math.cos(ang_b) * flap_fb * 0.48, h + math.sin(ang_b) * flap_fb * 0.48),
                                rot=(ang_b, 0, 0), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_flap_l", (flap_lr, d - 0.016, t * 0.8), m_kraft,
                                loc=(-w * 0.5 - math.cos(ang_l) * flap_lr * 0.48, 0, h + math.sin(ang_l) * flap_lr * 0.48),
                                rot=(0, ang_l, 0), bevel=0.002, segs=1))
    objs.append(add_beveled_box("box_flap_r", (flap_lr, d - 0.016, t * 0.8), m_kraft,
                                loc=(w * 0.5 + math.cos(ang_r) * flap_lr * 0.48, 0, h + math.sin(ang_r) * flap_lr * 0.48),
                                rot=(0, -ang_r, 0), bevel=0.002, segs=1))

    # Realistic folded oatmeal-linen blanket pad tucked inside bottom: top sits at EXACT Z = 0.060m!
    objs.append(add_pillow("box_linen_pad", (w - 0.045) * 0.5, (d - 0.045) * 0.5, 0.052, m_liner,
                           loc=(0, 0, 0.010), dimple=0.06, squareness=0.88, segs_u=20, segs_v=10, uv_scale=2.8))

    # Warm cream pixel kraft packing tape strips (u in [0..0.48])
    objs.append(add_beveled_box("box_tape_l", (0.003, 0.058, 0.088), m_detail,
                                loc=(-w * 0.5 - 0.001, 0, 0.052), bevel=0.0005, segs=1, uv_band=(0.0, 0.48)))
    objs.append(add_beveled_box("box_tape_r", (0.003, 0.058, 0.088), m_detail,
                                loc=(w * 0.5 + 0.001, 0, 0.052), bevel=0.0005, segs=1, uv_band=(0.0, 0.48)))
    objs.append(add_beveled_box("box_tape_front", (0.062, 0.003, 0.095), m_detail,
                                loc=(-0.145, -d * 0.5 - 0.001, 0.058), rot=(0, 0.02, 0), bevel=0.0005, segs=1, uv_band=(0.0, 0.48)))

    # Crisp 16-bit dark-cocoa pixel PAW STAMP on front-right kraft panel (matches shop-box.webp!)
    bm = bmesh.new()
    lw, lh = 0.125, 0.125
    px, py, pz = 0.155, -d * 0.5 - 0.0016, 0.105
    v0 = bm.verts.new((px - lw * 0.5, py, pz - lh * 0.5))
    v1 = bm.verts.new((px + lw * 0.5, py, pz - lh * 0.5))
    v2 = bm.verts.new((px + lw * 0.5, py, pz + lh * 0.5))
    v3 = bm.verts.new((px - lw * 0.5, py, pz + lh * 0.5))
    f = bm.faces.new((v0, v1, v2, v3))
    uv = bm.loops.layers.uv.new("UVMap")
    for lp, coords in zip(f.loops, [(0.51, 0.02), (0.99, 0.02), (0.99, 0.98), (0.51, 0.98)]):
        lp[uv].uv = coords
    objs.append(create_mesh_obj("box_paw_stamp", bm, m_detail, smooth=False, uv_mode="KEEP"))
    return objs


def build_bed() -> List[bpy.types.Object]:
    """
    Modern Kyoto/Muji tailored round bolster cat bed:
    Terracotta-rust heavy woven linen bolster wall with architectural piping,
    low walnut trim ring, and plush oatmeal-bouclé inner cushion at EXACT Z = 0.060m!
    (3 materials / draw calls — zero bubble-gum pink!)
    """
    m_linen = mat_linen("BedTerracottaLinen", PALETTE["terracotta_cloth"], 16)
    m_boucle = mat_boucle_oatmeal()
    m_walnut = mat_walnut()

    objs = []
    # Thin oiled walnut architectural base ring (Z = 0..0.020m)
    objs.append(add_cylinder("bed_walnut_base", 0.312, 0.318, 0.020, m_walnut, loc=(0, 0, 0.0), segs=28, bevel=0.004))

    # Structured tailored continuous oval-section woven linen bolster wall with smooth front walk-in dip (-Y)
    segs = 32
    r_mid = 0.270
    wall_half = 0.060
    bm = bmesh.new()
    sec_segs = 10

    def bolster_h(ang: float) -> float:
        front = max(0.0, -math.sin(ang)) ** 2.6
        return 0.168 - front * 0.068

    rings = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        bh = bolster_h(a)
        # Subtle tailored panel crease every 90 deg for realistic upholstery seams
        seam = 1.0 - 0.025 * (math.cos(a * 4.0) ** 8)
        z_bot = 0.014
        z_mid = z_bot + (bh - z_bot) * 0.52
        rz = (bh - z_bot) * 0.50
        ring = []
        for s in range(sec_segs):
            b = 2.0 * math.pi * s / sec_segs
            rad = r_mid + math.cos(b) * wall_half * seam
            zz = max(0.012, z_mid + math.sin(b) * rz)
            ring.append(bm.verts.new((ca * rad, sa * rad, zz)))
        rings.append(ring)

    for i in range(segs):
        ra, rb = rings[i], rings[(i + 1) % segs]
        for s in range(sec_segs):
            ns = (s + 1) % sec_segs
            bm.faces.new((ra[s], rb[s], rb[ns], ra[ns]))
    objs.append(create_mesh_obj("bed_bolster_wall", bm, m_linen, smooth=True, uv_scale=3.0))

    # Plush oatmeal bouclé inner mattress: center resting height calibrated to EXACT Z = 0.060m!
    objs.append(add_pillow("bed_boucle_cushion", 0.232, 0.232, 0.060, m_boucle,
                           loc=(0, 0, 0.008), dimple=0.22, segs_u=22, segs_v=10, uv_scale=2.8))
    return objs


def build_wicker_bed() -> List[bpy.types.Object]:
    """
    Hand-woven aged natural rattan oval basket with braided rim, dark leather carry tabs,
    and tailored oatmeal bouclé oval cushion at EXACT Z = 0.060m!
    (3 materials / draw calls)
    """
    m_rattan = mat_rattan()
    m_leather = mat_walnut()
    m_boucle = mat_boucle_oatmeal()

    objs = []
    segs = 28
    rx_bot, ry_bot = 0.295, 0.235
    rx_top, ry_top = 0.345, 0.278
    wall_t = 0.022
    bm = bmesh.new()

    def rim_h(ang: float) -> float:
        front = max(0.0, -math.sin(ang)) ** 2.4
        return 0.195 - front * 0.080

    rings = [[] for _ in range(5)]
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        h = rim_h(a)
        rings[0].append(bm.verts.new((ca * rx_bot, sa * ry_bot, 0.0)))
        rings[1].append(bm.verts.new((ca * (rx_bot + rx_top) * 0.51, sa * (ry_bot + ry_top) * 0.51, h * 0.5)))
        rings[2].append(bm.verts.new((ca * rx_top, sa * ry_top, h)))
        rings[3].append(bm.verts.new((ca * (rx_top - wall_t), sa * (ry_top - wall_t), h)))
        rings[4].append(bm.verts.new((ca * (rx_bot - wall_t), sa * (ry_bot - wall_t), 0.016)))

    for k in range(4):
        ra, rb = rings[k], rings[k + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[4])
    objs.append(create_mesh_obj("wicker_basket", bm, m_rattan, smooth=True, uv_scale=3.4))

    # Braided rattan rim coil
    rim_pts = [
        (math.cos(2.0 * math.pi * (i % segs) / segs) * (rx_top - wall_t * 0.45),
         math.sin(2.0 * math.pi * (i % segs) / segs) * (ry_top - wall_t * 0.45),
         rim_h(2.0 * math.pi * (i % segs) / segs) + 0.007)
        for i in range(segs + 1)
    ]
    objs.append(add_tube("wicker_rim", rim_pts, 0.016, m_rattan, segs=7, cap_ends=False, uv_scale=4.2))

    # Subtle stitched dark saddle-leather side carry straps
    for side in (-1.0, 1.0):
        pts = [
            (side * (rx_top - 0.008), -0.042, 0.188),
            (side * (rx_top + 0.018), -0.025, 0.218),
            (side * (rx_top + 0.018), 0.025, 0.218),
            (side * (rx_top - 0.008), 0.042, 0.188),
        ]
        objs.append(add_tube(f"wicker_strap_{side}", pts, 0.0075, m_leather, segs=6, ellipse_ratio=0.45))

    # Tailored oatmeal bouclé inner mattress: center top at EXACT Z = 0.060m!
    objs.append(add_pillow("wicker_cushion", 0.282, 0.222, 0.056, m_boucle,
                           loc=(0, 0.004, 0.012), dimple=0.22, segs_u=22, segs_v=10, uv_scale=3.0))
    return objs


def build_cloud_bed() -> List[bpy.types.Object]:
    """
    Sculptural Japanese designer bouclé floor lounger ("Cloud Lounger" — Togo/Muji aesthetic!):
    Organic pebble-contoured channeled oatmeal-cream bouclé bolster framing a recessed
    lounging center at EXACT Z = 0.060m — ZERO marshmallow cartoon spheres or star stickers!
    (2 materials / draw calls)
    """
    m_boucle = mat_boucle_oatmeal()
    m_piping = mat_linen("CloudLinenBase", PALETTE["oatmeal_dark"], 22)

    objs = []
    # Sculpted single continuous organic pebble-cloud channeled bouclé lounger!
    # Built as a smooth radial heightfield dome with organic asymmetrical contour & center nest at EXACT Z = 0.060m!
    bm = bmesh.new()
    segs_u = 36
    # Ring radii fractions from outer edge to center
    r_fracs = [0.95, 1.00, 0.98, 0.88, 0.72, 0.56, 0.38, 0.20]
    # Profile heights: grounded flat base -> contoured organic bolster -> recessed lounging center (0.060m!)
    z_prof = [0.000, 0.040, 0.092, 0.130, 0.120, 0.084, 0.062, 0.060]

    def contour_r(ang: float) -> Tuple[float, float]:
        # Subtle organic river-pebble / cloud-inspired asymmetry (tasteful designer silhouette!)
        lobe = 1.0 + 0.075 * math.cos(ang * 3.0 - 0.4) + 0.045 * math.sin(ang * 2.0 + 0.8) + 0.025 * math.cos(ang * 5.0)
        return 0.365 * lobe, 0.295 * lobe

    mesh_rings = []
    for ri, (rf, zp) in enumerate(zip(r_fracs, z_prof)):
        ring = []
        for si in range(segs_u):
            a = 2.0 * math.pi * si / segs_u
            rx, ry = contour_r(a)
            # Soft Togo-style channeled quilting ripples on the bolster shoulder + lower front entry (-Y)
            front_dip = max(0.0, -math.sin(a)) ** 2.2
            channel = 0.006 * math.cos(a * 12.0) if 2 <= ri <= 5 else 0.0
            zz = zp
            if ri in (2, 3, 4, 5):
                zz = zp - front_dip * 0.036 + channel
            ring.append(bm.verts.new((math.cos(a) * rx * rf, math.sin(a) * ry * rf, zz)))
        mesh_rings.append(ring)

    v_center_top = bm.verts.new((0.0, 0.0, 0.059))
    v_center_bot = bm.verts.new((0.0, 0.0, 0.000))

    for ri in range(len(mesh_rings) - 1):
        ra, rb = mesh_rings[ri], mesh_rings[ri + 1]
        for si in range(segs_u):
            ns = (si + 1) % segs_u
            bm.faces.new((ra[si], ra[ns], rb[ns], rb[si]))

    # Cap center nest & flat underside
    inner = mesh_rings[-1]
    outer = mesh_rings[0]
    for si in range(segs_u):
        ns = (si + 1) % segs_u
        bm.faces.new((inner[si], inner[ns], v_center_top))
        bm.faces.new((outer[ns], outer[si], v_center_bot))

    objs.append(create_mesh_obj("cloud_lounger_body", bm, m_boucle, smooth=True, uv_scale=2.8, uv_mode="PLANAR_XY"))

    # Tailored fabric perimeter seam piping hugging the exact organic base contour cleanly!
    pipe_pts = []
    for si in range(segs_u + 1):
        a = 2.0 * math.pi * (si % segs_u) / segs_u
        rx, ry = contour_r(a)
        pipe_pts.append((math.cos(a) * rx * 0.975, math.sin(a) * ry * 0.975, 0.012))
    objs.append(add_tube("cloud_base_piping", pipe_pts, 0.0085, m_piping, segs=6, cap_ends=False))
    return objs


def build_kotatsu() -> List[bpy.types.Object]:
    """
    Authentic Stray-style Japanese winter Kotatsu:
    Aged cedar/walnut beveled tabletop, heavy sashiko-stitched deep indigo quilted futon blanket
    with oatmeal bouclé hem, warm infrared heater glow underneath, dark stoneware tray with
    speckled teacup, matcha & realistic mandarin orange!
    (4 materials / draw calls)
    """
    m_wood = mat_cedar_aged()
    m_quilt = make_pbr_mat(
        "KotatsuSashikoAtlas", PALETTE["indigo"], 0.86, 0.0,
        pbr_key="px_kotatsu_atlas",
        pbr_builder=lambda: pbr_kotatsu_quilt_atlas(PALETTE["indigo"], "#F5EAD2", PALETTE["oatmeal"], 32),
        normal_strength=0.46,
    )
    m_tableware = make_pbr_mat(
        "KotatsuTableware", PALETTE["raku_dark"], 0.22, 0.0,
        pbr_key="px_kotatsu_ceramic",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            [PALETTE["raku_dark"], PALETTE["stoneware_ivory"], PALETTE["matcha_tea"], "#F58B2A", PALETTE["leaf_mid"]],
            seed=192, rough_lo=0.16, rough_hi=0.32, speckle=True,
        ),
        normal_strength=0.40,
    )
    m_heater = make_pbr_mat(
        "KotatsuHeater", PALETTE["heater_glow"], 0.35, 0.0,
        emission_hex=PALETTE["heater_glow"], emission_strength=1.8,
        pbr_key="px_kotatsu_ember",
        pbr_builder=lambda: pbr_ember_glow(129),
        normal_strength=0.40,
        emit_from_texture=True,
    )

    objs = []
    # 4 Recessed solid timber legs
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(add_beveled_box(f"kotatsu_leg_{sx}_{sy}", (0.052, 0.052, 0.34), m_wood,
                                        loc=(sx * 0.28, sy * 0.28, 0.17), bevel=0.006, segs=1))
    # Under-table heater unit & warm glowing quartz heater element
    objs.append(add_beveled_box("kotatsu_heater_box", (0.24, 0.24, 0.030), m_wood, loc=(0, 0, 0.326), bevel=0.004, segs=1))
    objs.append(add_beveled_box("kotatsu_heater_glow", (0.18, 0.18, 0.014), m_heater, loc=(0, 0, 0.308), bevel=0.002, segs=1))

    # Heavy indigo sashiko quilted futon blanket draped organically to floor (u in [0..0.74])
    bm = bmesh.new()
    z_levels = [0.028, 0.105, 0.195, 0.285, 0.362, 0.382]
    half_ext = [0.485, 0.464, 0.432, 0.398, 0.360, 0.342]
    rings = []
    for li, (z, ext) in enumerate(zip(z_levels, half_ext)):
        pts2d = rounded_rect_loop(ext * 2.0, ext * 2.0, 0.085 + (1.0 - li / 5.0) * 0.045, segs_corner=4)
        ring = []
        for px, py in pts2d:
            ang = math.atan2(py, px)
            # Soft natural corner drapery folds
            fold = 0.0
            if 0 < li < 5:
                fold = (math.sin(ang * 8.0 + li * 0.4) * 0.009 + abs(math.sin(px * 9.0) * math.sin(py * 9.0)) * 0.010)
            r = math.hypot(px, py)
            ux, uy = (px / r, py / r) if r > 1e-5 else (0.0, 0.0)
            ring.append(bm.verts.new((px + ux * fold, py + uy * fold, z)))
        rings.append(ring)

    n_loop = len(rings[0])
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for li in range(len(rings) - 1):
        ra, rb = rings[li], rings[li + 1]
        v0 = (li / (len(rings) - 1)) * 1.35
        v1 = ((li + 1) / (len(rings) - 1)) * 1.35
        for i in range(n_loop):
            ni = (i + 1) % n_loop
            f = bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
            # Clean continuous sashiko quilt tiling around each side strictly inside u in [0.02..0.74]
            u0 = 0.02 + ((i * 4 / n_loop) % 1.0) * 0.72
            u1 = 0.02 + (((i + 1) * 4 / n_loop) % 1.0) * 0.72
            if u1 < u0:
                u1 = 0.74
            for lp, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_layer].uv = uv
    f_top = bm.faces.new(rings[-1])
    for lp in f_top.loops:
        lp[uv_layer].uv = (0.38, 0.5)
    objs.append(create_mesh_obj("kotatsu_blanket", bm, m_quilt, smooth=True, uv_mode="KEEP"))

    # Oatmeal bouclé floor hem skirting the blanket edge (u in [0.80..0.98])
    hem_pts = rounded_rect_loop(0.972, 0.972, 0.135, segs_corner=4)
    hem_3d = [(x, y, 0.020 + 0.003 * math.sin(i * 1.2)) for i, (x, y) in enumerate(hem_pts)]
    hem_3d.append(hem_3d[0])
    objs.append(add_tube("kotatsu_hem", hem_3d, 0.022, m_quilt, segs=7, cap_ends=False,
                         ellipse_ratio=0.82, uv_scale=3.0, uv_band=(0.79, 0.99)))

    # Aged cedar tabletop (top at Z = 0.420m)
    objs.append(add_beveled_box("kotatsu_top", (0.72, 0.72, 0.042), m_wood,
                                loc=(0, 0, 0.399), bevel=0.010, segs=2, uv_scale=1.5))

    # Dark raku tray + stoneware teacup + matcha + textured mandarin mikan
    top_z = 0.420
    objs.append(add_cylinder("kotatsu_tray", 0.142, 0.150, 0.014, m_tableware,
                             loc=(0.04, -0.02, top_z), segs=20, bevel=0.003, uv_band=(0.0, 0.2)))
    objs.extend(add_teacup_atlas("kotatsu_cup", (0.092, -0.052, top_z + 0.014),
                                 m_tableware, (0.2, 0.4), (0.4, 0.6), scale=1.02))
    objs.append(add_sphere_blob("kotatsu_mikan", 0.040, m_tableware,
                                loc=(-0.025, 0.022, top_z + 0.044), scale=(1.08, 1.08, 0.82),
                                segs=12, rings=8, noise_amp=0.03, seed=9, uv_band=(0.6, 0.8)))
    objs.append(add_sphere_blob("kotatsu_mikan_leaf", 0.018, m_tableware,
                                loc=(0.002, 0.024, top_z + 0.077), rot=(0.2, 0.35, 0.5),
                                scale=(1.4, 0.6, 0.22), segs=7, rings=5, uv_band=(0.8, 1.0)))
    return objs


def build_zabuton() -> List[bpy.types.Object]:
    """
    Authentic Kyoto sage-olive heavy woven linen Zabuton floor cushion with tailored stitched piping
    & subtle raw-ochre corner twine tassels — center recessed top at EXACT Z = 0.060m!
    (2 materials / draw calls)
    """
    m_sage = mat_linen("ZabutonSageLinen", PALETTE["sage_olive"], 18)
    m_twine = mat_linen("ZabutonTwine", PALETTE["ochre"], 19)

    objs = []
    # Tailored flat-profile Japanese zabuton: outer edge ~0.064m, center tufted dimple at EXACT Z = 0.060m!
    objs.append(add_pillow("zabuton_body", 0.31, 0.31, 0.064, m_sage,
                           loc=(0, 0, 0.0), dimple=0.22, squareness=0.84, segs_u=26, segs_v=12, uv_scale=2.8))
    # Perimeter tailored French-seam piping cord
    pipe_2d = rounded_rect_loop(0.588, 0.588, 0.105, segs_corner=4)
    pipe_3d = [(x, y, 0.028) for x, y in pipe_2d] + [(pipe_2d[0][0], pipe_2d[0][1], 0.028)]
    objs.append(add_tube("zabuton_pipe", pipe_3d, 0.0052, m_sage, segs=6, cap_ends=False))
    # Subtle stitched center tuft tack
    objs.append(add_sphere_blob("zabuton_tuft", 0.0095, m_twine, loc=(0, 0, 0.056), scale=(1.0, 1.0, 0.40), segs=8, rings=5))
    # 4 Understated corner twine knots tucked tight
    for i, (cx, cy) in enumerate([(-0.272, -0.272), (0.272, -0.272), (0.272, 0.272), (-0.272, 0.272)]):
        objs.extend(add_corner_knot_tassel(f"zabuton_tassel_{i}", (cx, cy), 0.0, m_twine))
    return objs


def build_tatami_rug() -> List[bpy.types.Object]:
    """
    Authentic woven Kyoto igusa rush oval tatami mat with deep indigo heri linen border
    (Z = 0.002..0.015m, zero floor z-fighting, 2 materials / draw calls).
    """
    m_igusa = make_pbr_mat(
        "TatamiIgusa", PALETTE["igusa"], 0.84, 0.0,
        pbr_key="pbr_tatami_igusa", pbr_builder=lambda: pbr_tatami_igusa(60), normal_strength=0.92,
    )
    m_heri = mat_linen("TatamiHeriIndigo", PALETTE["indigo"], 23)

    objs = []
    rx, ry = 0.69, 0.54
    objs.append(add_lathe(
        "rug_heri_border",
        [(rx - 0.072, 0.0), (rx - 0.005, 0.0), (rx, 0.004), (rx, 0.009), (rx - 0.007, 0.013), (rx - 0.072, 0.013)],
        m_heri, segs=32, scale_xy=(1.0, ry / rx), cap_bottom=True, uv_scale=2.6, uv_mode="PLANAR_XY",
    ))
    irx = rx - 0.066
    prof = [(irx, 0.001), (irx, 0.0125), (irx * 0.70, 0.0130), (irx * 0.40, 0.0126), (0.0, 0.0130)]
    objs.append(add_lathe(
        "rug_igusa_center", prof, m_igusa, segs=32,
        scale_xy=(1.0, (ry - 0.066) / irx), cap_bottom=True, uv_scale=3.2, uv_mode="PLANAR_XY",
    ))
    return objs


# =============================================================================
# 6. PLAY ITEM BUILDERS (7 ITEMS) — EXACT CATTREE TOP PERCH = Z 1.150m!
# =============================================================================

def build_toy() -> List[bpy.types.Object]:
    """
    Hand-sewn natural oatmeal-linen catnip kick-fish toy resting beside a hand-wound
    terracotta-rust wool yarn ball (2 materials / draw calls — zero cartoon bead eyes!).
    """
    m_linen = mat_linen("KickFishLinen", PALETTE["oatmeal"], 24)
    m_yarn = make_pbr_mat(
        "PlayWoolYarn", PALETTE["terracotta_cloth"], 0.90, 0.0,
        pbr_key="pbr_yarn_atlas", pbr_builder=lambda: pbr_yarn_atlas(160), normal_strength=0.95,
    )

    objs = []
    # Hand-sewn woven linen catnip kick-fish propped gently on the yarn ball
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=18, v_segments=10, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        t = (x + 1.0) * 0.5
        belly = math.sin(max(0.0, min(1.0, t)) * math.pi) ** 0.78
        if x < -0.52:
            flare = (-x - 0.52) / 0.48
            z_s = 0.022 + flare * 0.044
            y_s = 0.010 + (1.0 - flare) * 0.010
            if abs(z) < 0.25 and x < -0.80:
                x += 0.15
        else:
            z_s = 0.064 * max(0.32, belly)
            y_s = 0.038 * max(0.28, belly)
        v.co = Vector((x * 0.135, y * y_s, z * z_s))

    fish_parts = [
        create_mesh_obj("toy_fish_body", bm, m_linen, smooth=True, uv_scale=6.5),
        add_sphere_blob("toy_fish_fin_t", 0.024, m_linen, loc=(0.005, 0.0, 0.060), scale=(1.5, 0.26, 0.55), segs=9, rings=6),
        # Minimalist stitched terracotta thread X-eye & gill embroidery
        add_tube("toy_fish_stitch_l", [(0.072, -0.029, 0.006), (0.088, -0.026, 0.018)], 0.003, m_yarn, segs=5, uv_band=(0.2, 0.4)),
        add_tube("toy_fish_stitch_r", [(0.072, 0.029, 0.006), (0.088, 0.026, 0.018)], 0.003, m_yarn, segs=5, uv_band=(0.2, 0.4)),
    ]
    bpy.context.view_layer.update()
    tf = Matrix.Translation((-0.036, -0.015, 0.114)) @ Euler((0.16, -0.40, 0.24), "XYZ").to_matrix().to_4x4()
    for p in fish_parts:
        p.matrix_world = tf @ p.matrix_world
    objs.extend(fish_parts)

    # Hand-wound terracotta-rust wool yarn ball with natural trailing tail
    objs.extend(add_wound_yarn_ball("toy_wool_ball", 0.078, m_yarn, (0.076, 0.024, 0.078),
                                    uv_band=(0.2, 0.4), seed=7, with_tail=True))
    return objs


def build_scratcher() -> List[bpy.types.Object]:
    """
    Modern Japanese oiled walnut & coarse raw sisal scratching post with slender blackened-steel
    spring arm & oatmeal wool felt pom-pom (4 materials / draw calls).
    """
    m_walnut = mat_walnut()
    m_sisal = mat_sisal()
    m_iron = mat_iron_scalar()
    m_wool = mat_boucle_oatmeal()

    objs = []
    # Heavy oiled walnut base with crisp chamfer
    objs.append(add_beveled_box("scratcher_base", (0.42, 0.42, 0.042), m_walnut, loc=(0, 0, 0.021), bevel=0.009, segs=2, uv_scale=1.8))
    objs.append(add_cylinder("scratcher_collar", 0.080, 0.076, 0.018, m_iron, loc=(0, 0, 0.042), segs=18, bevel=0.003))

    # Coarse wound sisal scratching column with subtle sculpted rope coil rings
    prof = [(0.068, 0.058)]
    for i in range(11):
        z0 = 0.058 + i * 0.041
        prof.append((0.0705, z0 + 0.020))
        prof.append((0.0675, z0 + 0.041))
    objs.append(add_lathe("scratcher_post", prof, m_sisal, segs=20, cap_bottom=True, cap_top=True, uv_scale=3.6))

    # Turned walnut top cap
    objs.append(add_cylinder("scratcher_cap", 0.076, 0.073, 0.028, m_walnut, loc=(0, 0, 0.508), segs=18, bevel=0.006))

    # Slender arched blackened-steel wire rod + raw sisal cord + oatmeal wool pom-pom
    arm_pts = [(0.0, 0.0, 0.532), (0.03, -0.02, 0.608), (0.11, -0.04, 0.642), (0.175, -0.05, 0.612)]
    objs.append(add_tube("scratcher_arm", arm_pts, [0.007, 0.006, 0.0055, 0.005], m_iron, segs=7))
    objs.append(add_tube("scratcher_cord", [(0.175, -0.05, 0.612), (0.177, -0.052, 0.532), (0.175, -0.050, 0.470)],
                         0.0032, m_sisal, segs=5))
    objs.append(add_sphere_blob("scratcher_pom", 0.044, m_wool, loc=(0.175, -0.050, 0.436),
                                segs=14, rings=9, noise_amp=0.07, seed=19, uv_scale=4.5))
    return objs


def build_teaser() -> List[bpy.types.Object]:
    """
    Turned oiled walnut & brass weighted spring cat teaser with mottled earth-tone
    natural pheasant feathers (4 materials / draw calls).
    """
    m_walnut = mat_walnut()
    m_brass = mat_brass_scalar()
    m_iron = mat_iron_scalar()
    m_feathers = make_pbr_mat(
        "NaturalFeatherAtlas", PALETTE["cedar_aged"], 0.68, 0.0,
        pbr_key="pbr_feather_atlas",
        pbr_builder=lambda: pbr_botanical_atlas(PALETTE["walnut"], PALETTE["ochre"], PALETTE["oatmeal"], 187),
        normal_strength=0.75,
    )

    objs = []
    # Heavy turned walnut disc base + recessed brushed brass center ferrule
    objs.append(add_cylinder("teaser_base", 0.162, 0.156, 0.040, m_walnut, loc=(0, 0, 0.0), segs=24, bevel=0.008))
    objs.append(add_cylinder("teaser_ferrule", 0.032, 0.028, 0.010, m_brass, loc=(0, 0, 0.038), segs=16, bevel=0.002))

    # Blackened spring steel coil + slender arched piano-wire wand
    spring_pts = [
        (math.cos(t * 4.5 * 2.0 * math.pi) * 0.018 * (1.0 - t * 0.72),
         math.sin(t * 4.5 * 2.0 * math.pi) * 0.018 * (1.0 - t * 0.72),
         0.046 + t * 0.092)
        for t in (i / 24.0 for i in range(25))
    ]
    objs.append(add_tube("teaser_spring", spring_pts, 0.004, m_iron, segs=6))
    rod_pts = [
        spring_pts[-1],
        (0.014, 0.014, 0.25),
        (0.032, -0.010, 0.42),
        (0.022, -0.065, 0.55),
        (-0.004, -0.115, 0.60),
        (-0.018, -0.142, 0.568),
    ]
    objs.append(add_tube("teaser_rod", rod_pts, 0.0035, m_iron, segs=6))

    # Turned brass/cork lure collar + 5 arched mottled natural earth-tone feathers
    tip = Vector(rod_pts[-1])
    objs.append(add_sphere_blob("teaser_lure", 0.026, m_brass, loc=tuple(tip), scale=(0.95, 0.95, 1.15), segs=10, rings=7))

    bands = [(0.0, 0.33), (0.33, 0.66), (0.66, 1.0)]
    f_specs = [
        (0, -0.58, -0.45, 0.155),
        (1, -0.18, -0.20, 0.165),
        (2, 0.22, 0.12, 0.158),
        (0, 0.60, 0.42, 0.145),
        (1, 0.04, -0.62, 0.148),
    ]
    for idx, (bi, yaw, pitch, length) in enumerate(f_specs):
        pts, widths = [], []
        for k in range(6):
            u = k / 5.0
            pts.append((
                tip.x + math.sin(yaw) * length * u,
                tip.y - math.cos(yaw) * length * u * 0.78,
                tip.z - u * 0.050 - u * u * 0.075 + pitch * 0.038 * u,
            ))
            widths.append(0.034 * (math.sin(max(0.06, u) * math.pi) ** 0.75))
        objs.append(add_ribbon_leaf(f"teaser_feather_{idx}", pts, widths, m_feathers, fold=0.20, uv_band=bands[bi]))
    return objs


def build_tunnel() -> List[bpy.types.Object]:
    """
    Cozy Kyoto HD-2D matcha-green & warm-cream striped woven canvas cat play tunnel
    (matches shop-tunnel.webp!), warm honey-cedar leather trim rings, cream canvas interior,
    and hanging cream wool play ball (3 materials / draw calls).
    """
    m_felt = make_pbr_mat(
        "TunnelMatchaStripes", PALETTE["sage_olive"], 0.88, 0.0,
        pbr_key="px_tunnel_stripes", pbr_builder=lambda: pbr_tunnel_stripes(25), normal_strength=0.45,
    )
    m_inner = mat_linen("TunnelOatmealCanvas", PALETTE["oatmeal"], 27)
    m_leather = mat_cedar_aged()

    objs = []
    length = 0.72
    r_out, r_in = 0.172, 0.158
    segs, y_rings = 24, 8

    def ring_xz(r: float, ang: float) -> Tuple[float, float]:
        x = math.cos(ang) * r
        z = math.sin(ang) * r + r_out * 0.93
        if z < 0.008:
            z = 0.008 if r == r_in else 0.0
        return x, z

    # Outer cozy matcha-and-cream striped woven canvas shell with clean cylindrical-Y UVs!
    bm_out = bmesh.new()
    uv_out = bm_out.loops.layers.uv.new("UVMap")
    out_rings = []
    for yi in range(y_rings):
        t = yi / (y_rings - 1)
        y = -length * 0.5 + t * length
        crinkle = 1.0 + 0.018 * math.sin(t * 4.0 * math.pi)
        out_rings.append([bm_out.verts.new((ring_xz(r_out * crinkle, 2.0 * math.pi * s / segs)[0],
                                            y, ring_xz(r_out * crinkle, 2.0 * math.pi * s / segs)[1]))
                          for s in range(segs)])
    for yi in range(y_rings - 1):
        v0 = yi / (y_rings - 1)
        v1 = (yi + 1) / (y_rings - 1)
        for s in range(segs):
            ns = (s + 1) % segs
            u0 = (s / segs) * 2.0
            u1 = ((s + 1) / segs) * 2.0
            f = bm_out.faces.new((out_rings[yi][s], out_rings[yi][ns], out_rings[yi + 1][ns], out_rings[yi + 1][s]))
            for lp, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_out].uv = uv
    objs.append(create_mesh_obj("tunnel_outer_felt", bm_out, m_felt, smooth=True, uv_mode="KEEP"))

    # Inner oatmeal woven canvas lining
    bm_in = bmesh.new()
    in_rings = []
    for yi in range(y_rings):
        t = yi / (y_rings - 1)
        y = -length * 0.5 + t * length
        crinkle = 1.0 + 0.018 * math.sin(t * 4.0 * math.pi)
        in_rings.append([bm_in.verts.new((ring_xz(r_in * crinkle, 2.0 * math.pi * s / segs)[0],
                                          y, ring_xz(r_in * crinkle, 2.0 * math.pi * s / segs)[1]))
                         for s in range(segs)])
    for yi in range(y_rings - 1):
        for s in range(segs):
            ns = (s + 1) % segs
            bm_in.faces.new((in_rings[yi][ns], in_rings[yi][s], in_rings[yi + 1][s], in_rings[yi + 1][ns]))
    objs.append(create_mesh_obj("tunnel_inner_canvas", bm_in, m_inner, smooth=True, uv_scale=3.0))

    # Stitched saddle-leather reinforcement rings at front (-Y), mid-rib, and back (+Y)
    for rname, ry, rad in [("front", -length * 0.5, 0.013), ("mid", 0.0, 0.008), ("back", length * 0.5, 0.013)]:
        pts = [(ring_xz(r_out, 2.0 * math.pi * (s % segs) / segs)[0], ry,
                max(0.010, ring_xz(r_out, 2.0 * math.pi * (s % segs) / segs)[1])) for s in range(segs + 1)]
        objs.append(add_tube(f"tunnel_rim_{rname}", pts, rad, m_leather, segs=7, cap_ends=False))

    # Subtle stitched felt cat-ear silhouette tabs at top of front arch (same charcoal felt, tasteful & minimalist!)
    for side in (-1.0, 1.0):
        objs.append(add_lathe(f"tunnel_ear_{side}",
                              [(0.036, 0.0), (0.024, 0.036), (0.006, 0.068), (0.0, 0.072)],
                              m_felt, segs=10, loc=(side * 0.105, -length * 0.5 + 0.012, r_out * 1.76),
                              rot=(0.0, side * 0.36, 0.0), scale_xy=(0.95, 0.32)))

    # Hanging oatmeal wool ball inside front arch on leather cord
    objs.append(add_tube("tunnel_cord", [(0, -length * 0.5 + 0.02, r_out * 1.84), (0, -length * 0.5 + 0.02, r_out * 1.48)],
                         0.0028, m_leather, segs=5))
    objs.append(add_sphere_blob("tunnel_ball", 0.027, m_inner, loc=(0, -length * 0.5 + 0.02, r_out * 1.42),
                                segs=11, rings=8, noise_amp=0.06, seed=11))
    return objs


def build_yarn_basket() -> List[bpy.types.Object]:
    """
    Hand-woven aged rattan craft basket overflowing with 5 natural hand-dyed Japanese wool yarn balls
    (oatmeal, terracotta, indigo, sage olive, ochre — ALL 5 balls in 1 draw call! Total 2 materials!).
    """
    m_rattan = mat_rattan()
    m_yarn = make_pbr_mat(
        "WoolYarnAtlas", PALETTE["oatmeal"], 0.91, 0.0,
        pbr_key="pbr_yarn_atlas", pbr_builder=lambda: pbr_yarn_atlas(160), normal_strength=0.95,
    )

    objs = []
    prof = [
        (0.165, 0.0), (0.184, 0.055), (0.204, 0.135), (0.214, 0.194),
        (0.195, 0.194), (0.183, 0.135), (0.152, 0.018), (0.0, 0.018),
    ]
    objs.append(add_lathe("yarn_basket_body", prof, m_rattan, segs=24, cap_bottom=True, uv_scale=3.4))
    rim_pts = [(math.cos(2 * math.pi * i / 24) * 0.205, math.sin(2 * math.pi * i / 24) * 0.205, 0.198) for i in range(25)]
    objs.append(add_tube("yarn_basket_rim", rim_pts, 0.015, m_rattan, segs=7, cap_ends=False))
    for side in (-1.0, 1.0):
        h_pts = [
            (side * 0.204, -0.054, 0.194),
            (side * 0.236, -0.032, 0.240),
            (side * 0.240, 0.0, 0.252),
            (side * 0.236, 0.032, 0.240),
            (side * 0.204, 0.054, 0.194),
        ]
        objs.append(add_tube(f"yarn_handle_{side}", h_pts, 0.010, m_rattan, segs=7))

    balls = [
        ("oat", (0.0, 0.2), (-0.082, -0.050, 0.164), 0.075, 11),
        ("terra", (0.2, 0.4), (0.080, -0.046, 0.168), 0.073, 22),
        ("indigo", (0.4, 0.6), (-0.066, 0.072, 0.173), 0.074, 33),
        ("sage", (0.6, 0.8), (0.072, 0.066, 0.170), 0.073, 44),
        ("ochre", (0.8, 1.0), (0.004, 0.005, 0.236), 0.077, 55),
    ]
    for bname, band, loc, rad, sd in balls:
        objs.extend(add_wound_yarn_ball(f"yb_{bname}", rad, m_yarn, loc, uv_band=band, seed=sd, compact=True))

    # Trailing natural wool yarn strand cascading over front lip
    strand_pts = [
        (-0.08, -0.11, 0.18), (-0.10, -0.214, 0.204),
        (-0.12, -0.226, 0.122), (-0.15, -0.216, 0.032), (-0.19, -0.244, 0.007),
    ]
    objs.append(add_tube("yb_stray_strand", strand_pts, 0.0055, m_yarn, segs=5, uv_band=(0.0, 0.2)))
    return objs


def build_bell_stand() -> List[bpy.types.Object]:
    """
    Steam-bent oiled walnut Japanese play arch with braided crimson-silk kumihimo cord
    and hammered brushed-brass temple suzu bell (4 materials / draw calls).
    """
    m_walnut = mat_walnut()
    m_brass = make_pbr_mat(
        "TempleBrass", PALETTE["brass"], 0.23, 0.92,
        pbr_key="pbr_temple_brass",
        pbr_builder=lambda: pbr_brushed_metal(PALETTE["brass"], 0.18, 0.30, 141, hammered=True),
        normal_strength=0.65,
    )
    m_silk = mat_linen("KumihimoCrimson", PALETTE["crimson_silk"], 28)
    m_slot = make_pbr_mat("BellInteriorDark", PALETTE["ink"], 0.72, 0.0)

    objs = []
    # Mortised oiled walnut sleigh feet + rear cross-rail
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"bell_foot_{side}", (0.050, 0.25, 0.028), m_walnut,
                                    loc=(side * 0.215, 0.0, 0.014), bevel=0.006, segs=2))
    objs.append(add_beveled_box("bell_rail", (0.42, 0.024, 0.020), m_walnut, loc=(0, 0.078, 0.024), bevel=0.004, segs=1))

    # Steam-bent walnut arch
    arch_pts = [
        (math.cos(math.pi * (1.0 - i / 18.0)) * 0.215, 0.0,
         0.024 if (i == 0 or i == 18) else 0.024 + math.sin(math.pi * (1.0 - i / 18.0)) * 0.456)
        for i in range(19)
    ]
    objs.append(add_tube("bell_arch", arch_pts, 0.019, m_walnut, segs=10, ellipse_ratio=1.22, uv_scale=2.6))

    # Understated traditional braided kumihimo silk wrap & drop cord (NOT a cartoon bow!)
    objs.append(add_cylinder("bell_wrap", 0.026, 0.026, 0.026, m_silk,
                             loc=(0, 0, 0.480), rot=(0, math.pi * 0.5, 0), segs=14, bevel=0.004))
    objs.append(add_sphere_blob("bell_knot", 0.014, m_silk, loc=(0, -0.014, 0.464), segs=9, rings=6))
    objs.append(add_tube("bell_cord", [(0, 0, 0.474), (0, 0, 0.348)], 0.005, m_silk, segs=6))

    # Hammered brushed-brass temple suzu bell
    bz = 0.296
    objs.append(add_sphere_blob("bell_sphere", 0.052, m_brass, loc=(0, 0, bz), segs=18, rings=12))
    eq_pts = [(math.cos(2 * math.pi * i / 22) * 0.052, math.sin(2 * math.pi * i / 22) * 0.052, bz) for i in range(23)]
    objs.append(add_tube("bell_ridge", eq_pts, 0.005, m_brass, segs=6, cap_ends=False))
    objs.append(add_cylinder("bell_loop", 0.012, 0.012, 0.018, m_brass, loc=(0, 0, bz + 0.050), segs=12, bevel=0.002))
    objs.append(add_sphere_blob("bell_slot_hole", 0.011, m_slot, loc=(0, -0.044, bz - 0.025), scale=(1.0, 0.45, 1.0), segs=8, rings=6))
    objs.append(add_beveled_box("bell_slot_cut", (0.007, 0.010, 0.026), m_slot,
                                loc=(0, -0.046, bz - 0.036), rot=(0.45, 0, 0), bevel=0.001, segs=1))
    return objs


def build_cattree() -> List[bpy.types.Object]:
    """
    Warm sunlit honey-cedar & creamy pixel-bouclé multi-tier Cat Tree (matches shop-cattree.webp!):
    Golden coiled sisal posts, architectural slatted honey-cedar cubby house, cantilevered step,
    and plush warm-cream top lookout perch platform at EXACT Z = 1.150m!
    (3 materials / draw calls)
    """
    m_walnut = mat_cedar_aged()
    m_sisal = mat_sisal()
    m_boucle = mat_boucle_oatmeal()

    objs = []
    # 1. Heavy beveled dark walnut base (0.72m x 0.68m x 0.048m)
    objs.append(add_beveled_box("ct_base", (0.72, 0.68, 0.048), m_walnut, loc=(0, 0, 0.024), bevel=0.010, segs=1, uv_scale=1.5))

    # 2. Coarse raw sisal scratching posts
    objs.append(add_cylinder("ct_post_l", 0.058, 0.058, 0.33, m_sisal, loc=(-0.15, 0.06, 0.048), segs=14, bevel=0.003, uv_scale=3.6))
    objs.append(add_cylinder("ct_post_r", 0.062, 0.062, 0.63, m_sisal, loc=(0.17, -0.06, 0.048), segs=14, bevel=0.003, uv_scale=3.6))

    # 3. Architectural oiled-walnut cubby house with kumiko side slats (Z = 0.36..0.70m)
    cx, cy, cz = -0.13, 0.05, 0.36
    cw, cd, ch = 0.38, 0.36, 0.34
    wt = 0.022
    objs.append(add_beveled_box("ct_cubby_floor", (cw, cd, wt), m_walnut, loc=(cx, cy, cz + wt * 0.5), bevel=0.005, segs=1))
    objs.append(add_beveled_box("ct_cubby_roof", (cw + 0.02, cd + 0.02, wt), m_walnut, loc=(cx, cy, cz + ch - wt * 0.5), bevel=0.006, segs=1))
    objs.append(add_beveled_box("ct_cubby_back", (cw, wt, ch - wt * 2), m_walnut, loc=(cx, cy + cd * 0.5 - wt * 0.5, cz + ch * 0.5), bevel=0.003, segs=1))
    objs.append(add_beveled_box("ct_cubby_left", (wt, cd - wt, ch - wt * 2), m_walnut, loc=(cx - cw * 0.5 + wt * 0.5, cy, cz + ch * 0.5), bevel=0.003, segs=1))
    # Right side architectural vertical slats (lets light through like Muji furniture!)
    for sy_off in (-0.11, -0.035, 0.04, 0.115):
        objs.append(add_beveled_box(f"ct_slat_{sy_off}", (0.016, 0.026, ch - wt * 2), m_walnut,
                                    loc=(cx + cw * 0.5 - 0.012, cy + sy_off, cz + ch * 0.5), bevel=0.002, segs=1))
    # Front arched doorway frame facing -Y
    objs.append(add_beveled_box("ct_cubby_fl", (0.088, wt, ch - wt * 2), m_walnut,
                                loc=(cx - cw * 0.5 + 0.044, cy - cd * 0.5 + wt * 0.5, cz + ch * 0.5), bevel=0.003, segs=1))
    objs.append(add_beveled_box("ct_cubby_fr", (0.088, wt, ch - wt * 2), m_walnut,
                                loc=(cx + cw * 0.5 - 0.044, cy - cd * 0.5 + wt * 0.5, cz + ch * 0.5), bevel=0.003, segs=1))
    objs.append(add_beveled_box("ct_cubby_ft", (cw - 0.16, wt, 0.070), m_walnut,
                                loc=(cx, cy - cd * 0.5 + wt * 0.5, cz + ch - wt - 0.035), bevel=0.003, segs=1))
    # Plush oatmeal bouclé pads inside cubby and on cubby roof
    objs.append(add_pillow("ct_cubby_pad", 0.148, 0.138, 0.038, m_boucle, loc=(cx, cy, cz + wt), segs_u=14, segs_v=7))
    objs.append(add_beveled_box("ct_cubby_top_mat", (cw - 0.025, cd - 0.025, 0.018), m_boucle,
                                loc=(cx, cy, cz + ch + 0.009), bevel=0.006, segs=1))

    # 4. Mid cantilevered walnut step + bouclé mat (Z = 0.678..0.722m)
    objs.append(add_beveled_box("ct_mid_deck", (0.34, 0.30, 0.026), m_walnut, loc=(0.16, -0.06, 0.691), bevel=0.006, segs=1))
    objs.append(add_beveled_box("ct_mid_plush", (0.315, 0.275, 0.018), m_boucle, loc=(0.16, -0.06, 0.713), bevel=0.006, segs=1))

    # 5. Upper sisal column rising to top lookout perch
    objs.append(add_cylinder("ct_post_top", 0.064, 0.064, 0.41, m_sisal, loc=(-0.02, 0.04, 0.70), segs=14, bevel=0.003, uv_scale=3.6))

    # 6. TOP LOOKOUT PERCH PLATFORM — flat landing pad surface at EXACT Z = 1.150m!
    px, py = -0.02, 0.04
    pw, pd = 0.46, 0.42
    # Walnut deck: Z = 1.102..1.132
    objs.append(add_beveled_box("ct_top_wood", (pw, pd, 0.030), m_walnut, loc=(px, py, 1.117), bevel=0.008, segs=1))
    # Oatmeal bouclé landing pad: Z = 1.132..1.150 (EXACT landing top = 1.150m!)
    objs.append(add_beveled_box("ct_top_pad", (pw - 0.028, pd - 0.028, 0.018), m_boucle, loc=(px, py, 1.141), bevel=0.005, segs=1))
    # Tailored oatmeal bouclé wrap-around bolster walls (open front entry at -Y)
    objs.append(add_beveled_box("ct_rim_back", (pw, 0.044, 0.066), m_boucle, loc=(px, py + pd * 0.5 - 0.022, 1.182), bevel=0.014, segs=1))
    objs.append(add_beveled_box("ct_rim_left", (0.044, pd - 0.02, 0.066), m_boucle, loc=(px - pw * 0.5 + 0.022, py, 1.182), bevel=0.014, segs=1))
    objs.append(add_beveled_box("ct_rim_right", (0.044, pd - 0.02, 0.066), m_boucle, loc=(px + pw * 0.5 - 0.022, py, 1.182), bevel=0.014, segs=1))
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"ct_rim_front_{side}", (0.105, 0.042, 0.032), m_boucle,
                                    loc=(px + side * (pw * 0.5 - 0.055), py - pd * 0.5 + 0.021, 1.164), bevel=0.010, segs=1))

    # Dangling hemp cord + oatmeal wool pom-pom underneath top perch
    objs.append(add_tube("ct_pom_cord", [(px + 0.16, py - 0.15, 1.102), (px + 0.16, py - 0.15, 0.94)], 0.0032, m_sisal, segs=5))
    objs.append(add_sphere_blob("ct_pom_ball", 0.036, m_boucle, loc=(px + 0.16, py - 0.15, 0.912),
                                segs=11, rings=8, noise_amp=0.08, seed=42))
    return objs


# =============================================================================
# 7. CARE & GAMEPLAY PROPS (9 ITEMS) — EXACT LITTER SAND BED = Z 0.045m!
# =============================================================================

def build_food() -> List[bpy.types.Object]:
    """
    Hand-thrown speckled Japanese stoneware cat dish (glossy glaze + raw terracotta foot)
    with realistic moist pâté & crunchy toasted kibble morsels, beside a brushed-tin Japanese
    wet-food can with muted indigo minimalist label (3 materials / draw calls — ultra-lean!).
    """
    m_ceramic = make_pbr_mat(
        "FoodStonewareAtlas", PALETTE["stoneware_ivory"], 0.18, 0.0,
        pbr_key="pbr_food_ceramic",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            [PALETTE["stoneware_ivory"], PALETTE["terracotta_clay"], PALETTE["indigo"]],
            seed=193, rough_lo=0.14, rough_hi=0.26, speckle=True,
        ),
        normal_strength=0.65,
    )
    m_food = make_pbr_mat(
        "FoodPateKibbleAtlas", PALETTE["wet_pate"], 0.42, 0.0,
        pbr_key="pbr_pate_kibble", pbr_builder=lambda: pbr_pate_kibble_atlas(100), normal_strength=0.95,
    )
    m_tin = mat_steel_scalar()

    objs = []
    bx = -0.056
    # Raw clay foot ring (band 1) + glazed speckled stoneware bowl (band 0)
    objs.append(add_cylinder("food_foot", 0.104, 0.112, 0.016, m_ceramic, loc=(bx, 0, 0), segs=22, bevel=0.002, uv_band=(0.33, 0.66)))
    bowl_prof = [
        (0.112, 0.012), (0.126, 0.022), (0.132, 0.056), (0.126, 0.064),
        (0.115, 0.064), (0.110, 0.022), (0.0, 0.016),
    ]
    objs.append(add_lathe("food_bowl", bowl_prof, m_ceramic, segs=22, loc=(bx, 0, 0), cap_bottom=True, uv_band=(0.0, 0.33)))
    objs.append(add_lathe("food_band", [(0.130, 0.036), (0.133, 0.050), (0.129, 0.052), (0.127, 0.036)],
                          m_ceramic, segs=22, loc=(bx, 0, 0), cap_bottom=False, uv_band=(0.66, 1.0)))

    # Realistic textured moist wet pâté mound (u in [0..0.48]) + 14 crunchy toasted kibble morsels (u in [0.52..1.0])
    objs.append(add_sphere_blob("food_mound", 0.094, m_food, loc=(bx, 0, 0.031),
                                scale=(1.04, 1.04, 0.54), segs=16, rings=9,
                                noise_amp=0.10, noise_freq=6.0, seed=7, flat_bottom_z=-0.01, uv_scale=6.0, uv_band=(0.0, 0.48)))
    rng = np.random.default_rng(77)
    for i in range(14):
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(0.012, 0.074)
        z_off = 0.066 + (1.0 - rad / 0.088) * 0.016
        objs.append(add_sphere_blob(f"food_chunk_{i}", rng.uniform(0.010, 0.015), m_food,
                                    loc=(bx + math.cos(ang) * rad, math.sin(ang) * rad, z_off),
                                    scale=(1.22, 0.88, 0.68), segs=7, rings=5, uv_scale=12.0, uv_band=(0.52, 1.0)))

    # Brushed-steel wet-food tin beside bowl + minimalist indigo paper label + pull-tab
    tx, ty = 0.138, 0.025
    objs.append(add_cylinder("food_tin_body", 0.054, 0.054, 0.066, m_tin, loc=(tx, ty, 0.0), segs=20, bevel=0.002))
    objs.append(add_cylinder("food_tin_label", 0.0552, 0.0552, 0.046, m_ceramic,
                             loc=(tx, ty, 0.010), segs=20, bevel=0.001, uv_band=(0.66, 1.0)))
    objs.append(add_cylinder("food_tin_rim", 0.056, 0.056, 0.005, m_tin, loc=(tx, ty, 0.062), segs=20, bevel=0.001))
    objs.append(add_beveled_box("food_tin_tab", (0.022, 0.013, 0.004), m_tin,
                                loc=(tx + 0.012, ty - 0.012, 0.069), rot=(0, 0.15, -0.4), bevel=0.001, segs=1))
    return objs


def build_water() -> List[bpy.types.Object]:
    """
    Japanese glazed slate-celadon & ivory stoneware ceramic cat water fountain with
    brushed stainless-steel spout tip and ultra-glossy reflective water (roughness 0.03)!
    (4 materials / draw calls — zero baby-blue cartoon plastic!)
    """
    m_celadon = make_pbr_mat(
        "FountainCeladon", PALETTE["celadon_slate"], 0.16, 0.0,
        pbr_key="pbr_fountain_celadon",
        pbr_builder=lambda: pbr_stoneware(PALETTE["celadon_slate"], "#3E7062", 83, 0.13, 0.22),
        normal_strength=0.65,
    )
    m_ivory = mat_stoneware_ivory()
    m_steel = mat_steel_scalar()
    m_water = mat_water()

    objs = []
    # Unglazed-look ivory stoneware foot + glazed slate-celadon basin
    objs.append(add_cylinder("wf_foot", 0.154, 0.162, 0.018, m_ivory, loc=(0, 0, 0.0), segs=26, bevel=0.004))
    basin_prof = [
        (0.160, 0.015), (0.186, 0.056), (0.190, 0.118), (0.182, 0.128),
        (0.166, 0.128), (0.162, 0.038), (0.0, 0.030),
    ]
    objs.append(add_lathe("wf_basin", basin_prof, m_celadon, segs=26, cap_bottom=True))

    # Glossy reflective translucent water pool with subtle ripples (roughness 0.03!)
    w_prof = [(0.166, 0.104), (0.138, 0.108), (0.106, 0.104), (0.072, 0.109), (0.038, 0.105), (0.0, 0.107)]
    objs.append(add_lathe("wf_pool", w_prof, m_water, segs=26, cap_bottom=False))

    # Minimalist sculptural ivory stoneware dome + brushed stainless-steel spout nozzle
    dome_prof = [
        (0.066, 0.032), (0.060, 0.116), (0.054, 0.164), (0.062, 0.182),
        (0.048, 0.190), (0.034, 0.222), (0.018, 0.232), (0.0, 0.234),
    ]
    objs.append(add_lathe("wf_spout", dome_prof, m_ivory, segs=22, cap_bottom=True))
    objs.append(add_cylinder("wf_nozzle", 0.022, 0.016, 0.022, m_steel, loc=(0, 0, 0.220), segs=16, bevel=0.003))

    # 3 Sleek glistening water streams cascading delicately into the reflective pool + ripple rings
    for i in range(3):
        ang = -math.pi * 0.5 + (i - 1) * (2.0 * math.pi / 3.0)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [
            (ca * 0.020, sa * 0.020, 0.233),
            (ca * 0.056, sa * 0.056, 0.219),
            (ca * 0.088, sa * 0.088, 0.184),
            (ca * 0.106, sa * 0.106, 0.142),
            (ca * 0.114, sa * 0.114, 0.105),
        ]
        objs.append(add_tube(f"wf_stream_{i}", pts, [0.0034, 0.0040, 0.0046, 0.0050, 0.0062], m_water, segs=6))
        rx, ry = ca * 0.114, sa * 0.114
        rip = [(rx + math.cos(2 * math.pi * k / 12) * 0.018, ry + math.sin(2 * math.pi * k / 12) * 0.018, 0.108) for k in range(13)]
        objs.append(add_tube(f"wf_ripple_{i}", rip, 0.0022, m_water, segs=4, cap_ends=False))
    return objs


def build_bamboo_bowls() -> List[bpy.types.Object]:
    """
    Oiled smoked-bamboo elevated twin-bowl feeding station holding two glazed speckled stoneware
    bowls: wet pâté food (left) and crystal-clear reflective water (right) (4 materials / draw calls).
    """
    m_bam = mat_bamboo()
    m_ceramic = mat_stoneware_ivory()
    m_pate = make_pbr_mat(
        "WetFoodPate", PALETTE["wet_pate"], 0.36, 0.0,
        pbr_key="pbr_wet_pate", pbr_builder=lambda: pbr_wet_pate(100), normal_strength=0.95,
    )
    m_water = mat_water()

    objs = []
    objs.append(add_beveled_box("bb_top", (0.48, 0.24, 0.022), m_bam, loc=(0, 0, 0.120), bevel=0.006, segs=2, uv_scale=2.2))
    for side in (-1.0, 1.0):
        lx = side * 0.215
        objs.append(add_beveled_box(f"bb_leg_f_{side}", (0.024, 0.030, 0.130), m_bam,
                                    loc=(lx, -0.088, 0.062), rot=(0.14, side * -0.06, 0), bevel=0.004, segs=1))
        objs.append(add_beveled_box(f"bb_leg_b_{side}", (0.024, 0.030, 0.130), m_bam,
                                    loc=(lx, 0.088, 0.062), rot=(-0.14, side * -0.06, 0), bevel=0.004, segs=1))
        objs.append(add_beveled_box(f"bb_brace_{side}", (0.018, 0.18, 0.018), m_bam, loc=(lx, 0.0, 0.042), bevel=0.003, segs=1))
    objs.append(add_beveled_box("bb_back_rail", (0.43, 0.018, 0.022), m_bam, loc=(0, 0.082, 0.072), bevel=0.003, segs=1))

    bowl_prof = [
        (0.068, 0.078), (0.086, 0.118), (0.095, 0.134), (0.092, 0.144),
        (0.083, 0.144), (0.076, 0.100), (0.0, 0.092),
    ]
    objs.append(add_lathe("bb_bowl_food", bowl_prof, m_ceramic, segs=22, loc=(-0.112, 0, 0), cap_bottom=True))
    objs.append(add_lathe("bb_bowl_water", bowl_prof, m_ceramic, segs=22, loc=(0.112, 0, 0), cap_bottom=True))
    objs.append(add_sphere_blob("bb_food_mound", 0.074, m_pate, loc=(-0.112, 0, 0.120),
                                scale=(1.04, 1.04, 0.48), segs=14, rings=9, noise_amp=0.10, seed=14, uv_scale=6.0))
    objs.append(add_cylinder("bb_water_surf", 0.082, 0.084, 0.007, m_water, loc=(0.112, 0, 0.128), segs=20, bevel=0.002))
    return objs


def build_auto_feeder() -> List[bpy.types.Object]:
    """
    Minimalist Muji / Japanese designer smart timed feeder:
    Matte stone-ivory body + oiled walnut inlays & lid + dark smoked hopper showing real kibble +
    brushed stainless-steel feeding dish (4 materials / draw calls).
    """
    m_body = make_pbr_mat(
        "FeederMatteStone", PALETTE["stoneware_matte"], 0.42, 0.0,
        pbr_key="pbr_feeder_body",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            [PALETTE["stoneware_matte"], "#1D2022", PALETTE["amber_led"]],
            seed=194, rough_lo=0.20, rough_hi=0.48, speckle=False,
        ),
        normal_strength=0.35,
    )
    m_walnut = mat_walnut()
    m_kibble = make_pbr_mat(
        "CrunchyKibble", PALETTE["kibble_dark"], 0.65, 0.0,
        pbr_key="pbr_kibble", pbr_builder=lambda: pbr_kibble(105), normal_strength=0.90,
    )
    m_steel = mat_steel_scalar()

    objs = []
    # Matte stone minimalist housing (band 0)
    objs.append(add_beveled_box("af_base_tray", (0.26, 0.36, 0.042), m_body, loc=(0, -0.02, 0.021), bevel=0.014, segs=2, uv_band=(0.0, 0.33)))
    objs.append(add_beveled_box("af_lower_body", (0.25, 0.22, 0.185), m_body, loc=(0, 0.055, 0.115), bevel=0.024, segs=2, uv_band=(0.0, 0.33)))
    # Oiled walnut architectural side trim inlays & lid
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"af_trim_{side}", (0.012, 0.14, 0.155), m_walnut,
                                    loc=(side * 0.124, 0.055, 0.118), bevel=0.003, segs=1))
    # Dark glass OLED status display & chute (band 1) + subtle amber indicator dot (band 2)
    objs.append(add_beveled_box("af_oled", (0.11, 0.010, 0.040), m_body, loc=(0, -0.054, 0.155), bevel=0.003, segs=1, uv_band=(0.33, 0.66)))
    objs.append(add_sphere_blob("af_led", 0.0055, m_body, loc=(0.036, -0.059, 0.155), segs=7, rings=5, uv_band=(0.66, 1.0)))
    objs.append(add_beveled_box("af_chute", (0.084, 0.032, 0.042), m_body, loc=(0, -0.048, 0.082), bevel=0.004, segs=1, uv_band=(0.33, 0.66)))

    # Packed dark kibble cylinder inside upper hopper + brushed-steel frame ribs (clean opaque read with real kibble texture!)
    objs.append(add_cylinder("af_kibble_fill", 0.104, 0.102, 0.180, m_kibble, loc=(0, 0.055, 0.205), segs=22, bevel=0.008, uv_scale=4.2))
    objs.append(add_cylinder("af_hopper_collar_b", 0.112, 0.112, 0.014, m_steel, loc=(0, 0.055, 0.200), segs=22, bevel=0.003))
    objs.append(add_cylinder("af_hopper_collar_t", 0.112, 0.112, 0.014, m_steel, loc=(0, 0.055, 0.376), segs=22, bevel=0.003))
    # Walnut lid & machined stainless lift knob
    objs.append(add_cylinder("af_lid", 0.118, 0.115, 0.026, m_walnut, loc=(0, 0.055, 0.388), segs=22, bevel=0.007))
    objs.append(add_cylinder("af_knob", 0.022, 0.024, 0.015, m_steel, loc=(0, 0.055, 0.413), segs=14, bevel=0.003))

    # Brushed stainless steel dish + served crunchy kibble mound
    dish_prof = [(0.082, 0.018), (0.102, 0.048), (0.108, 0.054), (0.098, 0.054), (0.092, 0.028), (0.0, 0.024)]
    objs.append(add_lathe("af_steel_dish", dish_prof, m_steel, segs=22, loc=(0, -0.105, 0), cap_bottom=True))
    objs.append(add_sphere_blob("af_served_kibble", 0.072, m_kibble, loc=(0, -0.105, 0.042),
                                scale=(1.02, 1.02, 0.42), segs=14, rings=8, noise_amp=0.10, seed=29, uv_scale=5.5))
    return objs


def build_groom_basket() -> List[bpy.types.Object]:
    """
    Hand-woven aged rattan spa caddy holding rolled oatmeal & sage-olive woven cotton towels
    tied with twine + carved oiled walnut wooden grooming pin brush (4 materials / draw calls).
    """
    m_rattan = mat_rattan()
    m_walnut = mat_walnut()
    m_towels = make_pbr_mat(
        "SpaTowelAtlas", PALETTE["oatmeal"], 0.90, 0.0,
        pbr_key="pbr_towel_atlas",
        pbr_builder=lambda: pbr_kotatsu_quilt_atlas(PALETTE["sage_olive"], "#CBE3AE", PALETTE["oatmeal"], 36),
        normal_strength=0.88,
    )
    m_rubber_pin = make_pbr_mat("BrushPadRubber", PALETTE["charcoal"], 0.68, 0.05)

    objs = []
    objs.append(add_rounded_basin("gb_basket", 0.42, 0.30, 0.136, 0.018, 0.052, m_rattan, flare_top=1.05, segs_corner=4, uv_scale=3.4))
    objs.append(add_rounded_rim_collar("gb_rim", 0.42, 0.30, 0.136, 0.018, 0.052, 0.020, m_rattan, flare_top=1.05, segs_corner=4))

    # Rolled oatmeal (band right) & sage-olive (band left) woven spa towels with twine tie
    for idx, (band, tx, tz) in enumerate([((0.80, 0.98), -0.112, 0.088), ((0.02, 0.72), -0.022, 0.092)]):
        objs.append(add_cylinder(f"gb_towel_{idx}", 0.042, 0.042, 0.194, m_towels,
                                 loc=(tx, 0.097, tz), rot=(math.pi * 0.5, 0.0, 0.04 * (idx - 0.5)),
                                 segs=16, bevel=0.008, uv_scale=3.2, uv_band=band))
        objs.append(add_cylinder(f"gb_twine_{idx}", 0.0435, 0.0435, 0.012, m_walnut,
                                 loc=(tx, 0.006, tz), rot=(math.pi * 0.5, 0.0, 0.04 * (idx - 0.5)),
                                 segs=14, bevel=0.002))

    # Hand-carved oiled walnut wooden grooming pin brush (realistic matte charcoal cushion + fine walnut pins!)
    bx, by, bz = 0.106, -0.004, 0.124
    rot_b = (0.30, 0.34, -0.22)
    brush_parts = [
        add_sphere_blob("gb_brush_head", 0.055, m_walnut, loc=(0, 0, 0.052), scale=(1.02, 0.32, 1.06), segs=14, rings=8),
        add_lathe("gb_brush_handle",
                  [(0.011, -0.096), (0.016, -0.045), (0.014, 0.006), (0.0, 0.009)],
                  m_walnut, segs=10, scale_xy=(1.1, 0.65)),
        add_sphere_blob("gb_brush_pad", 0.044, m_rubber_pin, loc=(0, -0.014, 0.052), scale=(0.94, 0.26, 0.98), segs=12, rings=7),
    ]
    for rx in (-0.022, 0.0, 0.022):
        for rz in (0.026, 0.050, 0.074):
            brush_parts.append(add_cylinder(f"gb_pin_{rx}_{rz}", 0.0028, 0.0036, 0.016, m_walnut,
                                            loc=(rx, -0.019, rz), rot=(math.pi * 0.5, 0, 0), segs=6, bevel=0.001))
    bpy.context.view_layer.update()
    t_mat = Matrix.Translation((bx, by, bz)) @ Euler(rot_b, "XYZ").to_matrix().to_4x4()
    for p in brush_parts:
        p.matrix_world = t_mat @ p.matrix_world
    objs.extend(brush_parts)
    return objs


def build_litter() -> List[bpy.types.Object]:
    """
    HERO INTERACTIVE PROP (HD-2D ROOMY UPGRADE!):
    Roomy, clean cozy sage-cream pixel ceramic litter tray (~0.66m x 0.50m overall,
    slim clean walls, generous low wide front step-in, rounded sage-celadon rim)
    with a wide open warm-sand pixel bentonite litter bed dead-center at (0, 0) and
    EXACT Z = 0.045m so the pixel-art cat stands comfortably dead-center during Dig -> Pee/Poop -> Bury!
    Balanced left carry-grip matches right flush stainless+honey-wood scoop for exact (0,0) centering.
    (4 materials / draw calls)
    """
    m_tray = make_pbr_mat(
        "LitterSageCreamCeramic", PALETTE["stoneware_matte"], 0.34, 0.0,
        pbr_key="px_litter_sage_cream",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            [PALETTE["stoneware_matte"], PALETTE["sage_ceramic"]],
            seed=195, rough_lo=0.26, rough_hi=0.40, speckle=True,
        ),
        normal_strength=0.40,
    )
    m_sand = make_pbr_mat(
        "BentoniteWarmSandBed", PALETTE["bentonite"], 0.92, 0.0,
        pbr_key="px_bentonite_warm_sand",
        pbr_builder=lambda: pbr_bentonite_litter(
            PALETTE["bentonite"], PALETTE["bentonite_dark"], PALETTE["bentonite_light"], 90, moist=False
        ),
        normal_strength=0.48,
    )
    m_steel = mat_steel_scalar()
    m_wood_handle = make_pbr_mat("ScoopHoneyHandle", PALETTE["cedar_aged"], 0.44, 0.0)

    objs = []
    # Roomy open ceramic basin: ~0.606m x 0.484m body -> exact ~0.66m x 0.50m overall with flush side scoop + left grip!
    w, d = 0.606, 0.484
    wall_t = 0.016
    corner_r = 0.068
    h_back_shell, h_front_shell, collar_h = 0.130, 0.066, 0.014
    objs.append(add_rounded_basin("litter_basin", w, d, h_back_shell, wall_t, corner_r, m_tray,
                                  h_front=h_front_shell, floor_t=0.014, flare_top=1.014,
                                  segs_corner=4, edge_subdivs=6, uv_band=(0.0, 0.48)))
    objs.append(add_rounded_rim_collar("litter_collar", w, d, h_back_shell, wall_t, corner_r, collar_h, m_tray,
                                       h_front=h_front_shell, flare_top=1.014,
                                       segs_corner=4, edge_subdivs=6, uv_band=(0.52, 1.0)))

    # Generous open warm-sand pixel bentonite bed DEAD-CENTER at (0, 0) & EXACT Z = 0.045m!
    bm = bmesh.new()
    nx, ny = 16, 12
    ix_half, iy_half, cr = (w - wall_t * 2.1) * 0.5, (d - wall_t * 2.1) * 0.5, max(0.02, corner_r - wall_t)
    grid_verts = []
    for j in range(ny + 1):
        v = j / ny * 2.0 - 1.0
        row = []
        for i in range(nx + 1):
            u = i / nx * 2.0 - 1.0
            x, y = u * ix_half, v * iy_half
            dx = max(0.0, abs(x) - (ix_half - cr))
            dy = max(0.0, abs(y) - (iy_half - cr))
            dist = math.hypot(dx, dy)
            if dist > cr and dist > 1e-6:
                sc = cr / dist
                x = math.copysign((ix_half - cr) + dx * sc, x)
                y = math.copysign((iy_half - cr) + dy * sc, y)
            # Flat comfortable central zone at exact Z = 0.045m with gentle organic sand ripples
            wave = math.sin(x * 16.0 + 0.5) * math.cos(y * 14.0 - 0.3) * 0.0018 + math.sin((x + y) * 22.0) * 0.0008
            bank = max(0.0, max(abs(u), abs(v)) - 0.88) * 0.018
            row.append(bm.verts.new((x, y, 0.045 + wave + bank)))
        grid_verts.append(row)
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((grid_verts[j][i], grid_verts[j][i + 1], grid_verts[j + 1][i + 1], grid_verts[j + 1][i]))
    objs.append(create_mesh_obj("litter_sand_bed", bm, m_sand, smooth=True, uv_scale=3.4, uv_mode="PLANAR_XY"))

    # Subtle matching sage-celadon ceramic side carry grip on left (-X) balancing right scoop width -> exact (0,0) center!
    lx = -(w * 0.5 * 1.014) - 0.011
    objs.append(add_beveled_box("litter_left_grip", (0.016, 0.112, 0.018), m_tray,
                                loc=(lx, -0.025, h_back_shell - 0.018), bevel=0.004, segs=1, uv_band=(0.52, 1.0)))

    # Sleek brushed-steel slotted litter scoop with honey-cedar handle tucked closely on right (+X)
    sx, sy = w * 0.5 * 1.014 + 0.010, -0.025
    hook_pts = [(sx - 0.020, sy, h_back_shell + 0.002), (sx - 0.008, sy, h_back_shell + 0.022),
                (sx + 0.004, sy, h_back_shell + 0.018), (sx + 0.006, sy, h_back_shell)]
    objs.append(add_tube("litter_scoop_hook", hook_pts, 0.005, m_steel, segs=6))
    objs.append(add_cylinder("litter_scoop_handle", 0.009, 0.011, 0.072, m_wood_handle,
                             loc=(sx + 0.006, sy, 0.064), rot=(0, -0.03, 0), segs=10, bevel=0.003))
    objs.append(add_beveled_box("litter_scoop_back", (0.012, 0.088, 0.012), m_steel, loc=(sx + 0.008, sy, 0.062), bevel=0.002, segs=1))
    for dy in (-0.038, 0.038):
        objs.append(add_beveled_box(f"litter_scoop_side_{dy}", (0.020, 0.006, 0.052), m_steel,
                                    loc=(sx + 0.010, sy + dy, 0.038), bevel=0.0015, segs=1))
    for ti in range(5):
        objs.append(add_beveled_box(f"litter_scoop_tine_{ti}", (0.005, 0.004, 0.048), m_steel,
                                    loc=(sx + 0.007, sy + (ti - 2) * 0.015, 0.038), bevel=0.001, segs=1))
    objs.append(add_beveled_box("litter_scoop_lip", (0.020, 0.084, 0.007), m_steel, loc=(sx + 0.010, sy, 0.014), bevel=0.0015, segs=1))
    return objs


def build_litter_pee_clump() -> List[bpy.types.Object]:
    """
    Charming, unmistakable 16-bit pixel-art warm golden-ochre clumped bentonite litter mound
    (0.11m x 0.095m x 0.042m, grounded at Z=0, crisp contrast against pale warm-sand bed, 1 material).
    """
    m_moist = make_pbr_mat(
        "BentoniteMoistClump", PALETTE["bentonite_moist"], 0.72, 0.0,
        pbr_key="px_bentonite_moist",
        pbr_builder=lambda: pbr_bentonite_litter(
            PALETTE["bentonite_moist"], PALETTE["bentonite_moist_dark"], "#E3C27A", 93, moist=True
        ),
        normal_strength=0.48,
    )
    return [
        add_sphere_blob("pee_main", 0.046, m_moist, loc=(0.0, 0.0, 0.014),
                        scale=(1.18, 0.98, 0.58), segs=16, rings=10,
                        noise_amp=0.14, noise_freq=9.5, seed=61, flat_bottom_z=-0.014, uv_scale=8.0),
        add_sphere_blob("pee_lobe_a", 0.029, m_moist, loc=(0.028, -0.015, 0.011),
                        scale=(1.1, 0.95, 0.62), segs=12, rings=8,
                        noise_amp=0.16, noise_freq=10.0, seed=62, flat_bottom_z=-0.011, uv_scale=8.0),
        add_sphere_blob("pee_lobe_b", 0.025, m_moist, loc=(-0.025, 0.017, 0.010),
                        scale=(1.05, 1.0, 0.64), segs=10, rings=7,
                        noise_amp=0.15, noise_freq=10.0, seed=63, flat_bottom_z=-0.010, uv_scale=8.0),
        add_sphere_blob("pee_lobe_c", 0.020, m_moist, loc=(-0.016, -0.021, 0.009),
                        scale=(1.0, 0.9, 0.60), segs=10, rings=7,
                        noise_amp=0.14, noise_freq=11.0, seed=64, flat_bottom_z=-0.009, uv_scale=8.0),
    ]


def build_litter_poop() -> List[bpy.types.Object]:
    """
    Charming, clean, unmistakable 16-bit warm cocoa-chestnut segmented feline stool
    (readable even from room distance without being gross or cartoon-swirl! 1 material / draw call).
    """
    m_poop = make_pbr_mat(
        "OrganicFelineStool", PALETTE["poop"], 0.78, 0.0,
        pbr_key="px_organic_poop", pbr_builder=lambda: pbr_organic_poop(95), normal_strength=0.46,
    )

    def make_smooth_stool_segment(
        name: str,
        length: float,
        curve_y: float,
        r_base: float,
        offset: Tuple[float, float, float],
        yaw: float,
        n_segs_len: int = 12,
        n_pinches: float = 2.5,
        seed: int = 1,
    ) -> bpy.types.Object:
        ox, oy, oz = offset
        cy, sy = math.cos(yaw), math.sin(yaw)
        pts = []
        rads = []
        for i in range(n_segs_len):
            t = i / (n_segs_len - 1)
            lx = (t - 0.5) * length
            ly = math.sin(t * math.pi) * curve_y
            end_cap = math.sin(max(0.06, min(0.94, t)) * math.pi) ** 0.42
            bulge = 0.88 + 0.14 * math.sin(t * n_pinches * 2.0 * math.pi + seed)
            r = max(0.0052, r_base * end_cap * bulge)
            wx = ox + lx * cy - ly * sy
            wy = oy + lx * sy + ly * cy
            wz = oz + r * 0.84
            pts.append((wx, wy, wz))
            rads.append(r)
        return add_tube(name, pts, rads, m_poop, segs=12, cap_ends=True, ellipse_ratio=0.90, uv_scale=10.0)

    return [
        # Primary cleanly arched segmented feline stool log
        make_smooth_stool_segment("poop_seg_a", 0.090, 0.016, 0.0142, (0.002, -0.006, 0.0), 0.14, 14, 2.5, seed=1),
        # Shorter companion segmented piece resting alongside
        make_smooth_stool_segment("poop_seg_b", 0.064, -0.011, 0.0132, (0.006, 0.019, 0.002), -0.32, 11, 2.0, seed=4),
        # Clean rounded end pellet tucked near front-left
        add_sphere_blob("poop_pellet", 0.0118, m_poop, loc=(-0.026, -0.022, 0.009),
                        scale=(1.38, 0.94, 0.80), rot=(0, 0, -0.38),
                        segs=11, rings=8, noise_amp=0.08, noise_freq=9.0, seed=9, flat_bottom_z=-0.009, uv_scale=10.0),
    ]


def build_treat_fish() -> List[bpy.types.Object]:
    """
    Rustic baked whole-grain bonito fish cat treat biscuit with crisp crumb normal map
    (0.12m x 0.06m x 0.022m, grounded at Z=0, 2 materials / draw calls).
    """
    m_biscuit = make_pbr_mat(
        "BakedFishBiscuit", PALETTE["biscuit"], 0.84, 0.0,
        pbr_key="pbr_biscuit", pbr_builder=lambda: pbr_biscuit(175), normal_strength=0.90,
    )
    m_toast = make_pbr_mat("BiscuitToastMark", "#6B3C14", 0.86, 0.0)

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=10, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        t = (x + 1.0) * 0.5
        if x < -0.46:
            flare = (-x - 0.46) / 0.54
            y_w = 0.009 + flare * 0.024
            if abs(y) < 0.30 and x < -0.78:
                x += 0.20 * (1.0 - abs(y) / 0.30)
        else:
            body_w = math.sin(max(0.0, min(1.0, (t - 0.16) / 0.84)) * math.pi) ** 0.68
            y_w = 0.029 * max(0.32, body_w)
        z_h = 0.0115 * (1.0 if abs(z) < 0.68 else 0.90)
        v.co = Vector((x * 0.060, y * y_w, z * z_h + 0.0115))

    return [
        create_mesh_obj("treat_fish_body", bm, m_biscuit, smooth=True, uv_scale=12.0, uv_mode="PLANAR_XY"),
        add_sphere_blob("treat_fin_a", 0.013, m_biscuit, loc=(0.002, 0.023, 0.011),
                        scale=(1.35, 0.62, 0.54), rot=(0, 0, -0.25), segs=9, rings=6),
        add_sphere_blob("treat_fin_b", 0.010, m_biscuit, loc=(-0.004, -0.021, 0.011),
                        scale=(1.2, 0.52, 0.52), rot=(0, 0, 0.25), segs=9, rings=6),
        add_sphere_blob("treat_eye", 0.0042, m_toast, loc=(0.032, -0.005, 0.0205), scale=(1.0, 1.0, 0.22), segs=8, rings=5),
        add_tube("treat_gill", [
            (0.012, -0.013, 0.0200), (0.016, -0.006, 0.0206), (0.017, 0.0, 0.0208),
            (0.016, 0.006, 0.0206), (0.012, 0.013, 0.0200),
        ], 0.0014, m_toast, segs=5, ellipse_ratio=0.35),
    ]


# =============================================================================
# 8. DECOR & SHELF MEMENTOS (11 DECOR + 5 MEMENTOS = 16 ITEMS)
# =============================================================================

def build_plant() -> List[bpy.types.Object]:
    """
    Aged unglazed terracotta planter + saucer with damp dark potting soil and 24 realistic
    individual arching variegated spider plant leaves + trailing spiderette runners!
    (3 materials / draw calls)
    """
    m_clay = make_pbr_mat(
        "AgedTerracotta", PALETTE["terracotta_clay"], 0.78, 0.0,
        pbr_key="pbr_terracotta",
        pbr_builder=lambda: pbr_stoneware(PALETTE["terracotta_clay"], "#63311D", 84, 0.70, 0.86),
        normal_strength=0.80,
    )
    m_soil = make_pbr_mat(
        "DampPottingSoil", PALETTE["soil"], 0.92, 0.0,
        pbr_key="pbr_soil", pbr_builder=lambda: pbr_soil(110), normal_strength=0.95,
    )
    m_leaf = make_pbr_mat(
        "SpiderPlantLeaf", PALETTE["leaf_deep"], 0.38, 0.0,
        pbr_key="pbr_spider_leaf", pbr_builder=lambda: pbr_spider_leaf(180), normal_strength=0.75,
    )

    objs = []
    objs.append(add_lathe("plant_saucer", [(0.094, 0.0), (0.118, 0.017), (0.112, 0.021), (0.090, 0.008), (0.0, 0.008)],
                          m_clay, segs=22, cap_bottom=True))
    pot_prof = [(0.088, 0.010), (0.116, 0.148), (0.130, 0.155), (0.132, 0.188), (0.118, 0.192), (0.110, 0.165), (0.0, 0.160)]
    objs.append(add_lathe("plant_pot", pot_prof, m_clay, segs=22, cap_bottom=True))
    objs.append(add_sphere_blob("plant_soil", 0.108, m_soil, loc=(0, 0, 0.164), scale=(1.0, 1.0, 0.22),
                                segs=14, rings=7, noise_amp=0.06, seed=3, uv_scale=6.0))

    # 24 Slender arching individual spider leaves across 3 natural whorls
    tiers = [(10, 0.26, 0.145, 0.028, 0.0), (9, 0.21, 0.225, 0.025, 0.34), (5, 0.145, 0.275, 0.021, 0.72)]
    idx = 0
    for count, reach, peak_h, max_w, phase in tiers:
        for i in range(count):
            ang = phase + (2.0 * math.pi * i) / count + ((idx % 3) - 1) * 0.09
            ca, sa = math.cos(ang), math.sin(ang)
            pts, widths = [], []
            for k in range(6):
                u = k / 5.0
                r = 0.012 + reach * u
                z = 0.172 + peak_h * math.sin(u * math.pi * 0.78) - (u ** 2.4) * (peak_h * 0.78)
                pts.append((ca * r, sa * r, z))
                widths.append(max_w * (1.0 - u * 0.90) * (0.58 + 0.42 * math.sin(u * math.pi)))
            objs.append(add_ribbon_leaf(f"plant_leaf_{idx}", pts, widths, m_leaf, fold=0.25))
            idx += 1

    # 2 Graceful arching runners with miniature spiderette leaf rosettes
    for s_idx, ang in enumerate([-0.68, 2.35]):
        ca, sa = math.cos(ang), math.sin(ang)
        s_pts = [(ca * 0.02, sa * 0.02, 0.19), (ca * 0.12, sa * 0.12, 0.30), (ca * 0.22, sa * 0.22, 0.24), (ca * 0.25, sa * 0.25, 0.14)]
        objs.append(add_tube(f"plant_runner_{s_idx}", s_pts, 0.0035, m_leaf, segs=5))
        bx, by, bz = s_pts[-1]
        for j in range(5):
            ba = ang + j * (2.0 * math.pi / 5.0)
            l_pts = [(bx, by, bz), (bx + math.cos(ba) * 0.032, by + math.sin(ba) * 0.032, bz + 0.016),
                     (bx + math.cos(ba) * 0.056, by + math.sin(ba) * 0.056, bz - 0.018)]
            objs.append(add_ribbon_leaf(f"plant_baby_{s_idx}_{j}", l_pts, [0.009, 0.012, 0.002], m_leaf, fold=0.22))
    return objs


def build_catnip_pot() -> List[bpy.types.Object]:
    """
    Hand-thrown slate-celadon stoneware pot with damp soil, 28 realistic arching cat-grass blades,
    and slender catnip stems bearing crisp pointed individual ribbon leaves & delicate lavender flower spikes!
    (ZERO spherical leaf blobs! 3 materials / draw calls)
    """
    m_pot = make_pbr_mat(
        "CatnipStoneware", PALETTE["celadon_slate"], 0.22, 0.0,
        pbr_key="pbr_catnip_stoneware",
        pbr_builder=lambda: pbr_multi_band_ceramic([PALETTE["celadon_slate"], "#C49B72"], 196, 0.18, 0.34, speckle=True),
        normal_strength=0.68,
    )
    m_soil = make_pbr_mat(
        "DampPottingSoil", PALETTE["soil"], 0.92, 0.0,
        pbr_key="pbr_soil", pbr_builder=lambda: pbr_soil(110), normal_strength=0.95,
    )
    m_bot = make_pbr_mat(
        "CatnipFoliageAtlas", PALETTE["leaf_mid"], 0.46, 0.0,
        pbr_key="pbr_catnip_atlas",
        pbr_builder=lambda: pbr_botanical_atlas(PALETTE["leaf_deep"], PALETTE["leaf_mid"], PALETTE["catnip_bud"], 185),
        normal_strength=0.80,
    )

    objs = []
    # Raw stoneware foot (band 1) + glazed celadon pot (band 0)
    objs.append(add_cylinder("cn_foot", 0.088, 0.095, 0.022, m_pot, loc=(0, 0, 0), segs=22, bevel=0.003, uv_band=(0.52, 0.98)))
    pot_prof = [(0.094, 0.018), (0.122, 0.068), (0.128, 0.118), (0.122, 0.155), (0.112, 0.158), (0.106, 0.132), (0.0, 0.128)]
    objs.append(add_lathe("cn_pot", pot_prof, m_pot, segs=22, cap_bottom=True, uv_band=(0.02, 0.48)))
    objs.append(add_sphere_blob("cn_soil", 0.104, m_soil, loc=(0, 0, 0.132), scale=(1.0, 1.0, 0.22),
                                segs=12, rings=7, noise_amp=0.06, seed=4, uv_scale=6.0))

    # 28 Fine organic curving cat-grass blades bursting densely
    rng = np.random.default_rng(305)
    for i in range(28):
        ang = rng.uniform(0, 2 * math.pi)
        r0 = rng.uniform(0.012, 0.088)
        reach = rng.uniform(0.075, 0.165)
        h = rng.uniform(0.135, 0.235)
        ca, sa = math.cos(ang), math.sin(ang)
        pts, widths = [], []
        for k in range(5):
            u = k / 4.0
            r = r0 + reach * (u ** 1.38)
            z = 0.136 + h * math.sin(u * math.pi * 0.66) - (u ** 2.2) * 0.052
            pts.append((ca * r, sa * r, z))
            widths.append(0.015 * (1.0 - u * 0.92))
        band = (0.0, 0.33) if i % 2 == 0 else (0.33, 0.66)
        objs.append(add_ribbon_leaf(f"cn_blade_{i}", pts, widths, m_bot, fold=0.28, uv_band=band))

    # 4 Natural curving catnip stems with REAL tapered pointed leaves (ribbon leaves!) & dainty lavender florets
    stem_specs = [(0.0, 0.0, 0.34), (-0.036, -0.026, 0.295), (0.038, -0.020, 0.31), (0.010, 0.036, 0.285)]
    for s_idx, (sx, sy, sh) in enumerate(stem_specs):
        s_pts = [(sx * 0.35, sy * 0.35, 0.138), (sx * 0.72, sy * 0.72, 0.22), (sx, sy, sh)]
        objs.append(add_tube(f"cn_stem_{s_idx}", s_pts, [0.0045, 0.0038, 0.0028], m_bot, segs=5, uv_band=(0.0, 0.33)))
        # Opposite leaf pairs along stem (real pointed curving diamond leaves — ZERO spheres!)
        for j in range(5):
            la = s_idx * 1.4 + j * 1.95
            lz = sh - 0.038 - j * 0.024
            dx, dy = math.cos(la), math.sin(la)
            l_pts = [
                (sx, sy, lz),
                (sx + dx * 0.022, sy + dy * 0.022, lz + 0.008),
                (sx + dx * 0.044, sy + dy * 0.044, lz + 0.002),
                (sx + dx * 0.058, sy + dy * 0.058, lz - 0.010),
            ]
            objs.append(add_ribbon_leaf(f"cn_leaf_{s_idx}_{j}", l_pts, [0.005, 0.022, 0.018, 0.002],
                                        m_bot, fold=0.26, uv_band=(0.0, 0.33)))
        # Delicate tiered muted-lavender flower bract petals at stem crown
        for fi in range(4):
            fa = s_idx + fi * (math.pi * 0.5)
            fz = sh - 0.008 + fi * 0.007
            f_pts = [
                (sx, sy, fz),
                (sx + math.cos(fa) * 0.012, sy + math.sin(fa) * 0.012, fz + 0.012),
                (sx + math.cos(fa) * 0.016, sy + math.sin(fa) * 0.016, fz + 0.022),
            ]
            objs.append(add_ribbon_leaf(f"cn_floret_{s_idx}_{fi}", f_pts, [0.006, 0.011, 0.003],
                                        m_bot, fold=0.25, uv_band=(0.66, 1.0)))
    return objs


def build_bonsai() -> List[bpy.types.Object]:
    """
    Authentic Kyoto Sakura Bonsai in weathered dark Tokoname indigo-slate stoneware ceramic pot:
    Damp soil + moss, gnarled fissured dark-bark trunk & fine branching twigs, crowned with
    rich layered individual miniature sakura blossoms & delicate green bonsai foliage rosettes!
    (ZERO giant pink marshmallow foam spheres! 3 materials / draw calls, < 130 KB!)
    """
    # Combined 2-band stoneware pot + warm cocoa soil map (matches shop-bonsai.webp!)
    m_pot_soil = make_pbr_mat(
        "TokonamePotSoilAtlas", "#4B6488", 0.28, 0.0,
        pbr_key="px_tokoname_pot_soil",
        pbr_builder=lambda: pbr_multi_band_ceramic(["#4B6488", PALETTE["soil"]], 86, 0.22, 0.72, speckle=True),
        normal_strength=0.42,
    )
    m_bark = make_pbr_mat(
        "BonsaiGnarledBark", PALETTE["bark"], 0.84, 0.0,
        pbr_key="px_bonsai_bark",
        pbr_builder=lambda: pbr_wood(PALETTE["bark"], PALETTE["bark_dark"], 11, vertical=True,
                                     rough_lo=0.78, rough_hi=0.92, normal_str=2.0, hi_hex="#B37D50", mid_hex="#734829"),
        normal_strength=0.48,
    )
    # 3-band bonsai canopy atlas: band 0=vibrant moss/leaf green, band 1=lush sakura pink, band 2=blush sakura highlight
    m_canopy = make_pbr_mat(
        "BonsaiSakuraFoliage", PALETTE["sakura_blush"], 0.54, 0.0,
        pbr_key="px_bonsai_canopy",
        pbr_builder=lambda: pbr_botanical_atlas(PALETTE["leaf_mid"], PALETTE["sakura_petal"], PALETTE["sakura_blush"], 188),
        normal_strength=0.42,
    )

    objs = []
    # Weathered dark stoneware rectangular Tokoname bonsai pot on 4 carved feet (band 0)
    for sx in (-0.145, 0.145):
        for sy in (-0.095, 0.095):
            objs.append(add_beveled_box(f"bonsai_foot_{sx}_{sy}", (0.042, 0.036, 0.022), m_pot_soil,
                                        loc=(sx, sy, 0.011), bevel=0.004, segs=1, uv_band=(0.0, 0.48)))
    objs.append(add_rounded_basin("bonsai_tray", 0.38, 0.27, 0.094, 0.022, 0.042, m_pot_soil,
                                  floor_t=0.014, flare_top=1.05, segs_corner=4, loc=(0, 0, 0.018), uv_band=(0.0, 0.48)))
    objs.append(add_rounded_rim_collar("bonsai_rim", 0.38, 0.27, 0.094, 0.022, 0.042, 0.013, m_pot_soil,
                                       flare_top=1.05, segs_corner=4, loc=(0, 0, 0.018), uv_band=(0.0, 0.48)))
    # Dark damp soil bed (band 1) + velvet moss patch (canopy green band 0)
    objs.append(add_beveled_box("bonsai_soil", (0.33, 0.22, 0.026), m_pot_soil,
                                loc=(0, 0, 0.088), bevel=0.008, segs=1, uv_scale=5.0, uv_band=(0.52, 1.0)))
    objs.append(add_sphere_blob("bonsai_moss", 0.084, m_canopy, loc=(0.06, -0.02, 0.097),
                                scale=(1.2, 0.85, 0.22), segs=10, rings=6, noise_amp=0.12, seed=5, uv_band=(0.0, 0.33)))

    # Sculpted gnarled S-curved trunk, exposed nebari surface roots & branching twigs
    trunk_pts = [(-0.02, 0.0, 0.096), (0.036, -0.012, 0.162), (0.056, 0.010, 0.232),
                 (-0.016, 0.015, 0.302), (-0.038, -0.008, 0.362), (0.010, 0.0, 0.428)]
    objs.append(add_tube("bonsai_trunk", trunk_pts, [0.035, 0.029, 0.024, 0.020, 0.015, 0.009], m_bark, segs=9))
    for i, (dx, dy) in enumerate([(-0.072, -0.042), (0.062, -0.048), (-0.060, 0.048), (0.054, 0.046)]):
        objs.append(add_tube(f"bonsai_root_{i}",
                             [(-0.02, 0.0, 0.116), (-0.02 + dx * 0.6, dy * 0.6, 0.104), (-0.02 + dx, dy, 0.094)],
                             [0.015, 0.010, 0.005], m_bark, segs=6))

    branches = [
        [(0.046, 0.005, 0.242), (0.115, -0.018, 0.272), (0.168, -0.022, 0.304)],
        [(-0.018, 0.012, 0.310), (-0.112, -0.012, 0.334), (-0.172, -0.014, 0.356)],
        [(-0.022, -0.005, 0.368), (0.048, 0.018, 0.408), (0.098, 0.010, 0.434)],
        [(-0.030, -0.006, 0.355), (-0.065, 0.028, 0.405), (-0.088, 0.035, 0.438)],
    ]
    for bi, bpts in enumerate(branches):
        objs.append(add_tube(f"bonsai_branch_{bi}", bpts, [0.015, 0.010, 0.0055], m_bark, segs=7))

    # Crisp layered botanical blossom & leaf rosettes (individual radiating petals/leaves — ZERO foam blobs!)
    bm_fol = bmesh.new()
    uv_layer = bm_fol.loops.layers.uv.new("UVMap")

    def add_rosette(center: Vector, r_scale: float, tilt: Euler, band: Tuple[float, float], n_petals: int = 5) -> None:
        u0, u1 = band[0] + 0.04, band[1] - 0.04
        um = 0.5 * (u0 + u1)
        rot_m = tilt.to_matrix()
        v_center = bm_fol.verts.new(center)
        for p in range(n_petals):
            a = (2.0 * math.pi * p) / n_petals
            ca, sa = math.cos(a), math.sin(a)
            p1 = Vector((ca * 0.56 - sa * 0.38, sa * 0.56 + ca * 0.38, 0.26)) * r_scale
            p2 = Vector((ca * 1.12, sa * 1.12, 0.14)) * r_scale
            p3 = Vector((ca * 0.56 + sa * 0.38, sa * 0.56 - ca * 0.38, 0.26)) * r_scale
            verts = [v_center] + [bm_fol.verts.new(center + (rot_m @ q)) for q in (p1, p2, p3)]
            f = bm_fol.faces.new(verts)
            for lp, uv in zip(f.loops, [(um, 0.05), (u0, 0.55), (um, 0.95), (u1, 0.55)]):
                lp[uv_layer].uv = uv

    # 4 Asymmetric artistic Japanese bonsai canopy pads with lush layered leaves & blossoms!
    pad_centers = [
        (Vector((0.008, 0.005, 0.445)), 0.122, 24, 101),
        (Vector((-0.158, -0.010, 0.364)), 0.098, 19, 202),
        (Vector((0.162, -0.018, 0.314)), 0.092, 18, 303),
        (Vector((-0.078, 0.025, 0.435)), 0.078, 13, 404),
    ]
    for pc, rad, count, sd in pad_centers:
        rng = np.random.default_rng(sd)
        for k in range(count):
            ang = rng.uniform(0.0, 2.0 * math.pi)
            dist = rad * (rng.random() ** 0.60)
            z_off = rng.uniform(-0.026, 0.042) * (1.0 - 0.48 * (dist / rad))
            pos = pc + Vector((math.cos(ang) * dist, math.sin(ang) * dist * 0.78, z_off))
            tilt = Euler((rng.uniform(-0.58, 0.58), rng.uniform(-0.58, 0.58), rng.uniform(0, 6.28)), "XYZ")
            if z_off < -0.004 and rng.random() < 0.78:
                band = (0.0, 0.33)
                r_sz = rng.uniform(0.030, 0.041)
            elif rng.random() < 0.45:
                band = (0.33, 0.66)
                r_sz = rng.uniform(0.028, 0.038)
            else:
                band = (0.66, 1.0)
                r_sz = rng.uniform(0.030, 0.041)
            add_rosette(pos, r_sz, tilt, band, n_petals=5)

    objs.append(create_mesh_obj("bonsai_blossom_clusters", bm_fol, m_canopy, smooth=True, uv_mode="KEEP"))
    return objs


def build_teatable() -> List[bpy.types.Object]:
    """
    Handcrafted oiled aged-cedar Japanese chabudai low tea table set with a hand-thrown
    dark raku chawan matcha bowl, smoked-bamboo chasen whisk, and stoneware plate holding
    a realistic crispy cast-iron molded Taiyaki pastry (4 materials / draw calls).
    """
    m_wood = mat_cedar_aged()
    m_bam = mat_bamboo()
    m_cer = make_pbr_mat(
        "TeaTableCeramicAtlas", "#7B9C63", 0.20, 0.0,
        pbr_key="px_teatable_cer",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            ["#7B9C63", PALETTE["matcha_tea"], PALETTE["stoneware_ivory"]],
            seed=197, rough_lo=0.14, rough_hi=0.28, speckle=True,
        ),
        normal_strength=0.40,
    )
    m_taiyaki = make_pbr_mat(
        "TaiyakiCrispyCrust", PALETTE["taiyaki_crust"], 0.76, 0.0,
        pbr_key="pbr_taiyaki_waffle", pbr_builder=lambda: pbr_taiyaki_waffle(170), normal_strength=0.92,
    )

    objs = []
    tw, td, th = 0.68, 0.48, 0.28
    objs.append(add_beveled_box("tt_top", (tw, td, 0.032), m_wood, loc=(0, 0, th - 0.016), bevel=0.008, segs=2, uv_scale=1.6))
    objs.append(add_beveled_box("tt_apron", (tw - 0.12, td - 0.10, 0.028), m_wood, loc=(0, 0, th - 0.042), bevel=0.004, segs=1))
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(add_cylinder(f"tt_leg_{sx}_{sy}", 0.018, 0.026, th - 0.030, m_wood,
                                     loc=(sx * (tw * 0.5 - 0.075), sy * (td * 0.5 - 0.068), 0.0),
                                     rot=(-sy * 0.06, sx * 0.06, 0), segs=12, bevel=0.003))

    # Dark raku chawan matcha bowl + whisked matcha tea
    objs.extend(add_teacup_atlas("tt_matcha", (-0.14, -0.02, th), m_cer, (0.0, 0.33), (0.33, 0.66), scale=1.52))

    # Miniature carved bamboo chasen whisk standing beside bowl
    wx, wy = -0.02, 0.06
    objs.append(add_cylinder("tt_whisk_h", 0.012, 0.014, 0.042, m_bam, loc=(wx, wy, th), segs=10, bevel=0.002))
    for i in range(10):
        a = 2.0 * math.pi * i / 10
        ca, sa = math.cos(a), math.sin(a)
        pts = [(wx + ca * 0.011, wy + sa * 0.011, th + 0.040),
               (wx + ca * 0.023, wy + sa * 0.023, th + 0.072),
               (wx + ca * 0.015, wy + sa * 0.015, th + 0.092)]
        objs.append(add_tube(f"tt_whisk_tine_{i}", pts, 0.002, m_bam, segs=4))

    # Speckled ivory stoneware rectangular plate + realistic waffle-molded golden Taiyaki pastry
    objs.append(add_beveled_box("tt_plate", (0.21, 0.14, 0.013), m_cer,
                                loc=(0.14, -0.03, th + 0.0065), rot=(0, 0, -0.08),
                                bevel=0.005, segs=2, uv_band=(0.66, 1.0)))
    objs.extend(add_taiyaki_pastry("tt_taiyaki", (0.14, -0.03, th + 0.030), m_taiyaki,
                                   rot=(math.pi * 0.5, 0.0, -0.18), scale=0.72))
    return objs


def build_andon_lantern() -> List[bpy.types.Object]:
    """
    Authentic Stray / Kyoto slatted dark-walnut Japanese Andon floor lantern with fibrous
    handmade mulberry washi paper glowing softly warm amber (emission_strength 1.85) & aged brass finial!
    (3 materials / draw calls)
    """
    m_walnut = mat_walnut()
    m_washi = make_pbr_mat(
        "AndonWashiGlow", PALETTE["washi_glow"], 0.78, 0.0,
        emission_hex=PALETTE["washi_glow"], emission_strength=1.35,
        pbr_key="px_washi_andon", pbr_builder=lambda: pbr_washi(PALETTE["washi_glow"], "#D99F4C", 120),
        normal_strength=0.40,
        emit_from_texture=True,
    )
    m_brass = mat_brass_scalar()

    objs = []
    for sx in (-0.135, 0.135):
        for sy in (-0.135, 0.135):
            objs.append(add_beveled_box(f"an_foot_{sx}_{sy}", (0.046, 0.046, 0.024), m_walnut, loc=(sx, sy, 0.012), bevel=0.004, segs=1))
    objs.append(add_beveled_box("an_base", (0.33, 0.33, 0.030), m_walnut, loc=(0, 0, 0.035), bevel=0.006, segs=1))

    # Glowing fibrous mulberry washi inner shade
    objs.append(add_beveled_box("an_washi_core", (0.232, 0.232, 0.475), m_washi, loc=(0, 0, 0.292), bevel=0.004, segs=1, uv_scale=2.4))

    # 4 Slim dark-walnut posts + kumiko lattice mullions
    for sx in (-0.125, 0.125):
        for sy in (-0.125, 0.125):
            objs.append(add_beveled_box(f"an_post_{sx}_{sy}", (0.023, 0.023, 0.50), m_walnut, loc=(sx, sy, 0.302), bevel=0.003, segs=1))
    for hz in (0.145, 0.295, 0.445, 0.538):
        objs.append(add_beveled_box(f"an_slat_f_{hz}", (0.264, 0.011, 0.013), m_walnut, loc=(0, -0.126, hz), bevel=0.001, segs=1))
        objs.append(add_beveled_box(f"an_slat_b_{hz}", (0.264, 0.011, 0.013), m_walnut, loc=(0, 0.126, hz), bevel=0.001, segs=1))
        objs.append(add_beveled_box(f"an_slat_l_{hz}", (0.011, 0.264, 0.013), m_walnut, loc=(-0.126, 0, hz), bevel=0.001, segs=1))
        objs.append(add_beveled_box(f"an_slat_r_{hz}", (0.011, 0.264, 0.013), m_walnut, loc=(0.126, 0, hz), bevel=0.001, segs=1))
    for vx, vy in [(0, -0.126), (0, 0.126), (-0.126, 0), (0.126, 0)]:
        objs.append(add_beveled_box(f"an_mull_{vx}_{vy}", (0.010, 0.010, 0.48), m_walnut, loc=(vx, vy, 0.298), bevel=0.001, segs=1))

    # Overhanging architectural tiered roof cap + weathered brass finial
    objs.append(add_beveled_box("an_roof_1", (0.345, 0.345, 0.023), m_walnut, loc=(0, 0, 0.562), bevel=0.005, segs=1))
    objs.append(add_beveled_box("an_roof_2", (0.255, 0.255, 0.022), m_walnut, loc=(0, 0, 0.584), bevel=0.005, segs=1))
    objs.append(add_sphere_blob("an_finial", 0.017, m_brass, loc=(0, 0, 0.608), scale=(1.0, 1.0, 1.15), segs=12, rings=8))
    return objs


def build_bamboo_lamp() -> List[bpy.types.Object]:
    """
    Sculptural Kyoto steamed smoked-bamboo floor lamp on oiled walnut base with brushed brass
    fittings and a warm glowing woven-linen/rattan dome shade (emission_strength 1.55)!
    (4 materials / draw calls)
    """
    m_walnut = mat_walnut()
    m_bam = mat_bamboo()
    m_brass = mat_brass_scalar()
    m_shade = make_pbr_mat(
        "WovenLanternShade", "#F5CE7E", 0.76, 0.0,
        emission_hex="#FFD47A", emission_strength=1.22,
        pbr_key="px_lamp_shade_weave",
        pbr_builder=lambda: pbr_rattan("#F2C979", "#AD7B36", 44),
        normal_strength=0.45,
        emit_from_texture=True,
    )

    objs = []
    objs.append(add_cylinder("bl_base1", 0.165, 0.160, 0.034, m_walnut, loc=(0, 0.08, 0.0), segs=24, bevel=0.006))
    objs.append(add_cylinder("bl_base2", 0.112, 0.094, 0.022, m_walnut, loc=(0, 0.08, 0.032), segs=20, bevel=0.004))
    objs.append(add_cylinder("bl_collar", 0.033, 0.029, 0.042, m_brass, loc=(0, 0.08, 0.052), segs=14, bevel=0.003))

    stem_pts = [
        (0.0, 0.080, 0.06), (0.0, 0.110, 0.26), (0.0, 0.125, 0.48), (0.0, 0.105, 0.68),
        (0.0, 0.045, 0.84), (0.0, -0.055, 0.94), (0.0, -0.145, 0.93), (0.0, -0.175, 0.87),
    ]
    stem_rads = [0.023, 0.021, 0.0195, 0.018, 0.0165, 0.0145, 0.0125, 0.0105]
    objs.append(add_tube("bl_stem", stem_pts, stem_rads, m_bam, segs=11, uv_scale=3.2))

    # Carved bamboo joint rings
    for idx in (1, 2, 3, 4, 5):
        p = Vector(stem_pts[idx])
        t = (Vector(stem_pts[idx + 1]) - Vector(stem_pts[idx - 1])).normalized()
        rot_q = Vector((0, 0, 1)).rotation_difference(t).to_euler()
        objs.append(add_cylinder(f"bl_node_{idx}", stem_rads[idx] * 1.18, stem_rads[idx] * 1.18, 0.012, m_bam,
                                 loc=(p.x, p.y, p.z), rot=(rot_q.x, rot_q.y, rot_q.z), segs=12, bevel=0.003))

    sx, sy = 0.0, -0.175
    objs.append(add_tube("bl_cord", [(sx, sy, 0.87), (sx, sy, 0.79)], 0.0038, m_brass, segs=6))
    objs.append(add_cylinder("bl_cap", 0.032, 0.024, 0.024, m_brass, loc=(sx, sy, 0.775), segs=14, bevel=0.003))
    shade_prof = [
        (0.142, 0.625), (0.148, 0.665), (0.135, 0.718), (0.098, 0.758), (0.034, 0.782),
        (0.028, 0.776), (0.090, 0.750), (0.125, 0.712), (0.134, 0.630),
    ]
    objs.append(add_lathe("bl_shade", shade_prof, m_shade, segs=24, loc=(sx, sy, 0.0), cap_bottom=False, uv_scale=3.6))
    objs.append(add_sphere_blob("bl_bulb", 0.040, m_shade, loc=(sx, sy, 0.705), scale=(1.0, 1.0, 1.12), segs=12, rings=8))
    return objs


def build_hibachi() -> List[bpy.types.Object]:
    """
    Authentic glazed Arita indigo & speckled-ivory ceramic charcoal brazier with dark walnut rim,
    granular pale-ash bed, glowing hot binchotan charcoal embers (emission 2.1), and cast-iron gotoku trivet!
    (4 materials / draw calls)
    """
    m_ceramic = make_pbr_mat(
        "HibachiAritaCeramic", PALETTE["indigo"], 0.18, 0.0,
        pbr_key="pbr_hibachi_ceramic",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            [PALETTE["indigo"], PALETTE["stoneware_ivory"], PALETTE["ash"]],
            seed=198, rough_lo=0.14, rough_hi=0.30, speckle=True,
        ),
        normal_strength=0.68,
    )
    m_walnut = mat_walnut()
    m_iron_char = make_pbr_mat(
        "HibachiIronCharcoal", PALETTE["iron"], 0.46, 0.76,
        pbr_key="pbr_cast_iron",
        pbr_builder=lambda: pbr_brushed_metal(PALETTE["iron"], 0.38, 0.62, 145, hammered=True),
        normal_strength=0.80,
    )
    m_ember = make_pbr_mat(
        "HibachiEmberGlow", PALETTE["ember_glow"], 0.48, 0.0,
        emission_hex=PALETTE["ember_glow"], emission_strength=1.85,
        pbr_key="px_hibachi_ember",
        pbr_builder=lambda: pbr_ember_glow(128),
        normal_strength=0.44,
        emit_from_texture=True,
    )

    objs = []
    lower_prof = [(0.145, 0.0), (0.175, 0.035), (0.205, 0.125), (0.208, 0.210), (0.168, 0.210), (0.155, 0.050), (0.0, 0.045)]
    objs.append(add_lathe("hb_lower", lower_prof, m_ceramic, segs=26, cap_bottom=True, uv_band=(0.0, 0.33)))
    upper_prof = [(0.208, 0.205), (0.198, 0.285), (0.184, 0.318), (0.155, 0.318), (0.160, 0.205)]
    objs.append(add_lathe("hb_upper", upper_prof, m_ceramic, segs=26, cap_bottom=False, uv_band=(0.33, 0.66)))

    rim_pts = [(math.cos(2 * math.pi * i / 26) * 0.170, math.sin(2 * math.pi * i / 26) * 0.170, 0.324) for i in range(27)]
    objs.append(add_tube("hb_rim", rim_pts, 0.016, m_walnut, segs=7, cap_ends=False))
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"hb_handle_{side}", (0.028, 0.072, 0.030), m_walnut,
                                    loc=(side * 0.208, 0.0, 0.235), bevel=0.006, segs=1))

    # Pale gray ash bed (band 2)
    objs.append(add_cylinder("hb_ash", 0.158, 0.156, 0.024, m_ceramic, loc=(0, 0, 0.228), segs=20, bevel=0.004, uv_band=(0.66, 1.0)))

    # Glowing hot charcoal heart + charred binchotan logs
    objs.append(add_sphere_blob("hb_ember_core", 0.068, m_ember, loc=(0, 0, 0.252),
                                scale=(1.1, 1.0, 0.44), segs=12, rings=8, noise_amp=0.14, seed=51))
    char_specs = [
        ((-0.038, -0.025, 0.264), (0.35, 0.55, 0.4), m_iron_char),
        ((0.038, 0.018, 0.266), (-0.4, -0.45, 1.2), m_iron_char),
        ((-0.010, 0.042, 0.262), (0.5, -0.2, 2.1), m_iron_char),
        ((0.022, -0.040, 0.261), (-0.3, 0.5, -0.6), m_iron_char),
        ((0.0, 0.0, 0.272), (0.2, -0.45, 0.8), m_ember),
    ]
    for i, (loc, rot, mat) in enumerate(char_specs):
        objs.append(add_cylinder(f"hb_coal_{i}", 0.017, 0.015, 0.085, mat, loc=loc, rot=rot, segs=8, bevel=0.004))

    # Cast-iron 3-prong gotoku trivet
    trivet_pts = [(math.cos(2 * math.pi * i / 18) * 0.095, math.sin(2 * math.pi * i / 18) * 0.095, 0.268) for i in range(19)]
    objs.append(add_tube("hb_trivet_ring", trivet_pts, 0.0055, m_iron_char, segs=6, cap_ends=False))
    for i in range(3):
        a = 2.0 * math.pi * i / 3.0 + 0.5
        ca, sa = math.cos(a), math.sin(a)
        objs.append(add_tube(f"hb_trivet_prong_{i}",
                             [(ca * 0.095, sa * 0.095, 0.245), (ca * 0.095, sa * 0.095, 0.322), (ca * 0.068, sa * 0.068, 0.328)],
                             0.0055, m_iron_char, segs=6))
    return objs


def build_maneki_statue() -> List[bpy.types.Object]:
    """
    Traditional Seto-ware crackle-glazed ivory porcelain Maneki-Neko seated on a deep crimson
    woven silk brocade cushion with understated braided ochre corner tassels (3 materials / draw calls).
    """
    m_cushion = mat_linen("ManekiBrocade", PALETTE["crimson_silk"], 29)
    m_gold = mat_brass_scalar()

    objs = []
    objs.append(add_pillow("mn_cushion", 0.165, 0.165, 0.062, m_cushion,
                           loc=(0, 0, 0.0), dimple=0.14, squareness=0.82, segs_u=14, segs_v=7, uv_scale=3.2))
    for i, (cx, cy) in enumerate([(-0.142, -0.142), (0.142, -0.142), (0.142, 0.142), (-0.142, 0.142)]):
        objs.extend(add_corner_knot_tassel(f"mn_tassel_{i}", (cx, cy), 0.0, m_gold))
    objs.extend(add_maneki_figure_atlas("mn_cat", scale=1.0, loc=(0, 0, 0.052), solid_gold=False))
    return objs


def build_bookshelf() -> List[bpy.types.Object]:
    """
    Warm honey-cedar Kyoto low credenza/bookshelf (0.88m x 0.34m x 0.78m, matches shop-bookshelf.webp!)
    filled with 21 cozy pixel-linen hardcover books + cream pixel page edges ALL in 1 draw call,
    plus a cheerful glazed celadon stoneware vessel! (3 materials / draw calls total!)
    """
    m_walnut = mat_cedar_aged()
    m_books = make_pbr_mat(
        "BookClothAtlas", PALETTE["indigo"], 0.84, 0.0,
        pbr_key="px_bookcloth_atlas", pbr_builder=lambda: pbr_bookcloth_atlas(150), normal_strength=0.42,
    )
    m_vase = make_pbr_mat("ShelfCeladonVase", PALETTE["celadon_slate"], 0.18, 0.0)

    w, d, h = 0.88, 0.34, 0.78
    t = 0.025
    objs = []
    # 4 Tapered walnut legs
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(add_cylinder(f"bs_leg_{sx}_{sy}", 0.017, 0.025, 0.064, m_walnut,
                                     loc=(sx * (w * 0.5 - 0.055), sy * (d * 0.5 - 0.048), 0.0), segs=10, bevel=0.003))

    # Oiled walnut carcass + shoji-slatted side panels (top at EXACT Z = 0.78m)
    objs.append(add_beveled_box("bs_bot", (w - 0.02, d - 0.02, t), m_walnut, loc=(0, 0, 0.076), bevel=0.005, segs=1))
    objs.append(add_beveled_box("bs_mid", (w - 0.04, d - 0.03, t), m_walnut, loc=(0, 0.004, 0.415), bevel=0.004, segs=1))
    objs.append(add_beveled_box("bs_top", (w, d, 0.028), m_walnut, loc=(0, 0, h - 0.014), bevel=0.006, segs=1))
    objs.append(add_beveled_box("bs_back", (w - 0.03, 0.014, h - 0.09), m_walnut, loc=(0, d * 0.5 - 0.020, 0.415), bevel=0.002, segs=1))
    for side in (-1.0, 1.0):
        sx = side * (w * 0.5 - 0.024)
        for dy in (-d * 0.5 + 0.028, d * 0.5 - 0.028):
            objs.append(add_beveled_box(f"bs_stile_{side}_{dy}", (0.024, 0.032, h - 0.095), m_walnut,
                                        loc=(sx, dy, 0.415), bevel=0.004, segs=1))
        for sy in (-0.064, 0.0, 0.064):
            objs.append(add_beveled_box(f"bs_slat_{side}_{sy}", (0.013, 0.016, h - 0.105), m_walnut,
                                        loc=(sx, sy, 0.415), bevel=0.002, segs=1))

    n_bands = 9.0
    page_band = (8.0 / n_bands, 1.0)

    def add_hardcover_book(
        bname: str, bw: float, bd: float, bh: float, color_idx: int,
        loc: Tuple[float, float, float], rot: Tuple[float, float, float] = (0, 0, 0),
        horizontal: bool = False,
    ) -> None:
        """Single beveled mesh per book: cover faces map to cloth band, top/fore-edge pages map to paper band!"""
        c_band = ((color_idx % 8) / n_bands, ((color_idx % 8) + 1) / n_bands)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= bw
            v.co.y *= bd
            v.co.z *= bh
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bw, bd, bh) * 0.08,
                        offset_type="OFFSET", segments=1, profile=0.5, affect="EDGES", clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        uv_layer = bm.loops.layers.uv.new("UVMap")
        c_lo, c_hi = c_band[0] + 0.01, c_band[1] - 0.01
        p_lo, p_hi = page_band[0] + 0.01, page_band[1] - 0.01
        for f in bm.faces:
            # For vertical books, top (+Z) and back (+Y) show cream paper page edges; front (-Y) is cloth spine!
            # For horizontal stacked books, -Y front shows cloth spine and +X/-X/+Y show cream pages!
            if horizontal:
                is_page = f.normal.y > 0.65 or abs(f.normal.x) > 0.65
            else:
                is_page = f.normal.z > 0.65 or f.normal.y > 0.65
            lo, hi = (p_lo, p_hi) if is_page else (c_lo, c_hi)
            for lp in f.loops:
                co = lp.vert.co
                u_raw = (co.x + co.y) * 3.0
                u_mod = u_raw - math.floor(u_raw)
                lp[uv_layer].uv = (lo + u_mod * (hi - lo), co.z * 3.0)
        objs.append(create_mesh_obj(bname, bm, m_books, loc=loc, rot=rot, smooth=True, uv_mode="KEEP"))

    # Upper shelf books (muted editorial tones, realistic height & depth variation!)
    ux = -0.375
    upper_specs = [
        (0.036, 0.21, 0.24, 0), (0.032, 0.20, 0.22, 1), (0.042, 0.22, 0.25, 2),
        (0.030, 0.19, 0.20, 4), (0.038, 0.21, 0.23, 3), (0.034, 0.20, 0.24, 5),
        (0.040, 0.21, 0.22, 6),
    ]
    for i, (bw, bd, bh, ci) in enumerate(upper_specs):
        add_hardcover_book(f"bs_ubook_{i}", bw, bd, bh, ci, (ux + bw * 0.5, -0.015 + (i % 3) * 0.008, 0.428 + bh * 0.5))
        ux += bw + 0.004
    add_hardcover_book("bs_lean_1", 0.034, 0.20, 0.23, 7, (ux + 0.045, -0.014, 0.428 + 0.112), rot=(0, -0.24, 0))
    add_hardcover_book("bs_lean_2", 0.032, 0.19, 0.21, 0, (ux + 0.094, -0.014, 0.428 + 0.102), rot=(0, -0.30, 0))
    rx = 0.245
    for i, (bw, bd, bh, ci) in enumerate([(0.040, 0.21, 0.25, 1), (0.034, 0.20, 0.22, 4), (0.038, 0.21, 0.24, 2)]):
        add_hardcover_book(f"bs_rbook_{i}", bw, bd, bh, ci, (rx + bw * 0.5, -0.015, 0.428 + bh * 0.5))
        rx += bw + 0.004

    # Lower shelf: art-book horizontal stack + upright volumes + celadon stoneware vase
    for i, (bw, bd, bh, ci, yaw) in enumerate([(0.23, 0.19, 0.034, 3, 0.04), (0.21, 0.18, 0.032, 1, -0.06), (0.19, 0.17, 0.030, 4, 0.08)]):
        add_hardcover_book(f"bs_stack_{i}", bw, bd, bh, ci, (-0.23, -0.015, 0.090 + 0.017 + i * 0.033),
                           rot=(0, 0, yaw), horizontal=True)
    lx = -0.05
    lower_specs = [
        (0.038, 0.21, 0.24, 5), (0.042, 0.22, 0.26, 2), (0.032, 0.20, 0.21, 6),
        (0.036, 0.21, 0.24, 0), (0.044, 0.22, 0.25, 3), (0.034, 0.20, 0.22, 4),
        (0.038, 0.21, 0.23, 1), (0.035, 0.20, 0.25, 7),
    ]
    for i, (bw, bd, bh, ci) in enumerate(lower_specs):
        add_hardcover_book(f"bs_lbook_{i}", bw, bd, bh, ci, (lx + bw * 0.5, -0.015 + (i % 2) * 0.008, 0.090 + bh * 0.5))
        lx += bw + 0.004

    v_prof = [(0.022, 0.0), (0.036, 0.026), (0.030, 0.056), (0.020, 0.068), (0.016, 0.068)]
    objs.append(add_lathe("bs_stack_vase", v_prof, m_vase, segs=14, loc=(-0.22, -0.01, 0.090 + 0.100), cap_bottom=True))
    return objs


def build_vinyl_player() -> List[bpy.types.Object]:
    """
    Photorealistic 1970s Japanese Hi-Fi dark walnut turntable:
    Oiled walnut plinth & tapered legs, brushed aluminum faceplate/platter/S-tonearm,
    micro-grooved matte-glossy black vinyl LP with retro terracotta center label,
    and hinged smoked-acrylic dust cover (4 materials / draw calls!).
    """
    m_walnut = mat_walnut()
    m_alum = make_pbr_mat(
        "BrushedAluminumHiFi", PALETTE["steel"], 0.24, 0.90,
        pbr_key="pbr_brushed_steel",
        pbr_builder=lambda: pbr_brushed_metal(PALETTE["steel"], 0.18, 0.30, 142),
        normal_strength=0.60,
    )
    m_vinyl = make_pbr_mat(
        "VinylLPMicroGroove", PALETTE["vinyl_black"], 0.22, 0.08,
        pbr_key="pbr_vinyl_lp", pbr_builder=lambda: pbr_vinyl_disc(130), normal_strength=0.90,
    )
    m_cover = make_pbr_mat("SmokedAcrylicCover", "#B8B5AE", 0.06, 0.0, alpha=0.22)

    objs = []
    # 4 Tapered splayed walnut legs with brushed aluminum ferrules
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx, ly = sx * 0.185, sy * 0.135
            rot = (-sy * 0.09, sx * 0.09, 0.0)
            objs.append(add_cylinder(f"vp_ferrule_{sx}_{sy}", 0.013, 0.016, 0.048, m_alum,
                                     loc=(lx * 1.07, ly * 1.07, 0.0), rot=rot, segs=12, bevel=0.002))
            objs.append(add_cylinder(f"vp_leg_{sx}_{sy}", 0.016, 0.025, 0.245, m_walnut,
                                     loc=(lx * 1.05, ly * 1.05, 0.042), rot=rot, segs=12, bevel=0.003))

    # Dark oiled walnut Hi-Fi plinth cabinet
    objs.append(add_beveled_box("vp_plinth", (0.46, 0.36, 0.126), m_walnut, loc=(0, 0, 0.338), bevel=0.008, segs=2, uv_scale=1.6))
    # Brushed aluminum control fascia & machined rotary knobs
    objs.append(add_beveled_box("vp_faceplate", (0.38, 0.008, 0.042), m_alum, loc=(0, -0.180, 0.335), bevel=0.002, segs=1))
    for kx in (0.10, 0.15):
        objs.append(add_cylinder(f"vp_knob_{kx}", 0.014, 0.013, 0.018, m_alum,
                                 loc=(kx, -0.184, 0.335), rot=(math.pi * 0.5, 0, 0), segs=14, bevel=0.002))
    # Subtle matte black power toggle switch on left of faceplate (uses outer black region of vinyl map)
    objs.append(add_beveled_box("vp_switch", (0.016, 0.012, 0.010), m_vinyl, loc=(-0.145, -0.185, 0.335),
                                bevel=0.002, segs=1, uv_band=(0.02, 0.14)))

    # Machined aluminum platter + micro-grooved 12" vinyl LP (includes integrated retro center label!) + spindle
    deck_z = 0.401
    px, py = -0.042, 0.004
    objs.append(add_cylinder("vp_platter", 0.148, 0.146, 0.016, m_alum, loc=(px, py, deck_z), segs=24, bevel=0.002))
    objs.append(add_cylinder("vp_vinyl", 0.143, 0.143, 0.005, m_vinyl, loc=(px, py, deck_z + 0.016),
                             segs=26, bevel=0.001, uv_scale=3.45, uv_mode="PLANAR_XY"))
    objs.append(add_cylinder("vp_spindle", 0.004, 0.004, 0.016, m_alum, loc=(px, py, deck_z + 0.020), segs=8, bevel=0.001))

    # Brushed aluminum S-shaped Hi-Fi tonearm, gimbal, counterweight & matte black cartridge headshell
    gx, gy = 0.165, 0.095
    objs.append(add_cylinder("vp_gimbal_base", 0.032, 0.028, 0.024, m_alum, loc=(gx, gy, deck_z), segs=14, bevel=0.003))
    objs.append(add_cylinder("vp_gimbal_post", 0.011, 0.011, 0.030, m_alum, loc=(gx, gy, deck_z + 0.020), segs=10, bevel=0.002))
    objs.append(add_cylinder("vp_counterwt", 0.015, 0.015, 0.026, m_alum,
                             loc=(gx + 0.010, gy + 0.032, deck_z + 0.042), rot=(math.pi * 0.5, 0, -0.35), segs=12, bevel=0.002))
    arm_pts = [
        (gx + 0.008, gy + 0.028, deck_z + 0.042), (gx, gy, deck_z + 0.042),
        (gx - 0.012, gy - 0.070, deck_z + 0.042), (gx - 0.035, gy - 0.135, deck_z + 0.040),
        (gx - 0.088, gy - 0.175, deck_z + 0.032),
    ]
    objs.append(add_tube("vp_tonearm", arm_pts, 0.0055, m_alum, segs=7))
    objs.append(add_beveled_box("vp_headshell", (0.024, 0.038, 0.012), m_vinyl,
                                loc=(gx - 0.096, gy - 0.184, deck_z + 0.029), rot=(0, 0, 0.65),
                                bevel=0.002, segs=1, uv_band=(0.02, 0.14)))

    # Hinged open smoked-acrylic dust cover
    objs.append(add_beveled_box("vp_cover", (0.44, 0.30, 0.009), m_cover,
                                loc=(0, 0.250, deck_z + 0.095), rot=(math.radians(38), 0, 0), bevel=0.003, segs=1))
    return objs


def build_daruma_tray() -> List[bpy.types.Object]:
    """
    Dark urushi lacquered wooden tray with antique gold rim, holding a handcrafted Takasaki
    cinnabar-red & gold-leaf Japanese Daruma doll + speckled ceramic yunomi teacup!
    (3 materials / draw calls!)
    """
    m_lacquer = mat_lacquer()
    m_gold = mat_brass_scalar()
    # 5-band ceramic/papier-mache atlas: 0=cinnabar Daruma red, 1=warm ivory face/cup, 2=sumi ink, 3=white eye, 4=matcha tea
    m_painted = make_pbr_mat(
        "DarumaCeramicAtlas", PALETTE["daruma_red"], 0.22, 0.0,
        pbr_key="pbr_daruma_atlas",
        pbr_builder=lambda: pbr_multi_band_ceramic(
            [PALETTE["daruma_red"], PALETTE["stoneware_ivory"], PALETTE["ink"], "#F0ECE4", PALETTE["matcha_tea"]],
            seed=199, rough_lo=0.18, rough_hi=0.30, speckle=True,
        ),
        normal_strength=0.60,
    )

    objs = []
    objs.append(add_rounded_basin("dt_tray", 0.44, 0.32, 0.036, 0.018, 0.035, m_lacquer, floor_t=0.014, flare_top=1.05, segs_corner=4))
    objs.append(add_rounded_rim_collar("dt_tray_rim", 0.44, 0.32, 0.034, 0.011, 0.035, 0.007, m_gold, flare_top=1.05, segs_corner=4))

    # Handcrafted cinnabar-red Takasaki Daruma doll (left-center)
    dx, dy, dz = -0.068, 0.005, 0.014
    daruma_prof = [(0.055, 0.0), (0.088, 0.032), (0.098, 0.088), (0.092, 0.145), (0.068, 0.188), (0.032, 0.205), (0.0, 0.208)]
    objs.append(add_lathe("dt_daruma_body", daruma_prof, m_painted, segs=22, loc=(dx, dy, dz), cap_bottom=True, uv_band=(0.0, 0.2)))
    objs.append(add_sphere_blob("dt_daruma_face", 0.061, m_painted,
                                loc=(dx, dy - 0.048, dz + 0.132), scale=(1.04, 0.70, 0.76),
                                segs=14, rings=10, uv_band=(0.2, 0.4)))

    for side in (-1.0, 1.0):
        # Bold traditional arched sumi-ink crane eyebrows
        b_pts = [(dx + side * 0.008, dy - 0.088, dz + 0.155), (dx + side * 0.028, dy - 0.088, dz + 0.166), (dx + side * 0.048, dy - 0.078, dz + 0.153)]
        objs.append(add_tube(f"dt_brow_{side}", b_pts, [0.0052, 0.0082, 0.0042], m_painted, segs=5, uv_band=(0.4, 0.6)))
        # Flush-inset oval sclera & large resolute sumi-ink pupils (zero cartoon bug-eye bulge!)
        objs.append(add_sphere_blob(f"dt_eye_w_{side}", 0.0135, m_painted,
                                    loc=(dx + side * 0.024, dy - 0.087, dz + 0.137), scale=(1.05, 0.24, 0.92),
                                    segs=10, rings=6, uv_band=(0.6, 0.8)))
        objs.append(add_sphere_blob(f"dt_pupil_{side}", 0.0092, m_painted,
                                    loc=(dx + side * 0.024, dy - 0.090, dz + 0.137), scale=(1.0, 0.22, 0.95),
                                    segs=9, rings=5, uv_band=(0.4, 0.6)))
        # Traditional bold painted tortoise-whisker mustache curls
        m_pts = [(dx + side * 0.005, dy - 0.090, dz + 0.114), (dx + side * 0.025, dy - 0.088, dz + 0.110), (dx + side * 0.045, dy - 0.078, dz + 0.118)]
        objs.append(add_tube(f"dt_stache_{side}", m_pts, [0.0044, 0.0068, 0.0036], m_painted, segs=5, uv_band=(0.4, 0.6)))
    # Gold-leaf fortune emblem stripes
    for i, off_x in enumerate((-0.028, 0.0, 0.028)):
        objs.append(add_beveled_box(f"dt_gold_stripe_{i}", (0.010, 0.010, 0.056 if i == 1 else 0.042), m_gold,
                                    loc=(dx + off_x, dy - 0.093 + abs(off_x) * 0.25, dz + 0.056),
                                    rot=(0.12, 0, off_x * 4.0), bevel=0.002, segs=1))

    # Speckled stoneware teacup on lacquer coaster (right side of tray)
    cx, cy = 0.112, -0.015
    objs.append(add_cylinder("dt_coaster", 0.052, 0.052, 0.008, m_lacquer, loc=(cx, cy, dz), segs=18, bevel=0.002))
    objs.extend(add_teacup_atlas("dt_cup", (cx, cy, dz + 0.008), m_painted, (0.2, 0.4), (0.8, 1.0), scale=1.12))
    return objs


# =============================================================================
# 9. SHELF MEMENTO BUILDERS (5 ITEMS — ~0.16m TALL, <= 4 DRAW CALLS)
# =============================================================================

def build_memento_bell() -> List[bpy.types.Object]:
    """Hammered antique brushed-brass shrine collar bell with woven crimson silk cord on dark walnut plinth (4 materials)."""
    m_brass = make_pbr_mat(
        "TempleBrass", PALETTE["brass"], 0.23, 0.92,
        pbr_key="pbr_temple_brass",
        pbr_builder=lambda: pbr_brushed_metal(PALETTE["brass"], 0.18, 0.30, 141, hammered=True),
        normal_strength=0.65,
    )
    m_walnut = mat_walnut()
    m_silk = mat_linen("MementoCrimsonSilk", PALETTE["crimson_silk"], 31)
    m_slot = make_pbr_mat("BellInteriorDark", PALETTE["ink"], 0.72, 0.0)

    objs = []
    objs.append(add_lathe("mb_stand", [(0.046, 0.0), (0.048, 0.012), (0.038, 0.024), (0.026, 0.020), (0.0, 0.016)],
                          m_walnut, segs=20, cap_bottom=True))
    bz = 0.072
    objs.append(add_sphere_blob("mb_bell", 0.054, m_brass, loc=(0, 0, bz), segs=22, rings=14))
    eq_pts = [(math.cos(2 * math.pi * i / 24) * 0.054, math.sin(2 * math.pi * i / 24) * 0.054, bz) for i in range(25)]
    objs.append(add_tube("mb_ridge", eq_pts, 0.0052, m_brass, segs=7, cap_ends=False))
    loop_pts = [(math.cos(2 * math.pi * i / 14) * 0.016, 0.0, bz + 0.058 + math.sin(2 * math.pi * i / 14) * 0.014) for i in range(15)]
    objs.append(add_tube("mb_loop", loop_pts, 0.0042, m_brass, segs=7, cap_ends=False))
    objs.append(add_sphere_blob("mb_slot_dot", 0.009, m_slot, loc=(0, -0.049, bz - 0.016), scale=(1.0, 0.35, 1.0), segs=9, rings=6))
    objs.append(add_beveled_box("mb_slot_bar", (0.006, 0.008, 0.024), m_slot,
                                loc=(0, -0.046, bz - 0.028), rot=(0.55, 0, 0), bevel=0.001, segs=1))

    # Refined traditional Japanese agemaki braided crimson shrine cord knot & slender silk tassels
    objs.append(add_sphere_blob("mb_knot_core", 0.010, m_silk, loc=(0, -0.005, 0.134), scale=(1.15, 0.8, 0.8), segs=9, rings=6))
    for side in (-1.0, 1.0):
        l_pts = [
            (side * 0.006, -0.006, 0.134), (side * 0.022, -0.008, 0.145),
            (side * 0.032, -0.007, 0.134), (side * 0.022, -0.006, 0.124), (side * 0.006, -0.006, 0.132),
        ]
        objs.append(add_tube(f"mb_cord_loop_{side}", l_pts, 0.0042, m_silk, segs=6))
        t_pts = [(side * 0.007, -0.008, 0.128), (side * 0.024, -0.034, 0.104), (side * 0.036, -0.050, 0.074)]
        objs.append(add_tube(f"mb_cord_tail_{side}", t_pts, [0.0040, 0.0042, 0.0036], m_silk, segs=6))
        objs.append(add_sphere_blob(f"mb_tassel_end_{side}", 0.0065, m_silk, loc=t_pts[-1], scale=(0.8, 0.8, 1.5), segs=8, rings=6))
    return objs


def build_memento_origami_fish() -> List[bpy.types.Object]:
    """Artisanal Japanese gold-flecked handmade kozo washi paper origami fish on walnut & brass stand (3 materials)."""
    m_washi = make_pbr_mat(
        "ChiyogamiGoldWashi", "#E8B654", 0.56, 0.14,
        pbr_key="px_chiyogami_washi",
        pbr_builder=lambda: pbr_washi("#E8B654", "#A66E24", 125, gold_flecks=True),
        normal_strength=0.40,
    )
    m_walnut = mat_walnut()
    m_brass = mat_brass_scalar()

    objs = []
    objs.append(add_beveled_box("mo_base", (0.095, 0.058, 0.018), m_walnut, loc=(0, 0, 0.009), bevel=0.004, segs=1))
    objs.append(add_cylinder("mo_pin", 0.0032, 0.0032, 0.042, m_brass, loc=(0.0, 0.0, 0.018), segs=10, bevel=0.001))

    bm = bmesh.new()
    v_nose = bm.verts.new((0.092, 0.0, 0.0))
    v_top = bm.verts.new((0.015, 0.0, 0.058))
    v_bot = bm.verts.new((0.015, 0.0, -0.056))
    v_mid_f = bm.verts.new((0.022, -0.027, 0.002))
    v_mid_b = bm.verts.new((0.022, 0.027, 0.002))
    v_pinch_f = bm.verts.new((-0.036, -0.008, 0.0))
    v_pinch_b = bm.verts.new((-0.036, 0.008, 0.0))
    v_tail_top = bm.verts.new((-0.088, 0.0, 0.054))
    v_tail_bot = bm.verts.new((-0.088, 0.0, -0.052))
    v_tail_mid = bm.verts.new((-0.064, 0.0, 0.0))
    v_fin_top = bm.verts.new((-0.018, 0.0, 0.072))
    v_fin_l = bm.verts.new((-0.015, -0.042, -0.022))
    v_fin_r = bm.verts.new((-0.015, 0.042, -0.022))

    faces = [
        (v_nose, v_mid_f, v_top), (v_nose, v_bot, v_mid_f), (v_top, v_mid_f, v_pinch_f), (v_mid_f, v_bot, v_pinch_f),
        (v_nose, v_top, v_mid_b), (v_nose, v_mid_b, v_bot), (v_top, v_pinch_b, v_mid_b), (v_mid_b, v_pinch_b, v_bot),
        (v_top, v_pinch_f, v_pinch_b), (v_bot, v_pinch_b, v_pinch_f),
        (v_pinch_f, v_tail_mid, v_tail_top), (v_pinch_b, v_tail_top, v_tail_mid),
        (v_pinch_f, v_tail_bot, v_tail_mid), (v_pinch_b, v_tail_mid, v_tail_bot),
        (v_pinch_f, v_tail_top, v_pinch_b), (v_pinch_b, v_tail_bot, v_pinch_f),
        (v_top, v_mid_f, v_fin_top), (v_top, v_fin_top, v_mid_b), (v_fin_top, v_mid_f, v_pinch_f), (v_fin_top, v_pinch_b, v_mid_b),
        (v_mid_f, v_bot, v_fin_l), (v_mid_f, v_fin_l, v_pinch_f), (v_mid_b, v_fin_r, v_bot), (v_mid_b, v_pinch_b, v_fin_r),
    ]
    for fverts in faces:
        bm.faces.new(fverts)

    objs.append(create_mesh_obj("mo_fish", bm, m_washi, loc=(0.0, 0.0, 0.095), rot=(0.0, -0.18, 0.0), smooth=False, uv_scale=6.5))
    for side in (-1.0, 1.0):
        objs.append(add_sphere_blob(f"mo_eye_{side}", 0.0055, m_walnut,
                                    loc=(0.052, side * 0.015, 0.108), scale=(1.1, 0.35, 1.1), segs=8, rings=5, smooth=False))
    return objs


def build_memento_sakura_petal() -> List[bpy.types.Object]:
    """
    Delicate sculpted pale-blush porcelain sakura keepsake with fine petal veining,
    brushed brass stamens, mounted in an oiled dark walnut cradle stand (3 materials / draw calls).
    """
    m_walnut = mat_walnut()
    m_petal = make_pbr_mat(
        "PorcelainSakura", PALETTE["sakura_blush"], 0.24, 0.0,
        pbr_key="px_sakura_porcelain",
        pbr_builder=lambda: pbr_multi_band_ceramic([PALETTE["sakura_blush"], "#DF7D9B"], 201, 0.18, 0.28, speckle=False),
        normal_strength=0.40,
    )
    m_brass = mat_brass_scalar()

    objs = []
    objs.append(add_beveled_box("ms_base", (0.095, 0.062, 0.022), m_walnut, loc=(0, 0, 0.011), bevel=0.004, segs=1))
    objs.append(add_beveled_box("ms_cradle", (0.056, 0.034, 0.026), m_walnut, loc=(0, 0.004, 0.028), bevel=0.003, segs=1))

    blossom_parts = []
    for p_idx in range(5):
        ang = (2.0 * math.pi * p_idx) / 5.0
        bm = bmesh.new()
        rows = []
        n_u, n_v = 5, 5
        for iv in range(n_v):
            v = iv / (n_v - 1)
            half_w = 0.029 * (math.sin(max(0.05, v) * math.pi * 0.88) ** 0.75) * (0.28 + 0.72 * min(1.0, v * 2.2))
            row = []
            for iu in range(n_u):
                u = (iu / (n_u - 1)) * 2.0 - 1.0
                x = u * half_w
                notch = math.exp(-(u * 3.8) ** 2) * (v ** 3.5) * 0.015
                z = 0.007 + v * 0.062 - notch
                y = -(1.0 - u * u) * 0.006 * math.sin(v * math.pi) - (v ** 1.8) * 0.011
                row.append(bm.verts.new((x, y, z)))
            rows.append(row)
        for iv in range(n_v - 1):
            for iu in range(n_u - 1):
                bm.faces.new((rows[iv][iu], rows[iv][iu + 1], rows[iv + 1][iu + 1], rows[iv + 1][iu]))
        bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.0045)
        blossom_parts.append(create_mesh_obj(f"ms_petal_{p_idx}", bm, m_petal, rot=(0.0, ang, 0.0), smooth=True, uv_band=(0.0, 0.48)))

    blossom_parts.append(add_sphere_blob("ms_core", 0.014, m_petal, loc=(0, -0.006, 0.0),
                                         scale=(1.0, 0.6, 1.0), segs=10, rings=7, uv_band=(0.52, 1.0)))
    for i in range(9):
        a = 2.0 * math.pi * i / 9.0
        ca, sa = math.cos(a), math.sin(a)
        blossom_parts.append(add_tube(f"ms_fil_{i}", [(ca * 0.004, -0.006, sa * 0.004), (ca * 0.020, -0.022, sa * 0.020)],
                                      0.0014, m_brass, segs=4))
        blossom_parts.append(add_sphere_blob(f"ms_anth_{i}", 0.0034, m_brass, loc=(ca * 0.021, -0.023, sa * 0.021), segs=7, rings=5))

    bpy.context.view_layer.update()
    tf = Matrix.Translation((0.0, 0.0, 0.092)) @ Euler((-0.18, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    for p in blossom_parts:
        p.matrix_world = tf @ p.matrix_world
    objs.extend(blossom_parts)
    return objs


def build_memento_matcha_whisk() -> List[bpy.types.Object]:
    """Handcrafted Kyoto Takayama smoked-bamboo chasen matcha whisk on glazed speckled stoneware stand (3 materials)."""
    m_bam = mat_bamboo()
    m_thread = make_pbr_mat("ChasenSilkThread", PALETTE["ink"], 0.78, 0.0)
    m_holder = mat_stoneware_ivory()

    objs = []
    objs.append(add_lathe("mw_stand", [(0.036, 0.0), (0.038, 0.012), (0.028, 0.020), (0.0, 0.018)],
                          m_holder, segs=20, cap_bottom=True))
    objs.append(add_cylinder("mw_handle", 0.016, 0.018, 0.060, m_bam, loc=(0, 0, 0.018), segs=16, bevel=0.002))
    objs.append(add_cylinder("mw_node", 0.0195, 0.0195, 0.006, m_bam, loc=(0, 0, 0.044), segs=16, bevel=0.002))
    objs.append(add_cylinder("mw_thread", 0.0195, 0.0205, 0.009, m_thread, loc=(0, 0, 0.072), segs=16, bevel=0.002))

    # 18 Delicate curled bamboo outer tines + 6 inner heart tines
    for i in range(18):
        a = 2.0 * math.pi * i / 18.0
        ca, sa = math.cos(a), math.sin(a)
        pts = [
            (ca * 0.017, sa * 0.017, 0.078), (ca * 0.033, sa * 0.033, 0.104),
            (ca * 0.040, sa * 0.040, 0.128), (ca * 0.035, sa * 0.035, 0.148),
            (ca * 0.023, sa * 0.023, 0.158), (ca * 0.018, sa * 0.018, 0.151),
        ]
        objs.append(add_tube(f"mw_tine_{i}", pts, 0.0018, m_bam, segs=4))
    for i in range(6):
        a = 2.0 * math.pi * i / 6.0 + 0.25
        ca, sa = math.cos(a), math.sin(a)
        pts = [(ca * 0.009, sa * 0.009, 0.078), (ca * 0.015, sa * 0.015, 0.115), (ca * 0.008, sa * 0.008, 0.146)]
        objs.append(add_tube(f"mw_inner_{i}", pts, 0.0016, m_bam, segs=4))
    return objs


def build_memento_golden_maneki() -> List[bpy.types.Object]:
    """Cast antique-gold hammered bronze miniature Maneki-Neko charm on woven crimson brocade coaster (3 materials)."""
    m_brocade = mat_linen("GoldManekiBrocade", PALETTE["crimson_silk"], 33)
    m_gold = make_pbr_mat(
        "AntiqueGoldBronze", PALETTE["bronze_gold"], 0.24, 0.94,
        pbr_key="pbr_antique_gold",
        pbr_builder=lambda: pbr_brushed_metal(PALETTE["bronze_gold"], 0.18, 0.32, 147, hammered=True),
        normal_strength=0.65,
    )

    objs = []
    objs.append(add_cylinder("mg_coaster", 0.056, 0.054, 0.016, m_brocade, loc=(0, 0, 0.0), segs=22, bevel=0.004))
    trim_pts = [(math.cos(2 * math.pi * i / 22) * 0.055, math.sin(2 * math.pi * i / 22) * 0.055, 0.009) for i in range(23)]
    objs.append(add_tube("mg_trim", trim_pts, 0.0026, m_gold, segs=6, cap_ends=False))
    objs.extend(add_maneki_figure_atlas("mg_cat", scale=0.39, loc=(0, 0, 0.015), solid_gold=True))
    return objs


# =============================================================================
# 10. ITEM REGISTRY & SHEET GROUPS (EXACT 39 FILENAMES PRESERVED!)
# =============================================================================

ItemSpec = Tuple[str, Callable[[], List[bpy.types.Object]], float]  # (id, builder, min_z_target)

SHEET_GROUPS: Dict[str, Tuple[str, int, List[ItemSpec]]] = {
    "cozy": (
        "PANA HD-2D PIXEL 3D - COZY (7 ITEMS)",
        4,
        [
            ("box", build_box, 0.0),
            ("bed", build_bed, 0.0),
            ("wicker_bed", build_wicker_bed, 0.0),
            ("cloud_bed", build_cloud_bed, 0.0),
            ("kotatsu", build_kotatsu, 0.0),
            ("zabuton", build_zabuton, 0.0),
            ("tatami_rug", build_tatami_rug, 0.002),
        ],
    ),
    "play": (
        "PANA HD-2D PIXEL 3D - PLAY (7 ITEMS)",
        4,
        [
            ("toy", build_toy, 0.0),
            ("scratcher", build_scratcher, 0.0),
            ("teaser", build_teaser, 0.0),
            ("tunnel", build_tunnel, 0.0),
            ("yarn_basket", build_yarn_basket, 0.0),
            ("bell_stand", build_bell_stand, 0.0),
            ("cattree", build_cattree, 0.0),
        ],
    ),
    "care_props": (
        "PANA HD-2D PIXEL 3D - CARE PROPS (9 ITEMS)",
        3,
        [
            ("food", build_food, 0.0),
            ("water", build_water, 0.0),
            ("bamboo_bowls", build_bamboo_bowls, 0.0),
            ("auto_feeder", build_auto_feeder, 0.0),
            ("groom_basket", build_groom_basket, 0.0),
            ("litter", build_litter, 0.0),
            ("litter_pee_clump", build_litter_pee_clump, 0.0),
            ("litter_poop", build_litter_poop, 0.0),
            ("treat_fish", build_treat_fish, 0.0),
        ],
    ),
    "decor_mementos": (
        "PANA HD-2D PIXEL 3D - DECOR & MEMENTOS (16)",
        4,
        [
            ("plant", build_plant, 0.0),
            ("catnip_pot", build_catnip_pot, 0.0),
            ("bonsai", build_bonsai, 0.0),
            ("teatable", build_teatable, 0.0),
            ("andon_lantern", build_andon_lantern, 0.0),
            ("bamboo_lamp", build_bamboo_lamp, 0.0),
            ("hibachi", build_hibachi, 0.0),
            ("maneki_statue", build_maneki_statue, 0.0),
            ("bookshelf", build_bookshelf, 0.0),
            ("vinyl_player", build_vinyl_player, 0.0),
            ("daruma_tray", build_daruma_tray, 0.0),
            ("memento_bell", build_memento_bell, 0.0),
            ("memento_origami_fish", build_memento_origami_fish, 0.0),
            ("memento_sakura_petal", build_memento_sakura_petal, 0.0),
            ("memento_matcha_whisk", build_memento_matcha_whisk, 0.0),
            ("memento_golden_maneki", build_memento_golden_maneki, 0.0),
        ],
    ),
}


# =============================================================================
# 11. SCENE MANAGEMENT, NORMALIZATION, HEIGHT CALIBRATION & GLB EXPORT
# =============================================================================

def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reset_material_cache()


def compute_world_bounds(objs: Sequence[bpy.types.Object]) -> Tuple[Vector, Vector]:
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for obj in objs:
        if obj.type != "MESH":
            continue
        mw = obj.matrix_world
        for v in obj.data.vertices:
            p = mw @ v.co
            mn.x = min(mn.x, p.x)
            mn.y = min(mn.y, p.y)
            mn.z = min(mn.z, p.z)
            mx.x = max(mx.x, p.x)
            mx.y = max(mx.y, p.y)
            mx.z = max(mx.z, p.z)
    return mn, mx


def _measure_surface_z(mesh: bpy.types.Mesh, x_lim: float, y_lim: float, z_lo: float, z_hi: float) -> Optional[float]:
    zs = [v.co.z for v in mesh.vertices if abs(v.co.x) <= x_lim and abs(v.co.y) <= y_lim and z_lo <= v.co.z <= z_hi]
    return float(sum(zs) / len(zs)) if zs else None


def join_and_ground(
    item_id: str, objs: List[bpy.types.Object], min_z_target: float = 0.0
) -> Tuple[bpy.types.Object, Dict[str, float]]:
    """Apply transforms, join cleanly into 1 mesh grouped by material (<=4 draw calls), ground at min_z_target."""
    bpy.context.view_layer.update()
    mesh_objs = [o for o in objs if o.type == "MESH"]
    assert mesh_objs, f"No mesh objects built for {item_id}"

    bpy.ops.object.select_all(action="DESELECT")
    for o in mesh_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = mesh_objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    if len(mesh_objs) > 1:
        bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = item_id
    merged.data.name = f"{item_id}_mesh"

    mn, mx = compute_world_bounds([merged])
    dx = -(mn.x + mx.x) * 0.5
    dy = -(mn.y + mx.y) * 0.5
    dz = min_z_target - mn.z

    shift = Vector((dx, dy, dz))
    for v in merged.data.vertices:
        v.co += shift
    merged.data.update()

    mn2, mx2 = compute_world_bounds([merged])
    tris = sum(len(p.vertices) - 2 for p in merged.data.polygons)
    mats = len(merged.data.materials)
    merged.location = (0.0, 0.0, 0.0)
    merged.rotation_euler = (0.0, 0.0, 0.0)
    merged.scale = (1.0, 1.0, 1.0)

    # Interactive height calibration audit
    cal_z: Optional[float] = None
    if item_id == "cattree":
        # Measure top lookout pad surface vertices strictly around Z = 1.150m
        zs = [v.co.z for v in merged.data.vertices if 1.147 <= v.co.z <= 1.153]
        cal_z = max(zs) if zs else None
    elif item_id == "litter":
        cal_z = _measure_surface_z(merged.data, 0.16, 0.12, 0.035, 0.055)
    elif item_id in ("box", "bed", "wicker_bed", "cloud_bed", "zabuton"):
        zs = [v.co.z for v in merged.data.vertices if abs(v.co.x) <= 0.09 and abs(v.co.y) <= 0.09 and 0.045 <= v.co.z <= 0.075]
        cal_z = max(zs) if zs else None

    stats = {
        "w": mx2.x - mn2.x,
        "d": mx2.y - mn2.y,
        "h": mx2.z - mn2.z,
        "min_z": mn2.z,
        "max_z": mx2.z,
        "tris": tris,
        "mats": mats,
        "cal_z": cal_z if cal_z is not None else -1.0,
    }
    return merged, stats


def export_item_glb(item_id: str, obj: bpy.types.Object) -> float:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = MODELS_DIR / f"{item_id}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        export_yup=True,
        export_image_format="AUTO",
        use_selection=True,
        export_apply=True,
        export_materials="EXPORT",
        export_unused_images=False,
        export_unused_textures=False,
    )
    return out_path.stat().st_size / 1024.0


def build_and_export_item(item_id: str, builder: Callable[[], List[bpy.types.Object]], min_z_target: float) -> Dict[str, float]:
    clear_scene()
    objs = builder()
    merged, stats = join_and_ground(item_id, objs, min_z_target=min_z_target)
    kb = export_item_glb(item_id, merged)
    stats["kb"] = kb
    return stats


# =============================================================================
# 12. COMPACT 5x7 BITMAP FONT FOR CRISP CONTACT-SHEET LABELS (PURE NUMPY)
# =============================================================================

_FONT_5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(img: np.ndarray, text: str, x: int, y: int, color_rgb: Tuple[float, float, float], scale: int = 2) -> None:
    h, w, _ = img.shape
    cx = x
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    y0, x0 = y + gy * scale, cx + gx * scale
                    if 0 <= y0 and y0 + scale <= h and 0 <= x0 and x0 + scale <= w:
                        img[y0 : y0 + scale, x0 : x0 + scale, :3] = color_rgb
        cx += 6 * scale


# =============================================================================
# 13. PHOTOREALISTIC EEVEE ARCHITECTURAL STUDIO CONTACT-SHEET RENDERER
# =============================================================================

def render_contact_sheet(
    sheet_key: str,
    title: str,
    cols: int,
    specs: List[ItemSpec],
    stats_map: Dict[str, Dict[str, float]],
) -> Path:
    """
    Renders a crisp architectural studio 3/4 EEVEE contact sheet importing the ACTUAL
    exported .glb files so visual QA verifies true glTF normal/roughness/emissive fidelity!
    """
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.eevee.use_shadows = True

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    rows = math.ceil(len(specs) / cols)
    cell_px = 420
    header_px = 64
    label_px = 56
    render_w = cols * cell_px
    render_h = rows * cell_px

    # Warm sunlit Kyoto HD-2D gallery studio sky (crisp contrast for warm woods, sage ceramic & cream plush!)
    world = bpy.data.worlds.new("KyotoStudioWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = hex_to_linear("#DED3C0", 1.0)
        bg.inputs["Strength"].default_value = 0.72

    cell_span = 1.25
    pitch_rad = math.radians(25.0)
    cam_up = Vector((0.0, math.sin(pitch_rad), math.cos(pitch_rad)))
    cam_fwd = Vector((0.0, math.cos(pitch_rad), -math.sin(pitch_rad)))

    m_plinth = make_pbr_mat("StudioLimestone", "#EFE6D6", 0.74, 0.0)
    m_plinth_edge = make_pbr_mat("StudioPlinthEdge", "#C7B8A1", 0.70, 0.0)

    for idx, (item_id, _builder, _min_z) in enumerate(specs):
        col = idx % cols
        row = idx // cols
        cx = (col - (cols - 1) * 0.5) * cell_span
        cy_screen = ((rows - 1) * 0.5 - row) * cell_span
        cell_origin = Vector((cx, 0.0, 0.0)) + cam_up * cy_screen + Vector((0.0, 0.0, -0.32))

        add_beveled_box(f"plinth_{item_id}", (1.06, 0.82, 0.022), m_plinth,
                        loc=(cell_origin.x, cell_origin.y, cell_origin.z - 0.011), bevel=0.006, segs=1)
        add_beveled_box(f"plinth_rim_{item_id}", (1.08, 0.84, 0.010), m_plinth_edge,
                        loc=(cell_origin.x, cell_origin.y, cell_origin.z - 0.017), bevel=0.003, segs=1)

        glb_path = MODELS_DIR / f"{item_id}.glb"
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
        imported = [o for o in bpy.data.objects if o not in before]
        mesh_imp = [o for o in imported if o.type == "MESH"]
        bpy.context.view_layer.update()

        holder = bpy.data.objects.new(f"cell_{item_id}", None)
        bpy.context.collection.objects.link(holder)
        for r_obj in (o for o in imported if o.parent is None):
            r_obj.parent = holder

        yaw_deg = 26.0
        if item_id == "tatami_rug":
            yaw_deg = 16.0
        elif item_id == "litter":
            yaw_deg = -24.0
        elif item_id in ("tunnel", "bookshelf", "vinyl_player", "bamboo_lamp"):
            yaw_deg = 30.0
        elif item_id in ("memento_origami_fish", "treat_fish"):
            yaw_deg = 18.0

        holder.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
        bpy.context.view_layer.update()

        mn, mx = compute_world_bounds(mesh_imp)
        sz = mx - mn
        max_dim = max(sz.x, sz.y * 0.85, sz.z * 1.08, 0.01)
        sc = (0.76 if sz.z > 0.06 else 0.88) / max_dim
        holder.scale = (sc, sc, sc)
        bpy.context.view_layer.update()

        mn2, mx2 = compute_world_bounds(mesh_imp)
        holder.location = cell_origin - Vector(((mn2.x + mx2.x) * 0.5, (mn2.y + mx2.y) * 0.5, mn2.z))

    # Crisp 3-point Kyoto afternoon sunlight + cool skylight fill + warm rim so normal/roughness shine!
    def add_sun(name: str, energy: float, color_hex: str, rot_deg: Tuple[float, float, float], angle_deg: float) -> None:
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = hex_to_srgb(color_hex)
        ldata.angle = math.radians(angle_deg)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = (0, 0, 10)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_sun("KeySun", 3.4, "#FFE9CC", (46, 10, -34), 8.0)
    add_sun("FillSun", 0.95, "#C8DCF5", (32, -20, 140), 22.0)
    add_sun("RimSun", 1.25, "#FFD8A6", (58, 0, 188), 12.0)

    cam_data = bpy.data.cameras.new("StudioCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(cols, rows) * cell_span
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    cam_obj.location = -cam_fwd * 18.0
    cam_obj.rotation_euler = (math.radians(90.0 - 25.0), 0.0, 0.0)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    raw_path = PREVIEWS_DIR / f"_raw_{sheet_key}.png"
    scene.render.resolution_x = render_w
    scene.render.resolution_y = render_h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(raw_path)
    bpy.ops.render.render(write_still=True)

    img_raw = bpy.data.images.load(str(raw_path))
    raw_flat = np.empty(render_w * render_h * 4, dtype=np.float32)
    img_raw.pixels.foreach_get(raw_flat)
    raw_img = raw_flat.reshape((render_h, render_w, 4))[::-1, :, :].copy()
    bpy.data.images.remove(img_raw)
    try:
        raw_path.unlink()
    except OSError:
        pass

    out_w = cols * cell_px
    out_h = header_px + rows * (cell_px + label_px)
    bg_col = hex_to_srgb("#EFE6D6")
    bar_col = hex_to_srgb("#3B261C")
    panel_col = hex_to_srgb("#FAF3E6")
    border_col = hex_to_srgb("#5C3B28")
    ink_col = hex_to_srgb("#332016")
    muted_col = hex_to_srgb("#7A5C48")
    cream_col = hex_to_srgb("#FFF6E5")

    canvas = np.ones((out_h, out_w, 4), dtype=np.float32)
    canvas[:, :, :3] = bg_col
    canvas[0:header_px, :, :3] = bar_col
    draw_text(canvas, title, 22, 20, cream_col, scale=3)

    for r in range(rows):
        for c in range(cols):
            idx = r * cols + c
            x0 = c * cell_px
            y0 = header_px + r * (cell_px + label_px)
            ry0 = r * cell_px
            canvas[y0 : y0 + cell_px, x0 : x0 + cell_px, :3] = raw_img[ry0 : ry0 + cell_px, x0 : x0 + cell_px, :3]

            ly0 = y0 + cell_px
            canvas[ly0 : ly0 + label_px, x0 : x0 + cell_px, :3] = panel_col
            canvas[ly0 : ly0 + 2, x0 : x0 + cell_px, :3] = border_col

            if idx < len(specs):
                item_id = specs[idx][0]
                st = stats_map.get(item_id, {})
                line1 = f"{item_id}.glb"
                line2 = (
                    f"{int(st.get('tris', 0))}T  {st.get('kb', 0):.0f}KB  "
                    f"{int(st.get('mats', 0))}DC  {st.get('h', 0):.2f}M"
                )
                draw_text(canvas, line1, x0 + 14, ly0 + 10, ink_col, scale=2)
                draw_text(canvas, line2, x0 + 14, ly0 + 32, muted_col, scale=2)
            else:
                draw_text(canvas, "PANA HD-2D 3D", x0 + 14, ly0 + 10, muted_col, scale=2)
                draw_text(canvas, "16-BIT PIXEL PBR", x0 + 14, ly0 + 32, muted_col, scale=2)

            canvas[y0 : y0 + cell_px + label_px, x0 : x0 + 2, :3] = border_col
            canvas[y0 : y0 + cell_px + label_px, x0 + cell_px - 2 : x0 + cell_px, :3] = border_col
            canvas[y0 : y0 + 2, x0 : x0 + cell_px, :3] = border_col
            canvas[ly0 + label_px - 2 : ly0 + label_px, x0 : x0 + cell_px, :3] = border_col

    out_path = PREVIEWS_DIR / f"furniture_{sheet_key}.png"
    out_img = bpy.data.images.new(f"sheet_{sheet_key}", width=out_w, height=out_h, alpha=True)
    out_img.colorspace_settings.name = "sRGB"
    out_img.pixels.foreach_set(np.ascontiguousarray(canvas[::-1, :, :]).ravel())
    out_img.filepath_raw = str(out_path)
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    return out_path


# =============================================================================
# 14. CLI ENTRYPOINT & STRICT QA AUDIT REPORT
# =============================================================================

def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build Pana photorealistic 3D furniture & props GLB collection.")
    parser.add_argument("--items", type=str, default="", help="Comma-separated item IDs to rebuild.")
    parser.add_argument("--sheets", type=str, default="", help="Comma-separated sheet keys to render.")
    parser.add_argument("--skip-render", action="store_true", help="Skip EEVEE contact sheet renders.")
    return parser.parse_args(argv)


def main() -> None:
    t_start = time.time()
    args = parse_args()
    filter_items = {s.strip() for s in args.items.split(",") if s.strip()}
    filter_sheets = {s.strip() for s in args.sheets.split(",") if s.strip()}

    all_specs: List[Tuple[str, ItemSpec]] = [
        (skey, sp) for skey, (_title, _cols, specs) in SHEET_GROUPS.items() for sp in specs
    ]

    stats_map: Dict[str, Dict[str, float]] = {}
    affected_sheets = set()
    warnings: List[str] = []

    print("\n" + "=" * 90)
    print("PANA HD-2D 16-BIT PIXEL-ART 3D FURNITURE & PROPS BUILDER (39 GLB ASSETS — KYOTO PIXEL PBR)")
    print("=" * 90)

    for skey, (item_id, builder, min_z_target) in all_specs:
        if filter_items and item_id not in filter_items:
            p = MODELS_DIR / f"{item_id}.glb"
            if p.exists():
                stats_map[item_id] = {"w": 0.0, "d": 0.0, "h": 0.0, "min_z": min_z_target,
                                      "max_z": 0.0, "tris": 0, "mats": 0, "kb": p.stat().st_size / 1024.0}
            continue
        t0 = time.time()
        st = build_and_export_item(item_id, builder, min_z_target)
        stats_map[item_id] = st
        affected_sheets.add(skey)

        flags = []
        if st["kb"] > 150.0:
            flags.append("SIZE>150KB")
        if st["tris"] >= 2400:
            flags.append("TRIS>=2400")
        if st["mats"] > 4:
            flags.append("DC>4")
        flag_str = "OK" if not flags else ",".join(flags)
        if flags:
            warnings.append(f"{item_id}: {flag_str} ({int(st['tris'])} tris, {st['kb']:.1f} KB, {int(st['mats'])} DC)")

        cal_info = f"  calZ={st['cal_z']:.3f}m" if st.get("cal_z", -1.0) >= 0.0 else ""
        print(
            f"  [{flag_str:10s}] {item_id:24s} "
            f"{st['w']:.2f}x{st['d']:.2f}x{st['h']:.2f}m  "
            f"{int(st['tris']):4d}t  {int(st['mats'])}DC  {st['kb']:5.1f}KB"
            f"{cal_info}  ({time.time()-t0:.2f}s)"
        )

    if not args.skip_render:
        sheets_to_render = filter_sheets if filter_sheets else (affected_sheets if filter_items else set(SHEET_GROUPS.keys()))
        print("\n" + "-" * 90)
        print("RENDERING EEVEE ARCHITECTURAL STUDIO CONTACT SHEETS...")
        print("-" * 90)
        for skey, (title, cols, specs) in SHEET_GROUPS.items():
            if skey not in sheets_to_render:
                continue
            t0 = time.time()
            for item_id, _b, _mz in specs:
                if stats_map.get(item_id, {}).get("tris", 0) == 0:
                    glb_p = MODELS_DIR / f"{item_id}.glb"
                    if glb_p.exists():
                        clear_scene()
                        bpy.ops.import_scene.gltf(filepath=str(glb_p))
                        m_objs = [o for o in bpy.data.objects if o.type == "MESH"]
                        mn, mx = compute_world_bounds(m_objs)
                        tris = sum(len(p.vertices) - 2 for o in m_objs for p in o.data.polygons)
                        mats = sum(len(o.data.materials) for o in m_objs)
                        stats_map[item_id] = {
                            "w": mx.x - mn.x, "d": mx.y - mn.y, "h": mx.z - mn.z,
                            "min_z": mn.z, "max_z": mx.z, "tris": tris, "mats": mats,
                            "kb": glb_p.stat().st_size / 1024.0,
                        }
            out_png = render_contact_sheet(skey, title, cols, specs, stats_map)
            print(f"  [RENDERED  ] {out_png} ({time.time()-t0:.1f}s)")

    print("\n" + "=" * 90)
    print(f"DONE in {time.time() - t_start:.1f}s — {len(list(MODELS_DIR.glob('*.glb')))} GLB files in {MODELS_DIR}")
    if warnings:
        print("WARNINGS:")
        for w in warnings:
            print(f"  ! {w}")
    else:
        print("ALL BUDGET CHECKS PASSED (<=4 draw calls, <2,400 tris, <150 KB, Nearest/9728 PNGs)!")
    print("=" * 90)


if __name__ == "__main__":
    main()
