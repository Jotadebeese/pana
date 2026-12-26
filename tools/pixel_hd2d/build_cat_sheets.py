"""
Pana HD-2D Cat Sprite-Sheet Packer
==================================
Combines existing handcrafted 16-bit sprites (`cat-<coat>*.webp`) with the
newly generated 3x2 action sheets (`walk_mid`, `run_leap`, `stretch`, `dig`,
`pee`, `poop`) into razor-sharp, foot-aligned, magenta-free 512x512 (4x4 grid
of 128x128 frames) lossless PNG sprite atlases for `flutter_scene` HD-2D!

Outputs:
  mobile/assets/sprites/hd2d_cat_tabby.png
  mobile/assets/sprites/hd2d_cat_calico.png
  mobile/assets/sprites/hd2d_cat_tuxedo.png
  mobile/assets/sprites/hd2d_cat_blue.png
  tools/pixel_hd2d/qa_cat_sheets.png   (Visual QA sheet over dark & light checks)
"""

from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(r"C:\Users\juanb\Desktop\feline-atlas")
SPRITES_DIR = ROOT / "mobile" / "assets" / "sprites"
BRAIN_DIR = Path(
    r"C:\Users\juanb\.gemini\antigravity\brain\61a7ea57-b976-43f9-bfd9-89c7ce900a8c"
)
OUT_QA = ROOT / "tools" / "pixel_hd2d" / "qa_cat_sheets.png"

ACTION_SHEETS = {
    "tabby": BRAIN_DIR / "cat_tabby_actions_sheet_v3_1798297740918.jpg",
    "calico": BRAIN_DIR / "calico_cat_sprite_sheet_3x2_v3_1798297730982.jpg",
    "tuxedo": BRAIN_DIR / "cat_tuxedo_sheet_3x2_final_1798297730736.jpg",
    "blue": BRAIN_DIR / "cat_blue_actions_sheet_final_1798297726261.jpg",
}

CELL_SIZE = 128
GRID_COLS = 4
GRID_ROWS = 4
FOOT_Y = 122  # Every frame's lowest paw sits cleanly at y=122 (6px safety gutter)

# Target visual height inside 128x128 cell for consistent world-space scale!
POSE_TARGET_HEIGHT = {
    "sit": 94,
    "blink": 94,
    "sleep": 62,
    "sleep_b": 64,
    "eat": 92,
    "eat_b": 90,
    "walk1": 94,
    "walk_mid": 94,
    "walk2": 94,
    "run_leap": 88,
    "pounce": 92,
    "stretch": 90,
    "dig": 92,
    "dig_b": 92,
    "pee": 90,
    "poop": 84,
}

MAX_W = 114  # Keep 7px horizontal margin on each side so zero UV bleed!


