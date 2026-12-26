"""
Pana 3D Furniture, Care, Play, Decor, Gameplay Props & Shelf Mementos Builder
=============================================================================
Blender 5.3.1 procedural glTF 2.0 (.glb) asset pipeline + EEVEE contact sheets.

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
import os
import sys
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

# =============================================================================
# 1. PATHS & GLOBAL CONSTANTS
# =============================================================================

ROOT_DIR = Path(r"C:\Users\juanb\Desktop\feline-atlas")
MODELS_DIR = ROOT_DIR / "mobile" / "assets" / "models" / "items"
PREVIEWS_DIR = ROOT_DIR / "tools" / "blender" / "previews"

PALETTE = {
    # Woods & Naturals
    "cedar_light": "#DFA971",
    "cedar_warm": "#C2804A",
    "cedar_dark": "#764A2D",
    "walnut": "#5C3822",
    "lacquer": "#392018",
    "bamboo": "#E0C382",
    "bamboo_node": "#B99754",
    "kraft": "#C89D6C",
    "kraft_dark": "#9E7347",
    "tape": "#E4C998",
    "sisal": "#D9BE8D",
    "rattan": "#C8955C",
    "rattan_dark": "#8F6335",
    "straw": "#E1C88D",
    "bark": "#61412B",
    "soil": "#4B3526",
    # Cozy Fabrics & Ceramics
    "cream": "#FAF1E2",
    "cream_warm": "#EFE0C6",
    "paper": "#FFF9EE",
    "sakura_pink": "#F4B0C0",
    "sakura_soft": "#FAD6DF",
    "sakura_deep": "#DF8298",
    "persimmon": "#D96236",
    "terracotta": "#C65A35",
    "clay": "#C86744",
    "matcha": "#56885A",
    "matcha_bright": "#6EA85C",
    "sage": "#88AE8D",
    "sage_soft": "#ACC7AF",
    "crimson": "#C43331",
    "daruma_red": "#CD312B",
    "yuzu": "#F0BF48",
    "sky": "#85BFDC",
    "mint": "#9DD3BA",
    "aqua": "#7AC7C9",
    "water_blue": "#4AC0CA",
    "indigo": "#3A4E6E",
    "indigo_soft": "#506587",
    "plum": "#7A4C63",
    "cocoa": "#3B261C",
    "ink": "#231915",
    "vinyl_black": "#1C1B1E",
    # Metals & Gameplay Props
    "brass": "#E4B348",
    "gold": "#F4C244",
    "steel": "#CDD3D8",
    "iron": "#3B3A3D",
    "ash": "#BEB9AE",
    "litter_sand": "#E6D5B4",
    "litter_moist": "#C49E5A",
    "poop_brown": "#7B4E2F",
    "biscuit": "#DC9646",
    "wet_food": "#7E4B2D",
    "kibble": "#9A6136",
    "leaf_green": "#4A8F47",
    "leaf_bright": "#6CB24D",
    "leaf_cream": "#F0F2D4",
    "lavender": "#B696CF",
    "washi_glow": "#FFE099",
    "ember": "#FF4814",
    "heater_red": "#FF3B14",
}

# =============================================================================
# 2. COLOR & PROCEDURAL NUMPY TEXTURE SYSTEM
# =============================================================================

_TEX_PIXEL_CACHE: Dict[str, Tuple[int, int, np.ndarray]] = {}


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


def _rgb_arr(hex_color: str) -> np.ndarray:
    return np.array(hex_to_srgb(hex_color), dtype=np.float32)


def _smooth_noise(h: int, w: int, scale: int, seed: int) -> np.ndarray:
    """Fast tileable bilinear value noise in [0, 1]."""
    rng = np.random.default_rng(seed)
    gh = max(2, h // scale)
    gw = max(2, w // scale)
    grid = rng.random((gh, gw), dtype=np.float32)
    ys = np.linspace(0, gh, h, endpoint=False)
    xs = np.linspace(0, gw, w, endpoint=False)
    y0 = np.floor(ys).astype(int) % gh
    x0 = np.floor(xs).astype(int) % gw
    y1 = (y0 + 1) % gh
    x1 = (x0 + 1) % gw
    fy = (ys - np.floor(ys))[:, None]
    fx = (xs - np.floor(xs))[None, :]
    # Smoothstep
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y1, x0)]
    v01 = grid[np.ix_(y0, x1)]
    v11 = grid[np.ix_(y1, x1)]
    return (v00 * (1 - fx) + v01 * fx) * (1 - fy) + (v10 * (1 - fx) + v11 * fx) * fy


def _pack_rgba_u8(rgb: np.ndarray) -> np.ndarray:
    """Convert HxWx3 float [0,1] sRGB to flat float32 RGBA (bottom-up for Blender)."""
    h, w, _ = rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    return np.ascontiguousarray(rgba[::-1, :, :]).ravel()


def get_texture_pixels(key: str, builder: Callable[[], np.ndarray]) -> Tuple[int, int, np.ndarray]:
    if key not in _TEX_PIXEL_CACHE:
        rgb = builder()
        h, w, _ = rgb.shape
        _TEX_PIXEL_CACHE[key] = (w, h, _pack_rgba_u8(rgb))
    return _TEX_PIXEL_CACHE[key]


def tex_wood(base_hex: str, dark_hex: str, seed: int = 1, vertical: bool = False) -> np.ndarray:
    n = 96
    base = _rgb_arr(base_hex)
    dark = _rgb_arr(dark_hex)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    if vertical:
        x, y = y, x
    warp = _smooth_noise(n, n, 12, seed) * 0.28 + _smooth_noise(n, n, 6, seed + 11) * 0.08
    rings = np.sin((y * 10.0 + warp * 4.5) * 2.0 * math.pi) * 0.5 + 0.5
    fine = _smooth_noise(n, n, 4, seed + 23) * 0.25
    t = np.clip(rings * 0.55 + fine * 0.45, 0.0, 1.0)[:, :, None]
    return base * (1.0 - t * 0.42) + dark * (t * 0.42)


def tex_cardboard() -> np.ndarray:
    n = 96
    base = _rgb_arr(PALETTE["kraft"])
    dark = _rgb_arr(PALETTE["kraft_dark"])
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    flute = (np.sin(x * 24.0 * 2.0 * math.pi) * 0.5 + 0.5) * 0.26
    speck = _smooth_noise(n, n, 4, 41) * 0.16 + _smooth_noise(n, n, 2, 42) * 0.10
    t = np.clip(flute + speck, 0.0, 1.0)[:, :, None]
    return base * (1.0 - t * 0.45) + dark * (t * 0.45)


def tex_rattan(base_hex: str = PALETTE["rattan"], dark_hex: str = PALETTE["rattan_dark"]) -> np.ndarray:
    n = 96
    base = _rgb_arr(base_hex)
    dark = _rgb_arr(dark_hex)
    hi = np.clip(base * 1.12, 0.0, 1.0)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    cells = 8.0
    gx = (x * cells) % 1.0
    gy = (y * cells) % 1.0
    ix = np.floor(x * cells).astype(int)
    iy = np.floor(y * cells).astype(int)
    checker = (ix + iy) % 2
    horiz = np.sin(gx * math.pi) * (0.65 + 0.35 * np.sin(gy * math.pi))
    vert = np.sin(gy * math.pi) * (0.65 + 0.35 * np.sin(gx * math.pi))
    weave = np.where(checker == 0, horiz, vert)
    grain = _smooth_noise(n, n, 4, 71) * 0.10
    v = np.clip(weave + grain - 0.05, 0.0, 1.0)[:, :, None]
    return dark * (1.0 - v) + hi * v


def tex_straw_braid() -> np.ndarray:
    n = 96
    base = _rgb_arr(PALETTE["straw"])
    dark = _rgb_arr("#B2945B")
    hi = _rgb_arr("#F3E2B3")
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    row = np.floor(y * 16.0)
    phase = (x * 12.0 + (row % 2) * 0.5) * 2.0 * math.pi
    braid = (np.sin(phase) * 0.5 + 0.5) * (0.45 + 0.55 * np.sin((y * 16.0 % 1.0) * math.pi))
    noise = _smooth_noise(n, n, 4, 88) * 0.12
    v = np.clip(braid + noise, 0.0, 1.0)[:, :, None]
    return dark * (1.0 - v) + (base * 0.6 + hi * 0.4) * v


def tex_sisal() -> np.ndarray:
    n = 96
    base = _rgb_arr(PALETTE["sisal"])
    dark = _rgb_arr("#9F8150")
    hi = _rgb_arr("#ECDBB2")
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    coil = np.sin(y * 20.0 * 2.0 * math.pi) * 0.5 + 0.5
    twist = np.sin((x * 14.0 + y * 20.0) * 2.0 * math.pi) * 0.25 + 0.75
    fibers = _smooth_noise(n, n, 2, 95) * 0.14
    v = np.clip(coil * twist * 0.85 + fibers, 0.0, 1.0)[:, :, None]
    return dark * (1.0 - v) + (base * 0.5 + hi * 0.5) * v


def tex_quilt(base_hex: str, seam_hex: str, tiles: int = 4) -> np.ndarray:
    n = 96
    base = _rgb_arr(base_hex)
    seam = _rgb_arr(seam_hex)
    hi = np.clip(base * 1.09, 0.0, 1.0)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    u = (x * tiles) % 1.0
    v = (y * tiles) % 1.0
    puff = (np.sin(u * math.pi) * np.sin(v * math.pi)) ** 0.55
    weave = _smooth_noise(n, n, 2, 105) * 0.06
    val = np.clip(puff + weave - 0.03, 0.0, 1.0)[:, :, None]
    return seam * (1.0 - val) + hi * val


def tex_knit(base_hex: str) -> np.ndarray:
    n = 80
    base = _rgb_arr(base_hex)
    dark = base * 0.86
    hi = np.clip(base * 1.06, 0.0, 1.0)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    u = (x * 12.0) % 1.0
    v = (y * 12.0) % 1.0
    chevron = np.sin((v + np.abs(u - 0.5) * 1.4) * 2.0 * math.pi) * 0.5 + 0.5
    rib = np.sin(u * math.pi) * 0.4 + 0.6
    fuzz = _smooth_noise(n, n, 2, 117) * 0.10
    t = np.clip(chevron * rib * 0.82 + fuzz, 0.0, 1.0)[:, :, None]
    return dark * (1.0 - t) + hi * t


def tex_linen(base_hex: str) -> np.ndarray:
    n = 64
    base = _rgb_arr(base_hex)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    wx = np.sin(x * 24.0 * 2.0 * math.pi) * 0.04
    wy = np.sin(y * 24.0 * 2.0 * math.pi) * 0.04
    slub = (_smooth_noise(n, n, 4, 131) - 0.5) * 0.09
    factor = np.clip(1.0 + wx + wy + slub, 0.84, 1.12)[:, :, None]
    return np.clip(base * factor, 0.0, 1.0)


def tex_yarn(base_hex: str, seed: int = 140) -> np.ndarray:
    n = 36
    base = _rgb_arr(base_hex)
    dark = base * 0.74
    hi = np.clip(base * 1.12, 0.0, 1.0)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    s1 = np.sin((x * 6.0 + y * 5.0) * 2.0 * math.pi) * 0.5 + 0.5
    s2 = np.sin((x * 5.0 - y * 6.0) * 2.0 * math.pi) * 0.5 + 0.5
    mask = (_smooth_noise(n, n, 9, seed) > 0.5).astype(np.float32)
    strand = s1 * mask + s2 * (1.0 - mask)
    fuzz = _smooth_noise(n, n, 2, seed + 5) * 0.12
    t = np.clip(strand * 0.78 + fuzz, 0.0, 1.0)[:, :, None]
    return dark * (1.0 - t) + hi * t


def tex_litter_sand(base_hex: str, speck_dark: str, speck_light: str, seed: int = 160) -> np.ndarray:
    n = 96
    rng = np.random.default_rng(seed)
    base = _rgb_arr(base_hex)
    dark = _rgb_arr(speck_dark)
    light = _rgb_arr(speck_light)
    grain = _smooth_noise(n, n, 4, seed) * 0.25 + _smooth_noise(n, n, 2, seed + 3) * 0.25
    micro = rng.random((n, n), dtype=np.float32)
    col = np.broadcast_to(base, (n, n, 3)).copy()
    col = col * (0.86 + grain[:, :, None] * 0.28)
    col = np.where((micro > 0.86)[:, :, None], light, col)
    col = np.where((micro < 0.14)[:, :, None], dark, col)
    return np.clip(col, 0.0, 1.0)


def tex_wet_food(base_hex: str = PALETTE["wet_food"]) -> np.ndarray:
    n = 80
    base = _rgb_arr(base_hex)
    dark = base * 0.62
    light = _rgb_arr("#B87B48")
    n1 = _smooth_noise(n, n, 8, 180)
    n2 = _smooth_noise(n, n, 4, 181)
    n3 = _smooth_noise(n, n, 2, 182)
    t = np.clip(n1 * 0.45 + n2 * 0.35 + n3 * 0.20, 0.0, 1.0)[:, :, None]
    return np.clip(dark * (1.0 - t) + light * t * 0.85 + base * 0.15, 0.0, 1.0)


def tex_taiyaki() -> np.ndarray:
    n = 80
    base = _rgb_arr("#E6AA4E")
    crust = _rgb_arr("#B5732A")
    hi = _rgb_arr("#F5CA76")
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    gx = np.abs(np.sin(x * 9.0 * math.pi))
    gy = np.abs(np.sin(y * 9.0 * math.pi))
    waffle = np.clip(np.minimum(gx, gy) * 1.4, 0.0, 1.0)
    noise = _smooth_noise(n, n, 4, 195) * 0.14
    t = np.clip(waffle * 0.82 + noise, 0.0, 1.0)[:, :, None]
    return crust * (1.0 - t) + (base * 0.5 + hi * 0.5) * t


def tex_stripe_fabric(col_a: str, col_b: str, stripes: int = 8) -> np.ndarray:
    n = 80
    ca = _rgb_arr(col_a)
    cb = _rgb_arr(col_b)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    band = ((np.floor(x * stripes) % 2) == 0)[:, :, None]
    weave = 0.94 + _smooth_noise(n, n, 2, 205) * 0.10
    return np.clip(np.where(band, ca, cb) * weave[:, :, None], 0.0, 1.0)


def tex_washi_gold(base_hex: str, fleck_hex: str = "#F5CB58") -> np.ndarray:
    n = 96
    rng = np.random.default_rng(215)
    base = _rgb_arr(base_hex)
    fleck = _rgb_arr(fleck_hex)
    fibers = 0.92 + _smooth_noise(n, n, 4, 216) * 0.14
    col = np.clip(base[None, None, :] * fibers[:, :, None], 0.0, 1.0)
    spots = _smooth_noise(n, n, 4, 217) * rng.random((n, n), dtype=np.float32)
    col = np.where((spots > 0.72)[:, :, None], fleck, col)
    return col


def tex_vinyl() -> np.ndarray:
    n = 96
    base = _rgb_arr(PALETTE["vinyl_black"])
    hi = _rgb_arr("#34333A")
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    r = np.hypot(x - 0.5, y - 0.5)
    grooves = (np.sin(r * 76.0 * math.pi) * 0.5 + 0.5) * 0.45
    sheen = (np.abs(np.cos(np.arctan2(y - 0.5, x - 0.5) * 2.0)) ** 3) * 0.35
    t = np.clip(grooves + sheen, 0.0, 1.0)[:, :, None]
    return base * (1.0 - t) + hi * t


def tex_ceramic_speckle(base_hex: str, speck_hex: str = "#5A473A", seed: int = 230) -> np.ndarray:
    n = 80
    rng = np.random.default_rng(seed)
    base = _rgb_arr(base_hex)
    speck = _rgb_arr(speck_hex)
    glaze = 0.95 + _smooth_noise(n, n, 12, seed) * 0.09
    col = np.clip(base[None, None, :] * glaze[:, :, None], 0.0, 1.0)
    dots = rng.random((n, n), dtype=np.float32)
    col = np.where((dots < 0.025)[:, :, None], speck, col)
    return col


def tex_spider_leaf() -> np.ndarray:
    n = 64
    edge = _rgb_arr(PALETTE["leaf_green"])
    mid = _rgb_arr(PALETTE["leaf_cream"])
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    dist = np.abs(x - 0.5) * 2.0
    stripe = np.clip((0.46 - dist) / 0.14, 0.0, 1.0)[:, :, None]
    tip_var = (0.92 + 0.14 * y)[:, :, None]
    return np.clip((edge * (1.0 - stripe) + mid * stripe) * tip_var, 0.0, 1.0)


def tex_biscuit() -> np.ndarray:
    n = 80
    base = _rgb_arr(PALETTE["biscuit"])
    toasted = _rgb_arr("#AD6727")
    crumb = _smooth_noise(n, n, 4, 245) * 0.3 + _smooth_noise(n, n, 2, 246) * 0.25
    t = np.clip(crumb, 0.0, 1.0)[:, :, None]
    return base * (1.0 - t * 0.4) + toasted * (t * 0.4)


# =============================================================================
# 3. MATERIAL FACTORY (BLENDER 5.3.1 + GLTF 2.0 PBR)
# =============================================================================

_SCENE_MATS: Dict[str, bpy.types.Material] = {}


def reset_material_cache() -> None:
    _SCENE_MATS.clear()


def make_mat(
    name: str,
    color_hex: str,
    roughness: float = 0.65,
    metallic: float = 0.0,
    emission_hex: Optional[str] = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
    tex_key: Optional[str] = None,
    tex_builder: Optional[Callable[[], np.ndarray]] = None,
) -> bpy.types.Material:
    if name in _SCENE_MATS and _SCENE_MATS[name].name in bpy.data.materials:
        return _SCENE_MATS[name]

    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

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

    if tex_key and tex_builder:
        w, h, flat = get_texture_pixels(tex_key, tex_builder)
        img = bpy.data.images.get(tex_key)
        if img is None:
            img = bpy.data.images.new(tex_key, width=w, height=h, alpha=True)
            img.colorspace_settings.name = "sRGB"
            img.pixels.foreach_set(flat)
            img.pack()
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        tex_node.location = (-320, 260)
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

    _SCENE_MATS[name] = mat
    return mat


def mat_cedar_warm() -> bpy.types.Material:
    return make_mat("CedarWarm", PALETTE["cedar_warm"], 0.44, 0.0,
                    tex_key="tex_cedar_warm",
                    tex_builder=lambda: tex_wood(PALETTE["cedar_warm"], PALETTE["cedar_dark"], 1))


def mat_cedar_light() -> bpy.types.Material:
    return make_mat("CedarLight", PALETTE["cedar_light"], 0.46, 0.0,
                    tex_key="tex_cedar_light",
                    tex_builder=lambda: tex_wood(PALETTE["cedar_light"], "#B47A46", 2))


def mat_cedar_dark() -> bpy.types.Material:
    return make_mat("CedarDark", PALETTE["cedar_dark"], 0.42, 0.0,
                    tex_key="tex_cedar_dark",
                    tex_builder=lambda: tex_wood(PALETTE["cedar_dark"], "#4D2D19", 3))


def mat_walnut() -> bpy.types.Material:
    return make_mat("Walnut", PALETTE["walnut"], 0.34, 0.0,
                    tex_key="tex_walnut",
                    tex_builder=lambda: tex_wood(PALETTE["walnut"], "#361E11", 4))


def mat_bamboo() -> bpy.types.Material:
    return make_mat("Bamboo", PALETTE["bamboo"], 0.42, 0.0,
                    tex_key="tex_bamboo",
                    tex_builder=lambda: tex_wood(PALETTE["bamboo"], PALETTE["bamboo_node"], 5, vertical=True))


def mat_lacquer() -> bpy.types.Material:
    return make_mat("LacquerDark", PALETTE["lacquer"], 0.24, 0.04)


def mat_rattan() -> bpy.types.Material:
    return make_mat("Rattan", PALETTE["rattan"], 0.78, 0.0,
                    tex_key="tex_rattan", tex_builder=tex_rattan)


def mat_sisal() -> bpy.types.Material:
    return make_mat("Sisal", PALETTE["sisal"], 0.90, 0.0,
                    tex_key="tex_sisal", tex_builder=tex_sisal)


def mat_cream_knit() -> bpy.types.Material:
    return make_mat("CreamKnit", PALETTE["cream"], 0.90, 0.0,
                    tex_key="tex_cream_knit", tex_builder=lambda: tex_knit(PALETTE["cream"]))


def mat_cream_ceramic() -> bpy.types.Material:
    return make_mat("CreamCeramic", PALETTE["cream"], 0.24, 0.0,
                    tex_key="tex_cream_cer",
                    tex_builder=lambda: tex_ceramic_speckle(PALETTE["cream"], "#B5A38C", 231))


def mat_brass() -> bpy.types.Material:
    return make_mat("Brass", PALETTE["brass"], 0.18, 0.92)


def mat_gold() -> bpy.types.Material:
    return make_mat("Gold", PALETTE["gold"], 0.15, 0.94)


def mat_steel() -> bpy.types.Material:
    return make_mat("Steel", PALETTE["steel"], 0.24, 0.88)


def mat_water() -> bpy.types.Material:
    return make_mat("WaterAqua", PALETTE["water_blue"], 0.05, 0.02, alpha=0.76)


# =============================================================================
# 4. BMESH GEOMETRY PRIMITIVES (SMOOTH, BEVELED, ZERO CRUDE BLOCKS)
# =============================================================================

def _assign_uv(bm: bmesh.types.BMesh, uv_scale: float = 2.0, uv_mode: str = "BOX") -> None:
    uv_layer = bm.loops.layers.uv.get("UVMap")
    if uv_layer is None:
        uv_layer = bm.loops.layers.uv.new("UVMap")
    if uv_mode == "KEEP":
        return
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
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_uv(bm, uv_scale=uv_scale, uv_mode=uv_mode)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    else:
        mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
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
    bevel: float = 0.010,
    segs: int = 2,
    uv_scale: float = 2.0,
    smooth: bool = True,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    max_bev = min(sx, sy, sz) * 0.42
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
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth, uv_scale=uv_scale)


def add_cylinder(
    name: str,
    r_bot: float,
    r_top: float,
    height: float,
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    segs: int = 20,
    bevel: float = 0.004,
    uv_scale: float = 2.5,
    uv_mode: str = "CYLINDER",
    smooth: bool = True,
) -> bpy.types.Object:
    """Cylinder centered at Z=0..height (bottom at Z=0 local) with soft beveled caps."""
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
                segments=2,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth, uv_scale=uv_scale, uv_mode=uv_mode)


def add_lathe(
    name: str,
    profile_rz: Sequence[Tuple[float, float]],
    mat: bpy.types.Material,
    segs: int = 24,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale_xy: Tuple[float, float] = (1.0, 1.0),
    cap_bottom: bool = True,
    cap_top: bool = False,
    uv_scale: float = 2.5,
    uv_mode: str = "CYLINDER",
    smooth: bool = True,
) -> bpy.types.Object:
    bm = bmesh.new()
    sx, sy = scale_xy
    rings: List[List[bmesh.types.BMVert]] = []
    for r, z in profile_rz:
        if r <= 1e-5:
            v = bm.verts.new((0.0, 0.0, z))
            rings.append([v])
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

    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth, uv_scale=uv_scale, uv_mode=uv_mode)


def add_sphere_blob(
    name: str,
    radius: float,
    mat: bpy.types.Material,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    segs: int = 18,
    rings: int = 12,
    noise_amp: float = 0.0,
    noise_freq: float = 3.5,
    seed: int = 0,
    flat_bottom_z: Optional[float] = None,
    uv_scale: float = 3.0,
    smooth: bool = True,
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
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=smooth, uv_scale=uv_scale)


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
    segs_u: int = 28,
    segs_v: int = 14,
    uv_scale: float = 2.0,
) -> bpy.types.Object:
    """Sculpted plump cushion/pillow sitting with bottom at local Z=0."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs_u, v_segments=segs_v, radius=1.0)
    p_exp = 2.0 + squareness * 2.2  # superellipse squareness
    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        # Superellipse radial mapping in XY
        r_xy = math.hypot(nx, ny)
        if r_xy > 1e-5 and squareness > 0.0:
            cx, cy = nx / r_xy, ny / r_xy
            denom = (abs(cx) ** p_exp + abs(cy) ** p_exp) ** (1.0 / p_exp)
            nx = (cx / denom) * r_xy
            ny = (cy / denom) * r_xy
        # Flatten bottom softly, puff top
        z_norm = nz
        if z_norm < 0.0:
            z_norm = -((-z_norm) ** 0.68) * 0.45
        else:
            z_norm = (z_norm ** 0.78) * 1.0
        # Optional center tufted dimple
        if dimple > 0.0:
            d2 = nx * nx + ny * ny
            pinch = math.exp(-d2 * 6.5) * dimple
            if z_norm > 0.0:
                z_norm -= pinch
            else:
                z_norm += pinch * 0.35
        v.co = Vector((nx * rx, ny * ry, (z_norm + 0.45) / 1.45 * rz))
    return create_mesh_obj(name, bm, mat, loc=loc, rot=rot, smooth=True, uv_scale=uv_scale)


