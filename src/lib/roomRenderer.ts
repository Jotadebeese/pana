import type { CatEntity, RoomPos, RoomThemeId, ShopDecorId } from '../types/feline';
import type { CatSpritePose } from './catStore';
import { getCatSpriteUrl, ITEM_META_MAP } from './catStore';
import type { PlacedItemSnapshot, SimCat } from './catSimulation';

export const CANVAS_W = 540;
export const CANVAS_H = 648; // 5:6 portrait — fits cleanly above the fold on mobile!

export interface CanvasParticle {
  x: number; // canvas px
  y: number; // canvas px
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
  kind: 'text' | 'pixel' | 'dust' | 'petal' | 'water' | 'ripple';
  text?: string;
  color: string;
  size: number;
}

export interface LaserTrailPoint {
  x: number;
  y: number;
  life: number;
}

export interface RoomRenderState {
  time: number;
  roomBgUrl: string;
  roomTheme: RoomThemeId;
  cats: CatEntity[];
  simCats: SimCat[];
  activeCatId: string;
  items: PlacedItemSnapshot[];
  itemWiggles: Partial<Record<ShopDecorId, number>>;
  particles: CanvasParticle[];
  laserMode: boolean;
  laserPos: RoomPos | null;
  laserTrail: LaserTrailPoint[];
  decorateMode: boolean;
  dragTarget:
    | { kind: 'cat'; id: string; pos: RoomPos }
    | { kind: 'item'; id: ShopDecorId; pos: RoomPos }
    | null;
  catBubble: { catId: string; text: string } | null;
  petBlinkUntil: Record<string, number>;
}

/**
 * Perspective depth scaling across the room floor (horizon y=42% -> foreground y=90%).
 * Grounds sprites physically in the room instead of looking like flat pasted stickers!
 */
export function getDepthScale(yPct: number): number {
  const t = Math.max(0, Math.min(1, (yPct - 42) / 48));
  return 0.76 + t * 0.34;
}

/**
 * Resolves the exact animation sprite frame for a cat at the current simulation timestamp.
 */
export function resolveCatFramePose(
  sim: SimCat,
  nowSec: number,
  petBlinkUntilSec: number
): CatSpritePose {
  if (sim.behavior === 'napping') return 'sleep';

  if (
    sim.behavior === 'walking' ||
    sim.behavior === 'zoomies' ||
    sim.behavior === 'chasing_laser'
  ) {
    const fps = sim.behavior === 'zoomies' || sim.behavior === 'chasing_laser' ? 10 : 7;
    return Math.floor(sim.animTime * fps) % 2 === 0 ? 'walk1' : 'walk2';
  }

  if (sim.behavior === 'eating' || sim.behavior === 'drinking') {
    // Rhythmic lapping/munching head-dip cycle
    return Math.floor(sim.animTime * 3.8) % 2 === 0 ? 'eat' : 'walk1';
  }

  if (sim.behavior === 'playing' || sim.behavior === 'scratching') {
    // Active batting / swatting paw cycle
    return Math.floor(sim.animTime * 5.2) % 2 === 0 ? 'pounce' : 'walk1';
  }

  if (nowSec < petBlinkUntilSec || sim.behavior === 'social_boop') {
    return 'blink';
  }

  // Natural periodic eye blink every ~3.6 seconds when sitting idle / perched / grooming
  const blinkCycle = (sim.animTime + (sim.id.charCodeAt(sim.id.length - 1) % 5) * 0.7) % 3.6;
  if (blinkCycle > 3.38) return 'blink';

  return 'sit';
}

export class SpriteImageCache {
  private cache = new Map<string, HTMLImageElement>();

  get(url: string): HTMLImageElement | null {
    if (!url) return null;
    const existing = this.cache.get(url);
    if (existing) {
      return existing.complete && existing.naturalWidth > 0 ? existing : null;
    }
    if (typeof Image === 'undefined') return null;
    const img = new Image();
    img.src = url;
    this.cache.set(url, img);
    return null;
  }