def chroma_key_floodfill(img_rgb: Image.Image) -> Image.Image:
    """Border-seeded flood-fill magenta chroma-key + JPEG halo cleanup.
    Protects internal pink noses/ears because removal only flows from outer borders!
    """
    arr = np.array(img_rgb.convert("RGBA"), dtype=np.int16)
    h, w, _ = arr.shape
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # Magenta distance: bright purple/pink background around (255, 0, 255)
    is_bg_candidate = (
        ((r > 145) & (b > 135) & (g < 125) & ((r - g) > 55) & ((b - g) > 50))
        | ((r > 170) & (b > 160) & (g < 145))
    )

    bg_mask = np.zeros((h, w), dtype=bool)
    q = deque()

    # Seed from all 4 edges
    for x in range(w):
        if is_bg_candidate[0, x] and not bg_mask[0, x]:
            bg_mask[0, x] = True
            q.append((0, x))
        if is_bg_candidate[h - 1, x] and not bg_mask[h - 1, x]:
            bg_mask[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg_candidate[y, 0] and not bg_mask[y, 0]:
            bg_mask[y, 0] = True
            q.append((y, 0))
        if is_bg_candidate[y, w - 1] and not bg_mask[y, w - 1]:
            bg_mask[y, w - 1] = True
            q.append((y, w - 1))

    # 4-connected BFS flood fill
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not bg_mask[ny, nx]:
                if is_bg_candidate[ny, nx]:
                    bg_mask[ny, nx] = True
                    q.append((ny, nx))

    # Also catch enclosed magenta holes between legs/under belly (pure saturated magenta only!)
    pure_magenta = (r > 205) & (b > 195) & (g < 65)
    bg_mask |= pure_magenta

    # 2-pass anti-halo fringe trim directly touching background (kills JPEG magenta ringing!)
    for _ in range(2):
        padded = np.pad(bg_mask, 1, constant_values=True)
        touches_bg = (
            padded[:-2, 1:-1]
            | padded[2:, 1:-1]
            | padded[1:-1, :-2]
            | padded[1:-1, 2:]
        )
        fringe = (
            (~bg_mask)
            & touches_bg
            & (
                ((r - g) > 35) & ((b - g) > 30) & (b > 95)
                | ((r > 180) & (b > 165) & (g < 155))
            )
        )
        bg_mask |= fringe

    out = arr.astype(np.uint8)
    out[bg_mask, 3] = 0
    out[~bg_mask, 3] = 255

    # Despill subtle purple cast on remaining border pixels touching transparent background
    padded = np.pad(bg_mask, 1, constant_values=True)
    edge = (~bg_mask) & (
        padded[:-2, 1:-1]
        | padded[2:, 1:-1]
        | padded[1:-1, :-2]
        | padded[1:-1, 2:]
    )
    er = out[:, :, 0].astype(np.int16)
    eg = out[:, :, 1].astype(np.int16)
    eb = out[:, :, 2].astype(np.int16)
    # If border pixel leans magenta (B & R both noticeably above G), neutralize purple bleed
    magenta_tint = edge & ((eb - eg) > 16) & ((er - eg) > 16) & (eb > 80)
    if np.any(magenta_tint):
        # Clamp blue & red slightly toward green/warm cocoa outline
        new_b = np.minimum(eb, np.maximum(eg + 8, (er * 0.72).astype(np.int16)))
        out[:, :, 2] = np.where(magenta_tint, np.clip(new_b, 0, 255), out[:, :, 2]).astype(
            np.uint8
        )

    # Remove tiny isolated dust specks (< 25 px)
    fg = ~bg_mask
    visited = np.zeros_like(fg)
    ys, xs = np.where(fg)
    for y0, x0 in zip(ys, xs):
        if visited[y0, x0]:
            continue
        comp = []
        cq = deque([(y0, x0)])
        visited[y0, x0] = True
        while cq:
            cy, cx = cq.popleft()
            comp.append((cy, cx))
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    cq.append((ny, nx))
        if len(comp) < 40:
            for cy, cx in comp:
                out[cy, cx, 3] = 0

    return Image.fromarray(out, mode="RGBA")


def harden_alpha(img: Image.Image) -> Image.Image:
    """Convert any soft edge alpha in existing webp sprites into crisp binary pixel alpha."""
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    arr[:, :, 3] = np.where(arr[:, :, 3] >= 120, 255, 0).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def crop_tight(img: Image.Image) -> Image.Image:
    bbox = img.getbbox()
    if bbox is None:
        return img
    return img.crop(bbox)


def fit_to_cell(sprite: Image.Image, pose_name: str, x_shift: int = 0, y_shift: int = 0) -> Image.Image:
    """Crisp nearest-neighbor fit into 128x128 cell with bottom paw pinned to FOOT_Y."""
    s = crop_tight(sprite)
    sw, sh = s.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGBA", (CELL_SIZE, CELL_SIZE), (0, 0, 0, 0))

    target_h = POSE_TARGET_HEIGHT[pose_name]
    scale = target_h / float(sh)
    if sw * scale > MAX_W:
        scale = MAX_W / float(sw)

    nw = max(1, int(round(sw * scale)))
    nh = max(1, int(round(sh * scale)))

    # Use NEAREST to preserve crisp pixel clusters!
    resized = s.resize((nw, nh), resample=Image.Resampling.NEAREST)
    resized = harden_alpha(resized)

    cell = Image.new("RGBA", (CELL_SIZE, CELL_SIZE), (0, 0, 0, 0))
    px = (CELL_SIZE - nw) // 2 + x_shift
    py = FOOT_Y - nh + y_shift
    px = max(2, min(CELL_SIZE - nw - 2, px))
    py = max(2, min(CELL_SIZE - nh - 2, py))
    cell.alpha_composite(resized, (px, py))
    return cell


def slice_action_sheet(sheet_path: Path) -> dict[str, Image.Image]:
    """Slice 3x2 grid cleanly into 6 named poses."""
    im = Image.open(sheet_path).convert("RGB")
    w, h = im.size
    cw = w / 3.0
    ch = h / 2.0
    names = [
        ["walk_mid", "run_leap", "stretch"],
        ["dig", "pee", "poop"],
    ]
    out = {}
    for row in range(2):
        for col in range(3):
            x0 = int(round(col * cw))
            y0 = int(round(row * ch))
            x1 = int(round((col + 1) * cw))
            y1 = int(round((row + 1) * ch))
            cell = im.crop((x0, y0, x1, y1))
            out[names[row][col]] = chroma_key_floodfill(cell)
    return out


def make_breathing_variant(base_cell: Image.Image, lift_px: int = 2) -> Image.Image:
    """Create a subtle alive pixel-art breathing frame (top half rises gently while paws stay anchored!)."""
    arr = np.array(base_cell, dtype=np.uint8)
    out = np.zeros_like(arr)
    # Keep bottom 16px anchored flush to floor, gently shift upper torso up by lift_px
    anchor_y = FOOT_Y - 14
    out[anchor_y:, :] = arr[anchor_y:, :]
    out[max(0, 0) : anchor_y - lift_px, :] = arr[lift_px:anchor_y, :]
    # Fill 2px seam seamlessly from anchor row above
    for k in range(lift_px):
        out[anchor_y - 1 - k, :] = arr[anchor_y - 1, :]
    return Image.fromarray(out, mode="RGBA")


def make_paw_dig_variant(dig_cell: Image.Image) -> Image.Image:
    """Create rapid second paw-rake frame for Dig/Bury by subtly shifting front lower paw & dipping head."""
    arr = np.array(dig_cell, dtype=np.uint8)
    out = np.zeros_like(arr)
    # Shift whole cat slightly forward/down 2px for lively paw-scraping rhythm
    out[2:, 2:] = arr[:-2, :-2]
    # Keep feet clipped cleanly at FOOT_Y
    out[FOOT_Y + 1 :, :] = 0
    return Image.fromarray(out, mode="RGBA")


def build_coat_atlas(coat: str) -> Image.Image:
    existing_map = {
        "sit": SPRITES_DIR / f"cat-{coat}.webp",
        "blink": SPRITES_DIR / f"cat-{coat}-blink.webp",
        "sleep": SPRITES_DIR / f"cat-{coat}-sleep.webp",
        "eat": SPRITES_DIR / f"cat-{coat}-eat.webp",
        "walk1": SPRITES_DIR / f"cat-{coat}-walk.webp",
        "walk2": SPRITES_DIR / f"cat-{coat}-walk2.webp",
        "pounce": SPRITES_DIR / f"cat-{coat}-pounce.webp",
    }

    frames: dict[str, Image.Image] = {}
    for name, path in existing_map.items():
        raw = harden_alpha(Image.open(path))
        frames[name] = fit_to_cell(raw, name)

    new_poses = slice_action_sheet(ACTION_SHEETS[coat])
    for name, raw in new_poses.items():
        frames[name] = fit_to_cell(raw, name)

    # Alive secondary animation frames for Dig/Bury, Eat/Drink & Sleep breathing
    frames["dig_b"] = make_paw_dig_variant(frames["dig"])
    frames["eat_b"] = make_breathing_variant(frames["eat"], lift_px=2)
    frames["sleep_b"] = make_breathing_variant(frames["sleep"], lift_px=2)

    order = [
        "sit", "blink", "sleep", "eat",
        "walk1", "walk_mid", "walk2", "run_leap",
        "pounce", "stretch", "dig", "pee",
        "poop", "dig_b", "eat_b", "sleep_b",
    ]

    atlas = Image.new("RGBA", (CELL_SIZE * GRID_COLS, CELL_SIZE * GRID_ROWS), (0, 0, 0, 0))
    for idx, name in enumerate(order):
        r = idx // GRID_COLS
        c = idx % GRID_COLS
        atlas.alpha_composite(frames[name], (c * CELL_SIZE, r * CELL_SIZE))

    out_path = SPRITES_DIR / f"hd2d_cat_{coat}.png"
    atlas.save(out_path, format="PNG", optimize=True)
    size_kb = out_path.stat().st_size / 1024.0
    print(f"Built {out_path.name}: {atlas.size[0]}x{atlas.size[1]} ({size_kb:.1f} KB)")
    return atlas


def build_qa_sheet(atlases: dict[str, Image.Image]) -> None:
    """Render all 4 coats' 4x4 atlases side-by-side over warm slate-tatami backdrop for visual QA."""
    w = CELL_SIZE * GRID_COLS
    h = CELL_SIZE * GRID_ROWS
    pad = 16
    qa = Image.new("RGBA", (w * 2 + pad * 3, h * 2 + pad * 3), (38, 42, 48, 255))

    # Subtle checkerboard background per cell to catch ANY magenta fringe or stray pixel!
    positions = [("tabby", 0, 0), ("calico", 1, 0), ("tuxedo", 0, 1), ("blue", 1, 1)]
    for coat, gx, gy in positions:
        ox = pad + gx * (w + pad)
        oy = pad + gy * (h + pad)
        tile_bg = np.zeros((h, w, 4), dtype=np.uint8)
        yy, xx = np.indices((h, w))
        chk = ((xx // 16) + (yy // 16)) % 2
        tile_bg[chk == 0] = (54, 62, 58, 255)
        tile_bg[chk == 1] = (46, 53, 50, 255)
        # Draw crisp subtle grid lines & green baseline at FOOT_Y
        for r in range(GRID_ROWS):
            tile_bg[r * CELL_SIZE, :] = (90, 96, 104, 255)
            tile_bg[r * CELL_SIZE + FOOT_Y, :] = (76, 140, 96, 255)
        for c in range(GRID_COLS):
            tile_bg[:, c * CELL_SIZE] = (90, 96, 104, 255)
        qa.alpha_composite(Image.fromarray(tile_bg, mode="RGBA"), (ox, oy))
        qa.alpha_composite(atlases[coat], (ox, oy))

    OUT_QA.parent.mkdir(parents=True, exist_ok=True)
    qa.save(OUT_QA, format="PNG")
    print(f"Saved QA contact sheet: {OUT_QA}")


def main() -> None:
    atlases = {}
    for coat in ("tabby", "calico", "tuxedo", "blue"):
        atlases[coat] = build_coat_atlas(coat)
    build_qa_sheet(atlases)


if __name__ == "__main__":
    main()