def add_tube(
    name: str,
    points: Sequence[Tuple[float, float, float]],
    radii: Sequence[float] | float,
    mat: bpy.types.Material,
    segs: int = 10,
    cap_ends: bool = True,
    ellipse_ratio: float = 1.0,
    uv_scale: float = 3.0,
    smooth: bool = True,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """Parallel-transport (Bishop frame) twist-free swept tube along 3D polyline."""
    pts = [Vector(p) for p in points]
    n_pts = len(pts)
    r_list = [float(radii)] * n_pts if isinstance(radii, (int, float)) else [float(r) for r in radii]

    tangents = []
    for i in range(n_pts):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n_pts - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized() if t.length > 1e-6 else Vector((0, 0, 1)))

    # Initial frame
    t0 = tangents[0]
    ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
    n_vec = t0.cross(ref).normalized()
    b_vec = t0.cross(n_vec).normalized()

    bm = bmesh.new()
    rings: List[List[bmesh.types.BMVert]] = []
    for i in range(n_pts):
        if i > 0:
            prev_t = tangents[i - 1]
            cur_t = tangents[i]
            axis = prev_t.cross(cur_t)
            if axis.length > 1e-6:
                ang = math.acos(max(-1.0, min(1.0, prev_t.dot(cur_t))))
                rot_m = Matrix.Rotation(ang, 3, axis.normalized())
                n_vec = (rot_m @ n_vec).normalized()
                b_vec = cur_t.cross(n_vec).normalized()

        r = r_list[i]
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / segs
            offset = n_vec * (math.cos(a) * r) + b_vec * (math.sin(a) * r * ellipse_ratio)
            ring.append(bm.verts.new(pts[i] + offset))
        rings.append(ring)

    for i in range(n_pts - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))

    if cap_ends and segs >= 3:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

    return create_mesh_obj(name, bm, mat, loc=loc, smooth=smooth, uv_scale=uv_scale)


def add_ribbon_leaf(
    name: str,
    points: Sequence[Tuple[float, float, float]],
    widths: Sequence[float],
    mat: bpy.types.Material,
    fold: float = 0.18,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """Organic gracefully arched leaf blade with subtle V-crease and proper ribbon UVs."""
    pts = [Vector(p) for p in points]
    n_pts = len(pts)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    rows: List[Tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0, 0, 1))
        side = t.cross(up)
        if side.length < 1e-4:
            side = Vector((1, 0, 0))
        else:
            side.normalize()
        normal = side.cross(t).normalized()
        w = widths[i] * 0.5
        v_left = bm.verts.new(p - side * w + normal * (w * fold))
        v_mid = bm.verts.new(p - normal * (w * fold * 0.4))
        v_right = bm.verts.new(p + side * w + normal * (w * fold))
        rows.append((v_left, v_mid, v_right))

    for i in range(n_pts - 1):
        v0 = i / (n_pts - 1)
        v1 = (i + 1) / (n_pts - 1)
        l0, m0, r0 = rows[i]
        l1, m1, r1 = rows[i + 1]
        f1 = bm.faces.new((l0, m0, m1, l1))
        f2 = bm.faces.new((m0, r0, r1, m1))
        for loop, uv in zip(f1.loops, [(0.0, v0), (0.5, v0), (0.5, v1), (0.0, v1)]):
            loop[uv_layer].uv = uv
        for loop, uv in zip(f2.loops, [(0.5, v0), (1.0, v0), (1.0, v1), (0.5, v1)]):
            loop[uv_layer].uv = uv

    return create_mesh_obj(name, bm, mat, loc=loc, smooth=True, uv_mode="KEEP")


def rounded_rect_loop(
    w: float, d: float, corner_r: float, segs_corner: int = 5, edge_subdivs: int = 1
) -> List[Tuple[float, float]]:
    """CCW 2D loop of (x, y) around a rounded rectangle centered at (0,0), with optional straight-edge subdivisions."""
    hw = w * 0.5
    hd = d * 0.5
    r = min(corner_r, hw * 0.9, hd * 0.9)
    cx = hw - r
    cy = hd - r
    corners = [
        (cx, -cy, -math.pi * 0.5, 0.0),
        (cx, cy, 0.0, math.pi * 0.5),
        (-cx, cy, math.pi * 0.5, math.pi),
        (-cx, -cy, math.pi, math.pi * 1.5),
    ]
    pts: List[Tuple[float, float]] = []
    for ci, (ox, oy, a0, a1) in enumerate(corners):
        # Corner arc (inclusive of end point so we can interpolate straight edge cleanly)
        arc = []
        for i in range(segs_corner + 1):
            a = a0 + (a1 - a0) * (i / segs_corner)
            arc.append((ox + math.cos(a) * r, oy + math.sin(a) * r))
        pts.extend(arc[:-1])
        # Next corner's start point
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
    flare_top: float = 1.03,
    segs_corner: int = 5,
    edge_subdivs: int = 1,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    uv_scale: float = 2.0,
) -> bpy.types.Object:
    """Hollow rounded-rectangle tray/basin with optional smooth front entry dip (at -Y)."""
    outer_pts = rounded_rect_loop(w, d, corner_r, segs_corner, edge_subdivs=edge_subdivs)
    inner_pts = rounded_rect_loop(
        w - wall_t * 2.0, d - wall_t * 2.0, max(0.01, corner_r - wall_t), segs_corner, edge_subdivs=edge_subdivs
    )
    n = len(outer_pts)

    def top_z_for_xy(x: float, y: float) -> float:
        if h_front is None:
            return h_back
        if y >= -d * 0.05:
            return h_back
        y_frac = max(0.0, min(1.0, (-y - d * 0.05) / (d * 0.42)))
        # Smooth flat-bottom U-shaped cat walk-in dip across the central front span!
        ax = abs(x) / (w * 0.36)
        x_entry = 1.0 if ax <= 0.55 else max(0.0, 1.0 - ((ax - 0.55) / 0.55) ** 2.0)
        dip_w = (y_frac ** 1.2) * (x_entry * x_entry * (3.0 - 2.0 * x_entry))
        return h_back * (1.0 - dip_w) + h_front * dip_w

    bm = bmesh.new()
    # Rings: 0=outer_bot, 1=outer_mid, 2=outer_top, 3=inner_top, 4=inner_bot
    rings: List[List[bmesh.types.BMVert]] = [[] for _ in range(5)]
    for i in range(n):
        ox, oy = outer_pts[i]
        ix, iy = inner_pts[i]
        tz = top_z_for_xy(ox, oy)
        rings[0].append(bm.verts.new((ox * 0.96, oy * 0.96, 0.0)))
        rings[1].append(bm.verts.new((ox, oy, tz * 0.45)))
        rings[2].append(bm.verts.new((ox * flare_top, oy * flare_top, tz)))
        rings[3].append(bm.verts.new((ix * flare_top, iy * flare_top, tz)))
        rings[4].append(bm.verts.new((ix * 0.96, iy * 0.96, floor_t)))

    for r_idx in range(4):
        ra, rb = rings[r_idx], rings[r_idx + 1]
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))

    # Cap bottom outside & inside floor
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[4])

    return create_mesh_obj(name, bm, mat, loc=loc, smooth=True, uv_scale=uv_scale)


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
    flare_top: float = 1.03,
    segs_corner: int = 5,
    edge_subdivs: int = 1,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """Clip-on rounded collar rim hugging the top edge of add_rounded_basin."""
    outer_pts = rounded_rect_loop(w, d, corner_r, segs_corner, edge_subdivs=edge_subdivs)
    n = len(outer_pts)

    def top_z_for_xy(x: float, y: float) -> float:
        if h_front is None:
            return h_back
        if y >= -d * 0.05:
            return h_back
        y_frac = max(0.0, min(1.0, (-y - d * 0.05) / (d * 0.42)))
        ax = abs(x) / (w * 0.36)
        x_entry = 1.0 if ax <= 0.55 else max(0.0, 1.0 - ((ax - 0.55) / 0.55) ** 2.0)
        dip_w = (y_frac ** 1.2) * (x_entry * x_entry * (3.0 - 2.0 * x_entry))
        return h_back * (1.0 - dip_w) + h_front * dip_w

    bm = bmesh.new()
    # Sweep an oval cross-section around the perimeter loop
    loop3d: List[Vector] = []
    for ox, oy in outer_pts:
        tz = top_z_for_xy(ox, oy)
        loop3d.append(Vector((ox * flare_top * 0.985, oy * flare_top * 0.985, tz + collar_h * 0.45)))

    sec_segs = 8
    rx = wall_t * 0.72
    rz = collar_h * 0.62
    rings = []
    for i in range(n):
        p = loop3d[i]
        p_prev = loop3d[(i - 1) % n]
        p_next = loop3d[(i + 1) % n]
        tang = (p_next - p_prev).normalized()
        out_dir = Vector((tang.y, -tang.x, 0.0)).normalized()
        up_dir = Vector((0.0, 0.0, 1.0))
        ring = []
        for s in range(sec_segs):
            a = (2.0 * math.pi * s) / sec_segs
            ring.append(bm.verts.new(p + out_dir * (math.cos(a) * rx) + up_dir * (math.sin(a) * rz)))
        rings.append(ring)

    for i in range(n):
        ra, rb = rings[i], rings[(i + 1) % n]
        for s in range(sec_segs):
            ns = (s + 1) % sec_segs
            bm.faces.new((ra[s], rb[s], rb[ns], ra[ns]))

    return create_mesh_obj(name, bm, mat, loc=loc, smooth=True, uv_scale=2.5)


def add_tassel(prefix: str, corner_xy: Tuple[float, float], z: float, mat: bpy.types.Material) -> List[bpy.types.Object]:
    cx, cy = corner_xy
    ang = math.atan2(cy, cx)
    dx, dy = math.cos(ang), math.sin(ang)
    objs = []
    # Cord loop
    p0 = (cx, cy, z + 0.018)
    p1 = (cx + dx * 0.022, cy + dy * 0.022, z + 0.014)
    p2 = (cx + dx * 0.042, cy + dy * 0.042, z + 0.009)
    objs.append(add_tube(f"{prefix}_cord", [p0, p1, p2], 0.0055, mat, segs=6))
    # Tassel bell lying gently outward on floor
    t_center = (cx + dx * 0.048, cy + dy * 0.048, z + 0.011)
    objs.append(
        add_lathe(
            f"{prefix}_skirt",
            [(0.006, 0.0), (0.011, 0.008), (0.007, 0.014), (0.014, 0.036), (0.016, 0.050), (0.0, 0.052)],
            mat,
            segs=10,
            loc=t_center,
            rot=(math.pi * 0.5, 0.0, ang - math.pi * 0.5),
            cap_bottom=True,
            cap_top=False,
        )
    )
    return objs


def add_teacup(prefix: str, loc: Tuple[float, float, float], cup_mat: bpy.types.Material,
               tea_hex: str = PALETTE["matcha_bright"], scale: float = 1.0) -> List[bpy.types.Object]:
    objs = []
    prof = [
        (0.024 * scale, 0.0),
        (0.026 * scale, 0.008 * scale),
        (0.038 * scale, 0.022 * scale),
        (0.041 * scale, 0.056 * scale),
        (0.039 * scale, 0.062 * scale),
        (0.035 * scale, 0.062 * scale),
        (0.034 * scale, 0.024 * scale),
        (0.0, 0.014 * scale),
    ]
    objs.append(add_lathe(f"{prefix}_cup", prof, cup_mat, segs=18, loc=loc, cap_bottom=True))
    m_tea = make_mat(f"{prefix}_tea_mat", tea_hex, 0.14, 0.0)
    objs.append(
        add_cylinder(
            f"{prefix}_tea",
            0.034 * scale,
            0.035 * scale,
            0.006 * scale,
            m_tea,
            loc=(loc[0], loc[1], loc[2] + 0.046 * scale),
            segs=16,
            bevel=0.001,
        )
    )
    return objs


def add_taiyaki_fish(prefix: str, loc: Tuple[float, float, float],
                     rot: Tuple[float, float, float] = (0.0, 0.0, 0.0),
                     scale: float = 1.0) -> List[bpy.types.Object]:
    """Adorable plump golden Taiyaki waffle fish (used in toy.glb and teatable.glb!)."""
    m_body = make_mat("TaiyakiWaffle", "#E5A84B", 0.78, 0.0,
                      tex_key="tex_taiyaki", tex_builder=tex_taiyaki)
    m_fin = make_mat("TaiyakiFin", "#D59139", 0.80, 0.0)
    m_eye = make_mat("TaiyakiEye", PALETTE["cocoa"], 0.35, 0.0)
    m_cheek = make_mat("TaiyakiCheek", PALETTE["sakura_deep"], 0.80, 0.0)

    objs = []
    # Main sculpted plump fish body
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        # Fish length along X (-0.11 to +0.09), plump height along Z, chubby thickness along Y
        t = (x + 1.0) * 0.5  # 0=tail, 1=nose
        belly = math.sin(max(0.0, min(1.0, t)) * math.pi) ** 0.75
        if x < -0.55:
            # Pinch tail peduncle then flare scalloped tail fin
            flare = ((-x - 0.55) / 0.45)
            z_scale = 0.022 + flare * 0.048
            y_scale = 0.012 + (1.0 - flare) * 0.012
            if abs(z) < 0.25 and x < -0.82:
                x += 0.14  # cute V-notch in tail
        else:
            z_scale = 0.068 * max(0.32, belly)
            y_scale = 0.042 * max(0.28, belly)
        v.co = Vector((x * 0.125 * scale, y * y_scale * scale, z * z_scale * scale))

    objs.append(create_mesh_obj(f"{prefix}_body", bm, m_body, smooth=True, uv_scale=8.0))
    # Dorsal fin
    objs.append(add_sphere_blob(f"{prefix}_dorsal", 0.026 * scale, m_fin,
                                loc=(0.005 * scale, 0.0, 0.062 * scale),
                                scale=(1.5, 0.32, 0.65), segs=12, rings=8))
    # Belly fin
    objs.append(add_sphere_blob(f"{prefix}_ventral", 0.019 * scale, m_fin,
                                loc=(-0.010 * scale, 0.0, -0.056 * scale),
                                scale=(1.3, 0.32, 0.55), segs=10, rings=8))
    # Cute eyes & rosy cheeks on both sides
    for side in (-1.0, 1.0):
        objs.append(add_sphere_blob(f"{prefix}_eye_{side}", 0.0085 * scale, m_eye,
                                    loc=(0.072 * scale, side * 0.030 * scale, 0.016 * scale),
                                    segs=10, rings=8))
        objs.append(add_sphere_blob(f"{prefix}_cheek_{side}", 0.009 * scale, m_cheek,
                                    loc=(0.056 * scale, side * 0.034 * scale, -0.004 * scale),
                                    scale=(1.1, 0.4, 0.8), segs=8, rings=6))

    # Transform whole group cleanly (flush view_layer first so local loc/rot/scale are in matrix_world!)
    bpy.context.view_layer.update()
    rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
    trans_m = Matrix.Translation(loc) @ rot_m
    for o in objs:
        o.matrix_world = trans_m @ o.matrix_world
    return objs


def add_yarn_ball(prefix: str, radius: float, color_hex: str,
                  loc: Tuple[float, float, float], seed: int = 1,
                  with_tail: bool = False, compact: bool = False) -> List[bpy.types.Object]:
    m_yarn = make_mat(f"Yarn_{color_hex}", color_hex, 0.90, 0.0,
                      tex_key=f"tex_yarn_{color_hex}",
                      tex_builder=lambda c=color_hex, s=seed: tex_yarn(c, s))
    objs = [
        add_sphere_blob(f"{prefix}_core", radius, m_yarn, loc=loc,
                        segs=12 if compact else 15, rings=9 if compact else 11,
                        noise_amp=0.04, noise_freq=4.0, seed=seed, uv_scale=5.5)
    ]
    # Add 2 crisscrossed wound yarn belt bands for unmistakable 3D silhouette
    b_segs = 10 if compact else 16
    c_segs = 5 if compact else 6
    for idx, (rx, ry, rz) in enumerate([(0.35, 0.2, seed * 0.7), (-0.45, 0.8, seed * 1.1)]):
        bm = bmesh.new()
        r_maj = radius * 0.97
        r_min = radius * 0.14
        rings = []
        for i in range(b_segs):
            a = 2.0 * math.pi * i / b_segs
            c = Vector((math.cos(a) * r_maj, math.sin(a) * r_maj, 0.0))
            rad_dir = Vector((math.cos(a), math.sin(a), 0.0))
            ring = []
            for j in range(c_segs):
                b = 2.0 * math.pi * j / c_segs
                ring.append(bm.verts.new(c + rad_dir * (math.cos(b) * r_min) + Vector((0, 0, math.sin(b) * r_min))))
            rings.append(ring)
        for i in range(b_segs):
            ra, rb = rings[i], rings[(i + 1) % b_segs]
            for j in range(c_segs):
                nj = (j + 1) % c_segs
                bm.faces.new((ra[j], rb[j], rb[nj], ra[nj]))
        objs.append(create_mesh_obj(f"{prefix}_band_{idx}", bm, m_yarn, loc=loc, rot=(rx, ry, rz), uv_scale=5.0))

    if with_tail:
        lx, ly, lz = loc
        pts = [
            (lx + radius * 0.7, ly - radius * 0.4, max(0.008, lz - radius * 0.5)),
            (lx + radius * 1.15, ly - radius * 0.85, 0.012),
            (lx + radius * 1.45, ly - radius * 0.45, 0.008),
            (lx + radius * 1.75, ly - radius * 0.75, 0.008),
        ]
        objs.append(add_tube(f"{prefix}_tail", pts, radius * 0.085, m_yarn, segs=6))
    return objs


def add_maneki_figure(prefix: str, scale: float, loc: Tuple[float, float, float],
                      solid_gold: bool = False) -> List[bpy.types.Object]:
    """Adorable sculpted Maneki-Neko lucky cat (ceramic painted OR solid gold charm!)."""
    objs = []
    m_body = mat_gold() if solid_gold else make_mat("ManekiWhite", "#FCF8F1", 0.16, 0.0)
    m_red = make_mat("ManekiRed", PALETTE["crimson"], 0.42 if not solid_gold else 0.52, 0.0)
    m_gold = mat_gold()
    m_pink = mat_gold() if solid_gold else make_mat("ManekiPink", PALETTE["sakura_pink"], 0.25, 0.0)
    m_ink = make_mat("ManekiInk", PALETTE["ink"], 0.22, 0.0)
    m_orange = make_mat("ManekiCalicoO", PALETTE["persimmon"], 0.20, 0.0)

    # Seated chubby body (lathe)
    body_prof = [
        (0.085 * scale, 0.0),
        (0.112 * scale, 0.035 * scale),
        (0.118 * scale, 0.095 * scale),
        (0.104 * scale, 0.165 * scale),
        (0.076 * scale, 0.215 * scale),
        (0.0, 0.225 * scale),
    ]
    objs.append(add_lathe(f"{prefix}_body", body_prof, m_body, segs=18, loc=loc, scale_xy=(1.0, 0.92)))

    # Round head
    head_z = loc[2] + 0.275 * scale
    objs.append(add_sphere_blob(f"{prefix}_head", 0.092 * scale, m_body,
                                loc=(loc[0], loc[1], head_z), scale=(1.08, 0.96, 0.92), segs=16, rings=11))

    # Pointed ears + inner pink ear
    for side in (-1.0, 1.0):
        ex = loc[0] + side * 0.062 * scale
        ey = loc[1] - 0.005 * scale
        ez = head_z + 0.068 * scale
        objs.append(add_lathe(f"{prefix}_ear_{side}",
                              [(0.034 * scale, 0.0), (0.022 * scale, 0.035 * scale), (0.005 * scale, 0.066 * scale), (0.0, 0.070 * scale)],
                              m_body, segs=12, loc=(ex, ey, ez),
                              rot=(0.12, side * 0.28, 0.0), scale_xy=(0.95, 0.68)))
        if not solid_gold:
            objs.append(add_lathe(f"{prefix}_inear_{side}",
                                  [(0.020 * scale, 0.0), (0.011 * scale, 0.028 * scale), (0.0, 0.048 * scale)],
                                  m_pink, segs=10, loc=(ex, ey - 0.012 * scale, ez + 0.004 * scale),
                                  rot=(0.15, side * 0.28, 0.0), scale_xy=(0.85, 0.45)))

    # Raised beckoning LEFT paw (cat's left = +X when facing -Y)
    paw_pts = [
        (loc[0] + 0.088 * scale, loc[1] - 0.020 * scale, loc[2] + 0.165 * scale),
        (loc[0] + 0.122 * scale, loc[1] - 0.038 * scale, loc[2] + 0.235 * scale),
        (loc[0] + 0.112 * scale, loc[1] - 0.056 * scale, loc[2] + 0.295 * scale),
    ]
    objs.append(add_tube(f"{prefix}_raised_paw", paw_pts, [0.032 * scale, 0.028 * scale, 0.026 * scale], m_body, segs=10))
    objs.append(add_sphere_blob(f"{prefix}_paw_tip", 0.030 * scale, m_body,
                                loc=(loc[0] + 0.110 * scale, loc[1] - 0.066 * scale, loc[2] + 0.298 * scale),
                                scale=(1.0, 0.9, 1.05), segs=12, rings=8))

    # Tucked right paw holding koban coin
    objs.append(add_sphere_blob(f"{prefix}_right_paw", 0.034 * scale, m_body,
                                loc=(loc[0] - 0.078 * scale, loc[1] - 0.075 * scale, loc[2] + 0.125 * scale),
                                scale=(1.1, 0.9, 0.85), segs=12, rings=8))

    # Seated feet
    for side in (-1.0, 1.0):
        objs.append(add_sphere_blob(f"{prefix}_foot_{side}", 0.034 * scale, m_body,
                                    loc=(loc[0] + side * 0.056 * scale, loc[1] - 0.078 * scale, loc[2] + 0.024 * scale),
                                    scale=(1.0, 1.25, 0.72), segs=10, rings=8))

    # Red silk collar & golden bell
    collar_pts = []
    for i in range(19):
        a = 2.0 * math.pi * i / 18
        collar_pts.append((loc[0] + math.cos(a) * 0.082 * scale,
                           loc[1] + math.sin(a) * 0.076 * scale,
                           loc[2] + 0.205 * scale))
    objs.append(add_tube(f"{prefix}_collar", collar_pts, 0.011 * scale, m_red, segs=8, cap_ends=False))
    objs.append(add_sphere_blob(f"{prefix}_bell", 0.020 * scale, m_gold,
                                loc=(loc[0], loc[1] - 0.086 * scale, loc[2] + 0.192 * scale), segs=12, rings=8))

    # Oval Gold Koban Coin held at belly
    objs.append(add_cylinder(f"{prefix}_koban", 0.044 * scale, 0.044 * scale, 0.014 * scale, m_gold,
                             loc=(loc[0] - 0.015 * scale, loc[1] - 0.105 * scale, loc[2] + 0.105 * scale),
                             rot=(math.pi * 0.46, 0.0, 0.08), segs=16, bevel=0.004 * scale))
    # Scale koban vertically into classic oval coin shape
    objs[-1].scale = (0.76, 1.0, 1.28)

    if not solid_gold:
        # Calico patches on head & side
        objs.append(add_sphere_blob(f"{prefix}_patch_o", 0.048 * scale, m_orange,
                                    loc=(loc[0] - 0.044 * scale, loc[1] - 0.042 * scale, head_z + 0.056 * scale),
                                    scale=(1.1, 0.75, 0.55), segs=10, rings=8))
        objs.append(add_sphere_blob(f"{prefix}_patch_b", 0.036 * scale, m_ink,
                                    loc=(loc[0] + 0.050 * scale, loc[1] - 0.028 * scale, head_z + 0.052 * scale),
                                    scale=(0.95, 0.75, 0.55), segs=10, rings=8))
        # Cute happy eyes, pink nose & rosy cheeks
        for side in (-1.0, 1.0):
            # Smiling arched eye
            epts = [
                (loc[0] + (side * 0.026 - 0.012) * scale, loc[1] - 0.085 * scale, head_z + 0.008 * scale),
                (loc[0] + side * 0.028 * scale, loc[1] - 0.090 * scale, head_z + 0.017 * scale),
                (loc[0] + (side * 0.026 + 0.012) * scale, loc[1] - 0.085 * scale, head_z + 0.008 * scale),
            ]
            objs.append(add_tube(f"{prefix}_eye_{side}", epts, 0.0045 * scale, m_ink, segs=6))
            objs.append(add_sphere_blob(f"{prefix}_cheek_{side}", 0.012 * scale, m_pink,
                                        loc=(loc[0] + side * 0.056 * scale, loc[1] - 0.075 * scale, head_z - 0.012 * scale),
                                        scale=(1.1, 0.45, 0.75), segs=8, rings=6))
        objs.append(add_sphere_blob(f"{prefix}_nose", 0.009 * scale, m_red,
                                    loc=(loc[0], loc[1] - 0.091 * scale, head_z - 0.008 * scale),
                                    scale=(1.2, 0.7, 0.8), segs=8, rings=6))
    else:
        # Subtle engraved eyes on solid gold charm
        for side in (-1.0, 1.0):
            objs.append(add_sphere_blob(f"{prefix}_geye_{side}", 0.007 * scale, m_ink,
                                        loc=(loc[0] + side * 0.032 * scale, loc[1] - 0.086 * scale, head_z + 0.010 * scale),
                                        segs=8, rings=6))
    return objs


# =============================================================================
# 5. COZY ITEM BUILDERS (7 ITEMS)
# =============================================================================

