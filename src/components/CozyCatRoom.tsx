'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  Droplets,
  Gamepad2,
  Heart,
  Image as ImageIcon,
  Lock,
  Pause,
  Pencil,
  Play,
  RotateCcw,
  Sofa,
  Sparkles,
  Utensils,
} from 'lucide-react';
import type {
  CatEntity,
  DailyCareLog,
  DailyTaskKey,
  HouseholdState,
  RoomPos,
  ShopDecorId,
} from '@/types/feline';
import {
  clampRoomPos,
  DAILY_ALL_DONE_BONUS,
  DAILY_TASKS,
  getAllCatSpriteUrls,
  getCatBondLevel,
  getCatPosition,
  getItemPosition,
  ITEM_META_MAP,
  PRESET_ROOMS,
  SHOP_DECOR_ITEMS,
} from '@/lib/catStore';
import {
  commandCatToItem,
  commandCatToPoint,
  createSimCat,
  getBehaviorLabel,
  stepCatSimulation,
  type PlacedItemSnapshot,
  type SimCat,
} from '@/lib/catSimulation';
import {
  CANVAS_H,
  CANVAS_W,
  hitTestRoomCanvas,
  renderCozyRoomFrame,
  SpriteImageCache,
  type CanvasParticle,
  type LaserTrailPoint,
} from '@/lib/roomRenderer';
import { cozySfx } from '@/lib/cozyAudio';
import { CatBioAudioEngine } from '@/lib/catAudio';

interface CozyCatRoomProps {
  household: HouseholdState;
  activeCat: CatEntity;
  todayLog: DailyCareLog;
  onSelectCat: (catId: string) => void;
  onPetCat: (catId: string) => void;
  onCompleteDailyTask: (
    taskKey: DailyTaskKey,
    opts?: { allowUncheck?: boolean }
  ) => { earnedCoins: number; bonusAwarded: boolean; newlyDone: boolean };
  onLaserPounceReward: (catId: string) => { earnedCoin: boolean };
  onUnlockDecor: (id: ShopDecorId, cost: number) => void;
  onToggleDecorPlaced: (id: ShopDecorId) => void;
  onMoveCat: (catId: string, pos: RoomPos) => void;
  onMoveItem: (itemId: ShopDecorId, pos: RoomPos) => void;
  onResetLayout: () => void;
  onOpenRoomThemes: () => void;
  onOpenMiniGame: () => void;
}

type DragTarget =
  | { kind: 'cat'; id: string; pos: RoomPos }
  | { kind: 'item'; id: ShopDecorId; pos: RoomPos };

function getPetBubble(cat: CatEntity): string {
  const lines = [
    'Mrrp~ ♡',
    'Purrrr...',
    '*slow blink*',
    'Chin scratches!',
    `Happy ${cat.name}!`,
  ];
  return lines[cat.petsCount % lines.length];
}

