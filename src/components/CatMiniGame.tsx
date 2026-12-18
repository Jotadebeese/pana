'use client';

import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { Heart, Play, RotateCcw, ShoppingBag, Trophy, X } from 'lucide-react';
import type { CatEntity } from '@/types/feline';
import { getCatSpriteUrl } from '@/lib/catStore';
import { cozySfx } from '@/lib/cozyAudio';

interface CatMiniGameProps {
  dialogRef: React.RefObject<HTMLDialogElement | null>;
  cat: CatEntity;
  bestScore: number;
  onFinishRound: (score: number, earnedCoins: number) => void;
  onOpenShop: () => void;
}

type ItemKind = 'taiyaki' | 'water' | 'wetcan' | 'lily';

interface FallingItem {
  id: number;
  kind: ItemKind;
  x: number;
  y: number;
  vy: number;
  wobblePhase: number;
}

interface FloatingPopup {
  x: number;
  y: number;
  text: string;
  color: string;
  life: number;
}

interface SparkleParticle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  color: string;
  life: number;
  maxLife: number;
}

interface ItemMeta {
  sprite: string;
  fallbackEmoji: string;
  points: number;
  toxic: boolean;
  label: string;
  glowInner: string;
  glowOuter: string;
  ringColor: string;
  particleColors: string[];
  drawSize: number;
}

const GAME_W = 360;
const GAME_H = 420;
const ROUND_SECONDS = 25;
const SHAKE_DURATION = 0.18;
const FLASH_DURATION = 0.26;
const HAPPY_BLINK_DURATION = 0.28;

type MiniGameCatPose = 'sit' | 'blink' | 'walk1' | 'walk2';
const MINIGAME_CAT_POSES: MiniGameCatPose[] = ['sit', 'blink', 'walk1', 'walk2'];

const ITEM_META: Record<ItemKind, ItemMeta> = {
  taiyaki: {
    sprite: '/sprites/game-taiyaki.webp',
    fallbackEmoji: '🐟',
    points: 2,
    toxic: false,
    label: '+2',
    glowInner: 'rgba(255, 246, 212, 0.92)',
    glowOuter: 'rgba(255, 206, 108, 0)',
    ringColor: 'rgba(232, 168, 56, 0.55)',
    particleColors: ['#FFD166', '#FF9F43', '#FFF6D6', '#F48C56'],
    drawSize: 38,
  },
  water: {
    sprite: '/sprites/game-water.webp',
    fallbackEmoji: '💧',
    points: 3,
    toxic: false,
    label: '+3',
    glowInner: 'rgba(245, 252, 255, 0.94)',
    glowOuter: 'rgba(130, 205, 245, 0)',
    ringColor: 'rgba(104, 184, 224, 0.55)',
    particleColors: ['#9CE0FF', '#FFF6D6', '#56B8E6', '#FFD166'],
    drawSize: 34,
  },
  wetcan: {
    sprite: '/sprites/game-wetcan.webp',
    fallbackEmoji: '🥫',
    points: 5,
    toxic: false,
    label: '+5!',
    glowInner: 'rgba(255, 249, 218, 0.95)',
    glowOuter: 'rgba(244, 196, 78, 0)',
    ringColor: 'rgba(207, 138, 29, 0.68)',
    particleColors: ['#FFD166', '#6EC488', '#FFF8DC', '#F48C56'],
    drawSize: 38,
  },
  lily: {
    sprite: '/sprites/game-lily.webp',
    fallbackEmoji: '🌺',
    points: 0,
    toxic: true,
    label: 'TOXIC!',
    glowInner: 'rgba(253, 234, 234, 0.94)',
    glowOuter: 'rgba(201, 59, 55, 0)',
    ringColor: '#C93B37',
    particleColors: ['#C93B37', '#F28B82'],
    drawSize: 38,
  },
};

function traceRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