def build_box() -> List[bpy.types.Object]:
    """Open corrugated cardboard box with folded flaps & cozy kraft tape."""
    m_kraft = make_mat("CardboardKraft", PALETTE["kraft"], 0.88, 0.0,
                       tex_key="tex_cardboard", tex_builder=tex_cardboard)
    m_kraft_in = make_mat("CardboardInner", "#B5895A", 0.90, 0.0,
                          tex_key="tex_cardboard", tex_builder=tex_cardboard)
    m_tape = make_mat("KraftTape", PALETTE["tape"], 0.52, 0.0)
    m_stamp = make_mat("PawStamp", PALETTE["cedar_dark"], 0.86, 0.0)

    w, d, h = 0.54, 0.44, 0.24
    t = 0.012
    objs = []
    # Bottom floor
    objs.append(add_beveled_box("box_floor", (w, d, t), m_kraft, loc=(0, 0, t * 0.5), bevel=0.003, segs=2))
    # Inner bottom flap seam
    objs.append(add_beveled_box("box_inner_seam", (w - 0.03, 0.004, 0.003), m_kraft_in,
                                loc=(0, 0, t + 0.0015), bevel=0.001, segs=1))
    # 4 vertical walls
    objs.append(add_beveled_box("box_front", (w, t, h), m_kraft, loc=(0, -d * 0.5 + t * 0.5, h * 0.5), bevel=0.003, segs=2))
    objs.append(add_beveled_box("box_back", (w, t, h), m_kraft, loc=(0, d * 0.5 - t * 0.5, h * 0.5), bevel=0.003, segs=2))
    objs.append(add_beveled_box("box_left", (t, d - t * 2, h), m_kraft, loc=(-w * 0.5 + t * 0.5, 0, h * 0.5), bevel=0.003, segs=2))
    objs.append(add_beveled_box("box_right", (t, d - t * 2, h), m_kraft, loc=(w * 0.5 - t * 0.5, 0, h * 0.5), bevel=0.003, segs=2))

    # 4 Open folded top flaps hinged along top rim (angled outward organically!)
    flap_len_fb = 0.14
    flap_len_lr = 0.13
    # Front flap (tilted forward-down)
    ang_f = math.radians(118)
    objs.append(add_beveled_box("box_flap_f", (w - 0.01, flap_len_fb, t * 0.85), m_kraft,
                                loc=(0, -d * 0.5 - math.sin(ang_f - math.pi * 0.5) * flap_len_fb * 0.45,
                                     h + math.cos(ang_f - math.pi * 0.5) * flap_len_fb * 0.18),
                                rot=(math.radians(24), 0, 0), bevel=0.003, segs=2))
    # Back flap (tilted slightly more upright)
    objs.append(add_beveled_box("box_flap_b", (w - 0.01, flap_len_fb, t * 0.85), m_kraft,
                                loc=(0, d * 0.5 + flap_len_fb * 0.36, h + flap_len_fb * 0.28),
                                rot=(-math.radians(36), 0, 0), bevel=0.003, segs=2))
    # Left & right side flaps (splayed slightly differently for natural charm)
    objs.append(add_beveled_box("box_flap_l", (flap_len_lr, d - 0.02, t * 0.85), m_kraft,
                                loc=(-w * 0.5 - flap_len_lr * 0.40, 0, h + flap_len_lr * 0.18),
                                rot=(0, -math.radians(22), 0), bevel=0.003, segs=2))
    objs.append(add_beveled_box("box_flap_r", (flap_len_lr, d - 0.02, t * 0.85), m_kraft,
                                loc=(w * 0.5 + flap_len_lr * 0.38, 0, h + flap_len_lr * 0.24),
                                rot=(0, math.radians(30), 0), bevel=0.003, segs=2))

    # Kraft packing tape running up left/right bottom crease & front center strip
    objs.append(add_beveled_box("box_tape_l", (0.004, 0.065, 0.08), m_tape,
                                loc=(-w * 0.5 - 0.001, 0, 0.042), bevel=0.001, segs=1))
    objs.append(add_beveled_box("box_tape_r", (0.004, 0.065, 0.08), m_tape,
                                loc=(w * 0.5 + 0.001, 0, 0.042), bevel=0.001, segs=1))
    objs.append(add_beveled_box("box_tape_front", (0.16, 0.004, 0.042), m_tape,
                                loc=(0.0, -d * 0.5 - 0.001, 0.185), rot=(0, 0.04, 0), bevel=0.001, segs=1))

    # Cute subtle stamped paw icon on front-right corner
    px, py, pz = 0.17, -d * 0.5 - 0.002, 0.085
    objs.append(add_sphere_blob("box_paw_pad", 0.018, m_stamp, loc=(px, py, pz), scale=(1.1, 0.2, 0.9), segs=10, rings=6))
    for dx, dz in [(-0.020, 0.018), (-0.007, 0.025), (0.008, 0.025), (0.021, 0.017)]:
        objs.append(add_sphere_blob("box_paw_toe", 0.007, m_stamp, loc=(px + dx, py, pz + dz), scale=(1.0, 0.2, 1.1), segs=8, rings=6))
    return objs


def build_bed() -> List[bpy.types.Object]:
    """Plush round sakura-pink quilted bolster cat bed with scalloped rim & cream inner pillow."""
    m_sakura = make_mat("SakuraQuilt", PALETTE["sakura_pink"], 0.88, 0.0,
                        tex_key="tex_sakura_quilt",
                        tex_builder=lambda: tex_quilt(PALETTE["sakura_pink"], PALETTE["sakura_deep"], 4))
    m_cream = mat_cream_knit()
    m_trim = make_mat("SakuraTrim", PALETTE["sakura_deep"], 0.86, 0.0)

    objs = []
    # Base flat disc
    objs.append(add_cylinder("bed_base", 0.31, 0.31, 0.024, m_trim, loc=(0, 0, 0.0), segs=24, bevel=0.006))
    # 12 Scalloped plump bolster lobes around the ring, with welcoming front dip at -Y
    n_lobes = 12
    ring_r = 0.245
    for i in range(n_lobes):
        ang = (2.0 * math.pi * i) / n_lobes
        lx = math.cos(ang) * ring_r
        ly = math.sin(ang) * ring_r
        # Dip height gently on the front (-Y, ang ~ -pi/2)
        front_factor = max(0.0, -math.sin(ang)) ** 2.2
        lobe_h = 0.195 - front_factor * 0.055
        lobe_r = 0.098
        objs.append(
            add_sphere_blob(
                f"bed_lobe_{i}",
                lobe_r,
                m_sakura,
                loc=(lx, ly, lobe_h * 0.50),
                rot=(0.0, 0.0, ang),
                scale=(1.02, 1.14, lobe_h / (lobe_r * 2.0)),
                segs=12,
                rings=8,
                flat_bottom_z=-lobe_h * 0.48,
                uv_scale=3.2,
            )
        )
    # Plush tufted cream inner pillow
    objs.append(add_pillow("bed_inner_pillow", 0.225, 0.225, 0.115, m_cream,
                           loc=(0, 0, 0.012), dimple=0.22, segs_u=20, segs_v=10, uv_scale=3.0))
    # Center tuft button
    objs.append(add_sphere_blob("bed_tuft_btn", 0.018, m_trim, loc=(0, 0, 0.094), scale=(1.0, 1.0, 0.45), segs=10, rings=6))
    return objs


def build_wicker_bed() -> List[bpy.types.Object]:
    """Woven rattan oval basket with dipped entry & cream knit cushion."""
    m_rattan = mat_rattan()
    m_rim = make_mat("RattanBraid", "#B68249", 0.80, 0.0,
                     tex_key="tex_rattan_dark",
                     tex_builder=lambda: tex_rattan("#BE894F", "#7E5329"))
    m_cream = mat_cream_knit()

    objs = []
    # Oval rattan basket walls with front dip at -Y
    segs = 32
    rx_bot, ry_bot = 0.30, 0.24
    rx_top, ry_top = 0.35, 0.285
    wall_t = 0.024
    bm = bmesh.new()

    def rim_h(ang: float) -> float:
        front = max(0.0, -math.sin(ang)) ** 2.4
        return 0.21 - front * 0.085

    rings = [[] for _ in range(5)]
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        h = rim_h(a)
        rings[0].append(bm.verts.new((ca * rx_bot, sa * ry_bot, 0.0)))
        rings[1].append(bm.verts.new((ca * (rx_bot + rx_top) * 0.51, sa * (ry_bot + ry_top) * 0.51, h * 0.5)))
        rings[2].append(bm.verts.new((ca * rx_top, sa * ry_top, h)))
        rings[3].append(bm.verts.new((ca * (rx_top - wall_t), sa * (ry_top - wall_t), h)))
        rings[4].append(bm.verts.new((ca * (rx_bot - wall_t), sa * (ry_bot - wall_t), 0.018)))

    for k in range(4):
        ra, rb = rings[k], rings[k + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[4])
    objs.append(create_mesh_obj("wicker_basket", bm, m_rattan, smooth=True, uv_scale=3.2))

    # Braided top rim rope coil following exact dipped contour
    rim_pts = []
    for i in range(segs + 1):
        a = 2.0 * math.pi * (i % segs) / segs
        rim_pts.append((math.cos(a) * (rx_top - wall_t * 0.45),
                        math.sin(a) * (ry_top - wall_t * 0.45),
                        rim_h(a) + 0.008))
    objs.append(add_tube("wicker_rim_braid", rim_pts, 0.018, m_rim, segs=8, cap_ends=False, uv_scale=4.0))

    # Cozy thick cream cable-knit oval inner cushion
    objs.append(add_pillow("wicker_cushion", 0.285, 0.225, 0.115, m_cream,
                           loc=(0, 0.005, 0.016), dimple=0.14, segs_u=24, segs_v=12, uv_scale=3.2))
    return objs


def build_cloud_bed() -> List[bpy.types.Object]:
    """Fluffy puffy cream cloud-shaped pillow cushion."""
    m_cloud = make_mat("CloudFleece", PALETTE["paper"], 0.92, 0.0,
                       tex_key="tex_cloud_knit", tex_builder=lambda: tex_knit("#FCF5E8"))
    m_pipe = make_mat("CloudPiping", PALETTE["cream_warm"], 0.88, 0.0)
    m_star = mat_gold()

    objs = []
    # Central wide plush lounging cushion with cozy center dip
    objs.append(add_pillow("cloud_center", 0.25, 0.19, 0.125, m_cloud,
                           loc=(0, 0, 0.0), dimple=0.22, segs_u=24, segs_v=12, uv_scale=2.5))
    # 7 overlapping puffy cloud lobes around the perimeter creating unmistakable cloud silhouette
    lobes = [
        (-0.24, -0.02, 0.135, 0.140, 0.155),
        (-0.15, 0.15, 0.145, 0.140, 0.168),
        (0.02, 0.18, 0.155, 0.145, 0.174),
        (0.18, 0.13, 0.140, 0.135, 0.164),
        (0.25, -0.03, 0.135, 0.135, 0.152),
        (0.14, -0.15, 0.135, 0.120, 0.132),
        (-0.12, -0.15, 0.135, 0.120, 0.132),
    ]
    for i, (lx, ly, rx, ry, rz) in enumerate(lobes):
        objs.append(add_pillow(f"cloud_lobe_{i}", rx, ry, rz, m_cloud,
                               loc=(lx, ly, 0.0), dimple=0.0, segs_u=16, segs_v=10, uv_scale=2.6))
    # Cute tiny golden embroidered 4-point star charm near front-right (no protruding disc underneath!)
    objs.append(add_sphere_blob("cloud_star_h", 0.024, m_star, loc=(0.17, -0.14, 0.125),
                                scale=(1.55, 0.45, 0.35), segs=10, rings=6))
    objs.append(add_sphere_blob("cloud_star_v", 0.024, m_star, loc=(0.17, -0.14, 0.125),
                                scale=(0.45, 1.55, 0.35), segs=10, rings=6))
    return objs


def build_kotatsu() -> List[bpy.types.Object]:
    """Japanese low cedar table draped with warm quilted persimmon-terracotta blanket + heater glow + teacup & mikan."""
    m_cedar = mat_cedar_warm()
    m_dark = mat_cedar_dark()
    m_quilt = make_mat("KotatsuQuilt", PALETTE["persimmon"], 0.88, 0.0,
                       tex_key="tex_kotatsu_quilt",
                       tex_builder=lambda: tex_quilt(PALETTE["persimmon"], "#A84020", 5))
    m_hem = mat_cream_knit()
    m_heater = make_mat("KotatsuHeater", PALETTE["heater_red"], 0.4, 0.0,
                        emission_hex=PALETTE["heater_red"], emission_strength=3.2)
    m_tray = mat_lacquer()
    m_cup = make_mat("KotatsuCup", PALETTE["sage"], 0.22, 0.0)
    m_mikan = make_mat("MikanOrange", "#F57C18", 0.42, 0.0)
    m_leaf = make_mat("MikanLeaf", PALETTE["leaf_green"], 0.55, 0.0)

    objs = []
    # 4 recessed dark-cedar legs tucked inside the kotatsu skirt
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(add_beveled_box(f"kotatsu_leg_{sx}_{sy}", (0.055, 0.055, 0.34), m_dark,
                                        loc=(sx * 0.28, sy * 0.28, 0.17), bevel=0.008, segs=2))
    # Glowing subtle red heater box mounted underneath tabletop
    objs.append(add_beveled_box("kotatsu_heater_frame", (0.24, 0.24, 0.032), m_dark,
                                loc=(0, 0, 0.325), bevel=0.005, segs=2))
    objs.append(add_beveled_box("kotatsu_heater_glow", (0.18, 0.18, 0.016), m_heater,
                                loc=(0, 0, 0.308), bevel=0.003, segs=1))

    # Quilted persimmon blanket draped from tabletop (0.72m) out to floor (0.98m) with puffy quilt billows
    bm = bmesh.new()
    segs_side = 10
    z_levels = [0.032, 0.11, 0.20, 0.29, 0.365, 0.382]
    half_extents = [0.485, 0.465, 0.435, 0.400, 0.362, 0.345]
    rings = []
    for li, (z, ext) in enumerate(zip(z_levels, half_extents)):
        pts2d = rounded_rect_loop(ext * 2.0, ext * 2.0, 0.085 + (1.0 - li / 5.0) * 0.04, segs_corner=4)
        ring = []
        for idx, (px, py) in enumerate(pts2d):
            # Subtle 3D quilted pillow puffing along sides
            ang = math.atan2(py, px)
            puff = 0.0
            if 0 < li < 5:
                puff = (abs(math.sin(px * 11.0)) * abs(math.sin(py * 11.0)) * 0.012
                        + abs(math.sin(ang * 8.0)) * 0.010)
            r = math.hypot(px, py)
            ux, uy = (px / r, py / r) if r > 1e-5 else (0.0, 0.0)
            ring.append(bm.verts.new((px + ux * puff, py + uy * puff, z)))
        rings.append(ring)

    n_loop = len(rings[0])
    for li in range(len(rings) - 1):
        ra, rb = rings[li], rings[li + 1]
        for i in range(n_loop):
            ni = (i + 1) % n_loop
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(rings[-1])
    objs.append(create_mesh_obj("kotatsu_blanket", bm, m_quilt, smooth=True, uv_scale=2.2))

    # Cozy cream sherpa fleece hem border skirting the floor (Z = 0..0.048m)
    hem_pts = rounded_rect_loop(0.975, 0.975, 0.13, segs_corner=5)
    hem_3d = [(x, y, 0.022 + 0.004 * math.sin(i * 1.1)) for i, (x, y) in enumerate(hem_pts)]
    hem_3d.append(hem_3d[0])
    objs.append(add_tube("kotatsu_hem", hem_3d, 0.025, m_hem, segs=8, cap_ends=False, ellipse_ratio=0.85, uv_scale=3.0))

    # Beveled warm honey-cedar tabletop (top at exact Z = 0.42m)
    objs.append(add_beveled_box("kotatsu_top", (0.72, 0.72, 0.044), m_cedar,
                                loc=(0, 0, 0.398), bevel=0.012, segs=3, uv_scale=1.6))

    # Lacquer tray + ceramic teacup + bright mandarin orange (mikan) on top!
    top_z = 0.420
    objs.append(add_cylinder("kotatsu_tray", 0.145, 0.155, 0.015, m_tray,
                             loc=(0.04, -0.02, top_z), segs=22, bevel=0.004))
    objs.extend(add_teacup("kotatsu_cup", (0.095, -0.055, top_z + 0.015), m_cup, tea_hex="#68A84F", scale=1.05))
    # Plump bright mandarin orange (mikan) + cute leaf
    objs.append(add_sphere_blob("kotatsu_mikan", 0.042, m_mikan,
                                loc=(-0.025, 0.022, top_z + 0.048), scale=(1.08, 1.08, 0.84), segs=14, rings=10))
    objs.append(add_sphere_blob("kotatsu_mikan_leaf", 0.022, m_leaf,
                                loc=(0.002, 0.024, top_z + 0.084), rot=(0.2, 0.35, 0.5),
                                scale=(1.45, 0.65, 0.22), segs=8, rings=6))
    return objs


def build_zabuton() -> List[bpy.types.Object]:
    """Plush square matcha-green Japanese floor cushion with golden corner tassels."""
    m_matcha = make_mat("ZabutonMatcha", PALETTE["matcha"], 0.88, 0.0,
                        tex_key="tex_matcha_linen", tex_builder=lambda: tex_linen(PALETTE["matcha"]))
    m_pipe = make_mat("ZabutonPipe", "#3D6741", 0.86, 0.0)
    m_tassel = make_mat("ZabutonGold", PALETTE["gold"], 0.55, 0.22)

    objs = []
    # Plump square pillow cushion with deep center tuft
    objs.append(add_pillow("zabuton_body", 0.315, 0.315, 0.145, m_matcha,
                           loc=(0, 0, 0.0), dimple=0.30, squareness=0.82, segs_u=30, segs_v=14, uv_scale=2.5))
    # Snug perimeter piping cord hugging the pillow mid-seam cleanly (zero corner gaps!)
    pipe_2d = rounded_rect_loop(0.585, 0.585, 0.115, segs_corner=5)
    pipe_3d = [(x, y, 0.056) for x, y in pipe_2d] + [(pipe_2d[0][0], pipe_2d[0][1], 0.056)]
    objs.append(add_tube("zabuton_pipe", pipe_3d, 0.0065, m_pipe, segs=6, cap_ends=False))
    # Center stitched golden cross-knot
    objs.append(add_sphere_blob("zabuton_knot", 0.017, m_tassel, loc=(0, 0, 0.108), scale=(1.1, 1.1, 0.55), segs=10, rings=6))
    # 4 Rich golden braided corner tassels resting outward from corners
    for i, (cx, cy) in enumerate([(-0.270, -0.270), (0.270, -0.270), (0.270, 0.270), (-0.270, 0.270)]):
        objs.extend(add_tassel(f"zabuton_tassel_{i}", (cx, cy), 0.0, m_tassel))
    return objs


def build_tatami_rug() -> List[bpy.types.Object]:
    """Flat braided oval straw woven rug with warm terracotta border (Z = 0.002..0.016m)."""
    m_straw = make_mat("TatamiStraw", PALETTE["straw"], 0.88, 0.0,
                       tex_key="tex_straw_braid", tex_builder=tex_straw_braid)
    m_border = make_mat("TatamiBorder", PALETTE["terracotta"], 0.85, 0.0,
                        tex_key="tex_terra_linen", tex_builder=lambda: tex_linen(PALETTE["terracotta"]))

    objs = []
    # Outer terracotta fabric border ring (1.38m x 1.08m x 0.014m)
    rx, ry = 0.69, 0.54
    objs.append(
        add_lathe(
            "rug_border",
            [(rx - 0.075, 0.0), (rx - 0.006, 0.0), (rx, 0.005), (rx, 0.010),
             (rx - 0.008, 0.014), (rx - 0.075, 0.014)],
            m_border,
            segs=36,
            scale_xy=(1.0, ry / rx),
            cap_bottom=True,
            cap_top=False,
            uv_scale=2.5,
            uv_mode="PLANAR_XY",
        )
    )
    # Inner braided woven straw mat with concentric gentle braided ridges
    irx = rx - 0.068
    prof = [(irx, 0.001), (irx, 0.0135)]
    for k in range(6, 0, -1):
        frac = k / 7.0
        ridge = 0.0015 if k % 2 == 0 else -0.0005
        prof.append((irx * frac, 0.0132 + ridge))
    prof.append((0.0, 0.014))
    objs.append(
        add_lathe(
            "rug_straw_center",
            prof,
            m_straw,
            segs=36,
            scale_xy=(1.0, (ry - 0.068) / irx),
            cap_bottom=True,
            cap_top=False,
            uv_scale=2.4,
            uv_mode="PLANAR_XY",
        )
    )
    return objs


# =============================================================================
# 6. PLAY ITEM BUILDERS (7 ITEMS)
# =============================================================================

def build_toy() -> List[bpy.types.Object]:
    """Plump golden Taiyaki plush fish toy + bright crimson yarn ball (height ~0.22m, center ~(0,0,0.11))."""
    objs = []
    # Plump Taiyaki fish resting slightly propped up on the crimson yarn ball so whole toy is ~0.22m tall!
    objs.extend(add_taiyaki_fish("toy_taiyaki", loc=(-0.035, -0.015, 0.118),
                                 rot=(0.18, -0.42, 0.25), scale=1.18))
    # Bright crimson wound yarn ball tucked beside/underneath
    objs.extend(add_yarn_ball("toy_crimson_yarn", 0.080, PALETTE["crimson"],
                              loc=(0.078, 0.025, 0.080), seed=7, with_tail=True))
    return objs


def build_scratcher() -> List[bpy.types.Object]:
    """Cedar base + sisal-rope scratching column + dangling curved yarn ball toy on top."""
    m_cedar = mat_cedar_warm()
    m_sisal = mat_sisal()
    m_brass = mat_brass()
    m_cord = make_mat("ScratcherCord", PALETTE["cream_warm"], 0.88, 0.0)

    objs = []
    # Heavy beveled square cedar base
    objs.append(add_beveled_box("scratcher_base", (0.42, 0.42, 0.044), m_cedar,
                                loc=(0, 0, 0.022), bevel=0.012, segs=3, uv_scale=2.0))
    # Decorative cedar collar ring at base of post
    objs.append(add_cylinder("scratcher_collar", 0.082, 0.076, 0.022, m_cedar,
                             loc=(0, 0, 0.044), segs=20, bevel=0.005))
    # Sisal-wrapped post with subtle sculpted coil rings
    prof = [(0.068, 0.062)]
    for i in range(12):
        z0 = 0.062 + i * 0.038
        prof.append((0.071, z0 + 0.018))
        prof.append((0.067, z0 + 0.038))
    objs.append(add_lathe("scratcher_post", prof, m_sisal, segs=22, cap_bottom=True, cap_top=True, uv_scale=3.8))
    # Rounded cedar top cap
    objs.append(add_cylinder("scratcher_cap", 0.078, 0.074, 0.028, m_cedar,
                             loc=(0, 0, 0.518), segs=20, bevel=0.008))
    # Graceful arched brass/wood arm extending out from top
    arm_pts = [
        (0.0, 0.0, 0.542),
        (0.03, -0.02, 0.615),
        (0.11, -0.04, 0.648),
        (0.175, -0.05, 0.618),
    ]
    objs.append(add_tube("scratcher_arm", arm_pts, [0.009, 0.008, 0.007, 0.006], m_brass, segs=8))
    # Twine cord + dangling crimson yarn ball
    cord_pts = [(0.175, -0.05, 0.618), (0.178, -0.052, 0.535), (0.175, -0.050, 0.475)]
    objs.append(add_tube("scratcher_cord", cord_pts, 0.0035, m_cord, segs=6))
    objs.extend(add_yarn_ball("scratcher_ball", 0.046, PALETTE["crimson"], (0.175, -0.050, 0.440), seed=19))
    return objs


def build_teaser() -> List[bpy.types.Object]:
    """Weighted wooden base with coiled spring rod & colorful feathered pom-pom."""
    m_cedar = mat_cedar_light()
    m_inlay = mat_cedar_dark()
    m_steel = mat_brass()
    m_pom = make_mat("TeaserPom", PALETTE["sakura_pink"], 0.90, 0.0,
                     tex_key="tex_pom_knit", tex_builder=lambda: tex_knit(PALETTE["sakura_pink"]))
    m_f1 = make_mat("FeatherPersimmon", PALETTE["persimmon"], 0.72, 0.0)
    m_f2 = make_mat("FeatherYuzu", PALETTE["yuzu"], 0.72, 0.0)
    m_f3 = make_mat("FeatherSky", PALETTE["sky"], 0.72, 0.0)

    objs = []
    # Heavy circular cedar base
    objs.append(add_cylinder("teaser_base", 0.165, 0.158, 0.044, m_cedar, loc=(0, 0, 0.0), segs=26, bevel=0.010))
    # Cute dark-wood cat paw inlay on front half of base
    objs.append(add_sphere_blob("teaser_paw", 0.024, m_inlay, loc=(0.0, -0.078, 0.044), scale=(1.1, 0.9, 0.18), segs=12, rings=6))
    for dx, dy in [(-0.026, -0.050), (-0.009, -0.042), (0.009, -0.042), (0.026, -0.050)]:
        objs.append(add_sphere_blob("teaser_toe", 0.009, m_inlay, loc=(dx, dy, 0.044), scale=(1.0, 1.1, 0.2), segs=8, rings=6))

    # Helical spring base + gracefully arched rod sweeping forward-up
    spring_pts = []
    for i in range(28):
        t = i / 27.0
        ang = t * 4.5 * 2.0 * math.pi
        r = 0.020 * (1.0 - t * 0.75)
        spring_pts.append((math.cos(ang) * r, math.sin(ang) * r, 0.044 + t * 0.095))
    objs.append(add_tube("teaser_spring", spring_pts, 0.0045, m_steel, segs=6))

    rod_pts = [
        spring_pts[-1],
        (0.015, 0.015, 0.25),
        (0.035, -0.010, 0.42),
        (0.025, -0.065, 0.56),
        (-0.005, -0.115, 0.61),
        (-0.020, -0.145, 0.575),
    ]
    objs.append(add_tube("teaser_rod", rod_pts, 0.004, m_steel, segs=6))

    # Fluffy pom-pom at tip
    tip = Vector(rod_pts[-1])
    objs.append(add_sphere_blob("teaser_pom", 0.042, m_pom, loc=tuple(tip),
                                segs=14, rings=10, noise_amp=0.14, noise_freq=6.0, seed=31))

    # 5 Colorful sculpted curved feathers radiating from pom-pom
    f_specs = [
        (m_f1, -0.55, -0.5, 0.14),
        (m_f2, -0.15, -0.2, 0.15),
        (m_f3, 0.25, 0.15, 0.145),
        (m_f1, 0.60, 0.45, 0.13),
        (m_f2, 0.05, -0.65, 0.135),
    ]
    for idx, (mat, yaw, pitch, length) in enumerate(f_specs):
        pts = []
        widths = []
        for k in range(6):
            u = k / 5.0
            dx = math.sin(yaw) * length * u
            dy = -math.cos(yaw) * length * u * 0.75
            dz = -u * 0.055 - u * u * 0.075 + pitch * 0.04 * u
            pts.append((tip.x + dx, tip.y + dy, tip.z + dz))
            widths.append(0.038 * math.sin(max(0.08, u) * math.pi) ** 0.75)
        objs.append(add_ribbon_leaf(f"teaser_feather_{idx}", pts, widths, mat, fold=0.22))
    return objs


