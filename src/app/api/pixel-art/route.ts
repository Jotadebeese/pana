import { NextRequest, NextResponse } from 'next/server';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { GoogleGenAI } from '@google/genai';
import sharp from 'sharp';

export const runtime = 'nodejs';
export const maxDuration = 60;

const MODELS_TO_TRY = ['gemini-nano-banana-2.1', 'gemini-3.1-flash-lite-image'] as const;

function isNearWhite(r: number, g: number, b: number, thresh = 236, maxChroma = 20): boolean {
  return (
    r >= thresh &&
    g >= thresh &&
    b >= thresh &&
    Math.max(r, g, b) - Math.min(r, g, b) <= maxChroma
  );
}

/**
 * Outer-edge BFS flood-fill transparency removal + tight crop for generated pixel-art sprites.
 * Preserves white fur, bibs, paws, and whiskers INSIDE the warm cocoa outline completely intact.
 */
async function stripWhiteBgAndCrop(pngOrJpgBuffer: Buffer, maxDim = 260): Promise<string> {
  const { data, info } = await sharp(pngOrJpgBuffer)
    .ensureAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });

  const w = info.width;
  const h = info.height;
  const pixels = new Uint8Array(data);
  const visited = new Uint8Array(w * h);

  const queue = new Int32Array(w * h);
  let head = 0;
  let tail = 0;

  const enqueueIfBg = (x: number, y: number) => {
    const pIdx = y * w + x;
    if (visited[pIdx]) return;
    const o = pIdx * 4;
    if (pixels[o + 3] < 20 || isNearWhite(pixels[o], pixels[o + 1], pixels[o + 2], 236, 20)) {
      visited[pIdx] = 1;
      queue[tail++] = pIdx;
    }
  };

  for (let x = 0; x < w; x++) {
    enqueueIfBg(x, 0);
    enqueueIfBg(x, h - 1);
  }
  for (let y = 0; y < h; y++) {
    enqueueIfBg(0, y);
    enqueueIfBg(w - 1, y);
  }

  while (head < tail) {
    const cur = queue[head++];
    const cx = cur % w;
    const cy = (cur - cx) / w;
    const o = cur * 4;
    pixels[o] = 0;
    pixels[o + 1] = 0;
    pixels[o + 2] = 0;
    pixels[o + 3] = 0;

    const neighbors = [
      [cx + 1, cy],
      [cx - 1, cy],
      [cx, cy + 1],
      [cx, cy - 1],
    ];
    for (let i = 0; i < 4; i++) {
      const nx = neighbors[i][0];
      const ny = neighbors[i][1];
      if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
      const nIdx = ny * w + nx;
      if (visited[nIdx]) continue;
      const no = nIdx * 4;
      if (pixels[no + 3] < 20 || isNearWhite(pixels[no], pixels[no + 1], pixels[no + 2], 226, 24)) {
        visited[nIdx] = 1;
        queue[tail++] = nIdx;
      }
    }
  }

  // Strip 1px bright anti-aliasing halo bordering transparent background
  const toClear: number[] = [];
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const pIdx = y * w + x;
      const o = pIdx * 4;
      if (pixels[o + 3] === 0) continue;
      if (isNearWhite(pixels[o], pixels[o + 1], pixels[o + 2], 210, 26)) {
        if (
          pixels[(pIdx + 1) * 4 + 3] === 0 ||
          pixels[(pIdx - 1) * 4 + 3] === 0 ||
          pixels[(pIdx + w) * 4 + 3] === 0 ||
          pixels[(pIdx - w) * 4 + 3] === 0
        ) {
          toClear.push(o);
        }
      }
    }
  }
  for (const o of toClear) {
    pixels[o] = 0;
    pixels[o + 1] = 0;
    pixels[o + 2] = 0;
    pixels[o + 3] = 0;
  }

  let minX = w;
  let minY = h;
  let maxX = 0;
  let maxY = 0;
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      if (pixels[(y * w + x) * 4 + 3] > 20) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  let pipeline = sharp(pixels, { raw: { width: w, height: h, channels: 4 } });
  if (maxX > minX && maxY > minY) {
    const pad = 6;
    const left = Math.max(0, minX - pad);
    const top = Math.max(0, minY - pad);
    const width = Math.min(w - left, maxX - minX + 1 + pad * 2);
    const height = Math.min(h - top, maxY - minY + 1 + pad * 2);
    pipeline = pipeline.extract({ left, top, width, height });
  }

  const finalWebp = await pipeline
    .resize({ width: maxDim, height: maxDim, fit: 'inside', withoutEnlargement: true })
    .webp({ quality: 88 })
    .toBuffer();

  return `data:image/webp;base64,${finalWebp.toString('base64')}`;
}

