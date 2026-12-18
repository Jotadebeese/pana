/**
 * Pure client-side Photo -> Cozy 16-Bit Pixel Art converter.
 * Runs 100% locally on HTML5 Canvas with 4x4 Bayer ordered dithering,
 * warm Japanese cozy palette harmonization, and crisp nearest-neighbor export.
 */

export type PixelPaletteId = 'kyoto_warm' | 'sunset_glow' | 'matcha_gb' | 'natural_16bit';
export type PixelChunkiness = 'fine' | 'cozy' | 'chunky';

const BAYER_4X4 = [
  [0, 8, 2, 10],
  [12, 4, 14, 6],
  [3, 11, 1, 9],
  [15, 7, 13, 5],
];

type RGB = [number, number, number];

const PALETTES: Record<Exclude<PixelPaletteId, 'natural_16bit'>, RGB[]> = {
  // Harmonized with our Kyoto Tatami room (warm woods, tatami sage, cream, terracotta, cocoa, sky)
  kyoto_warm: [
    [52, 35, 27],
    [74, 51, 40],
    [108, 76, 56],
    [148, 106, 72],
    [194, 146, 98],
    [228, 194, 148],
    [247, 232, 204],
    [255, 249, 236],
    [217, 98, 54],
    [232, 142, 86],
    [242, 186, 128],
    [186, 68, 62],
    [240, 166, 176],
    [68, 104, 78],
    [106, 148, 104],
    [156, 184, 132],
    [198, 210, 158],
    [58, 84, 118],
    [94, 146, 184],
    [156, 202, 224],
    [214, 234, 242],
    [118, 108, 104],
    [164, 154, 148],
    [208, 200, 192],
  ],
  sunset_glow: [
    [46, 28, 36],
    [82, 46, 54],
    [126, 68, 66],
    [176, 96, 74],
    [218, 134, 86],
    [244, 182, 120],
    [252, 224, 176],
    [255, 245, 226],
    [94, 62, 92],
    [144, 96, 122],
    [204, 142, 150],
    [240, 188, 188],
    [78, 92, 80],
    [126, 142, 114],
    [184, 188, 148],
    [66, 86, 118],
  ],
  matcha_gb: [
    [36, 48, 38],
    [64, 92, 68],
    [104, 142, 102],
    [154, 186, 138],
    [204, 220, 178],
    [242, 244, 218],
  ],
};

function clampByte(n: number): number {
  return n < 0 ? 0 : n > 255 ? 255 : Math.round(n);
}

function nearestColor(r: number, g: number, b: number, palette: RGB[]): RGB {
  let best = palette[0];
  let bestDist = Infinity;
  for (let i = 0; i < palette.length; i++) {
    const p = palette[i];
    // Perceptual redmean weighting keeps skin/fur/wood tones natural
    const dr = r - p[0];
    const dg = g - p[1];
    const db = b - p[2];
    const dist = dr * dr * 0.3 + dg * dg * 0.59 + db * db * 0.11;
    if (dist < bestDist) {
      bestDist = dist;
      best = p;
    }
  }
  return best;
}

function loadImageFromFile(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error('Could not read that image file.'));
    };
    img.src = url;
  });
}

function quantizeCanvasPixels(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  paletteId: PixelPaletteId,
  ditherStrength = 20
) {
  const imgData = ctx.getImageData(0, 0, w, h);
  const d = imgData.data;
  const fixedPalette = paletteId === 'natural_16bit' ? null : PALETTES[paletteId];

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const idx = (y * w + x) * 4;
      if (d[idx + 3] < 20) continue;

      const bayer = (BAYER_4X4[y & 3][x & 3] / 16 - 0.5) * ditherStrength;
      // Slight gentle warm boost so dim indoor phone snapshots look cozy
      let r = clampByte(d[idx] * 1.03 + 4 + bayer);
      let g = clampByte(d[idx + 1] * 1.01 + 2 + bayer);
      let b = clampByte(d[idx + 2] * 0.97 + bayer);

      if (fixedPalette) {
        const [pr, pg, pb] = nearestColor(r, g, b, fixedPalette);
        d[idx] = pr;
        d[idx + 1] = pg;
        d[idx + 2] = pb;
      } else {
        // Crisp 16-bit natural color stepping (6 levels per channel = 216 rich cozy tones)
        const step = 42;
        d[idx] = clampByte(Math.round(r / step) * step);
        d[idx + 1] = clampByte(Math.round(g / step) * step);
        d[idx + 2] = clampByte(Math.round(b / step) * step);
      }
      d[idx + 3] = 255;
    }
  }

  ctx.putImageData(imgData, 0, 0);
}

/**
 * Downscales any phone camera photo (even 12MP+) to a compact JPEG base64 data URL
 * so uploading over mobile 5G to /api/pixel-art is near-instant (~60-120 KB).
 */
export async function preparePhotoForAI(file: File, maxDim = 768): Promise<string> {
  const img = await loadImageFromFile(file);
  const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
  const w = Math.max(64, Math.round(img.width * scale));
  const h = Math.max(64, Math.round(img.height * scale));

  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas unavailable');

  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(img, 0, 0, w, h);

  return canvas.toDataURL('image/jpeg', 0.86);
}

/**
 * Converts a user's room photo into a crisp portrait (3:4) 16-bit pixel-art background data URL.
 */