def build_tunnel() -> List[bpy.types.Object]:
    """Striped cozy fabric cat play tunnel open at both ends with cute cat-ear arch rim."""
    m_stripe = make_mat("TunnelStripe", PALETTE["cream"], 0.88, 0.0,
                        tex_key="tex_tunnel_stripe",
                        tex_builder=lambda: tex_stripe_fabric(PALETTE["cream"], PALETTE["persimmon"], 8))
    m_trim = make_mat("TunnelTrim", PALETTE["terracotta"], 0.86, 0.0)
    m_inner_ear = make_mat("TunnelEarPink", PALETTE["sakura_pink"], 0.86, 0.0)
    m_inner = make_mat("TunnelInner", PALETTE["cream_warm"], 0.90, 0.0)
    m_ball = make_mat("TunnelBall", PALETTE["yuzu"], 0.86, 0.0)

    objs = []
    # Hollow cylinder running along Y (-0.36 to +0.36), flat resting bottom at Z=0
    length = 0.72
    r_out = 0.172
    r_in = 0.155
    segs = 26
    y_rings = 9
    bm = bmesh.new()

    def ring_xy(r: float, ang: float) -> Tuple[float, float]:
        x = math.cos(ang) * r
        z = math.sin(ang) * r + r_out * 0.93
        if z < 0.008:
            z = 0.008 if r == r_in else 0.0
        return x, z

    out_rings = []
    in_rings = []
    for yi in range(y_rings):
        t = yi / (y_rings - 1)
        y = -length * 0.5 + t * length
        # Gentle organic fabric crinkle ripple along length
        crinkle = 1.0 + 0.025 * math.sin(t * 4.0 * math.pi)
        ro = []
        ri = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            xo, zo = ring_xy(r_out * crinkle, a)
            xi, zi = ring_xy(r_in * crinkle, a)
            ro.append(bm.verts.new((xo, y, zo)))
            ri.append(bm.verts.new((xi, y, zi)))
        out_rings.append(ro)
        in_rings.append(ri)

    for yi in range(y_rings - 1):
        for s in range(segs):
            ns = (s + 1) % segs
            bm.faces.new((out_rings[yi][s], out_rings[yi][ns], out_rings[yi + 1][ns], out_rings[yi + 1][s]))
            bm.faces.new((in_rings[yi][ns], in_rings[yi][s], in_rings[yi + 1][s], in_rings[yi + 1][ns]))
    # Connect front & back lips cleanly
    for s in range(segs):
        ns = (s + 1) % segs
        bm.faces.new((out_rings[0][ns], out_rings[0][s], in_rings[0][s], in_rings[0][ns]))
        bm.faces.new((out_rings[-1][s], out_rings[-1][ns], in_rings[-1][ns], in_rings[-1][s]))

    # Assign clean cylindrical UV along Y so stripes wrap crisp around tunnel
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            u = (co.y / length) + 0.5
            v = math.atan2(co.z - r_out, co.x) / (2.0 * math.pi) + 0.5
            lp[uv_layer].uv = (u, v)
    objs.append(create_mesh_obj("tunnel_body", bm, m_stripe, smooth=True, uv_mode="KEEP"))

    # Padded terracotta trim rings at front (-Y) and back (+Y) entrances
    for end_name, ey in [("front", -length * 0.5), ("back", length * 0.5)]:
        pts = []
        for s in range(segs + 1):
            a = 2.0 * math.pi * (s % segs) / segs
            x, z = ring_xy(r_out, a)
            pts.append((x, ey, max(0.012, z)))
        objs.append(add_tube(f"tunnel_rim_{end_name}", pts, 0.015, m_trim, segs=8, cap_ends=False))

    # Cute standing cat ears on the front entrance arch!
    for side in (-1.0, 1.0):
        ex = side * 0.112
        ey = -length * 0.5 + 0.012
        ez = r_out * 1.76
        objs.append(add_lathe(f"tunnel_ear_{side}",
                              [(0.044, 0.0), (0.030, 0.045), (0.008, 0.088), (0.0, 0.095)],
                              m_trim, segs=12, loc=(ex, ey, ez),
                              rot=(0.0, side * 0.34, 0.0), scale_xy=(0.95, 0.42)))
        objs.append(add_lathe(f"tunnel_inear_{side}",
                              [(0.025, 0.0), (0.016, 0.036), (0.0, 0.064)],
                              m_inner_ear, segs=10, loc=(ex, ey - 0.012, ez + 0.008),
                              rot=(0.0, side * 0.34, 0.0), scale_xy=(0.85, 0.28)))

    # Dangling golden felt ball hanging just inside front arch
    objs.append(add_tube("tunnel_string", [(0, -length * 0.5 + 0.02, r_out * 1.84), (0, -length * 0.5 + 0.02, r_out * 1.48)],
                         0.003, m_inner, segs=6))
    objs.append(add_sphere_blob("tunnel_ball", 0.028, m_ball, loc=(0, -length * 0.5 + 0.02, r_out * 1.42), segs=12, rings=8))
    return objs


def build_yarn_basket() -> List[bpy.types.Object]:
    """Woven basket brimming with 5 pastel pink/yuzu/mint/sky/cream yarn balls."""
    m_rattan = mat_rattan()
    m_rim = make_mat("YarnBasketRim", "#B37F46", 0.80, 0.0)

    objs = []
    # Flared round woven rattan basket
    prof = [
        (0.165, 0.0),
        (0.185, 0.055),
        (0.205, 0.135),
        (0.215, 0.195),
        (0.196, 0.195),
        (0.184, 0.135),
        (0.152, 0.018),
        (0.0, 0.018),
    ]
    objs.append(add_lathe("yarn_basket_body", prof, m_rattan, segs=26, cap_bottom=True, uv_scale=3.4))
    # Braided rim coil
    rim_pts = [(math.cos(2 * math.pi * i / 28) * 0.206, math.sin(2 * math.pi * i / 28) * 0.206, 0.200) for i in range(29)]
    objs.append(add_tube("yarn_basket_rim", rim_pts, 0.015, m_rim, segs=8, cap_ends=False))
    # Two cute arched side handles
    for side in (-1.0, 1.0):
        h_pts = [
            (side * 0.205, -0.055, 0.195),
            (side * 0.238, -0.035, 0.242),
            (side * 0.242, 0.0, 0.255),
            (side * 0.238, 0.035, 0.242),
            (side * 0.205, 0.055, 0.195),
        ]
        objs.append(add_tube(f"yarn_handle_{side}", h_pts, 0.011, m_rim, segs=8))

    # 5 Plump pastel yarn balls heaped joyfully inside and crowning the rim!
    balls = [
        ("pink", PALETTE["sakura_pink"], (-0.082, -0.052, 0.165), 0.076, 11),
        ("yuzu", PALETTE["yuzu"], (0.082, -0.048, 0.170), 0.074, 22),
        ("mint", PALETTE["mint"], (-0.068, 0.074, 0.175), 0.075, 33),
        ("sky", PALETTE["sky"], (0.074, 0.068, 0.172), 0.074, 44),
        ("top", "#F5B89E", (0.004, 0.006, 0.238), 0.078, 55),
    ]
    for bname, col, loc, rad, sd in balls:
        objs.extend(add_yarn_ball(f"yb_{bname}", rad, col, loc, seed=sd, compact=True))

    # Stray pastel pink yarn strand cascading gracefully over front lip
    m_pink = make_mat(f"Yarn_{PALETTE['sakura_pink']}", PALETTE["sakura_pink"], 0.90, 0.0)
    strand_pts = [
        (-0.08, -0.11, 0.18),
        (-0.10, -0.215, 0.205),
        (-0.12, -0.228, 0.125),
        (-0.15, -0.218, 0.035),
        (-0.19, -0.245, 0.008),
    ]
    objs.append(add_tube("yb_stray_strand", strand_pts, 0.006, m_pink, segs=6))
    return objs


def build_bell_stand() -> List[bpy.types.Object]:
    """Curved wooden Japanese play arch with gleaming hanging brass bell & red ribbon."""
    m_cedar = mat_cedar_warm()
    m_dark = mat_cedar_dark()
    m_brass = mat_brass()
    m_ribbon = make_mat("BellRibbon", PALETTE["crimson"], 0.55, 0.0)

    objs = []
    # Two curved sleigh-style horizontal cedar feet (left & right)
    for side in (-1.0, 1.0):
        sx = side * 0.215
        objs.append(add_beveled_box(f"bell_foot_{side}", (0.052, 0.25, 0.030), m_cedar,
                                    loc=(sx, 0.0, 0.015), bevel=0.008, segs=3))
        # Cute dark-wood end caps on feet
        for fy in (-0.118, 0.118):
            objs.append(add_sphere_blob(f"bell_cap_{side}_{fy}", 0.012, m_dark,
                                        loc=(sx, fy, 0.016), scale=(1.5, 0.8, 0.8), segs=8, rings=6))
    # Subtle lower cross-stretcher rail near back so arch looks authentically joined
    objs.append(add_beveled_box("bell_rail", (0.42, 0.026, 0.022), m_dark,
                                loc=(0, 0.075, 0.026), bevel=0.005, segs=2))

    # Graceful bentwood parabolic/semicircular arch rising to Z = 0.49m
    arch_pts = []
    for i in range(19):
        t = i / 18.0
        a = math.pi * (1.0 - t)  # left (pi) to right (0)
        x = math.cos(a) * 0.215
        # Straight lower posts smoothly transitioning into arch
        z = 0.025 + math.sin(a) * 0.455
        if i == 0 or i == 18:
            z = 0.025
        arch_pts.append((x, 0.0, z))
    objs.append(add_tube("bell_arch", arch_pts, 0.020, m_cedar, segs=10, ellipse_ratio=1.25, uv_scale=2.5))

    # Crimson silk bow & ribbon suspending brass bell from apex (0, 0, 0.48)
    objs.append(add_cylinder("bell_wrap", 0.028, 0.028, 0.028, m_ribbon,
                             loc=(0, 0, 0.480), rot=(0, math.pi * 0.5, 0), segs=14, bevel=0.004))
    for side in (-1.0, 1.0):
        objs.append(add_sphere_blob(f"bell_bow_{side}", 0.036, m_ribbon,
                                    loc=(side * 0.038, -0.014, 0.502), rot=(0.15, side * -0.35, 0.0),
                                    scale=(1.25, 0.45, 0.72), segs=12, rings=8))
    objs.append(add_tube("bell_hang_ribbon", [(0, 0, 0.475), (0, 0, 0.345)], 0.007, m_ribbon, segs=6, ellipse_ratio=0.35))

    # Gleaming metallic brass jingle bell!
    bz = 0.295
    objs.append(add_sphere_blob("bell_sphere", 0.052, m_brass, loc=(0, 0, bz), segs=20, rings=14))
    # Equatorial bell seam ridge
    eq_pts = [(math.cos(2 * math.pi * i / 24) * 0.052, math.sin(2 * math.pi * i / 24) * 0.052, bz) for i in range(25)]
    objs.append(add_tube("bell_ridge", eq_pts, 0.0055, m_brass, segs=6, cap_ends=False))
    # Top hanging eyelet
    objs.append(add_cylinder("bell_loop", 0.013, 0.013, 0.018, m_brass, loc=(0, 0, bz + 0.050), segs=12, bevel=0.003))
    # Dark interior sound slot accent on front-bottom
    m_slot = make_mat("BellSlot", PALETTE["ink"], 0.6, 0.0)
    objs.append(add_sphere_blob("bell_slot_hole", 0.012, m_slot, loc=(0, -0.044, bz - 0.026), scale=(1.0, 0.5, 1.0), segs=10, rings=6))
    objs.append(add_beveled_box("bell_slot_cut", (0.008, 0.012, 0.028), m_slot,
                                loc=(0, -0.046, bz - 0.036), rot=(0.45, 0, 0), bevel=0.002, segs=1))
    return objs


def build_cattree() -> List[bpy.types.Object]:
    """Multi-tier cedar cat tree: base, sisal posts, mid cubby house, top plush lookout perch at EXACT Z = 1.15m!"""
    m_cedar = mat_cedar_warm()
    m_dark = mat_cedar_dark()
    m_sisal = mat_sisal()
    m_plush = mat_cream_knit()
    m_pom = make_mat("CatTreePom", PALETTE["persimmon"], 0.88, 0.0)

    objs = []
    # 1. Heavy beveled cedar base (0.72m x 0.68m x 0.05m)
    objs.append(add_beveled_box("ct_base", (0.72, 0.68, 0.050), m_cedar,
                                loc=(0, 0, 0.025), bevel=0.014, segs=2, uv_scale=1.6))

    # 2. Lower sisal scratching posts
    # Left-back post supporting cubby house (Z = 0.05..0.38m)
    objs.append(add_cylinder("ct_post_l", 0.058, 0.058, 0.33, m_sisal,
                             loc=(-0.15, 0.06, 0.05), segs=16, bevel=0.004, uv_scale=3.8))
    # Right-front post supporting mid perch step (Z = 0.05..0.68m)
    objs.append(add_cylinder("ct_post_r", 0.062, 0.062, 0.63, m_sisal,
                             loc=(0.17, -0.06, 0.05), segs=16, bevel=0.004, uv_scale=3.8))

    # 3. Cozy mid cedar cubby house (Z = 0.36..0.70m, centered at X=-0.13, Y=0.05)
    cx, cy, cz = -0.13, 0.05, 0.36
    cw, cd, ch = 0.38, 0.36, 0.34
    wt = 0.022
    # Floor & roof of cubby
    objs.append(add_beveled_box("ct_cubby_floor", (cw, cd, wt), m_cedar, loc=(cx, cy, cz + wt * 0.5), bevel=0.006, segs=1))
    objs.append(add_beveled_box("ct_cubby_roof", (cw + 0.02, cd + 0.02, wt), m_cedar, loc=(cx, cy, cz + ch - wt * 0.5), bevel=0.008, segs=1))
    # Back, left, right walls
    objs.append(add_beveled_box("ct_cubby_back", (cw, wt, ch - wt * 2), m_cedar, loc=(cx, cy + cd * 0.5 - wt * 0.5, cz + ch * 0.5), bevel=0.004, segs=1))
    objs.append(add_beveled_box("ct_cubby_left", (wt, cd - wt, ch - wt * 2), m_cedar, loc=(cx - cw * 0.5 + wt * 0.5, cy, cz + ch * 0.5), bevel=0.004, segs=1))
    objs.append(add_beveled_box("ct_cubby_right", (wt, cd - wt, ch - wt * 2), m_cedar, loc=(cx + cw * 0.5 - wt * 0.5, cy, cz + ch * 0.5), bevel=0.004, segs=1))
    # Front wall panels flanking a wide arched doorway facing -Y
    objs.append(add_beveled_box("ct_cubby_fl", (0.09, wt, ch - wt * 2), m_cedar, loc=(cx - cw * 0.5 + 0.045, cy - cd * 0.5 + wt * 0.5, cz + ch * 0.5), bevel=0.004, segs=1))
    objs.append(add_beveled_box("ct_cubby_fr", (0.09, wt, ch - wt * 2), m_cedar, loc=(cx + cw * 0.5 - 0.045, cy - cd * 0.5 + wt * 0.5, cz + ch * 0.5), bevel=0.004, segs=1))
    objs.append(add_beveled_box("ct_cubby_ft", (cw - 0.16, wt, 0.075), m_cedar, loc=(cx, cy - cd * 0.5 + wt * 0.5, cz + ch - wt - 0.037), bevel=0.004, segs=1))
    # Cozy plush pad inside cubby
    objs.append(add_pillow("ct_cubby_pad", 0.15, 0.14, 0.042, m_plush, loc=(cx, cy, cz + wt), segs_u=14, segs_v=7))
    # Top plush mat on cubby roof
    objs.append(add_beveled_box("ct_cubby_top_mat", (cw - 0.02, cd - 0.02, 0.022), m_plush,
                                loc=(cx, cy, cz + ch + 0.011), bevel=0.008, segs=1))

    # 4. Mid stepped plush perch on right-front (Z = 0.68..0.72m)
    objs.append(add_beveled_box("ct_mid_deck", (0.34, 0.30, 0.026), m_cedar,
                                loc=(0.16, -0.06, 0.693), bevel=0.008, segs=1))
    objs.append(add_beveled_box("ct_mid_plush", (0.32, 0.28, 0.022), m_plush,
                                loc=(0.16, -0.06, 0.715), bevel=0.008, segs=1))

    # 5. Upper central sisal scratching column rising from cubby roof to top lookout perch!
    objs.append(add_cylinder("ct_post_top", 0.064, 0.064, 0.41, m_sisal,
                             loc=(-0.02, 0.04, 0.70), segs=16, bevel=0.004, uv_scale=3.8))

    # 6. TOP PLUSH LOOKOUT PERCH PLATFORM — flat landing pad surface at EXACT Z = 1.150m!
    px, py = -0.02, 0.04
    pw, pd = 0.46, 0.42
    # Cedar deck: Z = 1.102..1.132
    objs.append(add_beveled_box("ct_top_wood", (pw, pd, 0.030), m_cedar,
                                loc=(px, py, 1.117), bevel=0.010, segs=2))
    # Plush lookout cushion pad: Z = 1.132..1.150 (EXACT landing height Z = 1.150m!)
    objs.append(add_beveled_box("ct_top_pad", (pw - 0.03, pd - 0.03, 0.018), m_plush,
                                loc=(px, py, 1.141), bevel=0.007, segs=2))
    # Cozy padded perimeter bolster rim around back & sides (open front entry dip at -Y)
    objs.append(add_beveled_box("ct_rim_back", (pw, 0.048, 0.068), m_plush,
                                loc=(px, py + pd * 0.5 - 0.024, 1.182), bevel=0.016, segs=2))
    objs.append(add_beveled_box("ct_rim_left", (0.048, pd - 0.02, 0.068), m_plush,
                                loc=(px - pw * 0.5 + 0.024, py, 1.182), bevel=0.016, segs=2))
    objs.append(add_beveled_box("ct_rim_right", (0.048, pd - 0.02, 0.068), m_plush,
                                loc=(px + pw * 0.5 - 0.024, py, 1.182), bevel=0.016, segs=2))
    # Low dipped front bumper tabs flanking entry
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"ct_rim_front_{side}", (0.11, 0.044, 0.034), m_plush,
                                    loc=(px + side * (pw * 0.5 - 0.058), py - pd * 0.5 + 0.022, 1.165),
                                    bevel=0.012, segs=2))

    # Dangling pom-pom hanging underneath front-right corner of top perch
    objs.append(add_tube("ct_pom_cord", [(px + 0.16, py - 0.15, 1.102), (px + 0.16, py - 0.15, 0.94)],
                         0.0035, m_dark, segs=6))
    objs.append(add_sphere_blob("ct_pom_ball", 0.038, m_pom, loc=(px + 0.16, py - 0.15, 0.91),
                                segs=12, rings=8, noise_amp=0.10, seed=42))
    return objs


# =============================================================================
# 7. CARE & GAMEPLAY PROP BUILDERS (6 CARE + 3 GAMEPLAY = 9 ITEMS)
# =============================================================================

def build_food() -> List[bpy.types.Object]:
    """Ceramic cream-and-persimmon cat food dish with textured wet food mound + wet-food tin beside it."""
    m_cream = mat_cream_ceramic()
    m_pers = make_mat("FoodPersimmon", PALETTE["persimmon"], 0.24, 0.0)
    m_wet = make_mat("WetFoodMound", PALETTE["wet_food"], 0.52, 0.0,
                     tex_key="tex_wet_food", tex_builder=tex_wet_food)
    m_kibble = make_mat("WetFoodChunk", PALETTE["kibble"], 0.45, 0.0)
    m_steel = mat_steel()
    m_label = make_mat("TinLabel", PALETTE["persimmon"], 0.58, 0.0,
                       tex_key="tex_tin_stripe",
                       tex_builder=lambda: tex_stripe_fabric(PALETTE["persimmon"], PALETTE["cream"], 4))

    objs = []
    # Main wide ceramic food bowl (left-center)
    bx = -0.055
    bowl_prof = [
        (0.105, 0.0),
        (0.125, 0.018),
        (0.132, 0.056),
        (0.126, 0.064),
        (0.115, 0.064),
        (0.110, 0.022),
        (0.0, 0.016),
    ]
    objs.append(add_lathe("food_bowl", bowl_prof, m_cream, segs=26, loc=(bx, 0, 0), cap_bottom=True))
    # Glazed persimmon decorative exterior band
    band_prof = [(0.129, 0.024), (0.134, 0.048), (0.130, 0.050), (0.126, 0.024)]
    objs.append(add_lathe("food_band", band_prof, m_pers, segs=26, loc=(bx, 0, 0), cap_bottom=False))
    # Savory wet food mound inside bowl
    objs.append(add_sphere_blob("food_mound", 0.095, m_wet, loc=(bx, 0, 0.032),
                                scale=(1.05, 1.05, 0.56), segs=18, rings=10,
                                noise_amp=0.09, noise_freq=5.5, seed=7, flat_bottom_z=-0.01))
    # 12 Chunky kibble/savory bits nestled atop the mound
    rng = np.random.default_rng(77)
    for i in range(12):
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(0.01, 0.072)
        z_off = 0.068 + (1.0 - rad / 0.085) * 0.018
        objs.append(add_sphere_blob(f"food_chunk_{i}", rng.uniform(0.012, 0.017), m_kibble,
                                    loc=(bx + math.cos(ang) * rad, math.sin(ang) * rad, z_off),
                                    scale=(1.2, 0.9, 0.72), segs=8, rings=6))

    # Cute matching wet-food tin sitting right beside the dish (+X)
    tx, ty = 0.138, 0.025
    objs.append(add_cylinder("food_tin_body", 0.054, 0.054, 0.066, m_steel, loc=(tx, ty, 0.0), segs=20, bevel=0.003))
    objs.append(add_cylinder("food_tin_label", 0.0552, 0.0552, 0.048, m_label, loc=(tx, ty, 0.009), segs=20, bevel=0.001))
    # Metallic top pull-tab ring
    objs.append(add_cylinder("food_tin_rim", 0.056, 0.056, 0.006, m_steel, loc=(tx, ty, 0.062), segs=20, bevel=0.002))
    objs.append(add_beveled_box("food_tin_tab", (0.022, 0.014, 0.004), m_steel,
                                loc=(tx + 0.012, ty - 0.012, 0.070), rot=(0, 0.15, -0.4), bevel=0.001, segs=1))
    return objs


def build_water() -> List[bpy.types.Object]:
    """Modern pastel-aqua ceramic cat water fountain with tiered spout & glossy translucent turquoise water."""
    m_aqua = make_mat("FountainAqua", PALETTE["aqua"], 0.20, 0.0,
                      tex_key="tex_aqua_cer",
                      tex_builder=lambda: tex_ceramic_speckle(PALETTE["aqua"], "#529A9C", 233))
    m_cream = mat_cream_ceramic()
    m_water = mat_water()
    m_foam = make_mat("WaterStream", "#B6F1F4", 0.06, 0.0, alpha=0.82)

    objs = []
    # Cream ceramic base foot ring
    objs.append(add_cylinder("wf_foot", 0.155, 0.165, 0.020, m_cream, loc=(0, 0, 0.0), segs=28, bevel=0.005))
    # Pastel-aqua rounded basin
    basin_prof = [
        (0.162, 0.016),
        (0.188, 0.058),
        (0.192, 0.118),
        (0.184, 0.130),
        (0.168, 0.130),
        (0.164, 0.040),
        (0.0, 0.032),
    ]
    objs.append(add_lathe("wf_basin", basin_prof, m_aqua, segs=28, cap_bottom=True))

    # Glossy translucent turquoise water pool with gentle concentric ripples
    w_prof = [(0.168, 0.105), (0.140, 0.109), (0.108, 0.105), (0.075, 0.110), (0.040, 0.106), (0.0, 0.108)]
    objs.append(add_lathe("wf_pool", w_prof, m_water, segs=28, cap_bottom=False))

    # Sculpted central tiered cream-and-aqua ceramic spout dome
    dome_prof = [
        (0.068, 0.035),
        (0.062, 0.118),
        (0.056, 0.165),
        (0.066, 0.186),  # flared lotus collar lip
        (0.050, 0.192),
        (0.038, 0.228),
        (0.018, 0.240),
        (0.0, 0.242),
    ]
    objs.append(add_lathe("wf_spout", dome_prof, m_cream, segs=24, cap_bottom=True))
    # Cute aqua lotus cap ring on top of spout
    objs.append(add_cylinder("wf_cap", 0.034, 0.022, 0.018, m_aqua, loc=(0, 0, 0.224), segs=18, bevel=0.004))

    # 3 Graceful cascading translucent water arcs pouring into the pool!
    for i in range(3):
        ang = -math.pi * 0.5 + (i - 1) * (2.0 * math.pi / 3.0)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [
            (ca * 0.038, sa * 0.038, 0.224),
            (ca * 0.078, sa * 0.078, 0.214),
            (ca * 0.110, sa * 0.110, 0.172),
            (ca * 0.122, sa * 0.122, 0.106),
        ]
        objs.append(add_tube(f"wf_stream_{i}", pts, [0.0065, 0.008, 0.0085, 0.011], m_foam, segs=8))
    return objs