/**
 * Slices a generated 2x2 cat animation sheet into 4 crisp transparent frames:
 * Top-Left: sit | Top-Right: walk1 | Bottom-Left: walk2 | Bottom-Right: sleep
 */
async function sliceCatSpriteSheet2x2(
  sheetBuf: Buffer
): Promise<{ sit: string; walk1: string; walk2: string; sleep: string }> {
  const meta = await sharp(sheetBuf).metadata();
  const w = meta.width ?? 1024;
  const h = meta.height ?? 1024;
  const hw = Math.floor(w / 2);
  const hh = Math.floor(h / 2);

  const [sitBuf, walk1Buf, walk2Buf, sleepBuf] = await Promise.all([
    sharp(sheetBuf).extract({ left: 0, top: 0, width: hw, height: hh }).png().toBuffer(),
    sharp(sheetBuf).extract({ left: hw, top: 0, width: w - hw, height: hh }).png().toBuffer(),
    sharp(sheetBuf).extract({ left: 0, top: hh, width: hw, height: h - hh }).png().toBuffer(),
    sharp(sheetBuf)
      .extract({ left: hw, top: hh, width: w - hw, height: h - hh })
      .png()
      .toBuffer(),
  ]);

  const [sit, walk1, walk2, sleep] = await Promise.all([
    stripWhiteBgAndCrop(sitBuf, 260),
    stripWhiteBgAndCrop(walk1Buf, 260),
    stripWhiteBgAndCrop(walk2Buf, 260),
    stripWhiteBgAndCrop(sleepBuf, 260),
  ]);

  return { sit, walk1, walk2, sleep };
}

async function optimizeRoomOutput(buf: Buffer): Promise<string> {
  const finalWebp = await sharp(buf)
    .resize({ width: 648, height: 864, fit: 'cover' })
    .webp({ quality: 86 })
    .toBuffer();

  return `data:image/webp;base64,${finalWebp.toString('base64')}`;
}

