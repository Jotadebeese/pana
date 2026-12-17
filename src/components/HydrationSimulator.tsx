'use client';

import React, { useId, useMemo, useState } from 'react';
import {
  ArrowRight,
  Check,
  ChevronDown,
  Droplets,
  Info,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import type { HydrationSimulatorProps } from '@/types/feline';
import {
  calculateHydration,
  celsiusToFahrenheit,
  DEFAULT_ENVIRONMENT_AUDIT,
  DEFAULT_HYDRATION_INPUT,
  fahrenheitToCelsius,
  kgToLbs,
  lbsToKg,
  MAX_TEMP_C,
  MAX_WEIGHT_KG,
  MIN_TEMP_C,
  MIN_WEIGHT_KG,
  type ActivityLevel,
  type EnvironmentAuditKey,
  type EnvironmentAuditState,
  type HealthMode,
  type HydrationDeficitRisk,
  type LifeStage,
} from '@/lib/hydrationMath';
import {
  ACTIVITY_OPTIONS,
  ENVIRONMENT_AUDIT_ITEMS,
  getActionableEnvironmentFixes,
  HEALTH_MODE_OPTIONS,
  HYDRATION_EDUCATION_CARDS,
  LIFE_STAGE_OPTIONS,
} from '@/data/hydrationData';

type WeightUnit = 'kg' | 'lbs';
type TempUnit = 'C' | 'F';

interface SimpleDietPreset {
  id: string;
  label: string;
  detail: string;
  wetFoodGrams: number;
  dryFoodGrams: number;
  brothTopperMl: number;
  healthMode: HealthMode;
}

const SIMPLE_DIETS: SimpleDietPreset[] = [
  {
    id: 'dry_only',
    label: 'Dry only',
    detail: 'Kibble only',
    wetFoodGrams: 0,
    dryFoodGrams: 65,
    brothTopperMl: 0,
    healthMode: 'maintenance',
  },
  {
    id: 'mixed',
    label: 'Half & half',
    detail: '~1–1.5 wet cans + dry',
    wetFoodGrams: 110,
    dryFoodGrams: 35,
    brothTopperMl: 15,
    healthMode: 'maintenance',
  },
  {
    id: 'mostly_wet',
    label: 'Mostly wet',
    detail: '2.5+ wet cans + splash',
    wetFoodGrams: 220,
    dryFoodGrams: 10,
    brothTopperMl: 30,
    healthMode: 'maintenance',
  },
];

const RISK_META: Record<
  HydrationDeficitRisk,
  {
    badge: string;
    summary: string;
    badgeClass: string;
  }
> = {
  optimal: {
    badge: 'Great balance',
    summary: 'Wet food covers most daily water needs, taking pressure off the water bowl.',
    badgeClass:
      'border border-[var(--sage-border)] bg-[var(--sage-soft)] text-[var(--sage)]',
  },
  watch: {
    badge: 'Needs bowl water',
    summary:
      'Cats have a weak thirst drive — adding a spoonful of warm water to meals makes hitting this goal easy.',
    badgeClass:
      'border border-[var(--amber-border)] bg-[var(--amber-soft)] text-[var(--amber)]',
  },
  high_risk: {
    badge: 'Low-moisture diet',
    summary:
      'Dry food has very little moisture, so most cats struggle to drink this much from a bowl alone.',
    badgeClass:
      'border border-[var(--danger-border)] bg-[var(--danger-soft)] text-[var(--danger)]',
  },
};

export function HydrationSimulator({ onInspectUrinary }: HydrationSimulatorProps) {
  const uid = useId();

  const [weightKg, setWeightKg] = useState<number>(DEFAULT_HYDRATION_INPUT.weightKg);
  const [weightUnit, setWeightUnit] = useState<WeightUnit>('kg');
  const [lifeStage, setLifeStage] = useState<LifeStage>(DEFAULT_HYDRATION_INPUT.lifeStage);
  const [activityLevel, setActivityLevel] = useState<ActivityLevel>(
    DEFAULT_HYDRATION_INPUT.activityLevel
  );
  const [healthMode, setHealthMode] = useState<HealthMode>(DEFAULT_HYDRATION_INPUT.healthMode);

  const [wetFoodGrams, setWetFoodGrams] = useState<number>(DEFAULT_HYDRATION_INPUT.wetFoodGrams);
  const [dryFoodGrams, setDryFoodGrams] = useState<number>(DEFAULT_HYDRATION_INPUT.dryFoodGrams);
  const [brothTopperMl, setBrothTopperMl] = useState<number>(DEFAULT_HYDRATION_INPUT.brothTopperMl);
  const [ambientTempC, setAmbientTempC] = useState<number>(DEFAULT_HYDRATION_INPUT.ambientTempC);
  const [tempUnit, setTempUnit] = useState<TempUnit>('C');
  const [environment, setEnvironment] = useState<EnvironmentAuditState>(DEFAULT_ENVIRONMENT_AUDIT);

  const result = useMemo(
    () =>
      calculateHydration({
        weightKg,
        lifeStage,
        wetFoodGrams,
        dryFoodGrams,
        brothTopperMl,
        ambientTempC,
        activityLevel,
        healthMode,
        environment,
      }),
    [
      weightKg,
      lifeStage,
      wetFoodGrams,
      dryFoodGrams,
      brothTopperMl,
      ambientTempC,
      activityLevel,
      healthMode,
      environment,
    ]
  );

  const activePresetId = useMemo(() => {
    const match = SIMPLE_DIETS.find(
      (p) => p.wetFoodGrams === wetFoodGrams && p.dryFoodGrams === dryFoodGrams
    );
    return match?.id ?? null;
  }, [wetFoodGrams, dryFoodGrams]);

  const actionableFixes = useMemo(() => getActionableEnvironmentFixes(environment), [environment]);
  const riskMeta = RISK_META[result.hydrationDeficitRisk];

  const handleToggleEnv = (key: EnvironmentAuditKey) => {
    setEnvironment((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleReset = () => {
    setWeightKg(DEFAULT_HYDRATION_INPUT.weightKg);
    setLifeStage(DEFAULT_HYDRATION_INPUT.lifeStage);
    setActivityLevel(DEFAULT_HYDRATION_INPUT.activityLevel);
    setHealthMode(DEFAULT_HYDRATION_INPUT.healthMode);
    setWetFoodGrams(DEFAULT_HYDRATION_INPUT.wetFoodGrams);
    setDryFoodGrams(DEFAULT_HYDRATION_INPUT.dryFoodGrams);
    setBrothTopperMl(DEFAULT_HYDRATION_INPUT.brothTopperMl);
    setAmbientTempC(DEFAULT_HYDRATION_INPUT.ambientTempC);
    setEnvironment(DEFAULT_ENVIRONMENT_AUDIT);
  };

  const displayWeight = weightUnit === 'kg' ? weightKg : kgToLbs(weightKg);
  const minWeight = weightUnit === 'kg' ? MIN_WEIGHT_KG : kgToLbs(MIN_WEIGHT_KG);
  const maxWeight = weightUnit === 'kg' ? MAX_WEIGHT_KG : kgToLbs(MAX_WEIGHT_KG);
  const displayTemp = tempUnit === 'C' ? ambientTempC : celsiusToFahrenheit(ambientTempC);
  const minTemp = tempUnit === 'C' ? MIN_TEMP_C : celsiusToFahrenheit(MIN_TEMP_C);
  const maxTemp = tempUnit === 'C' ? MAX_TEMP_C : celsiusToFahrenheit(MAX_TEMP_C);

  const fillPct = Math.min(100, Math.max(4, result.dietaryCoveragePct));

  return (
    <section aria-label="Daily Cat Water Guide" className="space-y-6">
      {/* Compact Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-[28px] font-bold text-[var(--ink)] leading-tight">
            Daily Water Guide
          </h1>
          <p className="text-sm text-[var(--ink-secondary)]">
            See how much water your cat gets from food — and how much they still need from the bowl.
          </p>
        </div>

        <button
          type="button"
          onClick={handleReset}
          className="self-start sm:self-auto inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3.5 py-1.5 text-xs font-semibold text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)] cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Reset</span>
        </button>
      </div>

      {/* Main Split: Simple Inputs (Left) + Crisp Hydration Meter (Right) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        {/* Left: Weight + 3-Tap Diet Picker + Clean Sliders */}
        <div className="atlas-card rounded-2xl p-5 sm:p-6 lg:col-span-6 space-y-6">
          {/* 1. Usual Diet Quick Picker */}
          <div className="space-y-2.5">
            <div className="text-sm font-bold text-[var(--ink)]">1. Usual diet</div>
            <div className="grid grid-cols-3 gap-2">
              {SIMPLE_DIETS.map((preset) => {
                const active = activePresetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setWetFoodGrams(preset.wetFoodGrams);
                      setDryFoodGrams(preset.dryFoodGrams);
                      setBrothTopperMl(preset.brothTopperMl);
                      setHealthMode(preset.healthMode);
                    }}
                    className={`rounded-xl border p-3 text-left transition-colors cursor-pointer ${
                      active
                        ? 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)]'
                        : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-subtle)]/70'
                    }`}
                  >
                    <div className="text-xs sm:text-sm font-semibold leading-tight">
                      {preset.label}
                    </div>
                    <div
                      className={`mt-1 text-[11px] leading-snug ${
                        active ? 'opacity-80' : 'text-[var(--ink-muted)]'
                      }`}
                    >
                      {preset.detail}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* 2. Core Sliders */}
          <div className="space-y-5 border-t border-[var(--border)] pt-5">
            {/* Weight */}
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor={`weight-${uid}`} className="text-sm font-semibold text-[var(--ink)]">
                  Cat&apos;s weight
                </label>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold tabular-nums text-[var(--ink)]">
                    {displayWeight} {weightUnit}
                  </span>
                  <div className="inline-flex rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] p-0.5">
                    {(['kg', 'lbs'] as WeightUnit[]).map((u) => (
                      <button
                        key={u}
                        type="button"
                        onClick={() => setWeightUnit(u)}
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold cursor-pointer ${
                          weightUnit === u
                            ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                            : 'text-[var(--ink-muted)]'
                        }`}
                      >
                        {u}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              <input
                id={`weight-${uid}`}
                type="range"
                min={minWeight}
                max={maxWeight}
                step={weightUnit === 'kg' ? 0.1 : 0.2}
                value={displayWeight}
                onChange={(e) => {
                  const v = Number(e.target.value);
                  setWeightKg(weightUnit === 'kg' ? v : lbsToKg(v));
                }}
                className="atlas-range"
              />
            </div>

            {/* Wet Food */}
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor={`wet-${uid}`} className="text-sm font-semibold text-[var(--ink)]">
                  Wet food per day
                </label>
                <span className="text-sm font-bold tabular-nums text-[var(--ink)]">
                  {wetFoodGrams} g{' '}
                  <span className="text-xs font-normal text-[var(--ink-muted)]">
                    (~{Math.round((wetFoodGrams / 85) * 10) / 10} pouches)
                  </span>
                </span>
              </div>
              <input
                id={`wet-${uid}`}
                type="range"
                min={0}
                max={340}
                step={10}
                value={wetFoodGrams}
                onChange={(e) => setWetFoodGrams(Number(e.target.value))}
                className="atlas-range"
              />
            </div>

            {/* Dry Food */}
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor={`dry-${uid}`} className="text-sm font-semibold text-[var(--ink)]">
                  Dry kibble per day
                </label>
                <span className="text-sm font-bold tabular-nums text-[var(--ink)]">
                  {dryFoodGrams} g
                </span>
              </div>
              <input
                id={`dry-${uid}`}
                type="range"
                min={0}
                max={140}
                step={5}
                value={dryFoodGrams}
                onChange={(e) => setDryFoodGrams(Number(e.target.value))}
                className="atlas-range"
              />
            </div>
          </div>

          {/* Optional Extra Details tucked in native <details> */}
          <details className="group border-t border-[var(--border)] pt-3.5">
            <summary className="atlas-summary flex items-center justify-between text-xs font-semibold text-[var(--ink-secondary)] hover:text-[var(--ink)] cursor-pointer">
              <span>Fine-tune (age, water splash, kidney/urinary goal, room temp)</span>
              <ChevronDown
                className="h-4 w-4 text-[var(--ink-muted)] transition-transform duration-200 group-open:rotate-180"
                aria-hidden="true"
              />
            </summary>

            <div className="mt-4 space-y-4">
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <label htmlFor={`broth-${uid}`} className="font-semibold text-[var(--ink)]">
                    Water or plain broth mixed into meals
                  </label>
                  <span className="font-semibold tabular-nums text-[var(--ink)]">
                    {brothTopperMl} ml
                  </span>
                </div>
                <input
                  id={`broth-${uid}`}
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={brothTopperMl}
                  onChange={(e) => setBrothTopperMl(Number(e.target.value))}
                  className="atlas-range"
                />
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-semibold text-[var(--ink)]">Age / Stage</div>
                <div className="grid grid-cols-2 gap-1.5">
                  {LIFE_STAGE_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setLifeStage(opt.value)}
                      className={`rounded-xl border px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                        lifeStage === opt.value
                          ? 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)] font-semibold'
                          : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] hover:text-[var(--ink)]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-semibold text-[var(--ink)]">Health goal</div>
                <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                  {HEALTH_MODE_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setHealthMode(opt.value)}
                      className={`rounded-xl border px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                        healthMode === opt.value
                          ? 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)] font-semibold'
                          : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] hover:text-[var(--ink)]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <div className="text-xs font-semibold text-[var(--ink)]">Activity</div>
                  <div className="flex gap-1">
                    {ACTIVITY_OPTIONS.map((opt) => (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setActivityLevel(opt.value)}
                        className={`flex-1 rounded-xl border px-2 py-1.5 text-[11px] transition-colors cursor-pointer ${
                          activityLevel === opt.value
                            ? 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)] font-semibold'
                            : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)]'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <label htmlFor={`temp-${uid}`} className="font-semibold text-[var(--ink)]">
                      Room temp
                    </label>
                    <button
                      type="button"
                      onClick={() => setTempUnit((u) => (u === 'C' ? 'F' : 'C'))}
                      className="font-semibold tabular-nums underline decoration-[var(--border-strong)] cursor-pointer"
                    >
                      {displayTemp}°{tempUnit}
                    </button>
                  </div>
                  <input
                    id={`temp-${uid}`}
                    type="range"
                    min={minTemp}
                    max={maxTemp}
                    step={1}
                    value={displayTemp}
                    onChange={(e) => {
                      const v = Number(e.target.value);
                      setAmbientTempC(tempUnit === 'C' ? v : fahrenheitToCelsius(v));
                    }}
                    className="atlas-range"
                  />
                </div>
              </div>
            </div>
          </details>
        </div>

        {/* Right: Clean Modern Hydration Meter & Plain-English Answer */}
        <div className="atlas-card rounded-2xl p-5 sm:p-6 lg:col-span-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className={`rounded-full px-3 py-1 text-xs font-semibold ${riskMeta.badgeClass}`}>
              {riskMeta.badge}
            </span>
            <span className="text-xs font-semibold tabular-nums text-[var(--ink-muted)]">
              Daily goal: {result.totalTargetMl} ml
            </span>
          </div>

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-12 items-center">
            {/* Minimalist Architectural Water Vessel */}
            <div className="sm:col-span-5 flex flex-col items-center">
              <div
                role="img"
                aria-label={`Food covers ${result.dietaryCoveragePct}% of daily water needs`}
                className="relative h-44 w-36 overflow-hidden rounded-b-[2.25rem] rounded-t-2xl border-2 border-[var(--border-strong)] bg-[var(--surface-subtle)]/50"
              >
                {/* Target Goal Dashed Line near top */}
                <div
                  className="pointer-events-none absolute inset-x-0 top-3 z-10 flex items-center justify-center border-t border-dashed border-[var(--ink-muted)]/40"
                  aria-hidden="true"
                >
                  <span className="bg-[var(--surface)]/85 px-1.5 -mt-2 text-[10px] font-semibold text-[var(--ink-muted)] tabular-nums">
                    Goal {result.totalTargetMl} ml
                  </span>
                </div>

                {/* Smoothly Rising Water Fill */}
                <div
                  className="absolute inset-x-0 bottom-0 bg-[#3B9EC4]/25 transition-all duration-300 ease-out"
                  style={{ height: `${fillPct}%` }}
                >
                  <div className="h-1.5 w-full bg-[#3B9EC4]/65" />
                </div>

                {/* Centered Clean Percentage Readout (frosted backing prevents waterline overlap) */}
                <div className="relative z-10 flex h-full items-center justify-center px-2 pt-3 text-center">
                  <div className="flex flex-col items-center rounded-xl bg-[var(--surface)]/92 px-3 py-1.5 shadow-xs backdrop-blur-xs">
                    <span className="font-[family-name:var(--font-display)] text-2xl sm:text-[26px] font-bold tabular-nums text-[var(--ink)] leading-none">
                      {result.dietaryCoveragePct}%
                    </span>
                    <span className="mt-0.5 text-[11px] font-medium text-[var(--ink-secondary)]">
                      from food
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Clear Numbers */}
            <div className="sm:col-span-7 space-y-3.5">
              <div>
                <div className="text-xs font-medium text-[var(--ink-muted)]">
                  Still needed from the water bowl
                </div>
                <div className="font-[family-name:var(--font-display)] text-4xl font-bold tabular-nums text-[var(--ink)] leading-tight mt-0.5">
                  {result.remainingBowlTargetMl} ml
                </div>
                <div className="text-xs text-[var(--ink-secondary)] mt-1 tabular-nums">
                  About {result.practicalConversions.tablespoons} tablespoons (
                  {result.practicalConversions.fountainVisits} bowl visits)
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)]/70 p-3 text-xs">
                <div>
                  <div className="text-[var(--ink-muted)]">From food</div>
                  <div className="font-bold tabular-nums text-[var(--ink)] mt-0.5">
                    {result.dietaryWaterMl} ml
                  </div>
                </div>
                <div>
                  <div className="text-[var(--ink-muted)]">Daily target</div>
                  <div className="font-bold tabular-nums text-[var(--ink)] mt-0.5">
                    {result.totalTargetMl} ml
                  </div>
                </div>
              </div>

              <p className="text-xs leading-relaxed text-[var(--ink-secondary)]">
                {riskMeta.summary}
              </p>
            </div>
          </div>

          {/* 1-Tap Practical Insight when bowl gap is high */}
          {result.remainingBowlTargetMl >= 70 && (
            <div className="flex flex-col gap-2.5 rounded-xl border border-[var(--sky-border)] bg-[var(--sky-soft)] p-3.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-2 text-xs text-[var(--ink)]">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-[var(--sky)]" aria-hidden="true" />
                <span>
                  Adding <strong>1 small wet pouch (85 g)</strong> gives ~66 ml of effortless water.
                </span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setWetFoodGrams((g) => Math.min(340, g + 85));
                  setDryFoodGrams((g) => Math.max(0, g - 20));
                }}
                className="shrink-0 rounded-full bg-[var(--ink)] px-3.5 py-1.5 text-xs font-semibold text-[var(--surface)] hover:opacity-90 cursor-pointer"
              >
                Try +1 wet pouch
              </button>
            </div>
          )}

          {onInspectUrinary && (
            <button
              type="button"
              onClick={onInspectUrinary}
              className="inline-flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)]/70 px-4 py-2 text-xs font-semibold text-[var(--ink)] hover:bg-[var(--surface-hover)] cursor-pointer"
            >
              <span>See how kidneys &amp; bladder work on the Body Map</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Compact Home Water Setup Checklist */}
      <div className="atlas-card rounded-2xl p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Droplets className="h-4 w-4 text-[var(--sky)]" aria-hidden="true" />
            <h2 className="text-base font-bold text-[var(--ink)]">
              Easy ways to help your cat drink more
            </h2>
          </div>
          <span className="rounded-full bg-[var(--surface-subtle)] px-3 py-1 text-xs font-semibold tabular-nums text-[var(--ink)]">
            Home setup: {result.environmentScore}/100
          </span>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {ENVIRONMENT_AUDIT_ITEMS.map((item) => {
            const checked = environment[item.key];
            return (
              <button
                key={item.key}
                type="button"
                role="checkbox"
                aria-checked={checked}
                onClick={() => handleToggleEnv(item.key)}
                className={`flex items-start gap-2.5 rounded-xl border p-3 text-left transition-colors cursor-pointer ${
                  checked
                    ? 'border-[var(--sage-border)] bg-[var(--sage-soft)]'
                    : 'border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-subtle)]/60'
                }`}
              >
                <span
                  className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                    checked
                      ? 'border-[var(--sage)] bg-[var(--sage)] text-white'
                      : 'border-[var(--border-strong)] bg-[var(--surface)]'
                  }`}
                  aria-hidden="true"
                >
                  {checked && <Check className="h-3 w-3 stroke-[3]" />}
                </span>
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-[var(--ink)] leading-snug">
                    {item.label}
                  </div>
                  <p className="mt-0.5 text-[11px] leading-snug text-[var(--ink-muted)]">
                    {item.whyItMatters}
                  </p>
                </div>
              </button>
            );
          })}
        </div>

        {actionableFixes.length > 0 && (
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] px-4 py-3 text-xs text-[var(--ink-secondary)]">
            <strong className="text-[var(--ink)]">Easiest next win: </strong>
            {actionableFixes[0].actionableFix}
          </div>
        )}
      </div>

      {/* Collapsible Why Cats Barely Drink Info */}
      <details className="atlas-card group overflow-hidden rounded-2xl">
        <summary className="atlas-summary flex min-h-[50px] items-center justify-between gap-2 px-5 py-3.5 text-sm font-semibold text-[var(--ink)] hover:bg-[var(--surface-subtle)]/60 cursor-pointer">
          <span className="inline-flex items-center gap-2">
            <Info className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
            Why cats barely drink from bowls
          </span>
          <ChevronDown
            className="h-4 w-4 text-[var(--ink-muted)] transition-transform duration-200 group-open:rotate-180"
            aria-hidden="true"
          />
        </summary>

        <div className="grid grid-cols-1 gap-3 border-t border-[var(--border)] p-4 sm:p-5 md:grid-cols-3">
          {HYDRATION_EDUCATION_CARDS.map((card) => (
            <div
              key={card.id}
              className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)]/50 p-4 space-y-2"
            >
              <span className="inline-block text-[11px] font-semibold uppercase tracking-wider text-[var(--accent)]">
                {card.tag}
              </span>
              <h3 className="text-sm font-bold text-[var(--ink)]">{card.title}</h3>
              <p className="text-xs leading-relaxed text-[var(--ink-secondary)]">{card.summary}</p>
              <p className="border-t border-[var(--border)] pt-2 text-xs leading-relaxed text-[var(--ink)]">
                <strong>Tip: </strong>
                {card.practicalTakeaway}
              </p>
            </div>
          ))}
        </div>
      </details>
    </section>
  );
}