def build_bamboo_bowls() -> List[bpy.types.Object]:
    """Elevated natural bamboo twin-bowl stand with food & water ceramic bowls."""
    m_bam = mat_bamboo()
    m_cream = mat_cream_ceramic()
    m_wet = make_mat("BamWetFood", PALETTE["wet_food"], 0.50, 0.0,
                     tex_key="tex_wet_food", tex_builder=tex_wet_food)
    m_water = mat_water()

    objs = []
    # Elevated bamboo tabletop plank (0.48 x 0.24 x 0.022m at Z = 0.118m)
    objs.append(add_beveled_box("bb_top", (0.48, 0.24, 0.022), m_bam,
                                loc=(0, 0, 0.120), bevel=0.007, segs=3, uv_scale=2.2))
    # Angled A-frame bamboo side legs
    for side in (-1.0, 1.0):
        lx = side * 0.215
        objs.append(add_beveled_box(f"bb_leg_f_{side}", (0.024, 0.032, 0.130), m_bam,
                                    loc=(lx, -0.088, 0.062), rot=(0.14, side * -0.06, 0), bevel=0.005, segs=2))
        objs.append(add_beveled_box(f"bb_leg_b_{side}", (0.024, 0.032, 0.130), m_bam,
                                    loc=(lx, 0.088, 0.062), rot=(-0.14, side * -0.06, 0), bevel=0.005, segs=2))
        objs.append(add_beveled_box(f"bb_brace_{side}", (0.018, 0.18, 0.018), m_bam,
                                    loc=(lx, 0.0, 0.042), bevel=0.004, segs=2))
    # Rear stabilizer rail
    objs.append(add_beveled_box("bb_back_rail", (0.43, 0.018, 0.024), m_bam,
                                loc=(0, 0.082, 0.072), bevel=0.004, segs=2))

    # Left & right ceramic bowls recessed cleanly into tabletop
    bowl_prof = [
        (0.068, 0.078),
        (0.086, 0.118),
        (0.095, 0.134),
        (0.092, 0.144),
        (0.083, 0.144),
        (0.076, 0.100),
        (0.0, 0.092),
    ]
    objs.append(add_lathe("bb_bowl_food", bowl_prof, m_cream, segs=24, loc=(-0.112, 0, 0), cap_bottom=True))
    objs.append(add_lathe("bb_bowl_water", bowl_prof, m_cream, segs=24, loc=(0.112, 0, 0), cap_bottom=True))

    # Food mound in left bowl
    objs.append(add_sphere_blob("bb_food_mound", 0.074, m_wet, loc=(-0.112, 0, 0.120),
                                scale=(1.04, 1.04, 0.50), segs=16, rings=10, noise_amp=0.10, seed=14))
    # Glossy aqua water in right bowl
    objs.append(add_cylinder("bb_water_surf", 0.082, 0.084, 0.008, m_water,
                             loc=(0.112, 0, 0.128), segs=22, bevel=0.002))
    return objs


def build_auto_feeder() -> List[bpy.types.Object]:
    """Sleek cream-and-wood smart timed cat feeder with translucent kibble hopper & stainless dish."""
    m_cream = make_mat("FeederCream", PALETTE["paper"], 0.28, 0.0)
    m_cedar = mat_cedar_warm()
    m_hopper = make_mat("FeederAcrylic", "#EFE6D8", 0.10, 0.0, alpha=0.40)
    m_kibble = make_mat("FeederKibble", PALETTE["kibble"], 0.62, 0.0,
                        tex_key="tex_feeder_kibble", tex_builder=lambda: tex_wet_food(PALETTE["kibble"]))
    m_screen = make_mat("FeederOLED", "#242B2E", 0.18, 0.1)
    m_led = make_mat("FeederLED", "#64E89B", 0.2, 0.0, emission_hex="#64E89B", emission_strength=3.0)
    m_steel = mat_steel()
    m_brass = mat_brass()

    objs = []
    # Lower rounded feeder housing (shifted slightly +Y so dish projects forward to -Y)
    objs.append(add_beveled_box("af_base_tray", (0.26, 0.36, 0.044), m_cream,
                                loc=(0, -0.02, 0.022), bevel=0.016, segs=3))
    objs.append(add_beveled_box("af_lower_body", (0.25, 0.22, 0.185), m_cream,
                                loc=(0, 0.055, 0.115), bevel=0.028, segs=3))
    # Warm cedar vertical accent strip on both sides
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"af_trim_{side}", (0.012, 0.14, 0.155), m_cedar,
                                    loc=(side * 0.124, 0.055, 0.118), bevel=0.004, segs=2))
    # Front minimalist clock/timer display bezel + glowing sage LED
    objs.append(add_beveled_box("af_oled", (0.11, 0.012, 0.042), m_screen,
                                loc=(0, -0.054, 0.155), bevel=0.004, segs=2))
    objs.append(add_sphere_blob("af_led", 0.006, m_led, loc=(0.036, -0.060, 0.155), segs=8, rings=6))
    # Chute opening above dish
    objs.append(add_beveled_box("af_chute", (0.085, 0.035, 0.042), m_screen,
                                loc=(0, -0.048, 0.082), bevel=0.005, segs=2))

    # Visible packed kibble heap inside translucent upper hopper!
    objs.append(add_cylinder("af_kibble_fill", 0.095, 0.092, 0.140, m_kibble,
                             loc=(0, 0.055, 0.205), segs=20, bevel=0.012, uv_scale=4.5))
    objs.append(add_sphere_blob("af_kibble_top", 0.090, m_kibble, loc=(0, 0.055, 0.335),
                                scale=(1.0, 1.0, 0.35), segs=14, rings=8, noise_amp=0.08, seed=21))

    # Translucent tinted kibble hopper cylinder/squircle
    objs.append(add_cylinder("af_hopper", 0.114, 0.114, 0.185, m_hopper,
                             loc=(0, 0.055, 0.202), segs=24, bevel=0.008))

    # Warm honey-cedar lid + brass lift knob
    objs.append(add_cylinder("af_lid", 0.120, 0.116, 0.028, m_cedar,
                             loc=(0, 0.055, 0.386), segs=24, bevel=0.009))
    objs.append(add_cylinder("af_knob", 0.022, 0.025, 0.016, m_brass,
                             loc=(0, 0.055, 0.412), segs=16, bevel=0.004))

    # Brushed stainless steel feeding dish tucked cleanly at front (-Y) + served kibble
    dish_prof = [
        (0.082, 0.018),
        (0.102, 0.048),
        (0.108, 0.054),
        (0.098, 0.054),
        (0.092, 0.028),
        (0.0, 0.024),
    ]
    objs.append(add_lathe("af_steel_dish", dish_prof, m_steel, segs=24, loc=(0, -0.105, 0), cap_bottom=True))
    objs.append(add_sphere_blob("af_served_kibble", 0.072, m_kibble, loc=(0, -0.105, 0.042),
                                scale=(1.02, 1.02, 0.42), segs=14, rings=8, noise_amp=0.10, seed=29))
    return objs


def build_groom_basket() -> List[bpy.types.Object]:
    """Woven wooden spa basket holding a cute cat-ear wooden brush & neatly rolled cream/sage grooming towels."""
    m_rattan = mat_rattan()
    m_rim = make_mat("GroomRim", "#B37E45", 0.78, 0.0)
    m_cedar = mat_cedar_light()
    m_cream = mat_cream_knit()
    m_sage = make_mat("TowelSage", PALETTE["sage_soft"], 0.90, 0.0,
                      tex_key="tex_sage_knit", tex_builder=lambda: tex_knit(PALETTE["sage_soft"]))
    m_twine = make_mat("SpaTwine", PALETTE["cedar_dark"], 0.85, 0.0)
    m_pad = make_mat("BrushPad", PALETTE["sakura_soft"], 0.72, 0.0)
    m_pin = mat_cedar_warm()

    objs = []
    # Woven rectangular rounded spa basket (0.42 x 0.30 x 0.14m)
    objs.append(add_rounded_basin("gb_basket", 0.42, 0.30, 0.138, 0.018, 0.055, m_rattan,
                                  flare_top=1.05, segs_corner=4, uv_scale=3.2))
    objs.append(add_rounded_rim_collar("gb_rim", 0.42, 0.30, 0.138, 0.018, 0.055, 0.022, m_rim,
                                       flare_top=1.05, segs_corner=4))

    # Two neatly rolled plush spa towels resting snugly INSIDE the left side of the basket!
    # Note: add_cylinder spans local Z=0..height, rotated +pi/2 around X spans -Y, so start at y=+0.095 -> spans +0.095..-0.095!
    for idx, (mat, tx, tz) in enumerate([(m_cream, -0.112, 0.088), (m_sage, -0.022, 0.092)]):
        objs.append(add_cylinder(f"gb_towel_{idx}", 0.042, 0.042, 0.195, mat,
                                 loc=(tx, 0.097, tz), rot=(math.pi * 0.5, 0.0, 0.04 * (idx - 0.5)),
                                 segs=16, bevel=0.010, uv_scale=3.5))
        # Subtle twine band wrapped around towel middle (centered at Y=0)
        objs.append(add_cylinder(f"gb_twine_{idx}", 0.0435, 0.0435, 0.014, m_twine,
                                 loc=(tx, 0.007, tz), rot=(math.pi * 0.5, 0.0, 0.04 * (idx - 0.5)),
                                 segs=16, bevel=0.002))

    # Cute carved wooden cat-ear grooming brush propped proudly angled on the right side!
    bx, by, bz = 0.105, -0.005, 0.125
    rot_b = (0.32, 0.36, -0.25)
    brush_parts = []
    # Paddle head
    brush_parts.append(add_sphere_blob("gb_brush_head", 0.056, m_cedar, loc=(0, 0, 0.052),
                                       scale=(1.06, 0.34, 0.92), segs=14, rings=9))
    # Cute sculpted cat ears on top of paddle head!
    for side in (-1.0, 1.0):
        brush_parts.append(add_lathe(f"gb_brush_ear_{side}",
                                     [(0.022, 0.0), (0.013, 0.024), (0.0, 0.040)],
                                     m_cedar, segs=10, loc=(side * 0.034, 0, 0.088),
                                     rot=(0, side * 0.28, 0), scale_xy=(0.95, 0.45)))
    # Ergonomic tapered handle
    brush_parts.append(add_lathe("gb_brush_handle",
                                 [(0.011, -0.095), (0.016, -0.045), (0.014, 0.005), (0.0, 0.008)],
                                 m_cedar, segs=10, scale_xy=(1.1, 0.65)))
    # Soft blush bristle cushion + neat wooden pins on front (-Y) face
    brush_parts.append(add_sphere_blob("gb_brush_pad", 0.045, m_pad, loc=(0, -0.015, 0.050),
                                       scale=(0.98, 0.28, 0.85), segs=12, rings=8))
    for rx in (-0.022, 0.0, 0.022):
        for rz in (0.028, 0.050, 0.072):
            brush_parts.append(add_cylinder(f"gb_pin_{rx}_{rz}", 0.003, 0.004, 0.016, m_pin,
                                            loc=(rx, -0.020, rz), rot=(math.pi * 0.5, 0, 0), segs=6, bevel=0.001))

    bpy.context.view_layer.update()
    t_mat = Matrix.Translation((bx, by, bz)) @ Euler(rot_b, "XYZ").to_matrix().to_4x4()
    for p in brush_parts:
        p.matrix_world = t_mat @ p.matrix_world
    objs.extend(brush_parts)
    return objs


def build_litter() -> List[bpy.types.Object]:
    """
    HERO INTERACTIVE PROP!
    Clean rounded cream-and-sage high-back litter box:
      - 0.70m wide x 0.56m deep
      - Outer high-back rim: 0.18m high
      - Dipped front entry lip (-Y): 0.10m high
      - Undulating warm sandy litter bed at EXACT Z = 0.045m
      - Matching slotted litter scoop hooked cleanly on the right (+X) side!
    """
    m_cream = make_mat("LitterCream", PALETTE["paper"], 0.28, 0.0)
    m_sage = make_mat("LitterSage", PALETTE["sage"], 0.26, 0.0)
    m_sand = make_mat("LitterSand", PALETTE["litter_sand"], 0.94, 0.0,
                      tex_key="tex_litter_sand",
                      tex_builder=lambda: tex_litter_sand(PALETTE["litter_sand"], "#BDA57B", "#F5ECDA", 160))

    objs = []
    # Main rounded cream basin (0.672m shell -> with collar exact 0.70m x 0.56m outer footprint!)
    w, d = 0.668, 0.530
    h_back_shell = 0.158
    h_front_shell = 0.078
    collar_h = 0.020  # top of collar reaches exact 0.180m back and 0.100m front!
    objs.append(add_rounded_basin("litter_basin", w, d, h_back_shell, 0.022, 0.105, m_cream,
                                  h_front=h_front_shell, floor_t=0.014, flare_top=1.015, segs_corner=5, edge_subdivs=8))
    objs.append(add_rounded_rim_collar("litter_collar", w, d, h_back_shell, 0.022, 0.105, collar_h, m_sage,
                                       h_front=h_front_shell, flare_top=1.015, segs_corner=5, edge_subdivs=8))

    # Undulating warm sandy litter bed filling interior cleanly at exact average Z = 0.045m!
    bm = bmesh.new()
    nx, ny = 18, 14
    ix_half = (w - 0.046) * 0.5
    iy_half = (d - 0.046) * 0.5
    cr = 0.082
    grid_verts = []
    for j in range(ny + 1):
        v = j / ny * 2.0 - 1.0
        row = []
        for i in range(nx + 1):
            u = i / nx * 2.0 - 1.0
            x = u * ix_half
            y = v * iy_half
            # Softly clamp corners to rounded interior contour
            dx = max(0.0, abs(x) - (ix_half - cr))
            dy = max(0.0, abs(y) - (iy_half - cr))
            dist = math.hypot(dx, dy)
            if dist > cr and dist > 1e-6:
                sc = cr / dist
                x = math.copysign((ix_half - cr) + dx * sc, x)
                y = math.copysign((iy_half - cr) + dy * sc, y)
            # Gentle sandy undulation centered strictly at Z = 0.045m (±0.0035m)
            wave = (math.sin(x * 16.0 + 0.5) * math.cos(y * 14.0 - 0.3) * 0.0028
                    + math.sin((x + y) * 24.0) * 0.0012)
            # Slightly bank sand upward right at edges
            edge_dist = max(abs(u), abs(v))
            bank = max(0.0, edge_dist - 0.82) * 0.025
            z = 0.045 + wave + bank
            row.append(bm.verts.new((x, y, z)))
        grid_verts.append(row)

    for j in range(ny):
        for i in range(nx):
            bm.faces.new((grid_verts[j][i], grid_verts[j][i + 1], grid_verts[j + 1][i + 1], grid_verts[j + 1][i]))
    objs.append(create_mesh_obj("litter_sand_bed", bm, m_sand, smooth=True, uv_scale=3.8, uv_mode="PLANAR_XY"))

    # Matching slotted litter scoop hooked cleanly & prominently onto the right exterior side (+X)!
    sx = w * 0.5 * 1.02 + 0.020
    sy = -0.055  # slightly forward along right side so it reads clearly in 3/4 view!
    # Arched sage rim-clasp hook gripping over the right rim collar
    hook_pts = [
        (sx - 0.030, sy, 0.158),
        (sx - 0.014, sy, 0.184),
        (sx + 0.006, sy, 0.180),
        (sx + 0.010, sy, 0.158),
    ]
    objs.append(add_tube("litter_scoop_hook", hook_pts, 0.0075, m_sage, segs=8))
    # Contoured ergonomic cream handle hanging cleanly from hook
    objs.append(add_beveled_box("litter_scoop_handle", (0.016, 0.026, 0.105), m_cream,
                                loc=(sx + 0.010, sy, 0.125), rot=(0, -0.05, 0), bevel=0.006, segs=2))
    # Sage scoop basket head hanging below handle (real slotted sifter tines clearly visible!)
    objs.append(add_beveled_box("litter_scoop_back", (0.020, 0.102, 0.018), m_sage,
                                loc=(sx + 0.014, sy, 0.074), bevel=0.004, segs=2))
    for dy in (-0.045, 0.045):
        objs.append(add_beveled_box(f"litter_scoop_side_{dy}", (0.034, 0.011, 0.072), m_sage,
                                    loc=(sx + 0.020, sy + dy, 0.044), bevel=0.003, segs=2))
    for ti in range(5):
        ty = sy + (ti - 2) * 0.019
        objs.append(add_beveled_box(f"litter_scoop_tine_{ti}", (0.009, 0.007, 0.068), m_sage,
                                    loc=(sx + 0.012, ty, 0.044), bevel=0.002, segs=1))
    objs.append(add_beveled_box("litter_scoop_lip", (0.032, 0.100, 0.010), m_sage,
                                loc=(sx + 0.020, sy, 0.012), bevel=0.003, segs=2))
    return objs


def build_litter_pee_clump() -> List[bpy.types.Object]:
    """Realistic stylized moist golden-tan clumped litter mound (0.11m x 0.09m x 0.04m, grounded at Z=0)."""
    m_moist = make_mat("LitterPeeMoist", PALETTE["litter_moist"], 0.72, 0.0,
                       tex_key="tex_litter_moist",
                       tex_builder=lambda: tex_litter_sand(PALETTE["litter_moist"], "#937138", "#DFC285", 166))
    objs = [
        # Main flattened bumpy clump
        add_sphere_blob("pee_main", 0.045, m_moist, loc=(0.0, 0.0, 0.012),
                        scale=(1.18, 0.96, 0.56), segs=18, rings=12,
                        noise_amp=0.14, noise_freq=9.5, seed=61, flat_bottom_z=-0.012, uv_scale=9.0),
        # Organic blended side clump lobes
        add_sphere_blob("pee_lobe_a", 0.028, m_moist, loc=(0.028, -0.016, 0.010),
                        scale=(1.1, 0.95, 0.62), segs=12, rings=8,
                        noise_amp=0.16, noise_freq=10.0, seed=62, flat_bottom_z=-0.010, uv_scale=9.0),
        add_sphere_blob("pee_lobe_b", 0.024, m_moist, loc=(-0.026, 0.018, 0.009),
                        scale=(1.05, 1.0, 0.65), segs=12, rings=8,
                        noise_amp=0.15, noise_freq=10.0, seed=63, flat_bottom_z=-0.009, uv_scale=9.0),
        add_sphere_blob("pee_lobe_c", 0.020, m_moist, loc=(-0.018, -0.022, 0.008),
                        scale=(1.0, 0.9, 0.60), segs=10, rings=8,
                        noise_amp=0.14, noise_freq=11.0, seed=64, flat_bottom_z=-0.008, uv_scale=9.0),
    ]
    return objs


def build_litter_poop() -> List[bpy.types.Object]:
    """Cute stylized smooth cartoon-organic curled brown cat poop cluster (0.10m x 0.07m x 0.05m, grounded at Z=0)."""
    m_poop = make_mat("LitterPoop", PALETTE["poop_brown"], 0.54, 0.0)
    m_poop_hi = make_mat("LitterPoopDark", "#673F24", 0.56, 0.0)

    # Silky smooth 2-tier stylized spiral coil (24 samples, zero kinks, cute curled peak!)
    n_pts = 24
    pts = []
    rads = []
    for i in range(n_pts):
        t = i / (n_pts - 1)
        ang = t * 3.15 * math.pi - 0.5
        # Smooth tapering spiral radius in cozy oval footprint (0.10m x 0.07m)
        rx = 0.033 * (1.0 - t) ** 0.72
        ry = 0.024 * (1.0 - t) ** 0.72
        z = 0.012 + (t ** 1.25) * 0.034
        pts.append((math.cos(ang) * rx, math.sin(ang) * ry, z))
        # Plump lower coil tapering gracefully into cute rounded tip
        r_tube = 0.0145 * math.sin(min(1.0, t * 4.5 + 0.25) * math.pi * 0.5) * (1.0 - 0.72 * (t ** 1.4))
        rads.append(max(0.0038, r_tube))

    objs = [
        add_tube("poop_coil", pts, rads, m_poop, segs=14, cap_ends=True),
        add_sphere_blob("poop_tip", 0.0048, m_poop, loc=pts[-1], scale=(0.95, 0.95, 1.35), segs=10, rings=8),
        # Cute plump companion nugget tucked snugly beside the base coil
        add_sphere_blob("poop_nugget", 0.0135, m_poop_hi, loc=(-0.034, -0.014, 0.010),
                        scale=(1.35, 0.95, 0.82), rot=(0, 0, -0.35), segs=12, rings=8, flat_bottom_z=-0.010),
    ]
    return objs


def build_treat_fish() -> List[bpy.types.Object]:
    """Crunchy golden-brown fish-shaped cat treat biscuit (0.12m long, grounded at Z=0)."""
    m_biscuit = make_mat("TreatBiscuit", PALETTE["biscuit"], 0.78, 0.0,
                         tex_key="tex_biscuit", tex_builder=tex_biscuit)
    m_stamp = make_mat("TreatStamp", "#8C4E19", 0.82, 0.0)

    # Plump crisp baked fish biscuit lying flat on Z=0 (0.12m x 0.06m x 0.025m)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=26, v_segments=12, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        t = (x + 1.0) * 0.5  # 0=tail, 1=nose
        if x < -0.46:
            flare = (-x - 0.46) / 0.54
            y_w = 0.009 + flare * 0.025
            if abs(y) < 0.30 and x < -0.78:
                x += 0.20 * (1.0 - abs(y) / 0.30)  # crisp V tail notch!
        else:
            body_w = math.sin(max(0.0, min(1.0, (t - 0.16) / 0.84)) * math.pi) ** 0.68
            y_w = 0.030 * max(0.32, body_w)
        z_h = 0.0125 * (1.0 if abs(z) < 0.68 else 0.90)
        v.co = Vector((x * 0.060, y * y_w, z * z_h + 0.0125))
    objs = [
        create_mesh_obj("treat_fish_body", bm, m_biscuit, smooth=True, uv_scale=12.0, uv_mode="PLANAR_XY"),
        # Cute little side biscuit dorsal & belly fins
        add_sphere_blob("treat_fin_a", 0.014, m_biscuit, loc=(0.002, 0.024, 0.012),
                        scale=(1.35, 0.65, 0.58), rot=(0, 0, -0.25), segs=10, rings=6),
        add_sphere_blob("treat_fin_b", 0.011, m_biscuit, loc=(-0.004, -0.022, 0.012),
                        scale=(1.2, 0.55, 0.55), rot=(0, 0, 0.25), segs=10, rings=6),
        # Flush-stamped toasted eye & smooth curved gill mark nestled cleanly into the biscuit top!
        add_sphere_blob("treat_eye", 0.0048, m_stamp, loc=(0.032, -0.005, 0.0222), scale=(1.0, 1.0, 0.25), segs=10, rings=6),
        add_tube("treat_gill", [
            (0.012, -0.014, 0.0218),
            (0.016, -0.007, 0.0224),
            (0.0175, 0.0, 0.0226),
            (0.016, 0.007, 0.0224),
            (0.012, 0.014, 0.0218),
        ], 0.0016, m_stamp, segs=6, ellipse_ratio=0.35),
    ]
    return objs


# =============================================================================
# 8. DECOR & SHELF MEMENTO BUILDERS (11 DECOR + 5 MEMENTOS = 16 ITEMS)
# =============================================================================