export function CozyCatRoom({
  household,
  activeCat,
  todayLog,
  onSelectCat,
  onPetCat,
  onCompleteDailyTask,
  onLaserPounceReward,
  onUnlockDecor,
  onToggleDecorPlaced,
  onMoveCat,
  onMoveItem,
  onResetLayout,
  onOpenRoomThemes,
  onOpenMiniGame,
}: CozyCatRoomProps) {
  const [decorateMode, setDecorateMode] = useState(false);
  const [laserMode, setLaserMode] = useState(false);
  const [laserCatches, setLaserCatches] = useState(0);
  const [motionPaused, setMotionPaused] = useState(false);
  const [coinBanner, setCoinBanner] = useState<string | null>(null);
  const [activeStatusLabel, setActiveStatusLabel] = useState<string>('Exploring room');

  // Mutable 60fps simulation & render refs (zero React re-renders per frame!)
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const spriteCacheRef = useRef<SpriteImageCache>(new SpriteImageCache());
  const simCatsRef = useRef<SimCat[]>(
    household.cats.map((c, idx) => createSimCat(c.id, getCatPosition(household, c.id, idx), idx))
  );
  const particlesRef = useRef<CanvasParticle[]>([]);
  const itemWigglesRef = useRef<Partial<Record<ShopDecorId, number>>>({});
  const laserPosRef = useRef<RoomPos | null>(null);
  const laserTrailRef = useRef<LaserTrailPoint[]>([]);
  const dragTargetRef = useRef<DragTarget | null>(null);
  const dragMovedRef = useRef(false);
  const catBubbleRef = useRef<{ catId: string; text: string; until: number } | null>(null);
  const petBlinkUntilRef = useRef<Record<string, number>>({});
  const clockRef = useRef(0);
  const lastPlacedItemRef = useRef<ShopDecorId | null>(null);

  const purrEngineRef = useRef<CatBioAudioEngine | null>(null);
  const purrTimerRef = useRef<number | null>(null);
  const coinTimerRef = useRef<number | null>(null);

  // Latest React props mirrored into refs for the 60fps canvas loop
  const householdRef = useRef(household);
  householdRef.current = household;
  const activeCatRef = useRef(activeCat);
  activeCatRef.current = activeCat;
  const decorateModeRef = useRef(decorateMode);
  decorateModeRef.current = decorateMode;
  const laserModeRef = useRef(laserMode);
  laserModeRef.current = laserMode;
  const motionPausedRef = useRef(motionPaused);
  motionPausedRef.current = motionPaused;
  const onLaserRewardRef = useRef(onLaserPounceReward);
  onLaserRewardRef.current = onLaserPounceReward;

  const roomBgUrl =
    household.roomTheme === 'custom' && household.customRoomDataUrl
      ? household.customRoomDataUrl
      : PRESET_ROOMS.find((r) => r.id === household.roomTheme)?.bgImage ??
        PRESET_ROOMS[0].bgImage;
  const roomBgRef = useRef(roomBgUrl);
  roomBgRef.current = roomBgUrl;

  const placedItems = useMemo<PlacedItemSnapshot[]>(
    () =>
      household.placedDecor.map((id) => {
        const p = getItemPosition(household, id);
        return { id, x: p.x, y: p.y };
      }),
    [household]
  );
  const placedItemsRef = useRef<PlacedItemSnapshot[]>(placedItems);
  placedItemsRef.current = placedItems;

  useEffect(() => {
    purrEngineRef.current = new CatBioAudioEngine();
    return () => {
      if (purrTimerRef.current !== null) window.clearTimeout(purrTimerRef.current);
      if (coinTimerRef.current !== null) window.clearTimeout(coinTimerRef.current);
      purrEngineRef.current?.dispose();
      purrEngineRef.current = null;
    };
  }, []);

  // Preload room background, all placed item sprites, and ALL animation frames of every cat
  useEffect(() => {
    const urls: string[] = [roomBgUrl];
    for (const item of SHOP_DECOR_ITEMS) urls.push(item.sprite);
    for (const cat of household.cats) urls.push(...getAllCatSpriteUrls(cat));
    spriteCacheRef.current.preload(urls);
  }, [household.cats, roomBgUrl]);

  // Sync simCats cleanly when cats are added or deleted
  const catIdsKey = household.cats.map((c) => c.id).join(',');
  useEffect(() => {
    const prevMap = new Map(simCatsRef.current.map((s) => [s.id, s]));
    simCatsRef.current = household.cats.map((c, idx) => {
      const existing = prevMap.get(c.id);
      if (existing) return existing;
      return createSimCat(c.id, getCatPosition(household, c.id, idx), idx);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catIdsKey]);

  const spawnTextParticle = useCallback(
    (xPct: number, yPct: number, text: string, color: string, size = 18) => {
      particlesRef.current.push({
        x: (xPct / 100) * CANVAS_W,
        y: (yPct / 100) * CANVAS_H,
        vx: (Math.random() - 0.5) * 16,
        vy: -36 - Math.random() * 14,
        life: 1.05,
        maxLife: 1.05,
        kind: 'text',
        text,
        color,
        size,
      });
    },
    []
  );

  const spawnBurstPixels = useCallback(
    (xPct: number, yPct: number, color: string, count = 6, kind: 'pixel' | 'water' | 'dust' = 'pixel') => {
      const cx = (xPct / 100) * CANVAS_W;
      const cy = (yPct / 100) * CANVAS_H;
      for (let i = 0; i < count; i++) {
        const angle = (Math.PI * 2 * i) / count + Math.random() * 0.5;
        const speed = kind === 'dust' ? 14 + Math.random() * 14 : 32 + Math.random() * 44;
        particlesRef.current.push({
          x: cx + (Math.random() - 0.5) * 8,
          y: cy + (Math.random() - 0.5) * 6,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - (kind === 'dust' ? 10 : 28),
          life: kind === 'dust' ? 0.45 : 0.65,
          maxLife: kind === 'dust' ? 0.45 : 0.65,
          kind,
          color,
          size: kind === 'dust' ? 5 : 4.5,
        });
      }
    },
    []
  );

  const spawnFloorRipple = useCallback((xPct: number, yPct: number) => {
    particlesRef.current.push({
      x: (xPct / 100) * CANVAS_W,
      y: (yPct / 100) * CANVAS_H,
      vx: 0,
      vy: 0,
      life: 0.55,
      maxLife: 0.55,
      kind: 'ripple',
      color: '#FFFAF0',
      size: 10,
    });
  }, []);

  const showBubble = useCallback((catId: string, text: string, duration = 2.4) => {
    catBubbleRef.current = { catId, text, until: clockRef.current + duration };
  }, []);

  const showCoinPop = useCallback((msg: string) => {
    setCoinBanner(msg);
    if (coinTimerRef.current !== null) window.clearTimeout(coinTimerRef.current);
    coinTimerRef.current = window.setTimeout(() => setCoinBanner(null), 2000);
  }, []);

  const triggerWiggle = useCallback((itemId: ShopDecorId) => {
    itemWigglesRef.current[itemId] = 0.45;
  }, []);

  // =========================================================================
  // UNIFIED 60FPS CANVAS GAME LOOP (Physics + Multi-Frame Animation + Shadows)
  // =========================================================================
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = CANVAS_W * dpr;
    canvas.height = CANVAS_H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    let rafId = 0;
    let lastNow = performance.now();
    let labelAcc = 0;

    const tick = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastNow) / 1000));
      lastNow = now;

      const isPaused = motionPausedRef.current;
      const isDecor = decorateModeRef.current;

      if (!isPaused) {
        clockRef.current += dt;
      }

      // 1. Decay item wiggles
      const wiggles = itemWigglesRef.current;
      for (const key of Object.keys(wiggles) as ShopDecorId[]) {
        const rem = (wiggles[key] ?? 0) - dt;
        if (rem <= 0) delete wiggles[key];
        else wiggles[key] = rem;
      }

      // 2. Step autonomous living cat AI (paused while dragging furniture or paused)
      if (!isDecor && !isPaused) {
        const { cats: updated, events } = stepCatSimulation(simCatsRef.current, {
          dt,
          items: placedItemsRef.current,
          laserPos: laserPosRef.current,
        });
        simCatsRef.current = updated;

        for (const ev of events) {
          if (ev.kind === 'paw_dust') {
            spawnBurstPixels(ev.x, ev.y, ev.color ?? '#DECAA2', 2, 'dust');
          } else if (ev.kind === 'particle' && ev.text) {
            spawnTextParticle(ev.x, ev.y, ev.text, ev.color ?? '#D96236', 17);
            if (ev.text === '💧') {
              spawnBurstPixels(ev.x, ev.y + 4, '#6EC1E4', 4, 'water');
            }
          } else if (ev.kind === 'wiggle_item' && ev.itemId) {
            triggerWiggle(ev.itemId);
          } else if (ev.kind === 'social_boop') {
            spawnTextParticle(ev.x, ev.y, '♥', '#E04F5F', 20);
            cozySfx.playPet();
          } else if (ev.kind === 'laser_catch') {
            spawnTextParticle(ev.x, ev.y, '✦', '#E59A38', 19);
            spawnBurstPixels(ev.x, ev.y + 4, '#F5B841', 5, 'pixel');
            cozySfx.playLaserPounce();
            setLaserCatches((c) => c + 1);
            const reward = onLaserRewardRef.current(ev.catId);
            if (reward.earnedCoin) {
              spawnTextParticle(ev.x, Math.max(10, ev.y - 6), '+1 🐟', '#CF8A1D', 17);
            }
          }
        }
      }

      // 3. Update particles
      const aliveParticles: CanvasParticle[] = [];
      for (const p of particlesRef.current) {
        const nextLife = p.life - dt;
        if (nextLife <= 0) continue;
        p.life = nextLife;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        if (p.kind === 'pixel' || p.kind === 'water') {
          p.vy += 120 * dt; // light gravity
        }
        aliveParticles.push(p);
      }
      particlesRef.current = aliveParticles.slice(-60);

      // 4. Update laser trail
      if (laserPosRef.current && laserModeRef.current) {
        laserTrailRef.current.push({
          x: (laserPosRef.current.x / 100) * CANVAS_W,
          y: (laserPosRef.current.y / 100) * CANVAS_H,
          life: 1,
        });
      }
      laserTrailRef.current = laserTrailRef.current
        .map((pt) => ({ ...pt, life: pt.life - dt * 3.8 }))
        .filter((pt) => pt.life > 0)
        .slice(-18);

      // Expire speech bubble cleanly
      const activeBubble =
        catBubbleRef.current && catBubbleRef.current.until > clockRef.current
          ? { catId: catBubbleRef.current.catId, text: catBubbleRef.current.text }
          : null;
      if (!activeBubble) catBubbleRef.current = null;

      // 5. Render unified 60fps cozy pixel world
      renderCozyRoomFrame(
        ctx,
        {
          time: clockRef.current,
          roomBgUrl: roomBgRef.current,
          roomTheme: householdRef.current.roomTheme,
          cats: householdRef.current.cats,
          simCats: simCatsRef.current,
          activeCatId: activeCatRef.current.id,
          items: placedItemsRef.current,
          itemWiggles: itemWigglesRef.current,
          particles: particlesRef.current,
          laserMode: laserModeRef.current,
          laserPos: laserPosRef.current,
          laserTrail: laserTrailRef.current,
          decorateMode: isDecor,
          dragTarget: dragTargetRef.current,
          catBubble: activeBubble,
          petBlinkUntil: petBlinkUntilRef.current,
        },
        spriteCacheRef.current
      );

      // Update live behavior status text quietly every ~0.35s
      labelAcc += dt;
      if (labelAcc >= 0.35) {
        labelAcc = 0;
        const curSim =
          simCatsRef.current.find((s) => s.id === activeCatRef.current.id) ??
          simCatsRef.current[0];
        if (curSim) {
          const nextLabel = getBehaviorLabel(curSim);
          setActiveStatusLabel((prev) => (prev === nextLabel ? prev : nextLabel));
        }
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [spawnBurstPixels, spawnTextParticle, triggerWiggle]);

  const sendActiveCatToItem = useCallback((itemId: ShopDecorId, emote?: string) => {
    const item = placedItemsRef.current.find((i) => i.id === itemId);
    if (!item) return;
    simCatsRef.current = simCatsRef.current.map((c) =>
      c.id === activeCatRef.current.id ? commandCatToItem(c, item, emote) : c
    );
  }, []);

  const handleExitDecorate = useCallback(() => {
    cozySfx.playPet();
    setDecorateMode(false);
    dragTargetRef.current = null;
    const newlyPlaced = lastPlacedItemRef.current;
    lastPlacedItemRef.current = null;
    if (newlyPlaced && householdRef.current.placedDecor.includes(newlyPlaced)) {
      window.setTimeout(() => {
        sendActiveCatToItem(newlyPlaced, '!');
        const meta = ITEM_META_MAP[newlyPlaced];
        if (meta) showCoinPop(`${activeCatRef.current.name} noticed ${meta.shortLabel}!`);
      }, 140);
    }
  }, [sendActiveCatToItem, showCoinPop]);

  const handlePetCatById = useCallback(
    (catId: string) => {
      const cat = householdRef.current.cats.find((c) => c.id === catId);
      const sim = simCatsRef.current.find((s) => s.id === catId);
      if (!cat || !sim) return;

      onSelectCat(cat.id);
      onPetCat(cat.id);
      cozySfx.playPet();
      petBlinkUntilRef.current[cat.id] = clockRef.current + 1.4;

      // Joyful micro hop!
      sim.jumpHeight = 5.5;
      spawnTextParticle(sim.x - 4, Math.max(12, sim.y - 12), '♥', '#E04F5F', 20);
      spawnTextParticle(sim.x + 5, Math.max(10, sim.y - 15), '♥', '#E86878', 17);
      showBubble(cat.id, getPetBubble({ ...cat, petsCount: cat.petsCount + 1 }));

      if (cozySfx.enabled && purrEngineRef.current) {
        purrEngineRef.current.start('purr').catch(() => {});
        if (purrTimerRef.current !== null) window.clearTimeout(purrTimerRef.current);
        purrTimerRef.current = window.setTimeout(() => purrEngineRef.current?.stop(), 1500);
      }
    },
    [onPetCat, onSelectCat, showBubble, spawnTextParticle]
  );

  const handleFeedAction = useCallback(() => {
    const res = onCompleteDailyTask('wetMeal', { allowUncheck: false });
    cozySfx.playMunch();
    const curCat = activeCatRef.current;
    if (householdRef.current.placedDecor.includes('food')) {
      triggerWiggle('food');
      sendActiveCatToItem('food', '🥣');
      const pos = getItemPosition(householdRef.current, 'food');
      spawnTextParticle(pos.x, Math.max(14, pos.y - 10), res.newlyDone ? '+5 🐟' : 'Nom! ♡', '#D96236', 18);
      spawnBurstPixels(pos.x, pos.y - 3, '#E89B54', 5, 'pixel');
    } else {
      const sim = simCatsRef.current.find((s) => s.id === curCat.id);
      if (sim) spawnTextParticle(sim.x, Math.max(14, sim.y - 12), res.newlyDone ? '+5 🐟' : 'Nom! ♡', '#D96236', 18);
    }

    if (res.bonusAwarded) {
      cozySfx.playLevelUp();
      showCoinPop(`All 4 care done! +${res.earnedCoins} 🐟`);
      showBubble(curCat.id, 'Best day ever! ★');
    } else if (res.earnedCoins > 0) {
      showCoinPop(`Fed ${curCat.name}! +${res.earnedCoins} 🐟`);
      showBubble(curCat.id, 'Yum! Wet food~');
    } else {
      showBubble(curCat.id, 'Snack time~ ♡');
    }
  }, [onCompleteDailyTask, sendActiveCatToItem, showBubble, showCoinPop, spawnBurstPixels, spawnTextParticle, triggerWiggle]);

  const handleWaterAction = useCallback(() => {
    const res = onCompleteDailyTask('water', { allowUncheck: false });
    cozySfx.playSplash();
    const curCat = activeCatRef.current;
    if (householdRef.current.placedDecor.includes('water')) {
      triggerWiggle('water');
      sendActiveCatToItem('water', '💧');
      const pos = getItemPosition(householdRef.current, 'water');
      spawnTextParticle(pos.x, Math.max(14, pos.y - 10), res.newlyDone ? '+5 🐟' : '💧 Fresh!', '#3D82A8', 18);
      spawnBurstPixels(pos.x, pos.y - 3, '#6EC1E4', 6, 'water');
    } else {
      const sim = simCatsRef.current.find((s) => s.id === curCat.id);
      if (sim) spawnTextParticle(sim.x, Math.max(14, sim.y - 12), res.newlyDone ? '+5 🐟' : '💧 Fresh!', '#3D82A8', 18);
    }

    if (res.bonusAwarded) {
      cozySfx.playLevelUp();
      showCoinPop(`All 4 care done! +${res.earnedCoins} 🐟`);
      showBubble(curCat.id, 'So refreshed! ★');
    } else if (res.earnedCoins > 0) {
      showCoinPop(`Fresh water! +${res.earnedCoins} 🐟`);
      showBubble(curCat.id, 'Splish~ cool water!');
    } else {
      showBubble(curCat.id, 'Sip sip~ 💧');
    }
  }, [onCompleteDailyTask, sendActiveCatToItem, showBubble, showCoinPop, spawnBurstPixels, spawnTextParticle, triggerWiggle]);

  const handleLitterAction = useCallback(
    (allowUncheck = true) => {
      const res = onCompleteDailyTask('litterOk', { allowUncheck });
      if (res.earnedCoins > 0) {
        cozySfx.playBell();
        if (householdRef.current.placedDecor.includes('litter')) {
          triggerWiggle('litter');
          sendActiveCatToItem('litter', '✨');
        }
        if (res.bonusAwarded) {
          cozySfx.playLevelUp();
          showCoinPop(`All 4 care done! +${res.earnedCoins} 🐟`);
        } else {
          showCoinPop(`Litter OK! +${res.earnedCoins} 🐟`);
        }
        showBubble(activeCatRef.current.id, 'Clean box! ✨');
      } else {
        cozySfx.playTap();
      }
    },
    [onCompleteDailyTask, sendActiveCatToItem, showBubble, showCoinPop, triggerWiggle]
  );

  const handleTapPlacedItem = useCallback(
    (itemId: ShopDecorId) => {
      if (itemId === 'food') {
        handleFeedAction();
        return;
      }
      if (itemId === 'water') {
        handleWaterAction();
        return;
      }
      if (itemId === 'litter') {
        handleLitterAction(false);
        return;
      }
      if (itemId === 'scratcher') cozySfx.playScratch();
      else cozySfx.playBell();
      triggerWiggle(itemId);
      sendActiveCatToItem(itemId, '!');
      const meta = ITEM_META_MAP[itemId];
      if (meta) showBubble(activeCatRef.current.id, meta.reaction);
    },
    [handleFeedAction, handleLitterAction, handleWaterAction, sendActiveCatToItem, showBubble, triggerWiggle]
  );

  // Convert pointer coordinates into clamped canvas %
  const clientToRoomPos = (clientX: number, clientY: number): RoomPos | null => {
    const el = canvasRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    const x = ((clientX - rect.left) / Math.max(1, rect.width)) * 100;
    const y = ((clientY - rect.top) / Math.max(1, rect.height)) * 100;
    return clampRoomPos({ x, y });
  };

  // Unified Canvas Pointer Handlers (Normal tap/call/pet, Decorate drag/drop/remove, Laser chase!)
  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const pos = clientToRoomPos(e.clientX, e.clientY);
    if (!pos) return;

    if (laserModeRef.current) {
      e.currentTarget.setPointerCapture(e.pointerId);
      laserPosRef.current = pos;
      return;
    }

    const hit = hitTestRoomCanvas(
      pos.x,
      pos.y,
      {
        cats: householdRef.current.cats,
        simCats: simCatsRef.current,
        items: placedItemsRef.current,
        decorateMode: decorateModeRef.current,
      },
      spriteCacheRef.current
    );

    if (decorateModeRef.current) {
      if (!hit) return;
      if (hit.kind === 'remove_item') {
        cozySfx.playTap();
        onToggleDecorPlaced(hit.id);
        return;
      }
      e.currentTarget.setPointerCapture(e.pointerId);
      dragMovedRef.current = false;
      cozySfx.playTap();
      dragTargetRef.current = hit;
      return;
    }

    // Normal living room interaction
    if (hit?.kind === 'cat') {
      handlePetCatById(hit.id);
      return;
    }
    if (hit?.kind === 'item') {
      handleTapPlacedItem(hit.id);
      return;
    }

    // Tapped empty tatami floor -> ripple & call active cat over!
    cozySfx.playTap();
    const floorY = Math.max(46, pos.y);
    spawnFloorRipple(pos.x, floorY);
    simCatsRef.current = simCatsRef.current.map((c) =>
      c.id === activeCatRef.current.id ? commandCatToPoint(c, { x: pos.x, y: floorY }) : c
    );
  };

  const handleCanvasPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (laserModeRef.current) {
      if (e.buttons > 0 || e.pointerType === 'touch') {
        const pos = clientToRoomPos(e.clientX, e.clientY);
        if (pos) laserPosRef.current = pos;
      }
      return;
    }

    if (decorateModeRef.current && dragTargetRef.current) {
      const pos = clientToRoomPos(e.clientX, e.clientY);
      if (!pos) return;
      dragMovedRef.current = true;
      dragTargetRef.current = { ...dragTargetRef.current, pos };
    }
  };

  const handleCanvasPointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }

    if (laserModeRef.current) {
      laserPosRef.current = null;
      return;
    }

    if (decorateModeRef.current && dragTargetRef.current) {
      const target = dragTargetRef.current;
      const finalPos = clientToRoomPos(e.clientX, e.clientY) ?? target.pos;
      if (target.kind === 'cat') {
        onMoveCat(target.id, finalPos);
        simCatsRef.current = simCatsRef.current.map((c) =>
          c.id === target.id
            ? {
                ...c,
                x: finalPos.x,
                y: finalPos.y,
                targetX: finalPos.x,
                targetY: finalPos.y,
                behavior: 'idle',
                targetItemId: null,
                pendingBehavior: null,
                jumpHeight: 0,
                timer: 2.0,
              }
            : c
        );
      } else {
        onMoveItem(target.id, finalPos);
      }
      cozySfx.playBell();
      dragTargetRef.current = null;
    }
  };

  const toggleLaserMode = () => {
    if (laserMode) {
      cozySfx.playTap();
      setLaserMode(false);
      laserPosRef.current = null;
      laserTrailRef.current = [];
    } else {
      cozySfx.playLaserPounce();
      setDecorateMode(false);
      dragTargetRef.current = null;
      catBubbleRef.current = null;
      setLaserCatches(0);
      setLaserMode(true);
      laserPosRef.current = { x: 52, y: 68 };
      window.setTimeout(() => {
        if (laserPosRef.current?.x === 52 && laserPosRef.current?.y === 68) {
          laserPosRef.current = null;
        }
      }, 1500);
    }
  };

  const completedCount = DAILY_TASKS.filter((t) => todayLog.completed[t.key]).length;
  const hasAffordableNewItem = SHOP_DECOR_ITEMS.some(
    (item) =>
      item.cost > 0 &&
      !household.unlockedDecor.includes(item.id) &&
      household.fishCoins >= item.cost
  );
  const bondInfo = getCatBondLevel(activeCat.bondXp);

  return (
    <section aria-label="Interactive Cozy Cat Room" className="space-y-2.5">
      {/* ===================================================================
          UNIFIED 60FPS PIXEL-CANVAS LIVING CAT ROOM
         =================================================================== */}
      <div
        className={`relative overflow-hidden rounded-2xl border-[3px] bg-[#EAD8B8] shadow-[0_5px_0_#4a3328] select-none transition-colors ${
          decorateMode
            ? 'border-[var(--persimmon)]'
            : laserMode
              ? 'border-[var(--vermilion)]'
              : 'border-[var(--cocoa)]'
        }`}
      >
        <div className="relative aspect-[5/6] w-full overflow-hidden">
          <canvas
            ref={canvasRef}
            aria-label={`Interactive living room with ${household.cats.map((c) => c.name).join(', ')}`}
            onPointerDown={handleCanvasPointerDown}
            onPointerMove={handleCanvasPointerMove}
            onPointerUp={handleCanvasPointerUp}
            onPointerCancel={handleCanvasPointerUp}
            className={`block h-full w-full ${
              decorateMode || laserMode ? 'touch-none' : ''
            } ${laserMode ? 'cursor-crosshair' : decorateMode ? 'cursor-grab' : 'cursor-pointer'}`}
          />

          {/* Floating Coin / Memento Celebration Banner */}
          {coinBanner && (
            <div className="anim-coin-pop pointer-events-none absolute top-16 left-1/2 z-50 -translate-x-1/2 whitespace-nowrap rounded-full border-2 border-[var(--cocoa)] bg-[var(--yuzu)] px-3.5 py-1 font-pixel text-xs font-bold text-white shadow-[0_3px_0_#4a3328]">
              {coinBanner}
            </div>
          )}

          {/* Minimal Top Overlay Bar inside Room */}
          <div
            onPointerDown={(e) => e.stopPropagation()}
            onPointerUp={(e) => e.stopPropagation()}
            className="absolute top-2.5 inset-x-2.5 z-40 flex items-center justify-between gap-2"
          >
            {decorateMode ? (
              <>
                <div className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper)]/96 px-2.5 py-1 font-pixel text-[11px] font-bold text-[var(--ink)] shadow-[0_2px_0_#4a3328]">
                  <span>✋ Drag cats or items</span>
                </div>
                <button
                  type="button"
                  onClick={handleExitDecorate}
                  className="px-btn inline-flex min-h-[32px] items-center gap-1 bg-[var(--matcha)] px-3 py-1 font-pixel text-xs font-bold text-white"
                >
                  <Check className="h-3.5 w-3.5 stroke-[3]" aria-hidden="true" />
                  <span>Done</span>
                </button>
              </>
            ) : laserMode ? (
              <>
                <div className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--vermilion-soft)] px-2.5 py-1 font-pixel text-[11px] font-bold text-[var(--vermilion)] shadow-[0_2px_0_#4a3328]">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#FF3B30]" />
                  <span>Drag anywhere! · {laserCatches} catches</span>
                </div>
                <button
                  type="button"
                  onClick={toggleLaserMode}
                  className="px-btn inline-flex min-h-[32px] items-center gap-1 bg-[var(--cocoa)] px-3 py-1 font-pixel text-xs font-bold text-[var(--paper)]"
                >
                  <span>Stop</span>
                </button>
              </>
            ) : (
              <>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      cozySfx.playTap();
                      onOpenRoomThemes();
                    }}
                    className="px-btn inline-flex min-h-[32px] items-center gap-1 bg-[var(--paper)]/94 px-2.5 py-1 font-pixel text-[11px] font-bold text-[var(--ink)]"
                  >
                    <ImageIcon className="h-3.5 w-3.5 text-[var(--persimmon)]" aria-hidden="true" />
                    <span>Room</span>
                  </button>

                  <button
                    type="button"
                    onClick={toggleLaserMode}
                    title="Play with live red laser pointer in the room!"
                    className="px-btn inline-flex min-h-[32px] items-center gap-1 bg-[var(--paper)]/94 px-2.5 py-1 font-pixel text-[11px] font-bold text-[var(--ink)]"
                  >
                    <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#E03E36] ring-1 ring-[var(--cocoa)]" />
                    <span>Laser</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setMotionPaused((p) => !p)}
                    aria-label={motionPaused ? 'Resume room animations' : 'Pause room animations'}
                    title={motionPaused ? 'Resume animations' : 'Pause animations'}
                    className="px-btn flex h-[32px] w-[32px] items-center justify-center bg-[var(--paper)]/90 text-[var(--ink-soft)]"
                  >
                    {motionPaused ? (
                      <Play className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <Pause className="h-3 w-3" aria-hidden="true" />
                    )}
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    cozySfx.playBell();
                    setLaserMode(false);
                    laserPosRef.current = null;
                    setDecorateMode(true);
                  }}
                  className="px-btn relative inline-flex min-h-[32px] items-center gap-1 bg-[var(--paper)]/94 px-2.5 py-1 font-pixel text-[11px] font-bold text-[var(--ink)]"
                >
                  <Pencil className="h-3.5 w-3.5 text-[var(--persimmon)]" aria-hidden="true" />
                  <span>Decorate</span>
                  {hasAffordableNewItem && (
                    <span
                      className="absolute -top-1 -right-1 h-2.5 w-2.5 rounded-full border border-[var(--cocoa)] bg-[var(--yuzu)]"
                      aria-hidden="true"
                    />
                  )}
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      {/* ===================================================================
          LIVE DECORATE & SHOP TRAY (When Decorate Mode is active!)
          OR CLEAR 4-BUTTON GAME ACTION DOCK (Normal Play Mode!)
         =================================================================== */}
      {decorateMode ? (
        <div className="px-panel p-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="font-pixel text-xs font-bold text-[var(--ink)]">
              Tap to Place / Buy · Drag in Room
            </div>
            <span className="inline-flex items-center gap-1 rounded-lg border-2 border-[var(--cocoa)] bg-[var(--yuzu-soft)] px-2 py-0.5 font-pixel text-[11px] font-bold text-[var(--ink)] tabular-nums">
              🐟 {household.fishCoins}
            </span>
          </div>

          <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
            {[...SHOP_DECOR_ITEMS]
              .sort((a, b) => (a.category === b.category ? 0 : a.category === 'furniture' ? -1 : 1))
              .map((item) => {
                const unlocked = item.cost === 0 || household.unlockedDecor.includes(item.id);
                const placed = household.placedDecor.includes(item.id);
                const canAfford = household.fishCoins >= item.cost;

                return (
                  <button
                    key={item.id}
                    type="button"
                    disabled={!unlocked && !canAfford}
                    onClick={() => {
                      if (unlocked) {
                        cozySfx.playTap();
                        if (!placed) lastPlacedItemRef.current = item.id;
                        onToggleDecorPlaced(item.id);
                      } else if (canAfford) {
                        cozySfx.playBell();
                        lastPlacedItemRef.current = item.id;
                        onUnlockDecor(item.id, item.cost);
                        showCoinPop(`Bought ${item.shortLabel}!`);
                      }
                    }}
                    className={`px-btn flex w-[78px] shrink-0 flex-col items-center gap-1 p-2 text-center ${
                      placed
                        ? 'bg-[var(--matcha-soft)] ring-2 ring-[var(--matcha)]'
                        : unlocked
                          ? 'bg-[var(--paper)]'
                          : canAfford
                            ? 'bg-[var(--yuzu-soft)]'
                            : 'bg-[var(--paper-warm)] opacity-60 cursor-not-allowed'
                    }`}
                  >
                    <img
                      src={item.sprite}
                      alt=""
                      className="pixel-art h-10 w-10 object-contain"
                    />
                    <span className="font-pixel text-[10px] font-bold text-[var(--ink)] leading-tight truncate w-full">
                      {item.shortLabel}
                    </span>
                    {unlocked ? (
                      <span
                        className={`rounded px-1.5 py-0.5 font-pixel text-[9px] font-bold ${
                          placed
                            ? 'bg-[var(--matcha)] text-white'
                            : 'bg-[var(--paper-warm)] text-[var(--ink-soft)]'
                        }`}
                      >
                        {placed ? 'Placed ✓' : '+ Place'}
                      </span>
                    ) : (
                      <span
                        className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-pixel text-[9px] font-bold ${
                          canAfford
                            ? 'bg-[var(--yuzu)] text-white'
                            : 'bg-[var(--cocoa)]/12 text-[var(--ink-muted)]'
                        }`}
                      >
                        {!canAfford && <Lock className="h-2.5 w-2.5" aria-hidden="true" />}
                        <span>🐟 {item.cost}</span>
                      </span>
                    )}
                  </button>
                );
              })}
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                onOpenRoomThemes();
              }}
              className="px-btn inline-flex min-h-[36px] items-center justify-center gap-1.5 bg-[var(--persimmon-soft)] px-2.5 py-1.5 font-pixel text-[11px] font-bold text-[var(--ink)]"
            >
              <ImageIcon className="h-3.5 w-3.5 text-[var(--persimmon)]" aria-hidden="true" />
              <span>AI / Room Style</span>
            </button>
            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                onResetLayout();
                showCoinPop('Layout reset!');
              }}
              className="px-btn inline-flex min-h-[36px] items-center justify-center gap-1.5 bg-[var(--paper-warm)] px-2.5 py-1.5 font-pixel text-[11px] font-bold text-[var(--ink)]"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Reset Layout</span>
            </button>
          </div>
        </div>
      ) : (
        /* NORMAL MODE: LIVE ACTIVITY & CARE METERS + 4 CRYSTAL-CLEAR GAME BUTTONS */
        <div className="px-panel p-2.5 space-y-2">
          <div className="flex items-center justify-between gap-2 px-0.5">
            <div className="flex items-center gap-1.5 min-w-0">
              <span className="font-pixel text-xs font-bold text-[var(--persimmon)] shrink-0">
                {activeCat.name}
              </span>
              <span className="rounded bg-[var(--yuzu-soft)] border border-[var(--cocoa)]/40 px-1 py-0.2 font-pixel text-[9px] font-bold text-[var(--ink)] shrink-0">
                Lv.{bondInfo.level}
              </span>
              <span className="text-[11px] font-bold text-[var(--ink-soft)] truncate">
                · {activeStatusLabel}
              </span>
            </div>

            <div
              className="flex shrink-0 items-center gap-1.5 font-pixel text-[10px] font-bold tabular-nums"
              title={`Fullness ${activeCat.hunger}% · Hydration ${activeCat.hydration}% · Joy ${activeCat.joy}%`}
            >
              <span className="inline-flex items-center gap-0.5 text-[var(--persimmon)]">
                🥣{activeCat.hunger}%
              </span>
              <span className="inline-flex items-center gap-0.5 text-[var(--sky)]">
                💧{activeCat.hydration}%
              </span>
              <span className="inline-flex items-center gap-0.5 text-[var(--vermilion)]">
                <Heart className="h-2.5 w-2.5 fill-current" aria-hidden="true" />
                {activeCat.joy}%
              </span>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-1.5">
            <button
              type="button"
              onClick={handleFeedAction}
              className={`px-btn relative flex min-h-[52px] flex-col items-center justify-center gap-0.5 py-1.5 ${
                todayLog.completed.wetMeal
                  ? 'bg-[var(--matcha-soft)] text-[var(--matcha)]'
                  : 'bg-[var(--paper)] text-[var(--ink)]'
              }`}
            >
              <Utensils className="h-4 w-4" aria-hidden="true" />
              <span className="font-pixel text-[11px] font-bold leading-none">Feed</span>
              <span className="font-pixel text-[9px] font-bold opacity-80">
                {todayLog.completed.wetMeal ? 'Done ✓' : '+5 🐟'}
              </span>
            </button>

            <button
              type="button"
              onClick={handleWaterAction}
              className={`px-btn relative flex min-h-[52px] flex-col items-center justify-center gap-0.5 py-1.5 ${
                todayLog.completed.water
                  ? 'bg-[var(--matcha-soft)] text-[var(--matcha)]'
                  : 'bg-[var(--paper)] text-[var(--ink)]'
              }`}
            >
              <Droplets className="h-4 w-4 text-[var(--sky)]" aria-hidden="true" />
              <span className="font-pixel text-[11px] font-bold leading-none">Water</span>
              <span className="font-pixel text-[9px] font-bold opacity-80">
                {todayLog.completed.water ? 'Done ✓' : '+5 🐟'}
              </span>
            </button>

            <button
              type="button"
              onClick={() => {
                cozySfx.playBell();
                onOpenMiniGame();
              }}
              className="px-btn flex min-h-[52px] flex-col items-center justify-center gap-0.5 bg-[var(--yuzu)] py-1.5 text-white"
            >
              <Gamepad2 className="h-4 w-4" aria-hidden="true" />
              <span className="font-pixel text-[11px] font-bold leading-none">Play</span>
              <span className="font-pixel text-[9px] font-bold text-white/90">
                {household.miniGameBestScore > 0 ? `★ ${household.miniGameBestScore}` : 'Earn 🐟'}
              </span>
            </button>

            <button
              type="button"
              onClick={() => {
                cozySfx.playBell();
                setLaserMode(false);
                laserPosRef.current = null;
                setDecorateMode(true);
              }}
              className="px-btn relative flex min-h-[52px] flex-col items-center justify-center gap-0.5 bg-[var(--persimmon)] py-1.5 text-white"
            >
              <Sofa className="h-4 w-4" aria-hidden="true" />
              <span className="font-pixel text-[11px] font-bold leading-none">Decor</span>
              <span className="font-pixel text-[9px] font-bold text-white/90">
                {hasAffordableNewItem ? 'Buy New!' : 'Move'}
              </span>
            </button>
          </div>
        </div>
      )}

      {/* ===================================================================
          COMPACT DAILY CARE BONUS BAR
         =================================================================== */}
      {!decorateMode && (
        <div className="px-panel px-3 py-2.5 flex items-center justify-between gap-2">
          <div className="min-w-0 space-y-1">
            <div className="flex items-center gap-1.5 font-pixel text-[11px] font-bold text-[var(--ink)]">
              <Sparkles className="h-3.5 w-3.5 shrink-0 text-[var(--yuzu)]" aria-hidden="true" />
              <span className="truncate">
                {completedCount === 4
                  ? `All 4 Care Done! (+${DAILY_ALL_DONE_BONUS} 🐟)`
                  : `Daily Care ${completedCount}/4 · +${DAILY_ALL_DONE_BONUS} 🐟 bonus`}
              </span>
            </div>
            <div className="flex items-center gap-1">
              {DAILY_TASKS.map((t) => {
                const done = todayLog.completed[t.key];
                return (
                  <span
                    key={t.key}
                    className={`inline-flex items-center gap-0.5 rounded-md border px-1.5 py-0.5 font-pixel text-[9px] font-bold ${
                      done
                        ? 'border-[var(--matcha)] bg-[var(--matcha-soft)] text-[var(--matcha)]'
                        : 'border-[var(--cocoa)]/25 bg-[var(--paper-warm)] text-[var(--ink-muted)]'
                    }`}
                  >
                    <span aria-hidden="true">{t.emoji}</span>
                    <span>{t.shortLabel}</span>
                    {done && <span aria-hidden="true">✓</span>}
                  </span>
                );
              })}
            </div>
          </div>

          <button
            type="button"
            role="checkbox"
            aria-checked={todayLog.completed.litterOk}
            onClick={() => handleLitterAction(true)}
            className={`px-btn shrink-0 inline-flex min-h-[38px] items-center gap-1.5 px-2.5 py-1.5 font-pixel text-[11px] font-bold ${
              todayLog.completed.litterOk
                ? 'bg-[var(--matcha)] text-white'
                : 'bg-[var(--paper)] text-[var(--ink)]'
            }`}
          >
            <span>{todayLog.completed.litterOk ? 'Litter ✓' : '✨ Litter'}</span>
          </button>
        </div>
      )}
    </section>
  );
}