export async function POST(req: NextRequest) {
  const apiKey = process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY;
  if (!apiKey) {
    return NextResponse.json(
      { error: 'Gemini API key is not configured on the server.' },
      { status: 503 }
    );
  }

  let mode: 'cat' | 'room';
  let imageBase64: string;
  let mimeType: 'image/jpeg' | 'image/png' | 'image/webp' = 'image/jpeg';

  try {
    const body = (await req.json()) as {
      mode?: string;
      imageBase64?: string;
    };
    if (body.mode !== 'cat' && body.mode !== 'room') {
      return NextResponse.json({ error: 'Invalid mode.' }, { status: 400 });
    }
    if (!body.imageBase64 || typeof body.imageBase64 !== 'string') {
      return NextResponse.json({ error: 'Missing image data.' }, { status: 400 });
    }
    mode = body.mode;
    const cleanB64 = body.imageBase64.replace(/^data:image\/[a-zA-Z0-9.+-]+;base64,/, '');

    const rawBuf = Buffer.from(cleanB64, 'base64');
    const normalizedBuf = await sharp(rawBuf)
      .rotate()
      .resize({ width: 768, height: 768, fit: 'inside', withoutEnlargement: true })
      .jpeg({ quality: 86 })
      .toBuffer();
    imageBase64 = normalizedBuf.toString('base64');
    mimeType = 'image/jpeg';
  } catch {
    return NextResponse.json({ error: 'Could not read uploaded photo.' }, { status: 400 });
  }

  // Load style & pose template reference!
  // For cats: uses our 2x2 animated template sheet (sit | walk1 | walk2 | sleep) so Gemini
  // draws ALL 4 matching animation frames of the user's real cat in one crisp shot!
  const refPath =
    mode === 'cat'
      ? path.join(process.cwd(), 'public', 'sprites', 'ref-cat-sheet-template.png')
      : path.join(process.cwd(), 'public', 'sprites', 'room-sakura-pond.webp');
  const refBuf = await sharp(await readFile(refPath)).png().toBuffer();
  const refBase64 = refBuf.toString('base64');

  const prompt =
    mode === 'cat'
      ? [
          'Create ONE clean 1:1 square 2x2 pixel-art ANIMATION SPRITE SHEET (2 rows x 2 columns) of the REAL cat shown in Image 1.',
          'CRITICAL LAYOUT & STYLE MATCH: Follow Image 2 as the EXACT 2x2 layout, pose, and 16-bit Stardew Valley / Neko Atsume art-style template (with crisp warm cocoa-brown pixel outlines #4A3328 and generous empty white margin around every quadrant so all 4 sprites slice cleanly without touching borders or each other):',
          '- Top-Left quadrant: Sitting front-facing pose, alert bright eyes, neat paws together, tail curled beside body.',
          '- Top-Right quadrant: Walking RIGHT (stride frame 1 — front-right paw lifted forward, tail curved up happily).',
          '- Bottom-Left quadrant: Walking RIGHT (stride frame 2 — opposite legs extended, front-left paw reaching forward, tail curved slightly differently for smooth walk animation).',
          '- Bottom-Right quadrant: Curled up fast asleep in a cozy round donut ball, happy curved closed eyes.',
          'CRITICAL IDENTITY PRESERVATION: Completely replace the orange tabby from Image 2 with the EXACT real cat from Image 1 across ALL 4 quadrants — faithfully matching its exact fur color, coat pattern, spots/stripes/patches, fluffiness, ear color, nose color, and eye color consistently in all 4 poses!',
          'CRITICAL CLEAN OUTPUT: Pure solid flat #FFFFFF white background everywhere outside the 4 cat poses. ZERO grid lines, ZERO dividers, ZERO furniture/floor from Image 1, ZERO ground shadows, ZERO frames, ZERO text, ZERO hearts, ZERO Zzz letters.',
        ].join(' ')
      : [
          'Transform the real room or scene shown in Image 1 into a gorgeous PORTRAIT (3:4 vertical) 16-bit cozy Japanese pixel-art room background matching the crisp warm 16-bit pixel art style, warm cocoa outlines (#4A3328), and sunlit perspective of Image 2.',
          'Keep the recognizable room layout, window, colors, and cozy atmosphere from Image 1, translated cleanly into charming Stardew Valley / Neko Atsume 16-bit pixel art.',
          'CRITICAL: Keep the ENTIRE lower 55% floor open, clean, and uncluttered (no floor pillows, no real pets, no people) so interactive animated pixel cats and furniture can walk and sit naturally on the floor! ZERO text, ZERO UI, ZERO borders.',
        ].join(' ');

  const ai = new GoogleGenAI({ apiKey });
  let lastError = 'Image generation temporarily unavailable.';

  for (const model of MODELS_TO_TRY) {
    try {
      const interaction = await ai.interactions.create({
        model,
        input: [
          { type: 'image', mime_type: mimeType, data: imageBase64 },
          { type: 'image', mime_type: 'image/png', data: refBase64 },
          { type: 'text', text: prompt },
        ],
        response_format: {
          type: 'image',
          aspect_ratio: mode === 'cat' ? '1:1' : '3:4',
          image_size: '1K',
        },
      });

      let outData: string | undefined = interaction.output_image?.data;
      if (!outData && Array.isArray(interaction.steps)) {
        for (const step of interaction.steps) {
          if (step.type !== 'model_output' || !Array.isArray(step.content)) continue;
          for (const item of step.content) {
            if (item.type === 'image' && item.data) {
              outData = item.data;
            }
          }
        }
      }

      if (!outData) {
        lastError = `Model ${model} did not return an image.`;
        continue;
      }

      const rawOutputBuf = Buffer.from(outData, 'base64');
      if (mode === 'cat') {
        const sprites = await sliceCatSpriteSheet2x2(rawOutputBuf);
        return NextResponse.json({
          dataUrl: sprites.sit,
          sprites,
          model,
        });
      }

      const dataUrl = await optimizeRoomOutput(rawOutputBuf);
      return NextResponse.json({ dataUrl, model });
    } catch (err) {
      lastError = err instanceof Error ? err.message : String(err);
      console.warn(`[pixel-art] ${model} failed:`, lastError);
    }
  }

  return NextResponse.json({ error: lastError }, { status: 502 });
}