export function CatMiniGame({
  dialogRef,
  cat,
  bestScore,
  onFinishRound,
  onOpenShop,
}: CatMiniGameProps) {
  const titleId = useId();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [phase, setPhase] = useState<'ready' | 'playing' | 'over'>('ready');
  const [score, setScore] = useState(0);
  const [timeLeft, setTimeLeft] = useState(ROUND_SECONDS);
  const [lives, setLives] = useState(3);
  const [earnedCoins, setEarnedCoins] = useState(0);
  const [isNewBest, setIsNewBest] = useState(false);
  const [hazardTip, setHazardTip] = useState<string | null>(null);

  const catSpritesRef = useRef<Record<MiniGameCatPose, HTMLImageElement | null>>({
    sit: null,
    blink: null,
    walk1: null,
    walk2: null,
  });
  const itemImgsRef = useRef<Record<ItemKind, HTMLImageElement | null>>({
    taiyaki: null,
    water: null,
    wetcan: null,
    lily: null,
  });
  const phaseRef = useRef(phase);
  phaseRef.current = phase;

  const gameStateRef = useRef({
    catX: GAME_W / 2,
    targetX: GAME_W / 2,
    catBounce: 0,
    stridePhase: 0,
    animClock: 0,
    happyBlinkTimer: 0,
    comboPop: 0,
    shakeTime: 0,
    damageFlash: 0,
    score: 0,
    combo: 0,
    lives: 3,
    timeLeft: ROUND_SECONDS,
    spawnCooldown: 0.4,
    nextId: 1,
    items: [] as FallingItem[],
    popups: [] as FloatingPopup[],
    particles: [] as SparkleParticle[],
    keysLeft: false,
    keysRight: false,
  });

  const sitSpriteUrl = getCatSpriteUrl(cat, 'sit');
  const blinkSpriteUrl = getCatSpriteUrl(cat, 'blink');
  const walk1SpriteUrl = getCatSpriteUrl(cat, 'walk1');
  const walk2SpriteUrl = getCatSpriteUrl(cat, 'walk2');

  // Preload sit, blink, walk1, and walk2 sprites for the active cat
  useEffect(() => {
    let active = true;
    const poseUrls: Record<MiniGameCatPose, string> = {
      sit: sitSpriteUrl,
      blink: blinkSpriteUrl,
      walk1: walk1SpriteUrl,
      walk2: walk2SpriteUrl,
    };
    const nextSprites: Record<MiniGameCatPose, HTMLImageElement | null> = {
      sit: null,
      blink: null,
      walk1: null,
      walk2: null,
    };
    catSpritesRef.current = nextSprites;

    const urlToImg = new Map<string, HTMLImageElement>();
    for (const pose of MINIGAME_CAT_POSES) {
      const url = poseUrls[pose];
      let img = urlToImg.get(url);
      if (!img) {
        img = new Image();
        img.src = url;
        urlToImg.set(url, img);
      }
      if (img.complete && img.naturalWidth > 0) {
        nextSprites[pose] = img;
      } else {
        const boundImg = img;
        boundImg.addEventListener(
          'load',
          () => {
            if (active) catSpritesRef.current[pose] = boundImg;
          },
          { once: true }
        );
      }
    }

    return () => {
      active = false;
    };
  }, [sitSpriteUrl, blinkSpriteUrl, walk1SpriteUrl, walk2SpriteUrl]);

  // Preload 16-bit falling item sprites once
  useEffect(() => {
    let active = true;
    (Object.keys(ITEM_META) as ItemKind[]).forEach((kind) => {
      const img = new Image();
      img.onload = () => {
        if (active) itemImgsRef.current[kind] = img;
      };
      img.src = ITEM_META[kind].sprite;
      if (img.complete && img.naturalWidth > 0) {
        itemImgsRef.current[kind] = img;
      }
    });
    return () => {
      active = false;
    };
  }, []);

  const finishGame = useCallback(
    (finalScore: number) => {
      const coins = Math.max(4, Math.min(35, Math.round(finalScore * 0.65) + 3));
      const beatBest = finalScore > bestScore && finalScore > 0;
      setScore(finalScore);
      setEarnedCoins(coins);
      setIsNewBest(beatBest);
      setPhase('over');
      if (beatBest) {
        cozySfx.playLevelUp();
      } else {
        cozySfx.playBell();
      }
      onFinishRound(finalScore, coins);
    },
    [bestScore, onFinishRound]
  );

  const startRound = useCallback(() => {
    cozySfx.playPet();
    setHazardTip(null);
    setScore(0);
    setLives(3);
    setTimeLeft(ROUND_SECONDS);
    setEarnedCoins(0);
    setIsNewBest(false);
    gameStateRef.current = {
      catX: GAME_W / 2,
      targetX: GAME_W / 2,
      catBounce: 0,
      stridePhase: 0,
      animClock: 0,
      happyBlinkTimer: 0,
      comboPop: 0,
      shakeTime: 0,
      damageFlash: 0,
      score: 0,
      combo: 0,
      lives: 3,
      timeLeft: ROUND_SECONDS,
      spawnCooldown: 0.35,
      nextId: 1,
      items: [],
      popups: [],
      particles: [],
      keysLeft: false,
      keysRight: false,
    };
    setPhase('playing');
  }, []);

  // Keyboard support for desktop testing
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (phaseRef.current !== 'playing') return;
      const key = e.key.toLowerCase();
      if (e.key === 'ArrowLeft' || key === 'a') gameStateRef.current.keysLeft = true;
      if (e.key === 'ArrowRight' || key === 'd') gameStateRef.current.keysRight = true;
    };
    const onKeyUp = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
      if (e.key === 'ArrowLeft' || key === 'a') gameStateRef.current.keysLeft = false;
      if (e.key === 'ArrowRight' || key === 'd') gameStateRef.current.keysRight = false;
    };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    };
  }, []);

  // 60fps cozy tatami mini-game loop
  useEffect(() => {
    if (phase !== 'playing') return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = GAME_W * dpr;
    canvas.height = GAME_H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const reducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const rawPixelFont = getComputedStyle(document.documentElement)
      .getPropertyValue('--font-pixel')
      .trim();
    const pixelFontFamily = rawPixelFont
      ? `${rawPixelFont}, ui-monospace, monospace`
      : 'ui-monospace, monospace';

    let rafId = 0;
    let lastTime = performance.now();
    let lastShownSec = ROUND_SECONDS;

    const spawnItem = () => {
      const st = gameStateRef.current;
      const roll = Math.random();
      let kind: ItemKind = 'taiyaki';
      if (roll < 0.36) kind = 'taiyaki';
      else if (roll < 0.62) kind = 'water';
      else if (roll < 0.77) kind = 'wetcan';
      else kind = 'lily';

      const speedBoost = 1 + (ROUND_SECONDS - st.timeLeft) * 0.025;
      st.items.push({
        id: st.nextId++,
        kind,
        x: 34 + Math.random() * (GAME_W - 68),
        y: -26,
        vy: (125 + Math.random() * 75) * speedBoost,
        wobblePhase: Math.random() * Math.PI * 2,
      });
    };

    const spawnCatchBurst = (x: number, y: number, colors: string[], count: number) => {
      const st = gameStateRef.current;
      for (let i = 0; i < count; i++) {
        const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.45;
        const speed = 58 + Math.random() * 88;
        const maxLife = 0.36 + Math.random() * 0.18;
        st.particles.push({
          x: x + (Math.random() - 0.5) * 8,
          y: y + (Math.random() - 0.5) * 8,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 44,
          size: i % 2 === 0 ? 5 : 4,
          color: colors[i % colors.length],
          life: maxLife,
          maxLife,
        });
      }
    };

    const drawTatamiBackdrop = () => {
      // Oversized horizontally so brief screen-shake never exposes edges
      const grad = ctx.createLinearGradient(0, 0, 0, GAME_H);
      grad.addColorStop(0, '#FFF5DE');
      grad.addColorStop(0.58, '#F6E7C4');
      grad.addColorStop(1, '#DEC99A');
      ctx.fillStyle = grad;
      ctx.fillRect(-14, 0, GAME_W + 28, GAME_H);

      // Subtle tatami horizontal reed lines & border strips
      ctx.fillStyle = 'rgba(74, 51, 40, 0.06)';
      for (let y = 260; y < GAME_H; y += 10) {
        ctx.fillRect(-14, y, GAME_W + 28, 1.5);
      }
      ctx.fillStyle = '#5B7A58';
      ctx.fillRect(-14, GAME_H - 18, GAME_W + 28, 18);
      ctx.fillStyle = '#4A3328';
      ctx.fillRect(-14, GAME_H - 20, GAME_W + 28, 2.5);

      // Sunbeam diagonal
      ctx.fillStyle = 'rgba(255, 250, 232, 0.34)';
      ctx.beginPath();
      ctx.moveTo(-14, 0);
      ctx.lineTo(130, 0);
      ctx.lineTo(250, GAME_H);
      ctx.lineTo(75, GAME_H);
      ctx.closePath();
      ctx.fill();
    };

    const drawFallingSprite = (item: FallingItem, drawX: number, now: number) => {
      const meta = ITEM_META[item.kind];
      const img = itemImgsRef.current[item.kind];
      const pulse = 0.5 + 0.5 * Math.sin(now * 0.012 + item.wobblePhase);

      ctx.save();

      if (meta.toxic) {
        // Pulsing vermilion warning aura + crisp danger ring for toxic lilies
        const auraGrad = ctx.createRadialGradient(drawX, item.y, 4, drawX, item.y, 28 + pulse * 4);
        auraGrad.addColorStop(0, 'rgba(201, 59, 55, 0.24)');
        auraGrad.addColorStop(1, 'rgba(201, 59, 55, 0)');
        ctx.fillStyle = auraGrad;
        ctx.beginPath();
        ctx.arc(drawX, item.y, 28 + pulse * 4, 0, Math.PI * 2);
        ctx.fill();

        // Crisp cream backing disc so the lily silhouette reads clearly
        ctx.beginPath();
        ctx.arc(drawX, item.y, 20.5, 0, Math.PI * 2);
        ctx.fillStyle = meta.glowInner;
        ctx.fill();

        // Inner pulsing vermilion warning ring
        ctx.beginPath();
        ctx.arc(drawX, item.y, 21 + pulse * 1.8, 0, Math.PI * 2);
        ctx.lineWidth = 2.5 + pulse * 0.8;
        ctx.strokeStyle = '#C93B37';
        ctx.stroke();

        // Outer stepped dashed warning halo
        ctx.save();
        ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.arc(drawX, item.y, 25.5 + pulse * 2.4, 0, Math.PI * 2);
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = `rgba(201, 59, 55, ${(0.5 + pulse * 0.4).toFixed(2)})`;
        ctx.stroke();
        ctx.restore();
      } else {
        // Soft warm cream/gold glow for safe treats
        const glowRadius = item.kind === 'wetcan' ? 27 : 24;
        const glow = ctx.createRadialGradient(drawX, item.y, 3, drawX, item.y, glowRadius);
        glow.addColorStop(0, meta.glowInner);
        glow.addColorStop(0.65, 'rgba(255, 244, 214, 0.45)');
        glow.addColorStop(1, meta.glowOuter);
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(drawX, item.y, glowRadius, 0, Math.PI * 2);
        ctx.fill();

        ctx.beginPath();
        ctx.arc(drawX, item.y, 19.5 + pulse * 0.9, 0, Math.PI * 2);
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = meta.ringColor;
        ctx.stroke();

        // Subtle golden pixel glints around high-value +5 wet cans
        if (item.kind === 'wetcan') {
          const glintOffset = Math.round(pulse * 2);
          ctx.fillStyle = '#FFD166';
          ctx.fillRect(Math.round(drawX - 20), Math.round(item.y - 16 - glintOffset), 3, 3);
          ctx.fillStyle = '#FFFDF5';
          ctx.fillRect(Math.round(drawX + 17), Math.round(item.y + 12 + glintOffset), 3, 3);
        }
      }

      // Draw crisp 16-bit sprite (or emoji fallback if still decoding)
      ctx.imageSmoothingEnabled = false;
      if (img && img.complete && img.naturalWidth > 0) {
        const scale = meta.drawSize / Math.max(img.naturalWidth, img.naturalHeight);
        const w = Math.round(img.naturalWidth * scale);
        const h = Math.round(img.naturalHeight * scale);
        ctx.drawImage(img, Math.round(drawX - w / 2), Math.round(item.y - h / 2), w, h);
      } else {
        ctx.font = '22px sans-serif';
        ctx.fillText(meta.fallbackEmoji, drawX, item.y + 1);
      }

      // Tiny crisp pixel '!' warning badge on top-right of toxic lilies
      if (meta.toxic) {
        const bx = Math.round(drawX + 14);
        const by = Math.round(item.y - 16 - pulse * 1.6);
        traceRoundedRect(ctx, bx - 7, by - 7, 14, 14, 4);
        ctx.fillStyle = '#C93B37';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#4A3328';
        ctx.stroke();

        // Crisp pixel exclamation mark
        ctx.fillStyle = '#FFFAF0';
        ctx.fillRect(bx - 1, by - 4, 2, 5);
        ctx.fillRect(bx - 1, by + 2, 2, 2);
      }

      ctx.restore();
    };

    const drawComboPill = (combo: number, comboPop: number) => {
      if (combo < 3) return;
      const isSuper = combo >= 6;
      const label = isSuper ? '✦ x3 SUPER!' : '★ x2 COMBO!';
      const popScale = 1 + Math.sin(comboPop * Math.PI) * 0.14;

      ctx.save();
      ctx.translate(GAME_W / 2, 26);
      ctx.scale(popScale, popScale);
      ctx.font = `700 13px ${pixelFontFamily}`;
      const textW = ctx.measureText(label).width;
      const pillW = Math.ceil(textW + 24);
      const pillH = 26;
      const x = -pillW / 2;
      const y = -pillH / 2;

      // Chunky 16-bit cocoa drop shadow
      traceRoundedRect(ctx, x, y + 3, pillW, pillH, 9);
      ctx.fillStyle = '#4A3328';
      ctx.fill();

      // Pill body
      traceRoundedRect(ctx, x, y, pillW, pillH, 9);
      ctx.fillStyle = isSuper ? '#D96236' : '#F7C948';
      ctx.fill();

      // Soft inner top highlight
      ctx.fillStyle = isSuper ? 'rgba(255, 240, 224, 0.28)' : 'rgba(255, 253, 240, 0.55)';
      ctx.fillRect(x + 8, y + 2.5, pillW - 16, 2.5);

      // Cocoa border
      traceRoundedRect(ctx, x, y, pillW, pillH, 9);
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = '#4A3328';
      ctx.stroke();

      // Crisp label
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = isSuper ? '#FFFAF0' : '#3A261B';
      ctx.fillText(label, 0, 0.5);
      ctx.restore();
    };

    const tick = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;
      const st = gameStateRef.current;

      // Timer
      st.timeLeft = Math.max(0, st.timeLeft - dt);
      const secInt = Math.ceil(st.timeLeft);
      if (secInt !== lastShownSec) {
        lastShownSec = secInt;
        setTimeLeft(secInt);
      }
      if (st.timeLeft <= 0) {
        finishGame(st.score);
        return;
      }

      // Keyboard movement
      if (st.keysLeft) st.targetX = Math.max(40, st.targetX - 310 * dt);
      if (st.keysRight) st.targetX = Math.min(GAME_W - 40, st.targetX + 310 * dt);

      // Smooth follow & walking stride
      st.animClock += dt;
      const prevX = st.catX;
      st.catX += (st.targetX - st.catX) * Math.min(1, dt * 16);
      const vx = (st.catX - prevX) / dt;
      const isWalking = Math.abs(vx) > 22;
      if (isWalking) {
        st.stridePhase += dt * (12 + Math.min(8, Math.abs(vx) * 0.02));
      }

      if (st.catBounce > 0) st.catBounce = Math.max(0, st.catBounce - dt * 3.8);
      if (st.happyBlinkTimer > 0) st.happyBlinkTimer = Math.max(0, st.happyBlinkTimer - dt);
      if (st.comboPop > 0) st.comboPop = Math.max(0, st.comboPop - dt * 4.5);
      if (st.shakeTime > 0) st.shakeTime = Math.max(0, st.shakeTime - dt);
      if (st.damageFlash > 0) st.damageFlash = Math.max(0, st.damageFlash - dt);

      // Spawn falling treats & hazards
      st.spawnCooldown -= dt;
      if (st.spawnCooldown <= 0) {
        spawnItem();
        st.spawnCooldown = Math.max(0.36, 0.72 - (ROUND_SECONDS - st.timeLeft) * 0.012);
      }

      const catFloorY = GAME_H - 20;
      const catHitY = catFloorY - 40;

      // Update items & check catches
      const remaining: FallingItem[] = [];
      for (const item of st.items) {
        item.y += item.vy * dt;
        item.wobblePhase += dt * 4;
        const drawX = item.x + Math.sin(item.wobblePhase) * 8;

        const hitX = Math.abs(drawX - st.catX) < 38;
        const hitY = Math.abs(item.y - catHitY) < 38;

        if (hitX && hitY) {
          const meta = ITEM_META[item.kind];
          if (meta.toxic) {
            st.lives = Math.max(0, st.lives - 1);
            st.combo = 0;
            st.happyBlinkTimer = 0;
            st.shakeTime = SHAKE_DURATION;
            st.damageFlash = FLASH_DURATION;
            setLives(st.lives);
            cozySfx.playAlert();
            setHazardTip('Lilies are deadly to cats — dodge the flowers!');
            st.popups.push({
              x: drawX,
              y: item.y - 12,
              text: meta.label,
              color: '#C93B37',
              life: 0.9,
            });
            if (st.lives <= 0) {
              finishGame(st.score);
              return;
            }
          } else {
            st.combo += 1;
            const multiplier = st.combo >= 6 ? 3 : st.combo >= 3 ? 2 : 1;
            const gained = meta.points * multiplier;
            st.score += gained;
            st.catBounce = 1;
            st.happyBlinkTimer = HAPPY_BLINK_DURATION;
            if (st.combo >= 3) st.comboPop = 1;
            setScore(st.score);

            // Pixel confetti / sparkle burst on every caught treat!
            spawnCatchBurst(
              drawX,
              item.y,
              meta.particleColors,
              item.kind === 'wetcan' || multiplier > 1 ? 8 : 7
            );

            if (st.combo === 3 || st.combo === 6) {
              cozySfx.playLaserPounce();
            } else if (item.kind === 'water') {
              cozySfx.playSplash();
            } else if (item.kind === 'wetcan') {
              cozySfx.playBell();
            } else {
              cozySfx.playMunch();
            }

            st.popups.push({
              x: drawX,
              y: item.y - 12,
              text: multiplier > 1 ? `+${gained} ★` : meta.label,
              color:
                multiplier >= 3
                  ? '#D96236'
                  : item.kind === 'wetcan'
                    ? '#45865D'
                    : '#D96236',
              life: 0.85,
            });
          }
          continue;
        }

        if (item.y < GAME_H + 30) {
          remaining.push(item);
        }
      }
      st.items = remaining;

      // Update pixel confetti particles
      st.particles = st.particles
        .map((p) => ({
          ...p,
          x: p.x + p.vx * dt,
          y: p.y + p.vy * dt,
          vx: p.vx * 0.96,
          vy: p.vy + 240 * dt,
          life: p.life - dt,
        }))
        .filter((p) => p.life > 0);

      // Update floating popups
      st.popups = st.popups
        .map((p) => ({ ...p, y: p.y - 44 * dt, life: p.life - dt }))
        .filter((p) => p.life > 0);

      // DRAW FRAME (with optional gentle horizontal screen-shake on toxic hit)
      const shakeX =
        st.shakeTime > 0 && !reducedMotion
          ? Math.round(Math.sin(st.shakeTime * 95) * (st.shakeTime / SHAKE_DURATION) * 6.5)
          : 0;

      ctx.save();
      if (shakeX !== 0) ctx.translate(shakeX, 0);

      drawTatamiBackdrop();

      // Draw falling 16-bit sprites
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      for (const item of st.items) {
        const drawX = item.x + Math.sin(item.wobblePhase) * 8;
        drawFallingSprite(item, drawX, now);
      }

      // Compute bouncy stride + catch hop
      const catchHop = Math.sin(st.catBounce * Math.PI) * 11;
      const strideHop = isWalking ? Math.abs(Math.sin(st.stridePhase)) * 5.5 : 0;
      const idleBob = isWalking ? 0 : Math.sin(now * 0.0045) * 1.1;
      const totalLift = catchHop + strideHop;

      // Draw cat contact shadow (reacts gently to hop height)
      const shadowScale = Math.max(0.74, 1 - totalLift * 0.015);
      ctx.fillStyle = 'rgba(74, 51, 40, 0.24)';
      ctx.beginPath();
      ctx.ellipse(
        st.catX,
        catFloorY - 1,
        (isWalking ? 33 : 29) * shadowScale,
        6.5 * shadowScale,
        0,
        0,
        Math.PI * 2
      );
      ctx.fill();

      // Draw player's pixel cat (happy 'blink' briefly on catch, 2-frame 'walk1'/'walk2' when moving, 'sit' when still)
      ctx.save();
      const isReady = (img: HTMLImageElement | null): img is HTMLImageElement =>
        Boolean(img && img.complete && img.naturalWidth > 0);
      const sprites = catSpritesRef.current;
      const sitImg = isReady(sprites.sit) ? sprites.sit : null;
      const blinkImg = isReady(sprites.blink) ? sprites.blink : null;
      const walk1Img = isReady(sprites.walk1) ? sprites.walk1 : null;
      const walk2Img = isReady(sprites.walk2) ? sprites.walk2 : null;

      const isHappyBlink = st.happyBlinkTimer > 0;
      const walkFrameIdx = Math.floor(st.animClock * 8) % 2;

      let activeCatImg: HTMLImageElement | null = null;
      let usingWalkSprite = false;

      if (isHappyBlink) {
        activeCatImg = blinkImg ?? sitImg;
      } else if (isWalking) {
        const preferredWalk = walkFrameIdx === 0 ? walk1Img : walk2Img;
        const fallbackWalk = walkFrameIdx === 0 ? walk2Img : walk1Img;
        if (preferredWalk) {
          activeCatImg = preferredWalk;
          usingWalkSprite = true;
        } else if (fallbackWalk) {
          activeCatImg = fallbackWalk;
          usingWalkSprite = true;
        } else {
          activeCatImg = sitImg;
        }
      } else {
        activeCatImg = sitImg;
      }

      const catchSquash = Math.sin(st.catBounce * Math.PI) * 0.085;
      const strideSquash = isWalking ? Math.sin(st.stridePhase * 2) * 0.045 : 0;
      const scaleX = 1 + catchSquash - strideSquash;
      const scaleY = 1 - catchSquash * 0.65 + strideSquash;
      const tilt = Math.max(-0.12, Math.min(0.12, vx * 0.0003));
      const flipX = usingWalkSprite && vx < 0 ? -1 : 1;

      ctx.translate(st.catX, catFloorY - totalLift + idleBob);
      ctx.rotate(tilt);
      ctx.scale(flipX * scaleX, scaleY);
      ctx.imageSmoothingEnabled = false;

      if (activeCatImg) {
        const maxH = usingWalkSprite ? 74 : 78;
        const maxW = usingWalkSprite ? 86 : 82;
        const aspect = activeCatImg.naturalWidth / Math.max(1, activeCatImg.naturalHeight);
        let drawH = maxH;
        let drawW = drawH * aspect;
        if (drawW > maxW) {
          drawW = maxW;
          drawH = drawW / Math.max(0.1, aspect);
        }
        ctx.drawImage(activeCatImg, -drawW / 2, -drawH, drawW, drawH);
      } else {
        ctx.font = '44px sans-serif';
        ctx.fillText('🐱', 0, -34);
      }
      ctx.restore();

      // Draw crisp 16-bit pixel confetti / sparkle burst particles
      for (const p of st.particles) {
        const alpha = Math.max(0, Math.min(1, p.life / p.maxLife));
        const px = Math.round(p.x - p.size / 2);
        const py = Math.round(p.y - p.size / 2);
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.fillStyle = '#4A3328';
        ctx.fillRect(px - 1, py - 1, p.size + 2, p.size + 2);
        ctx.fillStyle = p.color;
        ctx.fillRect(px, py, p.size, p.size);
        ctx.restore();
      }

      // Draw floating score / hazard popups
      for (const p of st.popups) {
        ctx.save();
        ctx.globalAlpha = Math.min(1, p.life * 1.4);
        ctx.font = `700 16px ${pixelFontFamily}`;
        ctx.lineWidth = 3.5;
        ctx.strokeStyle = '#FFFAF0';
        ctx.strokeText(p.text, p.x, p.y);
        ctx.fillStyle = p.color;
        ctx.fillText(p.text, p.x, p.y);
        ctx.restore();
      }

      ctx.restore();

      // Draw Combo Streak pill at top-center of canvas when catching 3+ in a row
      drawComboPill(st.combo, st.comboPop);

      // Draw crisp red flash border overlay when hitting a toxic lily
      if (st.damageFlash > 0) {
        const flashRatio = st.damageFlash / FLASH_DURATION;
        ctx.save();
        ctx.fillStyle = `rgba(201, 59, 55, ${(flashRatio * 0.16).toFixed(3)})`;
        ctx.fillRect(0, 0, GAME_W, GAME_H);
        ctx.strokeStyle = `rgba(201, 59, 55, ${(flashRatio * 0.92).toFixed(3)})`;
        ctx.lineWidth = 10;
        ctx.strokeRect(5, 5, GAME_W - 10, GAME_H - 10);
        ctx.restore();
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [finishGame, phase]);

  const handlePointer = (clientX: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const relX = ((clientX - rect.left) / Math.max(1, rect.width)) * GAME_W;
    gameStateRef.current.targetX = Math.max(36, Math.min(GAME_W - 36, relX));
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={() => setPhase('ready')}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="max-h-[90dvh] overflow-y-auto p-4 sm:p-5 space-y-3">
        {/* Header */}
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h1 id={titleId} className="inline-flex items-center gap-1.5 font-pixel text-lg font-bold text-[var(--ink)]">
              <img
                src="/sprites/game-taiyaki.webp"
                alt=""
                aria-hidden="true"
                className="pixel-art h-5 w-5 object-contain"
              />
              <span>Taiyaki Catch!</span>
            </h1>
            {bestScore > 0 && (
              <span className="inline-flex items-center gap-1 rounded-lg border-2 border-[var(--cocoa)] bg-[var(--yuzu-soft)] px-2 py-0.5 font-pixel text-[11px] font-bold text-[var(--ink)] tabular-nums">
                <Trophy className="h-3 w-3 text-[var(--yuzu)]" aria-hidden="true" />
                {bestScore}
              </span>
            )}
          </div>
          <form method="dialog">
            <button
              type="submit"
              aria-label="Close mini-game"
              className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </form>
        </div>

        {/* HUD Bar */}
        <div className="flex items-center justify-between rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] px-3 py-1.5 font-pixel text-xs font-bold tabular-nums">
          <div className="flex items-center gap-1 text-[var(--vermilion)]">
            {Array.from({ length: 3 }, (_, i) => (
              <Heart
                key={i}
                className={`h-4 w-4 ${i < lives ? 'fill-current' : 'opacity-25'}`}
                aria-hidden="true"
              />
            ))}
          </div>
          <div className="text-[var(--ink)]">Score: {score}</div>
          <div className={timeLeft <= 5 ? 'text-[var(--vermilion)]' : 'text-[var(--ink-soft)]'}>
            {timeLeft}s
          </div>
        </div>

        {/* Game Arena */}
        <div className="relative overflow-hidden rounded-2xl border-[3px] border-[var(--cocoa)] bg-[#F6E7C4] shadow-[0_4px_0_#4a3328]">
          {phase === 'playing' ? (
            <canvas
              ref={canvasRef}
              onPointerDown={(e) => {
                e.currentTarget.setPointerCapture(e.pointerId);
                handlePointer(e.clientX);
              }}
              onPointerMove={(e) => {
                if (e.buttons > 0 || e.pointerType === 'touch') {
                  handlePointer(e.clientX);
                }
              }}
              className="block w-full aspect-[360/420] touch-none cursor-ew-resize"
            />
          ) : phase === 'ready' ? (
            <div className="flex aspect-[360/420] flex-col items-center justify-center gap-3.5 bg-gradient-to-b from-[#FFF6E1] to-[#E6D2A6] p-5 text-center">
              <img
                src={getCatSpriteUrl(cat, 'sit')}
                alt={cat.name}
                className="pixel-art anim-cat-breathe h-24 w-24 object-contain"
              />
              <div className="space-y-1">
                <h2 className="font-pixel text-xl font-bold text-[var(--ink)]">
                  Help {cat.name} catch treats!
                </h2>
                <p className="text-xs font-bold text-[var(--ink-soft)] leading-relaxed">
                  Drag left &amp; right to build combos and earn{' '}
                  <span className="text-[var(--persimmon)]">Fish Coins</span> for your room shop.
                </p>
              </div>

              <div className="grid w-full grid-cols-2 gap-2 text-left text-[11px] font-bold">
                <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--matcha-soft)] p-2.5">
                  <div className="font-pixel text-[11px] text-[var(--matcha)]">CATCH ✓</div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[var(--ink)]">
                    <span className="inline-flex items-center gap-1">
                      <img
                        src="/sprites/game-taiyaki.webp"
                        alt="Taiyaki"
                        className="pixel-art h-5 w-5 object-contain"
                      />
                      <span>+2</span>
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <img
                        src="/sprites/game-water.webp"
                        alt="Water drop"
                        className="pixel-art h-5 w-5 object-contain"
                      />
                      <span>+3</span>
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <img
                        src="/sprites/game-wetcan.webp"
                        alt="Wet food can"
                        className="pixel-art h-5 w-5 object-contain"
                      />
                      <span>+5</span>
                    </span>
                  </div>
                </div>
                <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--vermilion-soft)] p-2.5">
                  <div className="font-pixel text-[11px] text-[var(--vermilion)]">DODGE ✕</div>
                  <div className="mt-1.5 flex items-center gap-1.5 text-[var(--ink)]">
                    <span className="relative inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 border-[var(--vermilion)] bg-[#FFFAF0]">
                      <img
                        src="/sprites/game-lily.webp"
                        alt="Toxic lily"
                        className="pixel-art h-4 w-4 object-contain"
                      />
                      <span
                        aria-hidden="true"
                        className="absolute -top-1 -right-1 flex h-3 w-3 items-center justify-center rounded-sm border border-[var(--cocoa)] bg-[var(--vermilion)] font-pixel text-[8px] leading-none text-white"
                      >
                        !
                      </span>
                    </span>
                    <span className="leading-tight">
                      Lilies <span className="text-[var(--vermilion)]">(-1 ♥)</span>
                    </span>
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={startRound}
                className="px-btn inline-flex min-h-[46px] w-full items-center justify-center gap-2 bg-[var(--persimmon)] px-5 py-2.5 font-pixel text-base font-bold text-white"
              >
                <Play className="h-4 w-4 fill-current" aria-hidden="true" />
                <span>Start 25s Round!</span>
              </button>
            </div>
          ) : (
            <div className="flex aspect-[360/420] flex-col items-center justify-center gap-4 bg-gradient-to-b from-[#FFF6E1] to-[#E6D2A6] p-6 text-center">
              <img
                src={getCatSpriteUrl(cat, 'sit')}
                alt={cat.name}
                className="pixel-art anim-cat-bounce h-24 w-24 object-contain"
              />
              <div className="space-y-1">
                {isNewBest && (
                  <span className="hanko-stamp bg-[var(--yuzu)] text-white border-[var(--cocoa)]">
                    ★ NEW HIGH SCORE!
                  </span>
                )}
                <h2 className="font-pixel text-2xl font-bold text-[var(--ink)]">
                  Score: {score}
                </h2>
                <div className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--yuzu-soft)] px-3.5 py-1.5 font-pixel text-sm font-bold text-[var(--ink)]">
                  <span>Earned +{earnedCoins} 🐟 Fish Coins!</span>
                </div>
              </div>

              <div className="grid w-full grid-cols-2 gap-2 pt-1">
                <button
                  type="button"
                  onClick={startRound}
                  className="px-btn inline-flex min-h-[44px] items-center justify-center gap-1.5 bg-[var(--persimmon)] px-3 py-2 font-pixel text-xs font-bold text-white"
                >
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  <span>Play Again</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    dialogRef.current?.close();
                    onOpenShop();
                  }}
                  className="px-btn inline-flex min-h-[44px] items-center justify-center gap-1.5 bg-[var(--matcha)] px-3 py-2 font-pixel text-xs font-bold text-white"
                >
                  <ShoppingBag className="h-4 w-4" aria-hidden="true" />
                  <span>Spend 🐟</span>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Live Safety Tip Flash when hitting a toxic item */}
        {hazardTip && phase === 'playing' && (
          <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--vermilion-soft)] px-3 py-2 text-center text-xs font-bold text-[var(--vermilion)]">
            ⚠️ {hazardTip}
          </div>
        )}
      </div>
    </dialog>
  );
}