def build_plant() -> List[bpy.types.Object]:
    """Terracotta pot with arched lush green-and-cream cat-safe spider plant leaves."""
    m_clay = make_mat("TerracottaPot", PALETTE["clay"], 0.76, 0.0,
                      tex_key="tex_clay_cer",
                      tex_builder=lambda: tex_ceramic_speckle(PALETTE["clay"], "#8F4225", 234))
    m_soil = make_mat("PotSoil", PALETTE["soil"], 0.95, 0.0)
    m_leaf = make_mat("SpiderLeaf", PALETTE["leaf_green"], 0.48, 0.0,
                      tex_key="tex_spider_leaf", tex_builder=tex_spider_leaf)
    m_stem = make_mat("SpiderStem", PALETTE["leaf_bright"], 0.55, 0.0)

    objs = []
    # Ceramic saucer + classic rolled-rim terracotta pot
    objs.append(add_lathe("plant_saucer", [(0.095, 0.0), (0.118, 0.018), (0.112, 0.022), (0.090, 0.008), (0.0, 0.008)],
                          m_clay, segs=24, cap_bottom=True))
    pot_prof = [
        (0.088, 0.010),
        (0.116, 0.148),
        (0.130, 0.155),
        (0.132, 0.188),
        (0.118, 0.192),
        (0.110, 0.165),
        (0.0, 0.160),
    ]
    objs.append(add_lathe("plant_pot", pot_prof, m_clay, segs=24, cap_bottom=True))
    objs.append(add_sphere_blob("plant_soil", 0.108, m_soil, loc=(0, 0, 0.165), scale=(1.0, 1.0, 0.20), segs=16, rings=8))

    # 22 Graceful arching variegated spider plant leaves in 3 tiered whorls
    tiers = [
        (9, 0.25, 0.14, 0.032, 0.0),
        (8, 0.21, 0.22, 0.028, 0.35),
        (5, 0.14, 0.27, 0.024, 0.70),
    ]
    idx = 0
    for count, reach, peak_h, max_w, phase in tiers:
        for i in range(count):
            ang = phase + (2.0 * math.pi * i) / count + (idx % 3 - 1) * 0.08
            ca, sa = math.cos(ang), math.sin(ang)
            pts = []
            widths = []
            for k in range(7):
                u = k / 6.0
                r = 0.015 + reach * u
                # Fountain arch: rises up then gracefully droops outward
                z = 0.172 + peak_h * math.sin(u * math.pi * 0.78) - (u ** 2.4) * (peak_h * 0.75)
                pts.append((ca * r, sa * r, z))
                widths.append(max_w * (1.0 - u * 0.88) * (0.6 + 0.4 * math.sin(u * math.pi)))
            objs.append(add_ribbon_leaf(f"plant_leaf_{idx}", pts, widths, m_leaf, fold=0.22))
            idx += 1

    # 2 Cute trailing runner stems with tiny spiderette tufts!
    for s_idx, ang in enumerate([-0.65, 2.35]):
        ca, sa = math.cos(ang), math.sin(ang)
        s_pts = [
            (ca * 0.02, sa * 0.02, 0.19),
            (ca * 0.12, sa * 0.12, 0.30),
            (ca * 0.22, sa * 0.22, 0.24),
            (ca * 0.25, sa * 0.25, 0.14),
        ]
        objs.append(add_tube(f"plant_runner_{s_idx}", s_pts, 0.004, m_stem, segs=6))
        bx, by, bz = s_pts[-1]
        for j in range(4):
            ba = ang + j * (math.pi * 0.5)
            l_pts = [(bx, by, bz), (bx + math.cos(ba) * 0.032, by + math.sin(ba) * 0.032, bz + 0.015),
                     (bx + math.cos(ba) * 0.055, by + math.sin(ba) * 0.055, bz - 0.018)]
            objs.append(add_ribbon_leaf(f"plant_baby_{s_idx}_{j}", l_pts, [0.010, 0.014, 0.003], m_leaf, fold=0.2))
    return objs


def build_catnip_pot() -> List[bpy.types.Object]:
    """Glazed sage ceramic pot overflowing with vibrant bright-green organic cat grass & catnip blades."""
    m_sage = make_mat("CatnipPotSage", PALETTE["sage"], 0.24, 0.0,
                      tex_key="tex_catnip_pot",
                      tex_builder=lambda: tex_ceramic_speckle(PALETTE["sage"], "#4A664D", 235))
    m_foot = make_mat("CatnipPotFoot", "#D8C1A0", 0.78, 0.0)
    m_soil = make_mat("CatnipSoil", PALETTE["soil"], 0.95, 0.0)
    m_grass1 = make_mat("CatGrassBright", PALETTE["leaf_bright"], 0.54, 0.0)
    m_grass2 = make_mat("CatGrassLush", PALETTE["leaf_green"], 0.52, 0.0)
    m_bud = make_mat("CatnipFlower", PALETTE["lavender"], 0.65, 0.0)

    objs = []
    # Unglazed stoneware foot + ribbed glazed sage pot
    objs.append(add_cylinder("cn_foot", 0.088, 0.095, 0.022, m_foot, loc=(0, 0, 0), segs=24, bevel=0.004))
    pot_prof = [
        (0.094, 0.018),
        (0.122, 0.068),
        (0.128, 0.118),
        (0.122, 0.155),
        (0.112, 0.158),
        (0.106, 0.132),
        (0.0, 0.128),
    ]
    objs.append(add_lathe("cn_pot", pot_prof, m_sage, segs=24, cap_bottom=True))
    objs.append(add_sphere_blob("cn_soil", 0.104, m_soil, loc=(0, 0, 0.132), scale=(1.0, 1.0, 0.22), segs=14, rings=8))

    # 28 Vibrant arching cat-grass blades bursting densely out of the pot
    rng = np.random.default_rng(305)
    for i in range(28):
        ang = rng.uniform(0, 2 * math.pi)
        r0 = rng.uniform(0.01, 0.088)
        reach = rng.uniform(0.07, 0.15)
        h = rng.uniform(0.14, 0.22)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        widths = []
        for k in range(5):
            u = k / 4.0
            r = r0 + reach * (u ** 1.35)
            z = 0.136 + h * math.sin(u * math.pi * 0.65) - (u ** 2.2) * 0.045
            pts.append((ca * r, sa * r, z))
            widths.append(0.020 * (1.0 - u * 0.90))
        objs.append(add_ribbon_leaf(f"cn_blade_{i}", pts, widths, m_grass1 if i % 2 == 0 else m_grass2, fold=0.25))

    # 4 Central leafy catnip stems with clusters of broad heart leaves & tiny lavender flower buds
    for s_idx, (sx, sy, sh) in enumerate([(0.0, 0.0, 0.34), (-0.032, -0.025, 0.30), (0.036, -0.018, 0.31), (0.012, 0.035, 0.29)]):
        objs.append(add_tube(f"cn_stem_{s_idx}", [(sx * 0.4, sy * 0.4, 0.14), (sx, sy, sh)], 0.006, m_grass2, segs=6))
        for j in range(4):
            la = s_idx * 1.3 + j * 1.57
            lz = sh - 0.04 - j * 0.022
            objs.append(add_sphere_blob(f"cn_leaf_{s_idx}_{j}", 0.026, m_grass2,
                                        loc=(sx + math.cos(la) * 0.028, sy + math.sin(la) * 0.028, lz),
                                        rot=(0.25, 0.2, la), scale=(1.2, 0.85, 0.28), segs=10, rings=6))
        # Cute lavender catnip blossom tip
        objs.append(add_sphere_blob(f"cn_bud_{s_idx}", 0.016, m_bud, loc=(sx, sy, sh + 0.012),
                                    scale=(0.85, 0.85, 1.35), segs=10, rings=8, noise_amp=0.12, seed=s_idx))
    return objs


def build_bonsai() -> List[bpy.types.Object]:
    """Classic Japanese ceramic bonsai tray with gnarled sculpted trunk & lush pink sakura blossom clusters."""
    m_pot = make_mat("BonsaiIndigo", PALETTE["indigo_soft"], 0.26, 0.0,
                     tex_key="tex_bonsai_pot",
                     tex_builder=lambda: tex_ceramic_speckle(PALETTE["indigo_soft"], "#2C3A52", 236))
    m_soil = make_mat("BonsaiSoil", PALETTE["soil"], 0.94, 0.0)
    m_moss = make_mat("BonsaiMoss", PALETTE["matcha_bright"], 0.92, 0.0)
    m_bark = make_mat("BonsaiBark", PALETTE["bark"], 0.86, 0.0,
                      tex_key="tex_bark", tex_builder=lambda: tex_wood(PALETTE["bark"], "#3C2517", 9, vertical=True))
    m_sak1 = make_mat("SakuraBlossom1", PALETTE["sakura_pink"], 0.80, 0.0)
    m_sak2 = make_mat("SakuraBlossom2", PALETTE["sakura_soft"], 0.80, 0.0)
    m_sak3 = make_mat("SakuraBlossom3", PALETTE["sakura_deep"], 0.82, 0.0)

    objs = []
    # 4 Carved corner feet
    for sx in (-0.145, 0.145):
        for sy in (-0.095, 0.095):
            objs.append(add_beveled_box(f"bonsai_foot_{sx}_{sy}", (0.044, 0.038, 0.022), m_pot,
                                        loc=(sx, sy, 0.011), bevel=0.006, segs=2))
    # Rectangular rounded ceramic bonsai tray (Z = 0.018..0.112m)
    objs.append(add_rounded_basin("bonsai_tray", 0.38, 0.27, 0.096, 0.022, 0.045, m_pot,
                                  floor_t=0.014, flare_top=1.06, segs_corner=4, loc=(0, 0, 0.018)))
    objs.append(add_rounded_rim_collar("bonsai_rim", 0.38, 0.27, 0.096, 0.022, 0.045, 0.014, m_pot,
                                       flare_top=1.06, segs_corner=4, loc=(0, 0, 0.018)))
    # Soil bed + soft velvet moss mound
    objs.append(add_beveled_box("bonsai_soil", (0.33, 0.22, 0.028), m_soil, loc=(0, 0, 0.088), bevel=0.010, segs=2))
    objs.append(add_sphere_blob("bonsai_moss", 0.085, m_moss, loc=(0.06, -0.02, 0.098),
                                scale=(1.2, 0.85, 0.25), segs=12, rings=8, noise_amp=0.10, seed=5))

    # Gnarled S-curved sculpted bonsai trunk
    trunk_pts = [
        (-0.02, 0.0, 0.098),
        (0.035, -0.012, 0.165),
        (0.055, 0.010, 0.235),
        (-0.015, 0.015, 0.305),
        (-0.038, -0.008, 0.365),
        (0.012, 0.0, 0.420),
    ]
    trunk_rads = [0.036, 0.030, 0.026, 0.022, 0.018, 0.012]
    objs.append(add_tube("bonsai_trunk", trunk_pts, trunk_rads, m_bark, segs=10))

    # 4 Exposed surface roots (nebari) gripping soil
    for i, (dx, dy) in enumerate([(-0.07, -0.04), (0.06, -0.05), (-0.06, 0.05), (0.05, 0.05)]):
        r_pts = [(-0.02, 0.0, 0.118), (-0.02 + dx * 0.6, dy * 0.6, 0.106), (-0.02 + dx, dy, 0.095)]
        objs.append(add_tube(f"bonsai_root_{i}", r_pts, [0.016, 0.011, 0.006], m_bark, segs=6))

    # 3 Major branches reaching into the 3 sakura blossom pads
    branches = [
        [(0.045, 0.005, 0.245), (0.115, -0.018, 0.275), (0.155, -0.025, 0.305)],
        [(-0.018, 0.012, 0.312), (-0.110, -0.012, 0.335), (-0.155, -0.015, 0.355)],
        [(-0.022, -0.005, 0.370), (0.045, 0.018, 0.410), (0.088, 0.010, 0.435)],
    ]
    for bi, bpts in enumerate(branches):
        objs.append(add_tube(f"bonsai_branch_{bi}", bpts, [0.016, 0.012, 0.008], m_bark, segs=8))

    # Lush fuller multi-puff clouds of sakura cherry blossoms crowning all 3 tiers (lean 10x6 puffs -> <3,100 tris)!
    clouds = [
        # (center_x, center_y, center_z, radius, count, seed)
        (0.01, 0.0, 0.455, 0.118, 8, 10),     # lush crown
        (-0.152, -0.012, 0.368, 0.092, 6, 20),  # left pad
        (0.150, -0.018, 0.318, 0.084, 6, 30),   # right lower pad
    ]
    mats = [m_sak1, m_sak2, m_sak3]
    p_idx = 0
    for cx, cy, cz, rad, count, sd in clouds:
        rng = np.random.default_rng(sd)
        for k in range(count):
            ang = (2.0 * math.pi * k) / max(1, count - 1) if k > 0 else 0.0
            dist = 0.0 if k == 0 else rad * rng.uniform(0.45, 0.85)
            px = cx + math.cos(ang) * dist
            py = cy + math.sin(ang) * dist * 0.78
            pz = cz + (0.028 if k == 0 else rng.uniform(-0.020, 0.026))
            pr = rad * rng.uniform(0.50, 0.68)
            objs.append(add_sphere_blob(f"bonsai_blossom_{p_idx}", pr, mats[p_idx % 3],
                                        loc=(px, py, pz), scale=(1.18, 1.02, 0.74),
                                        segs=10, rings=6, noise_amp=0.14, noise_freq=5.0, seed=p_idx))
            p_idx += 1
    return objs


def build_teatable() -> List[bpy.types.Object]:
    """Low Japanese cedar chabudai tea table with ceramic matcha bowl, bamboo whisk & golden taiyaki plate."""
    m_cedar = mat_cedar_warm()
    m_dark = make_mat("TeaTableApron", PALETTE["cedar_dark"], 0.44, 0.0)
    m_chawan = make_mat("ChawanDark", "#3E3028", 0.24, 0.0)
    m_plate = make_mat("TeaPlateCream", PALETTE["cream"], 0.22, 0.0)
    m_bam = make_mat("TeaWhiskBam", PALETTE["bamboo"], 0.45, 0.0)

    objs = []
    tw, td, th = 0.68, 0.48, 0.28
    # Beveled cedar tabletop (top at Z = 0.28m)
    objs.append(add_beveled_box("tt_top", (tw, td, 0.034), m_cedar,
                                loc=(0, 0, th - 0.017), bevel=0.010, segs=3, uv_scale=1.8))
    # Under-apron frame
    objs.append(add_beveled_box("tt_apron", (tw - 0.12, td - 0.10, 0.030), m_dark,
                                loc=(0, 0, th - 0.044), bevel=0.005, segs=2))
    # 4 Gracefully tapered splayed legs
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(add_cylinder(f"tt_leg_{sx}_{sy}", 0.019, 0.028, th - 0.032, m_cedar,
                                     loc=(sx * (tw * 0.5 - 0.075), sy * (td * 0.5 - 0.068), 0.0),
                                     rot=(-sy * 0.06, sx * 0.06, 0), segs=12, bevel=0.004))

    # Artisanal dark chawan matcha bowl + frothy bright matcha tea (left side)
    objs.extend(add_teacup("tt_matcha", (-0.14, -0.02, th), m_chawan, tea_hex="#68A84F", scale=1.55))

    # Mini carved bamboo chasen matcha whisk standing right beside bowl
    wx, wy = -0.02, 0.06
    objs.append(add_cylinder("tt_whisk_h", 0.012, 0.014, 0.042, m_bam, loc=(wx, wy, th), segs=12, bevel=0.002))
    for i in range(10):
        a = 2.0 * math.pi * i / 10
        ca, sa = math.cos(a), math.sin(a)
        pts = [(wx + ca * 0.011, wy + sa * 0.011, th + 0.040),
               (wx + ca * 0.024, wy + sa * 0.024, th + 0.072),
               (wx + ca * 0.016, wy + sa * 0.016, th + 0.092)]
        objs.append(add_tube(f"tt_whisk_tine_{i}", pts, 0.0022, m_bam, segs=5))

    # Cream rectangular ceramic plate + plump golden Taiyaki pastry (right side)
    objs.append(add_beveled_box("tt_plate", (0.21, 0.14, 0.014), m_plate,
                                loc=(0.14, -0.03, th + 0.007), rot=(0, 0, -0.08), bevel=0.006, segs=2))
    objs.extend(add_taiyaki_fish("tt_taiyaki", loc=(0.14, -0.03, th + 0.034),
                                 rot=(math.pi * 0.5, 0.0, -0.18), scale=0.72))
    return objs


def build_andon_lantern() -> List[bpy.types.Object]:
    """Traditional slatted dark-cedar Japanese paper lantern with warm glowing emissive washi core."""
    m_dark = mat_cedar_dark()
    m_washi = make_mat("AndonWashi", PALETTE["washi_glow"], 0.72, 0.0,
                       emission_hex=PALETTE["washi_glow"], emission_strength=2.5,
                       tex_key="tex_washi_andon", tex_builder=lambda: tex_washi_gold(PALETTE["washi_glow"]))
    m_brass = mat_brass()

    objs = []
    # 4 Low corner block feet + stepped square dark-cedar base
    for sx in (-0.135, 0.135):
        for sy in (-0.135, 0.135):
            objs.append(add_beveled_box(f"an_foot_{sx}_{sy}", (0.046, 0.046, 0.024), m_dark,
                                        loc=(sx, sy, 0.012), bevel=0.005, segs=2))
    objs.append(add_beveled_box("an_base", (0.33, 0.33, 0.032), m_dark, loc=(0, 0, 0.036), bevel=0.007, segs=2))

    # Glowing warm emissive washi paper inner core
    objs.append(add_beveled_box("an_washi_core", (0.232, 0.232, 0.475), m_washi,
                                loc=(0, 0, 0.292), bevel=0.006, segs=2, uv_scale=2.2))

    # 4 Slim dark-cedar vertical corner posts
    for sx in (-0.125, 0.125):
        for sy in (-0.125, 0.125):
            objs.append(add_beveled_box(f"an_post_{sx}_{sy}", (0.024, 0.024, 0.50), m_dark,
                                        loc=(sx, sy, 0.302), bevel=0.004, segs=2))

    # Kumiko lattice horizontal & vertical wooden slats wrapping all 4 faces
    for hz in (0.145, 0.295, 0.445, 0.538):
        objs.append(add_beveled_box(f"an_slat_f_{hz}", (0.265, 0.012, 0.014), m_dark, loc=(0, -0.126, hz), bevel=0.002, segs=1))
        objs.append(add_beveled_box(f"an_slat_b_{hz}", (0.265, 0.012, 0.014), m_dark, loc=(0, 0.126, hz), bevel=0.002, segs=1))
        objs.append(add_beveled_box(f"an_slat_l_{hz}", (0.012, 0.265, 0.014), m_dark, loc=(-0.126, 0, hz), bevel=0.002, segs=1))
        objs.append(add_beveled_box(f"an_slat_r_{hz}", (0.012, 0.265, 0.014), m_dark, loc=(0.126, 0, hz), bevel=0.002, segs=1))
    # Central vertical kumiko mullion on each face
    for vx, vy, sx, sy in [(0, -0.126, 0.011, 0.011), (0, 0.126, 0.011, 0.011), (-0.126, 0, 0.011, 0.011), (0.126, 0, 0.011, 0.011)]:
        objs.append(add_beveled_box(f"an_mull_{vx}_{vy}", (sx, sy, 0.48), m_dark, loc=(vx, vy, 0.298), bevel=0.002, segs=1))

    # Overhanging stepped traditional Japanese roof cap + turned brass finial
    objs.append(add_beveled_box("an_roof_1", (0.345, 0.345, 0.024), m_dark, loc=(0, 0, 0.562), bevel=0.007, segs=2))
    objs.append(add_beveled_box("an_roof_2", (0.255, 0.255, 0.024), m_dark, loc=(0, 0, 0.584), bevel=0.007, segs=2))
    objs.append(add_sphere_blob("an_finial", 0.018, m_brass, loc=(0, 0, 0.608), scale=(1.0, 1.0, 1.15), segs=12, rings=8))
    return objs


def build_bamboo_lamp() -> List[bpy.types.Object]:
    """Graceful curved bamboo floor lamp with warm glowing woven-gold dome shade."""
    m_dark = mat_cedar_dark()
    m_bam = mat_bamboo()
    m_node = make_mat("BambooJoint", PALETTE["bamboo_node"], 0.45, 0.0)
    m_shade = make_mat("WovenGoldShade", "#E6AC4A", 0.62, 0.05,
                       emission_hex="#FFAA38", emission_strength=1.55,
                       tex_key="tex_gold_weave",
                       tex_builder=lambda: tex_rattan("#ECAE4B", "#A66F24"))
    m_bulb = make_mat("LampBulbGlow", "#FFF1C4", 0.2, 0.0,
                      emission_hex="#FFE296", emission_strength=4.0)
    m_brass = mat_brass()

    objs = []
    # Weighted stepped dark-cedar circular base (slightly offset +Y so curved lamp balances around origin)
    objs.append(add_cylinder("bl_base1", 0.165, 0.160, 0.036, m_dark, loc=(0, 0.08, 0.0), segs=26, bevel=0.008))
    objs.append(add_cylinder("bl_base2", 0.115, 0.095, 0.024, m_dark, loc=(0, 0.08, 0.034), segs=22, bevel=0.006))
    objs.append(add_cylinder("bl_collar", 0.034, 0.030, 0.042, m_brass, loc=(0, 0.08, 0.054), segs=16, bevel=0.004))

    # Graceful S-curved bamboo floor stem arching forward over -Y
    stem_pts = [
        (0.0, 0.080, 0.06),
        (0.0, 0.110, 0.26),
        (0.0, 0.125, 0.48),
        (0.0, 0.105, 0.68),
        (0.0, 0.045, 0.84),
        (0.0, -0.055, 0.94),
        (0.0, -0.145, 0.93),
        (0.0, -0.175, 0.87),
    ]
    stem_rads = [0.024, 0.022, 0.020, 0.0185, 0.017, 0.015, 0.013, 0.011]
    objs.append(add_tube("bl_stem", stem_pts, stem_rads, m_bam, segs=12, uv_scale=3.0))

    # Segmented carved bamboo joint rings along the curve
    for idx in (1, 2, 3, 4, 5):
        p = Vector(stem_pts[idx])
        t = (Vector(stem_pts[idx + 1]) - Vector(stem_pts[idx - 1])).normalized()
        rot_q = Vector((0, 0, 1)).rotation_difference(t).to_euler()
        objs.append(add_cylinder(f"bl_node_{idx}", stem_rads[idx] * 1.18, stem_rads[idx] * 1.18, 0.014, m_node,
                                 loc=(p.x, p.y, p.z), rot=(rot_q.x, rot_q.y, rot_q.z), segs=14, bevel=0.004))

    # Brass pendant cord & warm glowing woven-gold dome shade!
    sx, sy = 0.0, -0.175
    objs.append(add_tube("bl_cord", [(sx, sy, 0.87), (sx, sy, 0.79)], 0.004, m_brass, segs=6))
    objs.append(add_cylinder("bl_cap", 0.032, 0.024, 0.024, m_brass, loc=(sx, sy, 0.775), segs=16, bevel=0.004))
    shade_prof = [
        (0.142, 0.625),
        (0.148, 0.665),
        (0.135, 0.718),
        (0.098, 0.758),
        (0.034, 0.782),
        (0.028, 0.776),
        (0.090, 0.750),
        (0.125, 0.712),
        (0.134, 0.630),
    ]
    objs.append(add_lathe("bl_shade", shade_prof, m_shade, segs=26, loc=(sx, sy, 0.0), cap_bottom=False, uv_scale=3.5))
    # Warm glowing inner light bulb
    objs.append(add_sphere_blob("bl_bulb", 0.042, m_bulb, loc=(sx, sy, 0.705), scale=(1.0, 1.0, 1.15), segs=14, rings=10))
    return objs


def build_hibachi() -> List[bpy.types.Object]:
    """Glazed indigo-and-cream ceramic charcoal brazier with glowing warm ember coals inside."""
    m_indigo = make_mat("HibachiIndigo", PALETTE["indigo"], 0.22, 0.0,
                        tex_key="tex_hibachi_indigo",
                        tex_builder=lambda: tex_ceramic_speckle(PALETTE["indigo"], "#1F2B40", 238))
    m_cream = mat_cream_ceramic()
    m_wood = mat_cedar_dark()
    m_ash = make_mat("HibachiAsh", PALETTE["ash"], 0.95, 0.0,
                     tex_key="tex_ash",
                     tex_builder=lambda: tex_litter_sand(PALETTE["ash"], "#8E8980", "#D9D5CD", 170))
    m_char = make_mat("HibachiCharcoal", "#241E1C", 0.85, 0.0)
    m_ember = make_mat("HibachiEmber", "#FF2A04", 0.42, 0.0,
                       emission_hex="#FF3306", emission_strength=2.4)
    m_iron = make_mat("HibachiIron", PALETTE["iron"], 0.42, 0.78)

    objs = []
    # Traditional barrel ceramic hibachi (indigo base + cream shoulder glaze band)
    lower_prof = [
        (0.145, 0.0),
        (0.175, 0.035),
        (0.205, 0.125),
        (0.208, 0.210),
        (0.168, 0.210),
        (0.155, 0.050),
        (0.0, 0.045),
    ]
    objs.append(add_lathe("hb_lower", lower_prof, m_indigo, segs=28, cap_bottom=True))
    upper_prof = [
        (0.208, 0.205),
        (0.198, 0.285),
        (0.184, 0.318),
        (0.155, 0.318),
        (0.160, 0.205),
    ]
    objs.append(add_lathe("hb_upper", upper_prof, m_cream, segs=28, cap_bottom=False))
    # Dark-cedar top rim ring & 2 carved wooden side handles
    rim_pts = [(math.cos(2 * math.pi * i / 28) * 0.170, math.sin(2 * math.pi * i / 28) * 0.170, 0.324) for i in range(29)]
    objs.append(add_tube("hb_rim", rim_pts, 0.017, m_wood, segs=8, cap_ends=False))
    for side in (-1.0, 1.0):
        objs.append(add_beveled_box(f"hb_handle_{side}", (0.028, 0.072, 0.032), m_wood,
                                    loc=(side * 0.208, 0.0, 0.235), bevel=0.008, segs=2))

    # Pale gray ash bed mound inside
    objs.append(add_cylinder("hb_ash", 0.158, 0.156, 0.024, m_ash, loc=(0, 0, 0.228), segs=22, bevel=0.005))

    # Glowing hot charcoal embers & charred binchotan logs in center!
    objs.append(add_sphere_blob("hb_ember_core", 0.068, m_ember, loc=(0, 0, 0.252),
                                scale=(1.1, 1.0, 0.45), segs=14, rings=8, noise_amp=0.14, seed=51))
    char_specs = [
        ((-0.038, -0.025, 0.264), (0.35, 0.55, 0.4), m_char),
        ((0.038, 0.018, 0.266), (-0.4, -0.45, 1.2), m_char),
        ((-0.010, 0.042, 0.262), (0.5, -0.2, 2.1), m_char),
        ((0.022, -0.040, 0.261), (-0.3, 0.5, -0.6), m_char),
        ((0.0, 0.0, 0.272), (0.2, -0.45, 0.8), m_ember),
    ]
    for i, (loc, rot, mat) in enumerate(char_specs):
        objs.append(add_cylinder(f"hb_coal_{i}", 0.017, 0.015, 0.085, mat, loc=loc, rot=rot, segs=8, bevel=0.005))

    # Iron 3-prong gotoku trivet ring resting over embers
    trivet_pts = [(math.cos(2 * math.pi * i / 20) * 0.095, math.sin(2 * math.pi * i / 20) * 0.095, 0.268) for i in range(21)]
    objs.append(add_tube("hb_trivet_ring", trivet_pts, 0.006, m_iron, segs=6, cap_ends=False))
    for i in range(3):
        a = 2.0 * math.pi * i / 3.0 + 0.5
        ca, sa = math.cos(a), math.sin(a)
        objs.append(add_tube(f"hb_trivet_prong_{i}",
                             [(ca * 0.095, sa * 0.095, 0.245), (ca * 0.095, sa * 0.095, 0.322), (ca * 0.068, sa * 0.068, 0.328)],
                             0.006, m_iron, segs=6))
    return objs


