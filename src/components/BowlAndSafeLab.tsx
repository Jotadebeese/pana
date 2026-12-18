'use client';

import React, { useId, useMemo, useState } from 'react';
import { Check, Minus, Plus, RotateCcw, Search, Sparkles, X } from 'lucide-react';
import type { CatEntity, MealsSubMode } from '@/types/feline';
import { getCatSpriteUrl } from '@/lib/catStore';
import {
  calculateHydration,
  DEFAULT_ENVIRONMENT_AUDIT,
  kgToLbs,
  lbsToKg,
  MAX_WEIGHT_KG,
  MIN_WEIGHT_KG,
  type EnvironmentAuditKey,
  type EnvironmentAuditState,
} from '@/lib/hydrationMath';
import { SAFE_TOXIC_ITEMS, type SafetyLevel } from '@/data/safeToxicData';
import { cozySfx } from '@/lib/cozyAudio';

interface BowlAndSafeLabProps {
  cat: CatEntity;
  subMode: MealsSubMode;
  onChangeSubMode: (mode: MealsSubMode) => void;
  onUpdateWeight: (kg: number) => void;
}

const BOWL_STICKERS: Array<{ key: EnvironmentAuditKey; label: string }> = [
  { key: 'wideShallowBowl', label: 'Wide dish' },
  { key: 'separatedFromFood', label: 'Away from food' },
  { key: 'separatedFromLitter', label: 'Far from litter' },
  { key: 'circulatingFountain', label: 'Fountain' },
  { key: 'dailyRinseRefill', label: 'Rinsed daily' },
];

const SAFETY_STAMP: Record<SafetyLevel, { label: string; badgeClass: string; cardBg: string }> = {
  deadly: {
    label: 'DEADLY / ER',
    badgeClass: 'bg-[var(--vermilion)] text-white border-[var(--cocoa)]',
    cardBg: 'bg-[var(--vermilion-soft)]',
  },
  avoid: {
    label: 'AVOID',
    badgeClass: 'bg-[var(--yuzu)] text-white border-[var(--cocoa)]',
    cardBg: 'bg-[var(--yuzu-soft)]',
  },
  safe: {
    label: 'SAFE',
    badgeClass: 'bg-[var(--matcha)] text-white border-[var(--cocoa)]',
    cardBg: 'bg-[var(--matcha-soft)]',
  },
};