export async function convertPhotoToPixelRoom(
  file: File,
  opts: { palette: PixelPaletteId; chunkiness: PixelChunkiness }
): Promise<string> {
  const img = await loadImageFromFile(file);

  // Target low-res pixel grid (3:4 portrait)
  const gridW = opts.chunkiness === 'chunky' ? 96 : opts.chunkiness === 'fine' ? 180 : 132;
  const gridH = Math.round((gridW * 4) / 3);

  const small = document.createElement('canvas');
  small.width = gridW;
  small.height = gridH;
  const sCtx = small.getContext('2d');
  if (!sCtx) throw new Error('Canvas unavailable');

  // Center-crop source image to 3:4
  const srcRatio = img.width / img.height;
  const targetRatio = 3 / 4;
  let sx = 0;
  let sy = 0;
  let sw = img.width;
  let sh = img.height;
  if (srcRatio > targetRatio) {
    sw = img.height * targetRatio;
    sx = (img.width - sw) / 2;
  } else {
    sh = img.width / targetRatio;
    sy = (img.height - sh) / 2;
  }

  sCtx.imageSmoothingEnabled = true;
  sCtx.imageSmoothingQuality = 'medium';
  sCtx.drawImage(img, sx, sy, sw, sh, 0, 0, gridW, gridH);
  quantizeCanvasPixels(sCtx, gridW, gridH, opts.palette, 22);

  // Upscale nearest-neighbor to crisp portrait WebP
  const out = document.createElement('canvas');
  out.width = 540;
  out.height = 720;
  const oCtx = out.getContext('2d');
  if (!oCtx) throw new Error('Canvas unavailable');
  oCtx.imageSmoothingEnabled = false;
  oCtx.drawImage(small, 0, 0, out.width, out.height);

  // Soft warm bottom vignette so foreground cats & props pop clearly
  const grad = oCtx.createLinearGradient(0, out.height * 0.72, 0, out.height);
  grad.addColorStop(0, 'rgba(74, 51, 40, 0)');
  grad.addColorStop(1, 'rgba(74, 51, 40, 0.16)');
  oCtx.fillStyle = grad;
  oCtx.fillRect(0, out.height * 0.72, out.width, out.height * 0.28);

  return out.toDataURL('image/webp', 0.86);
}

/**
 * Converts a user's cat photo into an adorable pixel-art cat charm/sticker sprite
 * framed with crisp cocoa pixel cat ears & double washi border so ANY photo blends
 * seamlessly inside the cozy pixel-art room.
 */
export async function convertPhotoToPixelCat(
  file: File,
  opts: { palette: PixelPaletteId; chunkiness: PixelChunkiness }
): Promise<string> {
  const img = await loadImageFromFile(file);

  const grid = opts.chunkiness === 'chunky' ? 40 : opts.chunkiness === 'fine' ? 72 : 54;
  const small = document.createElement('canvas');
  small.width = grid;
  small.height = grid;
  const sCtx = small.getContext('2d');
  if (!sCtx) throw new Error('Canvas unavailable');

  // Smart square center-crop biased slightly upward toward the cat's face
  const side = Math.min(img.width, img.height);
  const sx = (img.width - side) / 2;
  const sy = Math.max(0, (img.height - side) * 0.35);

  sCtx.imageSmoothingEnabled = true;
  sCtx.imageSmoothingQuality = 'medium';
  sCtx.drawImage(img, sx, sy, side, side, 0, 0, grid, grid);
  quantizeCanvasPixels(sCtx, grid, grid, opts.palette, 16);

  // Composite onto a crisp 256x288 pixel-art charm badge with cat ears + cocoa outline
  const out = document.createElement('canvas');
  out.width = 256;
  out.height = 280;
  const ctx = out.getContext('2d');
  if (!ctx) throw new Error('Canvas unavailable');
  ctx.imageSmoothingEnabled = false;

  const px = 8; // crisp 8px visual pixel unit
  const fillPx = (gx: number, gy: number, gw: number, gh: number, color: string) => {
    ctx.fillStyle = color;
    ctx.fillRect(gx * px, gy * px, gw * px, gh * px);
  };

  // Cute pixel cat ears peeking above the cozy frame!
  // Left ear (outline + cream fill + soft pink inner)
  fillPx(4, 1, 2, 1, '#4A3328');
  fillPx(3, 2, 4, 1, '#4A3328');
  fillPx(3, 3, 5, 2, '#4A3328');
  fillPx(4, 2, 2, 1, '#FFF6E3');
  fillPx(4, 3, 3, 2, '#FFF6E3');
  fillPx(5, 3, 1, 2, '#F2A9A2');

  // Right ear
  fillPx(26, 1, 2, 1, '#4A3328');
  fillPx(25, 2, 4, 1, '#4A3328');
  fillPx(24, 3, 5, 2, '#4A3328');
  fillPx(26, 2, 2, 1, '#FFF6E3');
  fillPx(25, 3, 3, 2, '#FFF6E3');
  fillPx(26, 3, 1, 2, '#F2A9A2');

  // Pixel-rounded square medallion body (28x28 grid blocks from y=4..32)
  // Outer cocoa outline
  fillPx(3, 4, 26, 28, '#4A3328');
  fillPx(2, 5, 28, 26, '#4A3328');
  fillPx(1, 7, 30, 22, '#4A3328');

  // Warm cream inner frame
  fillPx(3, 5, 26, 26, '#FFF6E3');
  fillPx(2, 7, 28, 22, '#FFF6E3');

  // Inner dark thin frame around portrait
  fillPx(4, 6, 24, 24, '#4A3328');

  // Draw crisp pixelated cat photo inside (22x22 pixel blocks = 176x176)
  ctx.drawImage(small, 5 * px, 7 * px, 22 * px, 22 * px);

  // Cute little golden bell pixel charm at the bottom center!
  fillPx(14, 31, 4, 3, '#4A3328');
  fillPx(15, 31, 2, 2, '#F6C85F');
  fillPx(15, 31, 1, 1, '#FFF3B8');

  return out.toDataURL('image/webp', 0.9);
}