def build_maneki_statue() -> List[bpy.types.Object]:
    """Adorable waving ceramic white-and-gold Maneki-Neko lucky cat on a crimson silk cushion."""
    m_cushion = make_mat("ManekiCushion", PALETTE["crimson"], 0.72, 0.0,
                         tex_key="tex_crimson_linen", tex_builder=lambda: tex_linen(PALETTE["crimson"]))
    m_tassel = make_mat("ManekiTassel", PALETTE["yuzu"], 0.60, 0.25)

    objs = []
    # Plush crimson silk cushion with 4 golden corner tassels
    objs.append(add_pillow("mn_cushion", 0.165, 0.165, 0.065, m_cushion,
                           loc=(0, 0, 0.0), dimple=0.14, squareness=0.80, segs_u=18, segs_v=8))
    for i, (cx, cy) in enumerate([(-0.142, -0.142), (0.142, -0.142), (0.142, 0.142), (-0.142, 0.142)]):
        objs.extend(add_tassel(f"mn_tassel_{i}", (cx, cy), 0.0, m_tassel))
    # Ceramic Maneki-Neko statue seated proudly on cushion
    objs.extend(add_maneki_figure("mn_cat", scale=1.0, loc=(0, 0, 0.054), solid_gold=False))
    return objs


def build_bookshelf() -> List[bpy.types.Object]:
    """Low cedar Japanese bookcase (0.88m x 0.34m x 0.78m) filled with tilted & neat colorful cloth-bound books."""
    m_cedar = mat_cedar_warm()
    m_light = make_mat("BookshelfBack", PALETTE["cedar_light"], 0.50, 0.0)
    m_dark = make_mat("BookshelfDark", PALETTE["cedar_dark"], 0.44, 0.0)
    m_pages = make_mat("BookPages", PALETTE["paper"], 0.90, 0.0)
    m_vase = make_mat("ShelfVase", PALETTE["sage"], 0.22, 0.0)

    w, d, h = 0.88, 0.34, 0.78
    t = 0.026
    objs = []
    # 4 Short tapered wooden legs (Z = 0..0.06m)
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs.append(add_cylinder(f"bs_leg_{sx}_{sy}", 0.018, 0.026, 0.065, m_dark,
                                     loc=(sx * (w * 0.5 - 0.055), sy * (d * 0.5 - 0.048), 0.0), segs=10, bevel=0.004))

    # Main cedar carcass: bottom shelf (Z=0.065), mid shelf (Z=0.405), overhanging top plank (top EXACT Z=0.78m!)
    objs.append(add_beveled_box("bs_bot", (w - 0.02, d - 0.02, t), m_cedar, loc=(0, 0, 0.078), bevel=0.006, segs=1))
    objs.append(add_beveled_box("bs_mid", (w - 0.04, d - 0.03, t), m_cedar, loc=(0, 0.004, 0.415), bevel=0.005, segs=1))
    objs.append(add_beveled_box("bs_top", (w, d, 0.030), m_cedar, loc=(0, 0, h - 0.015), bevel=0.008, segs=2))
    # Back cedar panel
    objs.append(add_beveled_box("bs_back", (w - 0.03, 0.016, h - 0.09), m_light, loc=(0, d * 0.5 - 0.020, 0.415), bevel=0.003, segs=1))
    # Shoji-inspired vertical slatted side panels
    for side in (-1.0, 1.0):
        sx = side * (w * 0.5 - 0.024)
        for dy in (-d * 0.5 + 0.030, d * 0.5 - 0.030):
            objs.append(add_beveled_box(f"bs_stile_{side}_{dy}", (0.026, 0.034, h - 0.095), m_cedar,
                                        loc=(sx, dy, 0.415), bevel=0.005, segs=1))
        for sy in (-0.065, 0.0, 0.065):
            objs.append(add_beveled_box(f"bs_slat_{side}_{sy}", (0.014, 0.018, h - 0.105), m_dark,
                                        loc=(sx, sy, 0.415), bevel=0.003, segs=1))

    # Curated matte cloth-bound book colors (clean solid PBR -> ultra-lean < 90KB GLB!)
    book_colors = [
        PALETTE["persimmon"], PALETTE["matcha"], PALETTE["indigo"],
        PALETTE["yuzu"], PALETTE["plum"], PALETTE["terracotta"],
        PALETTE["sage"], PALETTE["cedar_dark"], PALETTE["sky"], PALETTE["crimson"],
    ]
    book_mats = [make_mat(f"BookCloth_{i}", c, 0.84, 0.0) for i, c in enumerate(book_colors)]

    def add_book(bname: str, bw: float, bd: float, bh: float, mat: bpy.types.Material,
                 loc: Tuple[float, float, float], rot: Tuple[float, float, float] = (0, 0, 0)) -> None:
        objs.append(add_beveled_box(bname, (bw, bd, bh), mat, loc=loc, rot=rot, bevel=0.004, segs=1))
        objs.append(add_beveled_box(f"{bname}_pg", (bw * 0.78, bd * 0.92, bh * 0.94), m_pages,
                                    loc=(loc[0], loc[1] + 0.005, loc[2] + 0.002), rot=rot, bevel=0.001, segs=1))

    # Upper shelf books (Z base = 0.428)
    ux = -0.375
    upper_specs = [
        (0.036, 0.21, 0.24, 0), (0.032, 0.20, 0.22, 1), (0.042, 0.22, 0.25, 2),
        (0.030, 0.19, 0.20, 3), (0.038, 0.21, 0.23, 4), (0.034, 0.20, 0.24, 5),
        (0.040, 0.21, 0.22, 6),
    ]
    for i, (bw, bd, bh, ci) in enumerate(upper_specs):
        add_book(f"bs_ubook_{i}", bw, bd, bh, book_mats[ci], (ux + bw * 0.5, -0.015, 0.428 + bh * 0.5))
        ux += bw + 0.004
    add_book("bs_lean_1", 0.034, 0.20, 0.23, book_mats[7], (ux + 0.045, -0.015, 0.428 + 0.112), rot=(0, -0.24, 0))
    add_book("bs_lean_2", 0.032, 0.19, 0.21, book_mats[8], (ux + 0.095, -0.015, 0.428 + 0.102), rot=(0, -0.30, 0))
    rx = 0.245
    for i, (bw, bd, bh, ci) in enumerate([(0.040, 0.21, 0.25, 9), (0.034, 0.20, 0.22, 1), (0.038, 0.21, 0.24, 3)]):
        add_book(f"bs_rbook_{i}", bw, bd, bh, book_mats[ci], (rx + bw * 0.5, -0.015, 0.428 + bh * 0.5))
        rx += bw + 0.004

    # Lower shelf books (Z base = 0.091)
    for i, (bw, bd, bh, ci, yaw) in enumerate([(0.23, 0.19, 0.036, 2, 0.04), (0.21, 0.18, 0.034, 0, -0.06), (0.19, 0.17, 0.032, 3, 0.08)]):
        add_book(f"bs_stack_{i}", bw, bd, bh, book_mats[ci], (-0.23, -0.015, 0.091 + 0.018 + i * 0.035), rot=(0, 0, yaw))
    lx = -0.05
    lower_specs = [
        (0.038, 0.21, 0.24, 5), (0.042, 0.22, 0.26, 1), (0.032, 0.20, 0.21, 4),
        (0.036, 0.21, 0.24, 8), (0.044, 0.22, 0.25, 9), (0.034, 0.20, 0.22, 6),
        (0.038, 0.21, 0.23, 0), (0.035, 0.20, 0.25, 2),
    ]
    for i, (bw, bd, bh, ci) in enumerate(lower_specs):
        add_book(f"bs_lbook_{i}", bw, bd, bh, book_mats[ci], (lx + bw * 0.5, -0.015, 0.091 + bh * 0.5))
        lx += bw + 0.004

    # Tiny glazed ceramic trinket bowl tucked neatly inside lower-left stack so total height stays EXACT 0.78m!
    v_prof = [(0.022, 0.0), (0.036, 0.026), (0.030, 0.056), (0.020, 0.068), (0.016, 0.068)]
    objs.append(add_lathe("bs_stack_vase", v_prof, m_vase, segs=14, loc=(-0.22, -0.01, 0.091 + 0.106), cap_bottom=True))
    return objs


def build_vinyl_player() -> List[bpy.types.Object]:
    """Retro warm-walnut turntable record player on tapered legs with vinyl disc & golden tonearm."""
    m_walnut = mat_walnut()
    m_brass = mat_brass()
    m_steel = mat_steel()
    m_vinyl = make_mat("VinylLP", PALETTE["vinyl_black"], 0.22, 0.12,
                       tex_key="tex_vinyl", tex_builder=tex_vinyl)
    m_label = make_mat("VinylLabel", PALETTE["persimmon"], 0.48, 0.0)
    m_led = make_mat("VinylLED", "#FFAA42", 0.2, 0.0, emission_hex="#FFAA42", emission_strength=3.2)
    m_cover = make_mat("AcrylicCover", "#ECE7DE", 0.08, 0.0, alpha=0.22)
    m_dark = make_mat("HeadshellDark", PALETTE["ink"], 0.35, 0.2)

    objs = []
    # 4 Mid-century splayed tapered walnut legs with gleaming brass foot tips (Z = 0..0.28m)
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx = sx * 0.185
            ly = sy * 0.135
            rot = (-sy * 0.09, sx * 0.09, 0.0)
            objs.append(add_cylinder(f"vp_ferrule_{sx}_{sy}", 0.013, 0.016, 0.048, m_brass,
                                     loc=(lx * 1.07, ly * 1.07, 0.0), rot=rot, segs=12, bevel=0.003))
            objs.append(add_cylinder(f"vp_leg_{sx}_{sy}", 0.016, 0.025, 0.245, m_walnut,
                                     loc=(lx * 1.05, ly * 1.05, 0.042), rot=rot, segs=12, bevel=0.004))

    # Beveled warm-walnut plinth cabinet (Z = 0.275..0.405m)
    objs.append(add_beveled_box("vp_plinth", (0.46, 0.36, 0.128), m_walnut,
                                loc=(0, 0, 0.339), bevel=0.010, segs=3, uv_scale=1.8))
    # Front brushed-brass control plate + 2 rotary knobs + glowing warm power LED
    objs.append(add_beveled_box("vp_faceplate", (0.38, 0.008, 0.044), m_brass,
                                loc=(0, -0.180, 0.335), bevel=0.003, segs=2))
    for kx in (0.10, 0.15):
        objs.append(add_cylinder(f"vp_knob_{kx}", 0.014, 0.013, 0.018, m_brass,
                                 loc=(kx, -0.184, 0.335), rot=(math.pi * 0.5, 0, 0), segs=14, bevel=0.003))
    objs.append(add_sphere_blob("vp_led", 0.005, m_led, loc=(-0.145, -0.185, 0.335), segs=8, rings=6))

    # Brushed steel platter + grooved black vinyl LP + persimmon center record label + spindle
    deck_z = 0.403
    px, py = -0.042, 0.004
    objs.append(add_cylinder("vp_platter", 0.148, 0.146, 0.016, m_steel, loc=(px, py, deck_z), segs=24, bevel=0.003))
    objs.append(add_cylinder("vp_vinyl", 0.143, 0.143, 0.005, m_vinyl, loc=(px, py, deck_z + 0.016),
                             segs=26, bevel=0.001, uv_scale=3.4, uv_mode="PLANAR_XY"))
    objs.append(add_cylinder("vp_label", 0.050, 0.050, 0.006, m_label, loc=(px, py, deck_z + 0.017), segs=20, bevel=0.001))
    objs.append(add_cylinder("vp_spindle", 0.004, 0.004, 0.016, m_steel, loc=(px, py, deck_z + 0.020), segs=8, bevel=0.001))

    # Gleaming golden S-shaped tonearm on gimbal base (right-back)
    gx, gy = 0.165, 0.095
    objs.append(add_cylinder("vp_gimbal_base", 0.032, 0.028, 0.024, m_brass, loc=(gx, gy, deck_z), segs=14, bevel=0.004))
    objs.append(add_cylinder("vp_gimbal_post", 0.012, 0.012, 0.030, m_brass, loc=(gx, gy, deck_z + 0.020), segs=12, bevel=0.002))
    objs.append(add_cylinder("vp_counterwt", 0.015, 0.015, 0.026, m_brass,
                             loc=(gx + 0.010, gy + 0.032, deck_z + 0.042), rot=(math.pi * 0.5, 0, -0.35), segs=12, bevel=0.003))
    arm_pts = [
        (gx + 0.008, gy + 0.028, deck_z + 0.042),
        (gx, gy, deck_z + 0.042),
        (gx - 0.012, gy - 0.070, deck_z + 0.042),
        (gx - 0.035, gy - 0.135, deck_z + 0.040),
        (gx - 0.088, gy - 0.175, deck_z + 0.032),
    ]
    objs.append(add_tube("vp_tonearm", arm_pts, 0.0062, m_brass, segs=8))
    objs.append(add_beveled_box("vp_headshell", (0.024, 0.038, 0.012), m_dark,
                                loc=(gx - 0.096, gy - 0.184, deck_z + 0.029), rot=(0, 0, 0.65), bevel=0.003, segs=1))

    # Sleek open hinged smoked-acrylic dust cover tilted back cleanly so vinyl & gold tonearm shine!
    objs.append(add_beveled_box("vp_cover", (0.44, 0.30, 0.010), m_cover,
                                loc=(0, 0.250, deck_z + 0.095), rot=(math.radians(38), 0, 0), bevel=0.004, segs=1))
    return objs


def build_daruma_tray() -> List[bpy.types.Object]:
    """Lacquered wooden tray holding a cheerful red-and-gold Japanese Daruma doll & ceramic teacup."""
    m_tray = mat_lacquer()
    m_red = make_mat("DarumaRed", PALETTE["daruma_red"], 0.22, 0.0)
    m_face = make_mat("DarumaFace", PALETTE["cream"], 0.32, 0.0)
    m_ink = make_mat("DarumaInk", PALETTE["ink"], 0.24, 0.0)
    m_white = make_mat("DarumaEyeWhite", "#FFFFFF", 0.20, 0.0)
    m_gold = mat_gold()
    m_cup = make_mat("DarumaCup", PALETTE["cream_warm"], 0.24, 0.0,
                     tex_key="tex_daruma_cup",
                     tex_builder=lambda: tex_ceramic_speckle(PALETTE["cream_warm"], "#5D4838", 239))

    objs = []
    # Lacquered wooden serving tray with raised beveled rim (0.44m x 0.32m x 0.036m)
    objs.append(add_rounded_basin("dt_tray", 0.44, 0.32, 0.036, 0.018, 0.035, m_tray,
                                  floor_t=0.014, flare_top=1.05, segs_corner=4))
    # Subtle gold trim pinstripe around tray outer edge
    objs.append(add_rounded_rim_collar("dt_tray_rim", 0.44, 0.32, 0.034, 0.012, 0.035, 0.008, m_gold,
                                       flare_top=1.05, segs_corner=4))

    # Cheerful plump vermilion-red & gold Japanese Daruma doll (left-center)
    dx, dy, dz = -0.068, 0.005, 0.014
    daruma_prof = [
        (0.055, 0.0),
        (0.088, 0.032),
        (0.098, 0.088),
        (0.092, 0.145),
        (0.068, 0.188),
        (0.032, 0.205),
        (0.0, 0.208),
    ]
    objs.append(add_lathe("dt_daruma_body", daruma_prof, m_red, segs=26, loc=(dx, dy, dz), cap_bottom=True))
    # Warm cream painted face oval inset on upper front (-Y)
    objs.append(add_sphere_blob("dt_daruma_face", 0.062, m_face,
                                loc=(dx, dy - 0.048, dz + 0.132), scale=(1.05, 0.72, 0.78), segs=18, rings=12))
    # Bold expressive black crane eyebrows & beard/mustache curls!
    for side in (-1.0, 1.0):
        # Expressive thick arched crane eyebrow
        b_pts = [
            (dx + side * 0.010, dy - 0.090, dz + 0.156),
            (dx + side * 0.028, dy - 0.089, dz + 0.165),
            (dx + side * 0.046, dy - 0.080, dz + 0.154),
        ]
        objs.append(add_tube(f"dt_brow_{side}", b_pts, [0.0045, 0.007, 0.004], m_ink, segs=6))
        # Large round white sclera eyes
        objs.append(add_sphere_blob(f"dt_eye_w_{side}", 0.014, m_white,
                                    loc=(dx + side * 0.024, dy - 0.089, dz + 0.138), scale=(1.0, 0.45, 1.0), segs=12, rings=8))
        # Classic painted curled mustache wing
        m_pts = [
            (dx + side * 0.006, dy - 0.092, dz + 0.114),
            (dx + side * 0.024, dy - 0.090, dz + 0.111),
            (dx + side * 0.042, dy - 0.081, dz + 0.118),
        ]
        objs.append(add_tube(f"dt_stache_{side}", m_pts, [0.004, 0.006, 0.0035], m_ink, segs=6))
    # Painted black pupil in Daruma's left eye (traditional wish-making Daruma!) + subtle smile
    objs.append(add_sphere_blob("dt_pupil", 0.008, m_ink, loc=(dx - 0.024, dy - 0.095, dz + 0.138), scale=(1.0, 0.5, 1.0), segs=10, rings=6))
    objs.append(add_sphere_blob("dt_pupil_r", 0.008, m_ink, loc=(dx + 0.024, dy - 0.095, dz + 0.138), scale=(1.0, 0.5, 1.0), segs=10, rings=6))
    # Gleaming gold ornamental belly collar & fortune emblem stripes!
    for i, off_x in enumerate((-0.028, 0.0, 0.028)):
        objs.append(add_beveled_box(f"dt_gold_stripe_{i}", (0.011, 0.012, 0.056 if i == 1 else 0.042), m_gold,
                                    loc=(dx + off_x, dy - 0.093 + abs(off_x) * 0.25, dz + 0.056),
                                    rot=(0.12, 0, off_x * 4.0), bevel=0.003, segs=2))

    # Matching ceramic teacup on dark round coaster (right side of tray)
    cx, cy = 0.112, -0.015
    objs.append(add_cylinder("dt_coaster", 0.052, 0.052, 0.008, m_tray, loc=(cx, cy, dz), segs=20, bevel=0.002))
    objs.extend(add_teacup("dt_cup", (cx, cy, dz + 0.008), m_cup, scale=1.12))
    return objs


# =============================================================================
# 9. SHELF MEMENTO BUILDERS (5 ITEMS — ~0.16m TALL!)
# =============================================================================

def build_memento_bell() -> List[bpy.types.Object]:
    """Shiny golden brass collar bell with crimson silk bow (~0.16m tall)."""
    m_gold = mat_gold()
    m_wood = mat_cedar_dark()
    m_ribbon = make_mat("MementoRibbon", PALETTE["crimson"], 0.48, 0.0)
    m_slot = make_mat("MementoBellSlot", PALETTE["ink"], 0.5, 0.0)

    objs = []
    # Tiny turned dark-cedar display ring stand (Z = 0..0.024m)
    objs.append(add_lathe("mb_stand", [(0.046, 0.0), (0.048, 0.012), (0.038, 0.024), (0.026, 0.020), (0.0, 0.016)],
                          m_wood, segs=22, cap_bottom=True))
    # Gleaming brass sphere bell (R = 0.054m, center Z = 0.072m)
    bz = 0.072
    objs.append(add_sphere_blob("mb_bell", 0.054, m_gold, loc=(0, 0, bz), segs=24, rings=16))
    eq_pts = [(math.cos(2 * math.pi * i / 28) * 0.054, math.sin(2 * math.pi * i / 28) * 0.054, bz) for i in range(29)]
    objs.append(add_tube("mb_ridge", eq_pts, 0.0055, m_gold, segs=8, cap_ends=False))
    # Top brass loop eyelet
    loop_pts = [(math.cos(2 * math.pi * i / 16) * 0.016, 0.0, bz + 0.058 + math.sin(2 * math.pi * i / 16) * 0.014) for i in range(17)]
    objs.append(add_tube("mb_loop", loop_pts, 0.0045, m_gold, segs=8, cap_ends=False))
    # Flush dark front keyhole sound slot on the front-lower curve of the bell
    objs.append(add_sphere_blob("mb_slot_dot", 0.0095, m_slot, loc=(0, -0.049, bz - 0.016), scale=(1.0, 0.35, 1.0), segs=10, rings=6))
    objs.append(add_beveled_box("mb_slot_bar", (0.006, 0.008, 0.024), m_slot,
                                loc=(0, -0.046, bz - 0.028), rot=(0.55, 0, 0), bevel=0.0015, segs=1))

    # Sculpted crisp crimson silk ribbon bow tied delicately on top (Z ~ 0.125..0.158m)
    objs.append(add_sphere_blob("mb_bow_knot", 0.012, m_ribbon, loc=(0, -0.006, 0.132), scale=(1.0, 0.85, 0.85), segs=10, rings=8))
    for side in (-1.0, 1.0):
        # Ribbon loop formed with a pinched silk loop tube for authentic bow silhouette!
        l_pts = [
            (side * 0.006, -0.008, 0.132),
            (side * 0.026, -0.012, 0.150),
            (side * 0.044, -0.010, 0.138),
            (side * 0.032, -0.008, 0.122),
            (side * 0.006, -0.008, 0.130),
        ]
        objs.append(add_tube(f"mb_bow_loop_{side}", l_pts, [0.005, 0.010, 0.011, 0.009, 0.005],
                             m_ribbon, segs=8, ellipse_ratio=0.45))
        t_pts = [(side * 0.008, -0.010, 0.128), (side * 0.026, -0.036, 0.104), (side * 0.038, -0.052, 0.072)]
        objs.append(add_tube(f"mb_tail_{side}", t_pts, [0.0065, 0.0085, 0.006], m_ribbon, segs=6, ellipse_ratio=0.3))
    return objs


def build_memento_origami_fish() -> List[bpy.types.Object]:
    """Crisp faceted folded golden washi origami fish (~0.16m tall)."""
    m_washi = make_mat("OrigamiGoldWashi", PALETTE["yuzu"], 0.48, 0.18,
                       tex_key="tex_origami_gold",
                       tex_builder=lambda: tex_washi_gold(PALETTE["yuzu"], "#FFF0A8"))
    m_wood = mat_cedar_dark()
    m_brass = mat_brass()

    objs = []
    # Minimal sleek dark-cedar display base + thin brass stem holding the origami fish aloft
    objs.append(add_beveled_box("mo_base", (0.095, 0.058, 0.018), m_wood, loc=(0, 0, 0.009), bevel=0.004, segs=2))
    objs.append(add_cylinder("mo_pin", 0.0035, 0.0035, 0.042, m_brass, loc=(0.0, 0.0, 0.018), segs=10, bevel=0.001))

    # Crisp geometric folded origami fish mesh (FLAT shaded so every crisp origami fold shines!)
    bm = bmesh.new()
    # Vertices in local fish space (X: nose +0.095 to tail -0.095, Z: height +-0.058, Y: folded diamond thickness +-0.026)
    v_nose = bm.verts.new((0.092, 0.0, 0.0))
    v_top = bm.verts.new((0.015, 0.0, 0.058))
    v_bot = bm.verts.new((0.015, 0.0, -0.056))
    v_mid_f = bm.verts.new((0.022, -0.027, 0.002))
    v_mid_b = bm.verts.new((0.022, 0.027, 0.002))
    v_pinch = bm.verts.new((-0.036, 0.0, 0.0))
    v_pinch_f = bm.verts.new((-0.036, -0.008, 0.0))
    v_pinch_b = bm.verts.new((-0.036, 0.008, 0.0))
    # Tail wings (classic diamond-folded origami fish tail!)
    v_tail_top = bm.verts.new((-0.088, 0.0, 0.054))
    v_tail_bot = bm.verts.new((-0.088, 0.0, -0.052))
    v_tail_mid = bm.verts.new((-0.064, 0.0, 0.0))
    # Cute crisp origami dorsal & side pectoral flap folds
    v_fin_top = bm.verts.new((-0.018, 0.0, 0.072))
    v_fin_l = bm.verts.new((-0.015, -0.042, -0.022))
    v_fin_r = bm.verts.new((-0.015, 0.042, -0.022))

    # Front (-Y) body diamond facets
    bm.faces.new((v_nose, v_mid_f, v_top))
    bm.faces.new((v_nose, v_bot, v_mid_f))
    bm.faces.new((v_top, v_mid_f, v_pinch_f))
    bm.faces.new((v_mid_f, v_bot, v_pinch_f))
    # Back (+Y) body diamond facets
    bm.faces.new((v_nose, v_top, v_mid_b))
    bm.faces.new((v_nose, v_mid_b, v_bot))
    bm.faces.new((v_top, v_pinch_b, v_mid_b))
    bm.faces.new((v_mid_b, v_pinch_b, v_bot))
    # Seam edge closure
    bm.faces.new((v_top, v_pinch_f, v_pinch_b))
    bm.faces.new((v_bot, v_pinch_b, v_pinch_f))
    # Folded double-sided crisp tail fin
    bm.faces.new((v_pinch_f, v_tail_mid, v_tail_top))
    bm.faces.new((v_pinch_b, v_tail_top, v_tail_mid))
    bm.faces.new((v_pinch_f, v_tail_bot, v_tail_mid))
    bm.faces.new((v_pinch_b, v_tail_mid, v_tail_bot))
    bm.faces.new((v_pinch_f, v_tail_top, v_pinch_b))
    bm.faces.new((v_pinch_b, v_tail_bot, v_pinch_f))
    # Crisp dorsal fold crest
    bm.faces.new((v_top, v_mid_f, v_fin_top))
    bm.faces.new((v_top, v_fin_top, v_mid_b))
    bm.faces.new((v_fin_top, v_mid_f, v_pinch_f))
    bm.faces.new((v_fin_top, v_pinch_b, v_mid_b))
    # Crisp protruding folded side pectoral fins
    bm.faces.new((v_mid_f, v_bot, v_fin_l))
    bm.faces.new((v_mid_f, v_fin_l, v_pinch_f))
    bm.faces.new((v_mid_b, v_fin_r, v_bot))
    bm.faces.new((v_mid_b, v_pinch_b, v_fin_r))

    fish = create_mesh_obj("mo_fish", bm, m_washi, loc=(0.0, 0.0, 0.095),
                           rot=(0.0, -0.18, 0.0), smooth=False, uv_scale=6.0)
    objs.append(fish)
    # Crisp tiny folded dark-gold origami eye diamond on both cheeks!
    m_eye = make_mat("OrigamiEye", PALETTE["cedar_dark"], 0.45, 0.1)
    for side in (-1.0, 1.0):
        objs.append(add_sphere_blob(f"mo_eye_{side}", 0.0065, m_eye,
                                    loc=(0.052, side * 0.015, 0.108), scale=(1.1, 0.35, 1.1), segs=8, rings=6, smooth=False))
    return objs