export function BowlAndSafeLab({
  cat,
  subMode,
  onChangeSubMode,
  onUpdateWeight,
}: BowlAndSafeLabProps) {
  const uid = useId();
  const [weightUnit, setWeightUnit] = useState<'kg' | 'lbs'>('kg');
  const [wetPouches, setWetPouches] = useState(1);
  const [dryScoops, setDryScoops] = useState(2);
  const [waterSplashes, setWaterSplashes] = useState(1);
  const [stickers, setStickers] = useState<EnvironmentAuditState>(DEFAULT_ENVIRONMENT_AUDIT);

  const [searchQuery, setSearchQuery] = useState('');
  const [levelFilter, setLevelFilter] = useState<'all' | SafetyLevel>('all');

  const wetFoodGrams = wetPouches * 85;
  const dryFoodGrams = dryScoops * 25;
  const brothTopperMl = waterSplashes * 15;

  const hydration = useMemo(
    () =>
      calculateHydration({
        weightKg: cat.weightKg,
        lifeStage: cat.ageStage,
        wetFoodGrams,
        dryFoodGrams,
        brothTopperMl,
        ambientTempC: 23,
        activityLevel: 'moderate',
        healthMode: 'maintenance',
        environment: stickers,
      }),
    [cat.weightKg, cat.ageStage, wetFoodGrams, dryFoodGrams, brothTopperMl, stickers]
  );

  const collectedStickers = BOWL_STICKERS.filter((s) => stickers[s.key]).length;
  const fillPct = Math.min(100, Math.max(6, hydration.dietaryCoveragePct));

  // Align slider bounds with catStore persistence range (0.8–14 kg) so saved weights stay intact.
  const minWeightKg = Math.max(MIN_WEIGHT_KG, 0.8);
  const maxWeightKg = Math.min(MAX_WEIGHT_KG, 14);
  const displayWeight = weightUnit === 'kg' ? cat.weightKg : kgToLbs(cat.weightKg);
  const minW = weightUnit === 'kg' ? minWeightKg : kgToLbs(minWeightKg);
  const maxW = weightUnit === 'kg' ? maxWeightKg : kgToLbs(maxWeightKg);

  const filteredSafety = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return SAFE_TOXIC_ITEMS.filter((item) => {
      if (levelFilter !== 'all' && item.level !== levelFilter) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.oneLiner.toLowerCase().includes(q) ||
        item.aliases.some((a) => a.toLowerCase().includes(q))
      );
    });
  }, [levelFilter, searchQuery]);

  const hydrationVerdict =
    hydration.hydrationDeficitRisk === 'optimal'
      ? {
          stamp: 'HYDRATED!',
          badgeClass: 'bg-[var(--matcha)] text-white border-[var(--cocoa)]',
          tip: `Great balance! ${cat.name} gets most daily water straight from tasty wet meals.`,
        }
      : hydration.hydrationDeficitRisk === 'watch'
        ? {
            stamp: 'ADD A SPLASH',
            badgeClass: 'bg-[var(--yuzu)] text-white border-[var(--cocoa)]',
            tip: `Pretty close! Adding 1–2 warm water splashes to meals hits ${hydration.totalTargetMl} ml easily.`,
          }
        : {
            stamp: 'THIRSTY DIET',
            badgeClass: 'bg-[var(--vermilion)] text-white border-[var(--cocoa)]',
            tip: `Dry kibble is only ~9% water. Tap "+ Wet Pouch" to watch ${cat.name}'s bowl gap shrink!`,
          };

  return (
    <section aria-label="Daily Bowls and Safe or Toxic Lookup" className="space-y-4">
      <div className="space-y-2.5">
        <div>
          <h1 className="font-pixel text-2xl font-bold text-[var(--ink)] leading-tight">
            {subMode === 'water' ? `${cat.name}'s Daily Bowls` : 'Safe or Toxic?'}
          </h1>
          <p className="text-xs font-semibold text-[var(--ink-soft)]">
            {subMode === 'water'
              ? 'Tap wet pouches, kibble, and splashes to see daily hydration balance.'
              : 'Quick check for human foods, houseplants, and household hazards.'}
          </p>
        </div>

        <div
          className="grid grid-cols-2 gap-1.5 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] p-1"
          role="group"
          aria-label="Bowls or Safety mode"
        >
          <button
            type="button"
            aria-pressed={subMode === 'water'}
            onClick={() => {
              cozySfx.playTap();
              onChangeSubMode('water');
            }}
            className={`min-h-[38px] rounded-lg font-pixel text-xs font-bold cursor-pointer ${
              subMode === 'water'
                ? 'bg-[var(--persimmon)] text-white shadow-[0_2px_0_#4a3328]'
                : 'text-[var(--ink-soft)]'
            }`}
          >
            🥣 Water Bowl
          </button>
          <button
            type="button"
            aria-pressed={subMode === 'safety'}
            onClick={() => {
              cozySfx.playTap();
              onChangeSubMode('safety');
            }}
            className={`min-h-[38px] rounded-lg font-pixel text-xs font-bold cursor-pointer ${
              subMode === 'safety'
                ? 'bg-[var(--persimmon)] text-white shadow-[0_2px_0_#4a3328]'
                : 'text-[var(--ink-soft)]'
            }`}
          >
            🌿 Safe or Toxic
          </button>
        </div>
      </div>

      {subMode === 'water' ? (
        <div className="space-y-3.5">
          {/* Live Hydration Meter Card (First on mobile so sliders update visibly!) */}
          <div className="px-panel p-4 space-y-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className={`hanko-stamp ${hydrationVerdict.badgeClass}`}>
                {hydrationVerdict.stamp}
              </span>
              <span className="font-pixel text-xs font-bold tabular-nums text-[var(--ink-soft)]">
                Goal: {hydration.totalTargetMl} ml/day
              </span>
            </div>

            <div className="flex items-center gap-3.5">
              {/* Pixel Water Vessel */}
              <div
                role="img"
                aria-label={`Food covers ${hydration.dietaryCoveragePct}% of daily water`}
                className="relative h-32 w-28 shrink-0 overflow-hidden rounded-2xl border-[2.5px] border-[var(--cocoa)] bg-[#FAF4E8] shadow-[inset_0_2px_0_#fff,0_3px_0_#4a3328]"
              >
                <div
                  className="absolute inset-x-0 bottom-0 bg-[#62B7E3]/75 transition-all duration-300 ease-out"
                  style={{ height: `${fillPct}%` }}
                >
                  <div className="h-1.5 w-full bg-[#A8DDF8]" />
                </div>
                <div className="relative z-10 flex h-full items-center justify-center p-1.5">
                  <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper)]/95 px-2.5 py-1 text-center shadow-[0_2px_0_#4a3328]">
                    <div className="font-pixel text-xl font-bold tabular-nums text-[var(--ink)] leading-none">
                      {hydration.dietaryCoveragePct}%
                    </div>
                    <div className="text-[10px] font-bold text-[var(--ink-soft)]">from food</div>
                  </div>
                </div>
              </div>

              <div className="min-w-0 flex-1 space-y-2" aria-live="polite">
                <div className="flex items-center gap-2">
                  <img
                    src={getCatSpriteUrl(cat)}
                    alt=""
                    className="pixel-art h-11 w-11 shrink-0 object-contain"
                  />
                  <div className="min-w-0">
                    <div className="text-[11px] font-bold text-[var(--ink-muted)] leading-snug">
                      Still needed from bowl
                    </div>
                    <div className="font-pixel text-2xl font-bold tabular-nums text-[var(--ink)] leading-none">
                      {hydration.remainingBowlTargetMl} ml
                    </div>
                  </div>
                </div>
                <div className="text-xs font-semibold text-[var(--ink-soft)] tabular-nums">
                  {hydration.remainingBowlTargetMl === 0
                    ? 'Goal met from wet meals! ★'
                    : `~${hydration.practicalConversions.tablespoons} tbsp (${hydration.practicalConversions.fountainVisits} drinks)`}
                </div>
              </div>
            </div>

            <div className="px-inset p-2.5 text-xs font-semibold leading-snug text-[var(--ink)]">
              {hydrationVerdict.tip}
            </div>
          </div>

          {/* Serve Today's Meals Counters */}
          <div className="px-panel p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-pixel text-sm font-bold text-[var(--ink)]">
                Tap to Serve Today
              </span>
              <button
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  setWetPouches(1);
                  setDryScoops(2);
                  setWaterSplashes(1);
                }}
                className="px-btn inline-flex min-h-[32px] items-center gap-1 bg-[var(--paper-warm)] px-2.5 py-1 font-pixel text-[11px] font-bold text-[var(--ink)]"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                <span>Reset</span>
              </button>
            </div>

            {/* Wet Pouches */}
            <div className="px-card flex items-center justify-between gap-2.5 p-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <img src="/sprites/prop-food.webp" alt="" className="pixel-art h-10 w-10 shrink-0 object-contain" />
                <div className="min-w-0">
                  <div className="font-pixel text-xs font-bold text-[var(--ink)] leading-tight">
                    Wet Pouch / Can
                  </div>
                  <div className="text-[11px] font-semibold text-[var(--sky)] tabular-nums">
                    ~78% water · +{hydration.fromWetFoodMl} ml
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  disabled={wetPouches <= 0}
                  aria-label="Remove wet pouch"
                  onClick={() => {
                    cozySfx.playTap();
                    setWetPouches((n) => Math.max(0, n - 1));
                  }}
                  className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)] disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="w-5 text-center font-pixel text-base font-bold tabular-nums">
                  {wetPouches}
                </span>
                <button
                  type="button"
                  disabled={wetPouches >= 4}
                  aria-label="Add wet pouch"
                  onClick={() => {
                    cozySfx.playSplash();
                    setWetPouches((n) => Math.min(4, n + 1));
                  }}
                  className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--sky)] text-white disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>

            {/* Dry Kibble */}
            <div className="px-card flex items-center justify-between gap-2.5 p-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <span
                  aria-hidden="true"
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] text-lg"
                >
                  🥣
                </span>
                <div className="min-w-0">
                  <div className="font-pixel text-xs font-bold text-[var(--ink)] leading-tight">
                    Dry Kibble Scoop
                  </div>
                  <div className="text-[11px] font-semibold text-[var(--ink-muted)] tabular-nums">
                    Only ~9% water · {dryFoodGrams} g
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  disabled={dryScoops <= 0}
                  aria-label="Remove dry scoop"
                  onClick={() => {
                    cozySfx.playTap();
                    setDryScoops((n) => Math.max(0, n - 1));
                  }}
                  className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)] disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="w-5 text-center font-pixel text-base font-bold tabular-nums">
                  {dryScoops}
                </span>
                <button
                  type="button"
                  disabled={dryScoops >= 5}
                  aria-label="Add dry scoop"
                  onClick={() => {
                    cozySfx.playTap();
                    setDryScoops((n) => Math.min(5, n + 1));
                  }}
                  className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--persimmon)] text-white disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>

            {/* Water Splash */}
            <div className="px-card flex items-center justify-between gap-2.5 p-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <img src="/sprites/prop-fountain.webp" alt="" className="pixel-art h-10 w-10 shrink-0 object-contain" />
                <div className="min-w-0">
                  <div className="font-pixel text-xs font-bold text-[var(--ink)] leading-tight">
                    Warm Water Splash
                  </div>
                  <div className="text-[11px] font-semibold text-[var(--sky)] tabular-nums">
                    Mixed in food · +{brothTopperMl} ml
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  disabled={waterSplashes <= 0}
                  aria-label="Remove water splash"
                  onClick={() => {
                    cozySfx.playTap();
                    setWaterSplashes((n) => Math.max(0, n - 1));
                  }}
                  className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)] disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="w-5 text-center font-pixel text-base font-bold tabular-nums">
                  {waterSplashes}
                </span>
                <button
                  type="button"
                  disabled={waterSplashes >= 6}
                  aria-label="Add water splash"
                  onClick={() => {
                    cozySfx.playSplash();
                    setWaterSplashes((n) => Math.min(6, n + 1));
                  }}
                  className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--sky)] text-white disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>

            {/* Weight Slider */}
            <div className="border-t-2 border-dashed border-[var(--cocoa)]/15 pt-3 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor={`w-${uid}`} className="min-w-0 truncate font-pixel text-xs font-bold text-[var(--ink)]">
                  {cat.name}&apos;s Weight
                </label>
                <div className="flex shrink-0 items-center gap-1.5">
                  <span className="font-pixel text-xs font-bold tabular-nums">
                    {displayWeight} {weightUnit}
                  </span>
                  <div
                    role="group"
                    aria-label="Weight unit"
                    className="inline-flex rounded-lg border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] p-0.5"
                  >
                    {(['kg', 'lbs'] as const).map((u) => (
                      <button
                        key={u}
                        type="button"
                        aria-pressed={weightUnit === u}
                        onClick={() => {
                          cozySfx.playTap();
                          setWeightUnit(u);
                        }}
                        className={`rounded px-1.5 py-0.5 font-pixel text-[10px] font-bold cursor-pointer ${
                          weightUnit === u
                            ? 'bg-[var(--cocoa)] text-[var(--paper)]'
                            : 'text-[var(--ink-soft)]'
                        }`}
                      >
                        {u}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              <input
                id={`w-${uid}`}
                type="range"
                min={minW}
                max={maxW}
                step={weightUnit === 'kg' ? 0.1 : 0.2}
                value={displayWeight}
                aria-valuetext={`${displayWeight} ${weightUnit}`}
                onChange={(e) => {
                  const v = Number(e.target.value);
                  const nextKg = weightUnit === 'kg' ? v : lbsToKg(v);
                  onUpdateWeight(
                    Math.round(Math.max(minWeightKg, Math.min(maxWeightKg, nextKg)) * 100) / 100
                  );
                }}
                className="px-range"
              />
            </div>
          </div>

          {/* 5 Bowl Upgrade Stickers */}
          <div className="px-card p-3.5 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="font-pixel text-xs font-bold text-[var(--ink)]">Bowl Upgrade Stickers</span>
              <span className="font-pixel text-[11px] font-bold text-[var(--matcha)] tabular-nums">
                {collectedStickers === 5 ? '★ 5/5 Master!' : `${collectedStickers}/5`}
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {BOWL_STICKERS.map((sticker) => {
                const on = stickers[sticker.key];
                return (
                  <button
                    key={sticker.key}
                    type="button"
                    role="checkbox"
                    aria-checked={on}
                    onClick={() => {
                      if (!on) cozySfx.playBell();
                      else cozySfx.playTap();
                      setStickers((prev) => ({ ...prev, [sticker.key]: !prev[sticker.key] }));
                    }}
                    className={`px-btn inline-flex min-h-[34px] items-center gap-1.5 px-2.5 py-1 text-xs font-bold ${
                      on
                        ? 'bg-[var(--matcha-soft)] text-[var(--matcha)]'
                        : 'bg-[var(--paper)] text-[var(--ink-soft)]'
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`flex h-3.5 w-3.5 items-center justify-center rounded border border-[var(--cocoa)] ${
                        on ? 'bg-[var(--matcha)] text-white' : 'bg-white'
                      }`}
                    >
                      {on && <Check className="h-2.5 w-2.5 stroke-[3]" aria-hidden="true" />}
                    </span>
                    <span>{sticker.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        /* SAFE OR TOXIC LOOKUP */
        <div className="space-y-3">
          <div className="px-panel p-3.5 space-y-2.5">
            <div className="relative">
              <label htmlFor={`safe-${uid}`} className="sr-only">
                Search foods, plants, or household items
              </label>
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--ink-muted)]"
                aria-hidden="true"
              />
              <input
                id={`safe-${uid}`}
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search lily, tuna, garlic, chicken..."
                className="min-h-[40px] w-full rounded-xl border-2 border-[var(--cocoa)] bg-white pr-9 pl-9 text-sm font-semibold text-[var(--ink)] placeholder:text-[var(--ink-muted)] [&::-webkit-search-cancel-button]:appearance-none"
              />
              {searchQuery && (
                <button
                  type="button"
                  aria-label="Clear search"
                  onClick={() => {
                    cozySfx.playTap();
                    setSearchQuery('');
                  }}
                  className="absolute top-1/2 right-2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-md text-[var(--ink-muted)] hover:bg-[var(--paper-warm)] hover:text-[var(--ink)] cursor-pointer"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>

            <div className="grid grid-cols-4 gap-1.5" role="group" aria-label="Filter by safety level">
              {(
                [
                  { id: 'all', label: 'All', ariaLabel: 'Show all items' },
                  { id: 'deadly', label: '🚨 ER', ariaLabel: 'Deadly emergency hazards' },
                  { id: 'avoid', label: '⚠️ No', ariaLabel: 'Items to avoid' },
                  { id: 'safe', label: '✅ Safe', ariaLabel: 'Cat-safe items' },
                ] as const
              ).map((pill) => {
                const active = levelFilter === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    aria-label={pill.ariaLabel}
                    aria-pressed={active}
                    onClick={() => {
                      cozySfx.playTap();
                      setLevelFilter(pill.id);
                    }}
                    className={`px-btn min-h-[36px] py-1.5 font-pixel text-[11px] font-bold ${
                      active
                        ? 'bg-[var(--cocoa)] text-[var(--paper)]'
                        : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                    }`}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>
          </div>

          {filteredSafety.length === 0 ? (
            <div className="px-card p-5 text-center space-y-2.5 text-xs font-semibold text-[var(--ink-soft)]">
              <Sparkles className="mx-auto h-5 w-5 text-[var(--yuzu)]" aria-hidden="true" />
              <p>
                No matches{searchQuery ? ` for “${searchQuery}”` : ''}. Always double-check unlisted
                foods or plants with your vet!
              </p>
              {(searchQuery || levelFilter !== 'all') && (
                <button
                  type="button"
                  onClick={() => {
                    cozySfx.playTap();
                    setSearchQuery('');
                    setLevelFilter('all');
                  }}
                  className="px-btn inline-flex min-h-[34px] items-center gap-1 bg-[var(--paper-warm)] px-3 py-1 font-pixel text-xs font-bold text-[var(--ink)]"
                >
                  <RotateCcw className="h-3 w-3" aria-hidden="true" />
                  <span>Reset Search</span>
                </button>
              )}
            </div>
          ) : (
            <div className="space-y-2.5">
              {filteredSafety.map((item) => {
                const meta = SAFETY_STAMP[item.level];
                return (
                  <div key={item.id} className={`px-card p-3.5 space-y-1.5 ${meta.cardBg}`}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-start gap-2 min-w-0">
                        <span className="mt-0.5 text-xl leading-none shrink-0" aria-hidden="true">
                          {item.emoji}
                        </span>
                        <h2 className="font-pixel text-sm font-bold text-[var(--ink)] leading-snug">
                          {item.name}
                        </h2>
                      </div>
                      <span className={`hanko-stamp shrink-0 ${meta.badgeClass}`}>{meta.label}</span>
                    </div>
                    <p className="text-xs font-semibold leading-relaxed text-[var(--ink-soft)]">
                      {item.oneLiner}
                    </p>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