  preload(urls: string[]): void {
    for (const url of urls) {
      if (url && !this.cache.has(url)) {
        this.get(url);
      }
    }
  }
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

/**
 * Draws grounded dual-layer floor shadows (ambient occlusion contact oval + soft directional sun shadow)
 * so every cat and furniture piece sits physically on the tatami mat.
 */
function drawGroundedShadow(
  ctx: CanvasRenderingContext2D,
  cx: number,
  baseY: number,
  radiusX: number,
  radiusY: number,
  isNight: boolean,
  jumpFactor = 0
) {
  const shrink = Math.max(0.45, 1 - jumpFactor * 0.045);
  const rx = radiusX * shrink;
  const ry = radiusY * shrink;

  // 1. Directional sunlight cast shadow (shifted right/down away from left shoji window)
  ctx.save();
  ctx.fillStyle = isNight ? 'rgba(26, 20, 32, 0.22)' : 'rgba(62, 42, 28, 0.14)';
  ctx.beginPath();
  ctx.ellipse(cx + (isNight ? 3 : 8), baseY + 2, rx * 1.12, ry * 0.95, 0, 0, Math.PI * 2);
  ctx.fill();

  // 2. Tight dark ambient-occlusion contact shadow right under base/paws
  ctx.fillStyle = isNight ? 'rgba(22, 16, 28, 0.34)' : 'rgba(54, 34, 22, 0.28)';
  ctx.beginPath();
  ctx.ellipse(cx, baseY, rx * 0.86, ry * 0.72, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawCoverBackground(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  w: number,
  h: number
) {
  const imgRatio = img.naturalWidth / Math.max(1, img.naturalHeight);
  const canvasRatio = w / h;
  let sx = 0;
  let sy = 0;
  let sw = img.naturalWidth;
  let sh = img.naturalHeight;

  if (imgRatio > canvasRatio) {
    sw = img.naturalHeight * canvasRatio;
    sx = (img.naturalWidth - sw) / 2;
  } else {
    sh = img.naturalWidth / canvasRatio;
    // Keep slightly more of the lower tatami floor visible so foreground space is generous
    sy = (img.naturalHeight - sh) * 0.58;
  }

  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(img, sx, sy, sw, sh, 0, 0, w, h);
}

/**
 * Draws the entire 60fps living pixel room into the unified canvas.
 */
export function renderCozyRoomFrame(
  ctx: CanvasRenderingContext2D,
  state: RoomRenderState,
  cache: SpriteImageCache
): void {
  const w = CANVAS_W;
  const h = CANVAS_H;
  const t = state.time;
  const isNight = state.roomTheme === 'rainy_tokyo';
  const hasSakura = state.roomTheme === 'kyoto' || state.roomTheme === 'sakura_pond';

  ctx.clearRect(0, 0, w, h);

  // 1. ROOM BACKGROUND
  const bgImg = cache.get(state.roomBgUrl);
  if (bgImg) {
    drawCoverBackground(ctx, bgImg, w, h);
  } else {
    ctx.fillStyle = '#EAD8B8';
    ctx.fillRect(0, 0, w, h);
  }

  // 2. AMBIENT ATMOSPHERIC SUNBEAM / TWILIGHT RAIN / FLOATING MOTES
  if (!isNight && state.roomTheme !== 'custom') {
    // Gentle sunlit golden diagonal light wash from left shoji window
    const sunAlpha = 0.08 + Math.sin(t * 0.9) * 0.02;
    const sunGrad = ctx.createLinearGradient(0, h * 0.12, w * 0.72, h * 0.85);
    sunGrad.addColorStop(0, `rgba(255, 246, 206, ${sunAlpha * 1.8})`);
    sunGrad.addColorStop(0.6, `rgba(255, 238, 185, ${sunAlpha})`);
    sunGrad.addColorStop(1, 'rgba(255, 238, 185, 0)');
    ctx.fillStyle = sunGrad;
    ctx.beginPath();
    ctx.moveTo(w * 0.08, h * 0.1);
    ctx.lineTo(w * 0.48, h * 0.15);
    ctx.lineTo(w * 0.88, h * 0.95);
    ctx.lineTo(w * 0.14, h * 0.95);
    ctx.closePath();
    ctx.fill();

    // Drifting golden sunlit dust motes
    for (let i = 0; i < 6; i++) {
      const mx = ((w * 0.18 + i * 52 + t * (6 + (i % 3) * 2.5)) % (w * 0.65)) + w * 0.08;
      const my = h * 0.25 + ((i * 57 + Math.sin(t * 0.8 + i) * 18) % (h * 0.45));
      const a = 0.25 + Math.sin(t * 1.8 + i * 1.4) * 0.2;
      ctx.fillStyle = `rgba(255, 250, 224, ${Math.max(0.05, a)})`;
      ctx.fillRect(Math.round(mx), Math.round(my), 3, 3);
    }
  }

  if (isNight) {
    // Animated twilight rain outside the shoji opening on the left
    ctx.save();
    ctx.strokeStyle = 'rgba(182, 214, 248, 0.45)';
    ctx.lineWidth = 1.5;
    for (let i = 0; i < 12; i++) {
      const rx = w * 0.1 + ((i * 19 + t * 22) % (w * 0.34));
      const ry = h * 0.12 + ((i * 47 + t * 230) % (h * 0.42));
      ctx.beginPath();
      ctx.moveTo(rx, ry);
      ctx.lineTo(rx - 4, ry + 14);
      ctx.stroke();
    }
    // Warm golden glow pooling softly across the room from the hanging paper lantern
    const lanternAlpha = 0.11 + Math.sin(t * 2.1) * 0.025;
    const rad = ctx.createRadialGradient(w * 0.55, h * 0.36, 10, w * 0.55, h * 0.55, w * 0.68);
    rad.addColorStop(0, `rgba(255, 198, 108, ${lanternAlpha * 1.6})`);
    rad.addColorStop(0.6, `rgba(255, 170, 82, ${lanternAlpha * 0.55})`);
    rad.addColorStop(1, 'rgba(255, 170, 82, 0)');
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }

  if (hasSakura && !state.decorateMode) {
    // 5 graceful drifting pixel cherry blossom petals from the left garden
    for (let i = 0; i < 5; i++) {
      const cycle = (t * (0.11 + (i % 3) * 0.02) + i * 0.23) % 1;
      const px = w * 0.12 + cycle * w * 0.42 + Math.sin(t * 2.2 + i) * 14;
      const py = h * 0.14 + cycle * h * 0.54;
      const alpha = Math.sin(cycle * Math.PI) * 0.85;
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(t * 1.6 + i);
      ctx.fillStyle = `rgba(247, 178, 190, ${alpha})`;
      ctx.fillRect(-3, -2, 6, 4);
      ctx.fillStyle = `rgba(255, 224, 232, ${alpha})`;
      ctx.fillRect(-2, -1, 3, 2);
      ctx.restore();
    }
  }

  // 3. BUILD DEPTH-SORTED RENDER QUEUE (ITEMS + CATS)
  type DrawEntry =
    | { kind: 'item'; sortY: number; item: PlacedItemSnapshot }
    | { kind: 'cat'; sortY: number; cat: CatEntity; sim: SimCat; idx: number };

  const queue: DrawEntry[] = [];

  for (const item of state.items) {
    const dtItem = state.dragTarget?.kind === 'item' && state.dragTarget.id === item.id ? state.dragTarget : null;
    const pos = dtItem ? dtItem.pos : item;
    queue.push({
      kind: 'item',
      sortY: dtItem ? 200 : pos.y,
      item: { id: item.id, x: pos.x, y: pos.y },
    });
  }

  state.cats.forEach((cat, idx) => {
    const sim = state.simCats.find((s) => s.id === cat.id);
    if (!sim) return;
    const dtCat = state.dragTarget?.kind === 'cat' && state.dragTarget.id === cat.id ? state.dragTarget : null;
    const pos = dtCat ? dtCat.pos : { x: sim.x, y: sim.y };

    // Keep cats napping inside a bed/box or perched on the cat tree cleanly IN FRONT of that furniture!
    let sortY = dtCat ? 201 : pos.y + 0.5;
    if (
      !dtCat &&
      sim.targetItemId &&
      (sim.behavior === 'napping' || sim.behavior === 'perched')
    ) {
      const targetItem = state.items.find((it) => it.id === sim.targetItemId);
      if (targetItem) sortY = Math.max(sortY, targetItem.y + 1.2);
    }

    queue.push({
      kind: 'cat',
      sortY,
      cat,
      sim: { ...sim, x: pos.x, y: pos.y },
      idx,
    });
  });

  queue.sort((a, b) => a.sortY - b.sortY);

  // 4. RENDER EVERY GROUNDED ITEM & ANIMATED CAT
  for (const entry of queue) {
    if (entry.kind === 'item') {
      const { item } = entry;
      const meta = ITEM_META_MAP[item.id];
      if (!meta) continue;
      const img = cache.get(meta.sprite);
      const isDragging = state.dragTarget?.kind === 'item' && state.dragTarget.id === item.id;
      const depthScale = getDepthScale(item.y);

      const cx = (item.x / 100) * w;
      const cy = (item.y / 100) * h;
      const drawW = (meta.widthPct / 100) * w * depthScale * (isDragging ? 1.09 : 1);
      const aspect = img ? img.naturalHeight / Math.max(1, img.naturalWidth) : 1;
      const drawH = drawW * aspect;

      // Grounded shadow flush under item base
      const baseY = cy + drawH * 0.42;
      drawGroundedShadow(ctx, cx, baseY, drawW * 0.46, Math.max(5, drawH * 0.14), isNight, isDragging ? 6 : 0);

      // Warm Kotatsu glowing under-blanket heat aura!
      if (item.id === 'kotatsu' && !state.decorateMode) {
        const pulse = 0.2 + Math.sin(t * 2.4) * 0.06;
        const glow = ctx.createRadialGradient(cx, baseY - 2, 4, cx, baseY, drawW * 0.58);
        glow.addColorStop(0, `rgba(255, 146, 54, ${pulse})`);
        glow.addColorStop(1, 'rgba(255, 146, 54, 0)');
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.ellipse(cx, baseY, drawW * 0.56, drawH * 0.28, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      // Compute lively per-item wiggle / spring sway
      const wiggleRemaining = state.itemWiggles[item.id] ?? 0;
      let rot = 0;
      let scaleX = 1;
      let scaleY = 1;
      if (wiggleRemaining > 0) {
        const p = wiggleRemaining / 0.45;
        rot = Math.sin(p * Math.PI * 4) * 0.14 * p;
        scaleX = 1 + Math.sin(p * Math.PI * 2) * 0.07;
        scaleY = 1 - Math.sin(p * Math.PI * 2) * 0.05;
      } else if (item.id === 'teaser' && !state.decorateMode) {
        // Gentle constant springy sway on the Feather Teaser!
        rot = Math.sin(t * 2.5) * 0.055;
      }

      ctx.save();
      ctx.translate(cx, baseY);
      ctx.rotate(rot);
      ctx.scale(scaleX, scaleY);
      ctx.imageSmoothingEnabled = false;

      if (img) {
        ctx.drawImage(img, -drawW / 2, -drawH * 0.92, drawW, drawH);
      }

      // Live animated water ripples on the Water Fountain!
      if (item.id === 'water' && !state.decorateMode) {
        const rippleR = ((t * 14) % 12) + 3;
        const rippleA = Math.max(0, 1 - rippleR / 15) * 0.65;
        ctx.strokeStyle = `rgba(232, 250, 255, ${rippleA})`;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.ellipse(drawW * 0.08, -drawH * 0.34, rippleR, rippleR * 0.45, 0, 0, Math.PI * 2);
        ctx.stroke();

        // Sparkling water glint pixel
        const glint = Math.sin(t * 5.2) > 0.3;
        if (glint) {
          ctx.fillStyle = '#FFFFFF';
          ctx.fillRect(-drawW * 0.06, -drawH * 0.56, 3, 3);
        }
      }

      // Subtle warm evening lighting tint so sprites harmonize with Rainy Tokyo Night!
      if (isNight) {
        ctx.globalCompositeOperation = 'source-atop';
        ctx.fillStyle = 'rgba(255, 186, 110, 0.09)';
        ctx.fillRect(-drawW / 2, -drawH, drawW, drawH);
      }

      ctx.restore();

      // Decorate Mode grab ring + crisp red × remove pill
      if (state.decorateMode) {
        ctx.save();
        ctx.strokeStyle = isDragging ? '#D96236' : 'rgba(255, 250, 240, 0.92)';
        ctx.lineWidth = 2;
        ctx.setLineDash([5, 4]);
        drawRoundedRect(ctx, cx - drawW / 2 - 4, baseY - drawH * 0.94 - 2, drawW + 8, drawH + 6, 10);
        ctx.stroke();
        ctx.setLineDash([]);

        if (!isDragging) {
          const bx = cx + drawW / 2 + 2;
          const by = baseY - drawH * 0.92 - 2;
          ctx.fillStyle = '#C93B37';
          ctx.strokeStyle = '#4A3328';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(bx, by, 10, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = 2.2;
          ctx.beginPath();
          ctx.moveTo(bx - 3.5, by - 3.5);
          ctx.lineTo(bx + 3.5, by + 3.5);
          ctx.moveTo(bx + 3.5, by - 3.5);
          ctx.lineTo(bx - 3.5, by + 3.5);
          ctx.stroke();
        }
        ctx.restore();
      }
    } else {
      // DRAW ANIMATED CAT!
      const { cat, sim, idx } = entry;
      const isDragging = state.dragTarget?.kind === 'cat' && state.dragTarget.id === cat.id;
      const isSelected = cat.id === state.activeCatId;

      const pose: CatSpritePose = state.decorateMode
        ? 'sit'
        : resolveCatFramePose(sim, t, state.petBlinkUntil[cat.id] ?? 0);

      const spriteUrl = getCatSpriteUrl(cat, pose);
      const fallbackUrl = getCatSpriteUrl(cat, 'sit');
      const img = cache.get(spriteUrl) ?? cache.get(fallbackUrl);

      const depthScale = getDepthScale(sim.y);
      const inCozyNest =
        pose === 'sleep' && (sim.targetItemId === 'bed' || sim.targetItemId === 'box');
      const baseWidthPct = idx === 0 ? 22.5 : 20.5;
      const effectivePct = inCozyNest ? 19.5 : pose === 'sleep' ? baseWidthPct + 1.5 : baseWidthPct;

      const cx = (sim.x / 100) * w;
      const groundY = (sim.y / 100) * h;
      const jumpPx = state.decorateMode ? 0 : (sim.jumpHeight / 100) * h;

      const drawW = (effectivePct / 100) * w * depthScale * (isDragging ? 1.09 : 1);
      const aspect = img ? img.naturalHeight / Math.max(1, img.naturalWidth) : 1;
      const drawH = drawW * aspect;
      const footY = groundY + drawH * 0.36;

      // Grounded shadow (shrinks naturally during Cat Tree leaps & pounces!)
      drawGroundedShadow(
        ctx,
        cx,
        footY,
        drawW * 0.42,
        Math.max(5, drawH * 0.13),
        isNight,
        isDragging ? 6 : sim.jumpHeight
      );

      // Compute lively per-behavior squash/stretch & facing direction
      const flipX =
        (pose === 'walk1' || pose === 'walk2' || pose === 'eat' || pose === 'pounce') &&
        sim.facing === 'left'
          ? -1
          : 1;

      let scaleX = flipX;
      let scaleY = 1;
      let rot = 0;

      if (!state.decorateMode) {
        if (pose === 'sleep') {
          const breath = Math.sin(t * 2.1 + idx) * 0.035;
          scaleX = flipX * (1 + breath);
          scaleY = 1 - breath * 0.85;
        } else if (pose === 'walk1' || pose === 'walk2') {
          const stride = Math.sin(sim.animTime * 14);
          rot = stride * 0.045 * flipX;
          scaleY = 1 + Math.abs(stride) * 0.035;
          scaleX = flipX * (1 - Math.abs(stride) * 0.025);
        } else if (sim.behavior === 'eating' || sim.behavior === 'drinking') {
          const dip = Math.sin(sim.animTime * 7.5);
          rot = dip * 0.06 * flipX;
          scaleY = 1 - Math.max(0, dip) * 0.04;
        } else if (sim.behavior === 'playing' || sim.behavior === 'scratching') {
          const sw = Math.sin(sim.animTime * 11);
          rot = sw * 0.08 * flipX;
          scaleY = 1 + Math.abs(sw) * 0.06;
        } else {
          // Gentle sitting breathing
          const b = Math.sin(t * 2.4 + idx * 1.1) * 0.02;
          scaleX = flipX * (1 + b);
          scaleY = 1 - b;
        }
      }

      ctx.save();
      ctx.translate(cx, footY - jumpPx);
      ctx.rotate(rot);
      ctx.scale(scaleX, scaleY);
      ctx.imageSmoothingEnabled = false;

      if (img) {
        ctx.drawImage(img, -drawW / 2, -drawH * 0.94, drawW, drawH);
      }

      if (isNight) {
        ctx.globalCompositeOperation = 'source-atop';
        ctx.fillStyle = 'rgba(255, 192, 120, 0.08)';
        ctx.fillRect(-drawW / 2, -drawH, drawW, drawH);
      }
      ctx.restore();

      // Decorate Mode dashed persimmon box around cat
      if (state.decorateMode) {
        ctx.save();
        ctx.strokeStyle = '#D96236';
        ctx.lineWidth = 2.2;
        ctx.setLineDash([5, 4]);
        drawRoundedRect(ctx, cx - drawW / 2 - 4, footY - drawH * 0.96 - 2, drawW + 8, drawH + 6, 12);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      }

      // Multi-cat / Decorate Mode nameplate pill
      if (state.cats.length > 1 || state.decorateMode) {
        ctx.save();
        ctx.font = 'bold 12px monospace';
        const tw = ctx.measureText(cat.name).width;
        const pw = tw + 14;
        const ph = 20;
        const px = cx - pw / 2;
        const py = footY + 3;
        drawRoundedRect(ctx, px, py, pw, ph, 6);
        ctx.fillStyle = isSelected ? '#D96236' : 'rgba(255, 250, 240, 0.94)';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#4A3328';
        ctx.stroke();
        ctx.fillStyle = isSelected ? '#FFFFFF' : '#3A261B';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(cat.name, cx, py + ph / 2 + 0.5);
        ctx.restore();
      }

      // Live Pixel Speech / Emote Bubble above Cat
      const bubbleText =
        !state.decorateMode &&
        (state.catBubble?.catId === cat.id ? state.catBubble.text : sim.emoteText);
      if (bubbleText) {
        ctx.save();
        ctx.font = 'bold 13px monospace';
        const tw = ctx.measureText(bubbleText).width;
        const bw = Math.max(30, tw + 18);
        const bh = 26;
        const bx = Math.max(8, Math.min(w - bw - 8, cx - bw / 2));
        const by = Math.max(54, footY - jumpPx - drawH - 34);

        // Crisp hard cocoa shadow
        drawRoundedRect(ctx, bx, by + 2.5, bw, bh, 9);
        ctx.fillStyle = '#4A3328';
        ctx.fill();

        drawRoundedRect(ctx, bx, by, bw, bh, 9);
        ctx.fillStyle = '#FFFAF0';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#4A3328';
        ctx.stroke();

        ctx.fillStyle = '#3A261B';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(bubbleText, bx + bw / 2, by + bh / 2 + 0.5);
        ctx.restore();
      }
    }
  }

  // 5. LIVE LASER TRAIL & GLOWING RED LASER DOT
  if (state.laserMode) {
    if (state.laserTrail.length > 1) {
      ctx.save();
      for (let i = 1; i < state.laserTrail.length; i++) {
        const prev = state.laserTrail[i - 1];
        const curr = state.laserTrail[i];
        ctx.strokeStyle = `rgba(255, 59, 48, ${Math.max(0, curr.life) * 0.55})`;
        ctx.lineWidth = 4 * curr.life;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(prev.x, prev.y);
        ctx.lineTo(curr.x, curr.y);
        ctx.stroke();
      }
      ctx.restore();
    }

    if (state.laserPos) {
      const lx = (state.laserPos.x / 100) * w;
      const ly = (state.laserPos.y / 100) * h;
      const pulse = 1 + Math.sin(t * 14) * 0.16;

      ctx.save();
      const aura = ctx.createRadialGradient(lx, ly, 2, lx, ly, 18 * pulse);
      aura.addColorStop(0, 'rgba(255, 59, 48, 0.85)');
      aura.addColorStop(0.5, 'rgba(255, 59, 48, 0.3)');
      aura.addColorStop(1, 'rgba(255, 59, 48, 0)');
      ctx.fillStyle = aura;
      ctx.beginPath();
      ctx.arc(lx, ly, 18 * pulse, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = '#FF3B30';
      ctx.beginPath();
      ctx.arc(lx, ly, 5.5 * pulse, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(lx, ly, 2.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  // 6. FOREGROUND PARTICLES (HEARTS, Zzz, PAW DUST, WATER DROPS, RIPPLES)
  for (const p of state.particles) {
    const alpha = Math.max(0, Math.min(1, p.life / Math.max(0.01, p.maxLife)));
    ctx.save();
    ctx.globalAlpha = alpha;
    if (p.kind === 'ripple') {
      const progress = 1 - alpha;
      const r = 6 + progress * 24;
      ctx.strokeStyle = '#FFFAF0';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.ellipse(p.x, p.y, r, r * 0.55, 0, 0, Math.PI * 2);
      ctx.stroke();
    } else if (p.kind === 'dust' || p.kind === 'pixel' || p.kind === 'water' || p.kind === 'petal') {
      ctx.fillStyle = p.color;
      const s = p.size * (p.kind === 'dust' ? 0.6 + alpha * 0.6 : 1);
      ctx.fillRect(Math.round(p.x - s / 2), Math.round(p.y - s / 2), Math.ceil(s), Math.ceil(s));
    } else if (p.kind === 'text' && p.text) {
      ctx.font = `bold ${Math.round(p.size)}px monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = 3.5;
      ctx.strokeStyle = '#4A3328';
      ctx.strokeText(p.text, p.x, p.y);
      ctx.fillStyle = p.color;
      ctx.fillText(p.text, p.x, p.y);
    }
    ctx.restore();
  }

  // 7. DECORATE MODE CLEAN INTERIOR DASHED BORDER
  if (state.decorateMode) {
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 250, 240, 0.9)';
    ctx.lineWidth = 2.5;
    ctx.setLineDash([8, 6]);
    drawRoundedRect(ctx, 10, 10, w - 20, h - 20, 14);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();
  }
}

/**
 * Hit-testing helper in logical canvas space (returns top-most cat, item, or decorate remove button).
 */
export function hitTestRoomCanvas(
  xPct: number,
  yPct: number,
  state: Pick<RoomRenderState, 'cats' | 'simCats' | 'items' | 'decorateMode'>,
  cache: SpriteImageCache
):
  | { kind: 'remove_item'; id: ShopDecorId }
  | { kind: 'cat'; id: string; pos: RoomPos }
  | { kind: 'item'; id: ShopDecorId; pos: RoomPos }
  | null {
  const px = (xPct / 100) * CANVAS_W;
  const py = (yPct / 100) * CANVAS_H;

  // Check Decorate Mode red × remove buttons first (highest priority!)
  if (state.decorateMode) {
    for (const item of [...state.items].reverse()) {
      const meta = ITEM_META_MAP[item.id];
      if (!meta) continue;
      const img = cache.get(meta.sprite);
      const depthScale = getDepthScale(item.y);
      const drawW = (meta.widthPct / 100) * CANVAS_W * depthScale;
      const drawH = drawW * (img ? img.naturalHeight / Math.max(1, img.naturalWidth) : 1);
      const cx = (item.x / 100) * CANVAS_W;
      const baseY = (item.y / 100) * CANVAS_H + drawH * 0.42;
      const bx = cx + drawW / 2 + 2;
      const by = baseY - drawH * 0.92 - 2;
      if (Math.hypot(px - bx, py - by) <= 16) {
        return { kind: 'remove_item', id: item.id };
      }
    }
  }

  // Check cats in reverse depth order (front-most cat wins!)
  const sortedCats = state.cats
    .map((c, idx) => ({ c, idx, sim: state.simCats.find((s) => s.id === c.id) }))
    .filter((e): e is { c: CatEntity; idx: number; sim: SimCat } => Boolean(e.sim))
    .sort((a, b) => b.sim.y - a.sim.y);

  for (const { idx, sim } of sortedCats) {
    const depthScale = getDepthScale(sim.y);
    const drawW = ((idx === 0 ? 22.5 : 20.5) / 100) * CANVAS_W * depthScale;
    const drawH = drawW;
    const cx = (sim.x / 100) * CANVAS_W;
    const cy = ((sim.y - (state.decorateMode ? 0 : sim.jumpHeight)) / 100) * CANVAS_H;
    if (Math.abs(px - cx) <= drawW * 0.52 && Math.abs(py - cy) <= drawH * 0.55) {
      return { kind: 'cat', id: sim.id, pos: { x: sim.x, y: sim.y } };
    }
  }

  // Check placed items in reverse depth order
  const sortedItems = [...state.items].sort((a, b) => b.y - a.y);
  for (const item of sortedItems) {
    const meta = ITEM_META_MAP[item.id];
    if (!meta) continue;
    const img = cache.get(meta.sprite);
    const depthScale = getDepthScale(item.y);
    const drawW = (meta.widthPct / 100) * CANVAS_W * depthScale;
    const drawH = drawW * (img ? img.naturalHeight / Math.max(1, img.naturalWidth) : 1);
    const cx = (item.x / 100) * CANVAS_W;
    const cy = (item.y / 100) * CANVAS_H;
    if (Math.abs(px - cx) <= drawW * 0.52 && Math.abs(py - cy) <= drawH * 0.52) {
      return { kind: 'item', id: item.id, pos: { x: item.x, y: item.y } };
    }
  }

  return null;
}