def build_memento_sakura_petal() -> List[bpy.types.Object]:
    """Sculpted delicate 5-petal pink sakura blossom with notched tips in tiny cedar stand (~0.16m tall)."""
    m_wood = mat_cedar_dark()
    m_petal = make_mat("SakuraMementoPetal", PALETTE["sakura_pink"], 0.28, 0.0)
    m_center = make_mat("SakuraMementoCore", PALETTE["sakura_deep"], 0.35, 0.0)
    m_stamen = mat_gold()

    objs = []
    # Stepped dark-cedar display cradle stand (Z = 0..0.036m)
    objs.append(add_beveled_box("ms_base", (0.095, 0.062, 0.022), m_wood, loc=(0, 0, 0.011), bevel=0.005, segs=2))
    objs.append(add_beveled_box("ms_cradle", (0.056, 0.034, 0.026), m_wood, loc=(0, 0.004, 0.028), bevel=0.004, segs=2))

    # Build 5 delicate cupped sakura petals WITH signature sakura tip notch!
    blossom_parts = []
    for p_idx in range(5):
        ang = (2.0 * math.pi * p_idx) / 5.0
        bm = bmesh.new()
        rows = []
        n_u = 6
        n_v = 6
        for iv in range(n_v):
            v = iv / (n_v - 1)  # 0=base, 1=tip
            half_w = 0.030 * (math.sin(max(0.05, v) * math.pi * 0.88) ** 0.75) * (0.28 + 0.72 * min(1.0, v * 2.2))
            row = []
            for iu in range(n_u):
                u = (iu / (n_u - 1)) * 2.0 - 1.0
                x = u * half_w
                # Signature sakura tip notch right at u=0, v near 1!
                notch = math.exp(-(u * 3.8) ** 2) * (v ** 3.5) * 0.015
                z = 0.007 + v * 0.062 - notch
                y = -(1.0 - u * u) * 0.006 * math.sin(v * math.pi) - (v ** 1.8) * 0.011
                row.append(bm.verts.new((x, y, z)))
            rows.append(row)
        for iv in range(n_v - 1):
            for iu in range(n_u - 1):
                bm.faces.new((rows[iv][iu], rows[iv][iu + 1], rows[iv + 1][iu + 1], rows[iv + 1][iu]))
        bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.005)
        # Rotate petal cleanly around Y in local XZ plane so all 5 petals radiate into a full 5-petal blossom!
        petal = create_mesh_obj(f"ms_petal_{p_idx}", bm, m_petal, rot=(0.0, ang, 0.0), smooth=True)
        blossom_parts.append(petal)

    # Rosy center bud + golden stamen cluster protruding forward (-Y)
    blossom_parts.append(add_sphere_blob("ms_core", 0.015, m_center, loc=(0, -0.006, 0.0), scale=(1.0, 0.6, 1.0), segs=12, rings=8))
    for i in range(9):
        a = 2.0 * math.pi * i / 9.0
        ca, sa = math.cos(a), math.sin(a)
        blossom_parts.append(add_tube(f"ms_fil_{i}", [(ca * 0.004, -0.006, sa * 0.004), (ca * 0.020, -0.022, sa * 0.020)],
                                      0.0016, m_stamen, segs=5))
        blossom_parts.append(add_sphere_blob(f"ms_anth_{i}", 0.0038, m_stamen,
                                             loc=(ca * 0.021, -0.023, sa * 0.021), segs=8, rings=6))

    # FLUSH view_layer before composing matrix_world so ALL 5 petal rotations are preserved!
    bpy.context.view_layer.update()
    tf = Matrix.Translation((0.0, 0.0, 0.092)) @ Euler((-0.18, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    for p in blossom_parts:
        p.matrix_world = tf @ p.matrix_world
    objs.extend(blossom_parts)
    return objs


def build_memento_matcha_whisk() -> List[bpy.types.Object]:
    """Traditional carved bamboo chasen matcha whisk on tiny ceramic holder (~0.16m tall)."""
    m_bam = mat_bamboo()
    m_node = make_mat("WhiskNode", PALETTE["bamboo_node"], 0.48, 0.0)
    m_thread = make_mat("WhiskThread", PALETTE["ink"], 0.78, 0.0)
    m_holder = mat_cream_ceramic()

    objs = []
    # Tiny cream ceramic kusenaoshi stand base (Z = 0..0.020m)
    objs.append(add_lathe("mw_stand", [(0.036, 0.0), (0.038, 0.012), (0.028, 0.020), (0.0, 0.018)],
                          m_holder, segs=22, cap_bottom=True))
    # Carved bamboo handle cylinder with bamboo joint ring (Z = 0.018..0.078m)
    objs.append(add_cylinder("mw_handle", 0.016, 0.018, 0.060, m_bam, loc=(0, 0, 0.018), segs=18, bevel=0.003))
    objs.append(add_cylinder("mw_node", 0.020, 0.020, 0.007, m_node, loc=(0, 0, 0.044), segs=18, bevel=0.002))
    # Crisp black silk thread binding collar around base of tines
    objs.append(add_cylinder("mw_thread", 0.0195, 0.0205, 0.009, m_thread, loc=(0, 0, 0.072), segs=18, bevel=0.002))

    # 20 Delicate flared & incurved outer bamboo tines creating the iconic lantern-like chasen silhouette!
    for i in range(20):
        a = 2.0 * math.pi * i / 20.0
        ca, sa = math.cos(a), math.sin(a)
        pts = [
            (ca * 0.017, sa * 0.017, 0.078),
            (ca * 0.033, sa * 0.033, 0.104),
            (ca * 0.040, sa * 0.040, 0.128),
            (ca * 0.035, sa * 0.035, 0.148),
            (ca * 0.023, sa * 0.023, 0.158),
            (ca * 0.018, sa * 0.018, 0.151),
        ]
        objs.append(add_tube(f"mw_tine_{i}", pts, 0.0020, m_bam, segs=5))
    # 8 Inner curled heart tines
    for i in range(8):
        a = 2.0 * math.pi * i / 8.0 + 0.2
        ca, sa = math.cos(a), math.sin(a)
        pts = [
            (ca * 0.009, sa * 0.009, 0.078),
            (ca * 0.015, sa * 0.015, 0.115),
            (ca * 0.008, sa * 0.008, 0.146),
        ]
        objs.append(add_tube(f"mw_inner_{i}", pts, 0.0018, m_bam, segs=5))
    return objs


def build_memento_golden_maneki() -> List[bpy.types.Object]:
    """Miniature solid-gold lucky cat charm seated on a tiny crimson velvet coaster (~0.16m tall)."""
    m_velvet = make_mat("GoldManekiCoaster", PALETTE["crimson"], 0.85, 0.0)
    m_gold = mat_gold()

    objs = []
    # Plump circular crimson velvet display coaster with delicate gold trim ring (Z = 0..0.016m)
    objs.append(add_cylinder("mg_coaster", 0.056, 0.054, 0.016, m_velvet, loc=(0, 0, 0.0), segs=24, bevel=0.005))
    trim_pts = [(math.cos(2 * math.pi * i / 24) * 0.055, math.sin(2 * math.pi * i / 24) * 0.055, 0.009) for i in range(25)]
    objs.append(add_tube("mg_trim", trim_pts, 0.0028, m_gold, segs=6, cap_ends=False))
    # Miniature solid-gold Maneki-Neko charm (scale ~0.39 -> total height ~0.16m!)
    objs.extend(add_maneki_figure("mg_cat", scale=0.39, loc=(0, 0, 0.015), solid_gold=True))
    return objs


# =============================================================================
# 10. ITEM REGISTRY & SHEET GROUPS
# =============================================================================

ItemSpec = Tuple[str, Callable[[], List[bpy.types.Object]], float]  # (id, builder, min_z_target)

SHEET_GROUPS: Dict[str, Tuple[str, int, List[ItemSpec]]] = {
    "cozy": (
        "PANA 3D FURNITURE - COZY (7 ITEMS)",
        4,
        [
            ("box", build_box, 0.0),
            ("bed", build_bed, 0.0),
            ("wicker_bed", build_wicker_bed, 0.0),
            ("cloud_bed", build_cloud_bed, 0.0),
            ("kotatsu", build_kotatsu, 0.0),
            ("zabuton", build_zabuton, 0.0),
            ("tatami_rug", build_tatami_rug, 0.002),  # Z = 0.002..0.016m zero z-fighting!
        ],
    ),
    "play": (
        "PANA 3D FURNITURE - PLAY (7 ITEMS)",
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
        "PANA 3D CARE & GAMEPLAY PROPS (9 ITEMS)",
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
        "PANA 3D DECOR & SHELF MEMENTOS (16 ITEMS)",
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
# 11. SCENE MANAGEMENT, NORMALIZATION & GLB EXPORT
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


def join_and_ground(item_id: str, objs: List[bpy.types.Object], min_z_target: float = 0.0) -> Tuple[bpy.types.Object, Dict[str, float]]:
    """Apply transforms, join cleanly into 1 multi-material mesh, ground bottom strictly at min_z_target."""
    bpy.context.view_layer.update()
    mesh_objs = [o for o in objs if o.type == "MESH"]
    assert mesh_objs, f"No mesh objects built for {item_id}"

    # Apply transforms cleanly on every part so normals/scales are baked at (1,1,1)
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

    # Compute exact vertex bounds & shift XY to center, Z bottom to exact min_z_target
    mn, mx = compute_world_bounds([merged])
    dx = -(mn.x + mx.x) * 0.5
    dy = -(mn.y + mx.y) * 0.5
    dz = min_z_target - mn.z

    # Keep exact authored Z for hero height-calibrated props when min_z is already ~0
    if abs(mn.z) < 0.006 and min_z_target == 0.0:
        # Ground precisely while keeping exact vertical calibration intact
        pass

    shift = Vector((dx, dy, dz))
    for v in merged.data.vertices:
        v.co += shift
    merged.data.update()

    # Recalculate stats after grounding
    mn2, mx2 = compute_world_bounds([merged])
    tris = sum(len(p.vertices) - 2 for p in merged.data.polygons)
    merged.location = (0.0, 0.0, 0.0)
    merged.rotation_euler = (0.0, 0.0, 0.0)
    merged.scale = (1.0, 1.0, 1.0)

    stats = {
        "w": mx2.x - mn2.x,
        "d": mx2.y - mn2.y,
        "h": mx2.z - mn2.z,
        "min_z": mn2.z,
        "max_z": mx2.z,
        "tris": tris,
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
                    y0 = y + gy * scale
                    x0 = cx + gx * scale
                    if 0 <= y0 and y0 + scale <= h and 0 <= x0 and x0 + scale <= w:
                        img[y0 : y0 + scale, x0 : x0 + scale, :3] = color_rgb
        cx += 6 * scale


# =============================================================================
# 13. EEVEE STUDIO CONTACT-SHEET RENDERER (4 CLEAN GRIDS!)
# =============================================================================

def render_contact_sheet(
    sheet_key: str,
    title: str,
    cols: int,
    specs: List[ItemSpec],
    stats_map: Dict[str, Dict[str, float]],
) -> Path:
    """
    Renders a single ultra-crisp orthographic EEVEE 3/4 studio contact sheet for the group,
    importing the exact exported GLBs so visual QA verifies the ACTUAL exported glTF files!
    """
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
    scene.eevee.use_shadows = True

    rows = math.ceil(len(specs) / cols)
    cell_px = 420
    header_px = 64
    label_px = 56
    render_w = cols * cell_px
    render_h = rows * cell_px

    # Studio World: warm sunlit cream Kyoto backdrop
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    wnt = world.node_tree
    bg = wnt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = hex_to_linear("#FFF6E6", 1.0)
        bg.inputs["Strength"].default_value = 0.92

    # Studio cell geometry spacing in meters (each cell is 1.25m x 1.25m in orthographic camera plane!)
    cell_span = 1.25
    pitch_deg = 25.0
    pitch_rad = math.radians(pitch_deg)
    # In orthographic camera tilted by pitch_deg around X:
    # Camera looks along (0, cos(p), -sin(p)), camera-up is (0, sin(p), cos(p)).
    # To lay out rows cleanly vertically in camera screen space with zero overlap between rows,
    # step each row along camera-up (both +Y and +Z so each row sits on its own stepped studio shelf!).
    cam_up = Vector((0.0, math.sin(pitch_rad), math.cos(pitch_rad)))
    cam_fwd = Vector((0.0, math.cos(pitch_rad), -math.sin(pitch_rad)))

    m_plinth = make_mat("StudioPlinth", "#F7EFE0", 0.85, 0.0)
    m_plinth_edge = make_mat("StudioPlinthEdge", "#E4D4B9", 0.78, 0.0)

    # Import ACTUAL exported .glb files into each studio cell so visual QA inspects exact glTF fidelity!
    for idx, (item_id, _builder, _min_z) in enumerate(specs):
        col = idx % cols
        row = idx // cols
        cx = (col - (cols - 1) * 0.5) * cell_span
        # Top row = row 0 -> highest along cam_up
        cy_screen = ((rows - 1) * 0.5 - row) * cell_span
        cell_origin = Vector((cx, 0.0, 0.0)) + cam_up * cy_screen + Vector((0.0, 0.0, -0.32))

        # Subtle warm studio floor pad underneath each item so contact shadows & grounding read clearly!
        add_beveled_box(
            f"plinth_{item_id}",
            (1.06, 0.82, 0.022),
            m_plinth,
            loc=(cell_origin.x, cell_origin.y, cell_origin.z - 0.011),
            bevel=0.008,
            segs=2,
        )
        add_beveled_box(
            f"plinth_rim_{item_id}",
            (1.08, 0.84, 0.010),
            m_plinth_edge,
            loc=(cell_origin.x, cell_origin.y, cell_origin.z - 0.017),
            bevel=0.004,
            segs=1,
        )

        glb_path = MODELS_DIR / f"{item_id}.glb"
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
        imported = [o for o in bpy.data.objects if o not in before]
        mesh_imp = [o for o in imported if o.type == "MESH"]
        bpy.context.view_layer.update()

        # Parent imported roots to a cell empty for clean uniform fit-to-cell framing
        holder = bpy.data.objects.new(f"cell_{item_id}", None)
        bpy.context.collection.objects.link(holder)
        roots = [o for o in imported if o.parent is None]
        for r_obj in roots:
            r_obj.parent = holder

        # Slight flattering 3/4 yaw turn so front (-Y) faces camera slightly angled to show full 3D depth!
        yaw_deg = 26.0
        if item_id in ("tatami_rug",):
            yaw_deg = 16.0
        elif item_id in ("litter",):
            yaw_deg = -24.0  # turn right-side hooked scoop prominently toward camera!
        elif item_id in ("tunnel", "bookshelf", "vinyl_player", "bamboo_lamp"):
            yaw_deg = 30.0
        elif item_id in ("memento_origami_fish", "treat_fish"):
            yaw_deg = 18.0

        holder.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
        bpy.context.view_layer.update()

        # Uniform scale to fill cell nicely (~0.76m max visual span) while preserving exact proportions!
        mn, mx = compute_world_bounds(mesh_imp)
        sz = mx - mn
        max_dim = max(sz.x, sz.y * 0.85, sz.z * 1.08, 0.01)
        target_fit = 0.76 if sz.z > 0.06 else 0.88
        sc = target_fit / max_dim
        holder.scale = (sc, sc, sc)
        bpy.context.view_layer.update()

        # Re-measure after scaling & place bottom strictly flush on the studio plinth!
        mn2, mx2 = compute_world_bounds(mesh_imp)
        center_xy = Vector(((mn2.x + mx2.x) * 0.5, (mn2.y + mx2.y) * 0.5, mn2.z))
        holder.location = cell_origin - center_xy

        # Slightly tilt flat rug & flat treat fish up only in preview if completely horizontal? No — keep true grounding!
        # For flat tatami_rug, 25° camera elevation already shows the entire braided oval & terracotta border clearly!

    # Warm 3-point Studio Lighting
    def add_light(name: str, ltype: str, energy: float, color_hex: str, loc: Tuple[float, float, float],
                  rot_deg: Tuple[float, float, float], size: float = 4.0) -> None:
        ldata = bpy.data.lights.new(name, type=ltype)
        ldata.energy = energy
        ldata.color = hex_to_srgb(color_hex)
        if ltype == "AREA":
            ldata.size = size
        elif ltype == "SUN":
            ldata.angle = math.radians(14.0)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = loc
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_light("KeySun", "SUN", 2.9, "#FFF2DC", (0, 0, 10), (48, 12, -32))
    add_light("FillSun", "SUN", 1.15, "#DCEBFF", (0, 0, 10), (35, -18, 135))
    add_light("RimSun", "SUN", 0.95, "#FFE1BA", (0, 0, 10), (62, 0, 185))

    # Orthographic Studio Camera centered cleanly on the grid!
    cam_data = bpy.data.cameras.new("StudioCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(cols, rows) * cell_span
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    cam_obj.location = -cam_fwd * 18.0
    cam_obj.rotation_euler = (math.radians(90.0 - pitch_deg), 0.0, 0.0)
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

    # Composite crisp labeled contact sheet in NumPy!
    img_raw = bpy.data.images.load(str(raw_path))
    raw_flat = np.empty(render_w * render_h * 4, dtype=np.float32)
    img_raw.pixels.foreach_get(raw_flat)
    raw_img = raw_flat.reshape((render_h, render_w, 4))[::-1, :, :].copy()  # top-down sRGB
    bpy.data.images.remove(img_raw)
    try:
        raw_path.unlink()
    except OSError:
        pass

    # Build final sheet canvas with header bar + per-cell label strips!
    out_w = cols * cell_px
    out_h = header_px + rows * (cell_px + label_px)
    bg_col = hex_to_srgb("#F6ECD7")
    bar_col = hex_to_srgb("#3B261C")
    panel_col = hex_to_srgb("#FFF9EE")
    border_col = hex_to_srgb("#593E30")
    ink_col = hex_to_srgb("#3A261B")
    muted_col = hex_to_srgb("#7A5E4D")
    cream_col = hex_to_srgb("#FFF9EE")

    canvas = np.ones((out_h, out_w, 4), dtype=np.float32)
    canvas[:, :, :3] = bg_col
    # Top header banner
    canvas[0:header_px, :, :3] = bar_col
    draw_text(canvas, title, 22, 20, cream_col, scale=3)

    # Place each rendered tile + clean bottom label bar
    for r in range(rows):
        for c in range(cols):
            idx = r * cols + c
            x0 = c * cell_px
            y0 = header_px + r * (cell_px + label_px)
            ry0 = r * cell_px
            tile = raw_img[ry0 : ry0 + cell_px, x0 : x0 + cell_px, :]
            canvas[y0 : y0 + cell_px, x0 : x0 + cell_px, :3] = tile[:, :, :3]

            # Label bar below tile
            ly0 = y0 + cell_px
            canvas[ly0 : ly0 + label_px, x0 : x0 + cell_px, :3] = panel_col
            # Subtle divider line above label
            canvas[ly0 : ly0 + 2, x0 : x0 + cell_px, :3] = border_col

            if idx < len(specs):
                item_id = specs[idx][0]
                st = stats_map.get(item_id, {})
                line1 = f"{item_id}.glb"
                line2 = (
                    f"{st.get('w', 0):.2f}x{st.get('d', 0):.2f}x{st.get('h', 0):.2f}M  "
                    f"{int(st.get('tris', 0))}T  {st.get('kb', 0):.0f}KB"
                )
                draw_text(canvas, line1, x0 + 14, ly0 + 10, ink_col, scale=2)
                draw_text(canvas, line2, x0 + 14, ly0 + 32, muted_col, scale=2)
            else:
                # Summary card in unused trailing slot
                draw_text(canvas, "PANA 3D STUDIO", x0 + 14, ly0 + 10, muted_col, scale=2)
                draw_text(canvas, "GLTF 2.0 PBR", x0 + 14, ly0 + 32, muted_col, scale=2)

            # Crisp cell border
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
# 14. CLI ENTRYPOINT & AUDIT REPORT
# =============================================================================

def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build Pana 3D furniture & props GLB collection.")
    parser.add_argument("--items", type=str, default="", help="Comma-separated item IDs to rebuild.")
    parser.add_argument("--sheets", type=str, default="", help="Comma-separated sheet keys to render.")
    parser.add_argument("--skip-render", action="store_true", help="Skip EEVEE contact sheet renders.")
    return parser.parse_args(argv)


def main() -> None:
    t_start = time.time()
    args = parse_args()
    filter_items = {s.strip() for s in args.items.split(",") if s.strip()}
    filter_sheets = {s.strip() for s in args.sheets.split(",") if s.strip()}

    all_specs: List[Tuple[str, ItemSpec]] = []
    for skey, (_title, _cols, specs) in SHEET_GROUPS.items():
        for sp in specs:
            all_specs.append((skey, sp))

    stats_map: Dict[str, Dict[str, float]] = {}
    affected_sheets = set()

    print("\n" + "=" * 78)
    print("PANA 3D FURNITURE, CARE, PLAY, DECOR & MEMENTOS BUILDER (39 GLB ASSETS)")
    print("=" * 78)

    for skey, (item_id, builder, min_z_target) in all_specs:
        if filter_items and item_id not in filter_items:
            # Load existing size stats if skipping rebuild so contact sheet labels stay complete
            p = MODELS_DIR / f"{item_id}.glb"
            if p.exists():
                stats_map[item_id] = {"w": 0.0, "d": 0.0, "h": 0.0, "min_z": min_z_target, "max_z": 0.0, "tris": 0, "kb": p.stat().st_size / 1024.0}
            continue
        t0 = time.time()
        st = build_and_export_item(item_id, builder, min_z_target)
        stats_map[item_id] = st
        affected_sheets.add(skey)
        flag = "OK"
        if st["kb"] > 150.0:
            flag = "WARN_SIZE"
        elif st["tris"] > 3500:
            flag = "WARN_TRIS"
        print(
            f"  [{flag:9s}] {item_id:24s} "
            f"{st['w']:.2f}x{st['d']:.2f}x{st['h']:.2f}m  "
            f"Z=[{st['min_z']:.3f}..{st['max_z']:.3f}]  "
            f"{int(st['tris']):5d} tris  {st['kb']:6.1f} KB  ({time.time()-t0:.2f}s)"
        )

    # Render contact sheets
    if not args.skip_render:
        sheets_to_render = filter_sheets if filter_sheets else (affected_sheets if filter_items else set(SHEET_GROUPS.keys()))
        print("\n" + "-" * 78)
        print("RENDERING EEVEE STUDIO CONTACT SHEETS...")
        print("-" * 78)
        for skey, (title, cols, specs) in SHEET_GROUPS.items():
            if skey not in sheets_to_render:
                continue
            t0 = time.time()
            # Fill missing stats from exported GLB if --items subset was used
            for item_id, _b, _mz in specs:
                if stats_map.get(item_id, {}).get("tris", 0) == 0:
                    glb_p = MODELS_DIR / f"{item_id}.glb"
                    if glb_p.exists():
                        clear_scene()
                        bpy.ops.import_scene.gltf(filepath=str(glb_p))
                        m_objs = [o for o in bpy.data.objects if o.type == "MESH"]
                        mn, mx = compute_world_bounds(m_objs)
                        tris = sum(len(p.vertices) - 2 for o in m_objs for p in o.data.polygons)
                        stats_map[item_id] = {
                            "w": mx.x - mn.x,
                            "d": mx.y - mn.y,
                            "h": mx.z - mn.z,
                            "min_z": mn.z,
                            "max_z": mx.z,
                            "tris": tris,
                            "kb": glb_p.stat().st_size / 1024.0,
                        }
            out_png = render_contact_sheet(skey, title, cols, specs, stats_map)
            print(f"  [RENDERED ] {out_png} ({time.time()-t0:.1f}s)")

    print("\n" + "=" * 78)
    print(f"DONE in {time.time() - t_start:.1f}s — {len(list(MODELS_DIR.glob('*.glb')))} GLB files in {MODELS_DIR}")
    print("=" * 78)


if __name__ == "__main__":
    main()
