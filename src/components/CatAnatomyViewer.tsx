'use client';

import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  Play,
  Square,
  Volume2,
} from 'lucide-react';
import type {
  AnatomyLayer,
  CatAnatomyViewerProps,
  CatBioSoundId,
  CatSex,
  OrganId,
} from '@/types/feline';
import {
  ANATOMY_DATA,
  ANATOMY_LAYERS,
  BIO_SOUNDS,
  BIO_SOUND_BY_ID,
  ORGAN_LIST,
} from '@/data/anatomyData';
import { CatBioAudioEngine } from '@/lib/catAudio';

export function CatAnatomyViewer({
  selectedOrgan,
  onSelectOrgan,
  onOpenIllnessesForOrgan,
  catSex,
  onChangeSex,
}: CatAnatomyViewerProps) {
  const [layer, setLayer] = useState<AnatomyLayer>('inside');
  const [hoveredOrgan, setHoveredOrgan] = useState<OrganId | null>(null);
  const [activeSound, setActiveSound] = useState<CatBioSoundId | null>(null);
  const [audioError, setAudioError] = useState<string | null>(null);

  const audioEngineRef = useRef<CatBioAudioEngine | null>(null);
  const inspectorHeadingId = useId();

  useEffect(() => {
    audioEngineRef.current = new CatBioAudioEngine();
    return () => {
      audioEngineRef.current?.dispose();
      audioEngineRef.current = null;
    };
  }, []);

  const handleToggleSound = useCallback(
    async (soundId: CatBioSoundId) => {
      const engine = audioEngineRef.current;
      if (!engine) return;
      setAudioError(null);

      if (activeSound === soundId) {
        engine.stop();
        setActiveSound(null);
        return;
      }

      try {
        await engine.start(soundId, { heartRateBpm: 160 });
        setActiveSound(soundId);
      } catch {
        setAudioError('Tap again to allow audio playback in your browser.');
      }
    },
    [activeSound]
  );

  const handleStopSound = useCallback(() => {
    audioEngineRef.current?.stop();
    setActiveSound(null);
  }, []);

  const activeOrgan = ANATOMY_DATA[selectedOrgan];
  const activeSoundMeta = activeSound ? BIO_SOUND_BY_ID[activeSound] : null;
  const sexNote = activeOrgan.sexSpecificNote?.[catSex];

  return (
    <section aria-label="Interactive Cat Body Map" className="space-y-6">
      {/* Compact Page Intro */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-[28px] font-bold text-[var(--ink)] leading-tight">
            Cat Body Map
          </h1>
          <p className="text-sm text-[var(--ink-secondary)]">
            Tap any dot on the cat to see what&apos;s normal at home and when to call a vet.
          </p>
        </div>

        {/* Minimal Layer + Sex Switcher */}
        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex items-center rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] p-0.5"
            role="group"
            aria-label="Cat view layer"
          >
            {ANATOMY_LAYERS.map((item) => {
              const active = layer === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setLayer(item.id)}
                  className={`min-h-[34px] rounded-full px-3.5 py-1 text-xs font-semibold transition-all cursor-pointer ${
                    active
                      ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                      : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </div>

          <div
            className="inline-flex items-center rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] p-0.5"
            role="group"
            aria-label="Cat sex"
          >
            {(['male', 'female'] as CatSex[]).map((sexOpt) => {
              const active = catSex === sexOpt;
              return (
                <button
                  key={sexOpt}
                  type="button"
                  aria-pressed={active}
                  onClick={() => onChangeSex(sexOpt)}
                  className={`min-h-[34px] rounded-full px-3 py-1 text-xs font-semibold capitalize transition-all cursor-pointer ${
                    active
                      ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                      : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                  }`}
                >
                  {sexOpt}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Main Two-Column Stage + Focused Guide */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        {/* Left: Pixel-Aligned Editorial Cat Illustration & Interactive Pins */}
        <div className="atlas-card overflow-hidden rounded-2xl lg:col-span-7">
          {/* Pure studio-white mat keeps editorial illustrations seamless in both light & dark modes */}
          <div className="relative aspect-[3/2] w-full bg-white select-none overflow-hidden">
            {/* Outside coat layer */}
            <img
              src="/images/cat-body-outside.webp"
              alt="Standing British Shorthair cat side profile"
              width={1248}
              height={832}
              className={`absolute inset-0 h-full w-full object-contain transition-opacity duration-300 ${
                layer === 'outside' ? 'opacity-100' : 'opacity-0'
              }`}
            />

            {/* Inside organs cutaway layer (LCP hero image on initial load) */}
            <img
              src="/images/cat-body-inside.webp"
              alt="Anatomical cutaway of a cat showing brain, mouth, heart and lungs, stomach and gut, kidneys and bladder, and spine"
              width={1248}
              height={832}
              fetchPriority="high"
              className={`absolute inset-0 h-full w-full object-contain transition-opacity duration-300 ${
                layer === 'inside' ? 'opacity-100' : 'opacity-0'
              }`}
            />

            {/* 6 Calibrated Interactive Hotspot Pins */}
            {ORGAN_LIST.map((organ) => {
              const isSelected = selectedOrgan === organ.id;
              const isHovered = hoveredOrgan === organ.id;
              const showLabel = isSelected || isHovered;
              const labelPosClass =
                organ.hotspot.labelSide === 'top'
                  ? 'bottom-full left-1/2 -translate-x-1/2 mb-2'
                  : organ.hotspot.labelSide === 'bottom'
                    ? 'top-full left-1/2 -translate-x-1/2 mt-2'
                    : organ.hotspot.labelSide === 'left'
                      ? 'right-full top-1/2 -translate-y-1/2 mr-2'
                      : 'left-full top-1/2 -translate-y-1/2 ml-2';

              return (
                <button
                  key={organ.id}
                  type="button"
                  aria-label={`Inspect ${organ.label}`}
                  aria-pressed={isSelected}
                  onClick={() => onSelectOrgan(organ.id)}
                  onMouseEnter={() => setHoveredOrgan(organ.id)}
                  onMouseLeave={() => setHoveredOrgan((cur) => (cur === organ.id ? null : cur))}
                  onFocus={() => setHoveredOrgan(organ.id)}
                  onBlur={() => setHoveredOrgan((cur) => (cur === organ.id ? null : cur))}
                  style={{
                    left: `${organ.hotspot.xPct}%`,
                    top: `${organ.hotspot.yPct}%`,
                  }}
                  className={`group absolute -translate-x-1/2 -translate-y-1/2 flex h-11 w-11 items-center justify-center rounded-full focus-visible:outline-none cursor-pointer ${
                    showLabel ? 'z-30' : 'z-10'
                  }`}
                >
                  {isSelected && (
                    <span
                      className="pin-pulse-ring pointer-events-none absolute h-6 w-6 rounded-full"
                      style={{ backgroundColor: organ.colorHex }}
                      aria-hidden="true"
                    />
                  )}
                  <span
                    className={`relative flex items-center justify-center rounded-full border-2 border-white shadow-md transition-transform duration-150 group-focus-visible:ring-2 group-focus-visible:ring-[#C85A28] group-focus-visible:ring-offset-2 ${
                      isSelected
                        ? 'h-5 w-5 scale-110'
                        : 'h-4 w-4 opacity-90 group-hover:scale-115 group-hover:opacity-100'
                    }`}
                    style={{ backgroundColor: organ.colorHex }}
                    aria-hidden="true"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-white" />
                  </span>

                  {/* Crisp non-overlapping floating tag on active/hover */}
                  <span
                    className={`pointer-events-none absolute z-20 whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold shadow-sm transition-opacity duration-150 ${labelPosClass} ${
                      showLabel ? 'opacity-100' : 'opacity-0'
                    } ${
                      isSelected
                        ? 'bg-[#1C1917] text-white'
                        : 'border border-[#E7E1D8] bg-white/95 text-[#1C1917]'
                    }`}
                  >
                    {organ.shortLabel}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Quick-Tap Organ Bar (Consistent labels, zero redundancy) */}
          <div className="border-t border-[var(--border)] bg-[var(--surface-subtle)]/70 p-3">
            <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
              {ORGAN_LIST.map((organ) => {
                const active = selectedOrgan === organ.id;
                return (
                  <button
                    key={organ.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => onSelectOrgan(organ.id)}
                    className={`inline-flex min-h-[38px] items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                      active
                        ? 'bg-[var(--ink)] text-[var(--surface)] font-semibold shadow-xs'
                        : 'bg-[var(--surface)] text-[var(--ink-secondary)] border border-[var(--border)] hover:text-[var(--ink)] hover:border-[var(--border-strong)]'
                    }`}
                  >
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: organ.colorHex }}
                      aria-hidden="true"
                    />
                    <span className="truncate">{organ.shortLabel}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right: Calm, Scannable Organ Card */}
        <aside
          aria-labelledby={inspectorHeadingId}
          className="atlas-card rounded-2xl p-5 sm:p-6 lg:col-span-5 space-y-5"
        >
          {/* Header */}
          <div className="space-y-2 border-b border-[var(--border)] pb-4">
            <div className="flex items-center gap-2.5">
              <span
                className="h-3 w-3 shrink-0 rounded-full"
                style={{ backgroundColor: activeOrgan.colorHex }}
                aria-hidden="true"
              />
              <h2
                id={inspectorHeadingId}
                className="text-xl font-bold text-[var(--ink)]"
              >
                {activeOrgan.label}
              </h2>
            </div>
            <p className="text-sm leading-relaxed text-[var(--ink-secondary)]">
              {activeOrgan.plainEnglishFunction}
            </p>
          </div>

          {/* 1. Normal at home */}
          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--sage)]">
              Normal at home
            </h3>
            <ul className="space-y-1.5 text-[13px] leading-snug text-[var(--ink)]">
              {activeOrgan.normalAtHome.map((item) => (
                <li key={item} className="flex items-start gap-2.5">
                  <span
                    className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--sage)]"
                    aria-hidden="true"
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>

          {/* 2. Early warning signs */}
          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--amber)]">
              Watch for
            </h3>
            <ul className="space-y-1.5 text-[13px] leading-snug text-[var(--ink)]">
              {activeOrgan.earlyWarningSigns.map((sign) => (
                <li key={sign} className="flex items-start gap-2.5">
                  <span
                    className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--amber)]"
                    aria-hidden="true"
                  />
                  <span>{sign}</span>
                </li>
              ))}
            </ul>
          </div>

          {/* Optional Male/Female Note (shown ONLY where sex anatomy truly matters) */}
          {sexNote && (
            <div className="rounded-xl border border-[var(--amber-border)] bg-[var(--amber-soft)] p-3.5 text-xs leading-relaxed text-[var(--ink)]">
              <span className="font-semibold capitalize">{catSex} cat note: </span>
              {sexNote}
            </div>
          )}

          {/* 3. ER Red Flag */}
          <div className="rounded-xl border border-[var(--danger-border)] bg-[var(--danger-soft)] p-3.5 text-xs leading-relaxed text-[var(--ink)]">
            <div className="flex items-start gap-2.5">
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-[var(--danger)]"
                aria-hidden="true"
              />
              <div>
                <span className="font-semibold text-[var(--danger)]">Go to ER now: </span>
                {activeOrgan.emergencyRedFlag}
              </div>
            </div>
          </div>

          {/* Clear Next Step */}
          {onOpenIllnessesForOrgan && (
            <button
              type="button"
              onClick={() => onOpenIllnessesForOrgan(activeOrgan.id)}
              className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-[var(--ink)] px-4 py-2.5 text-sm font-semibold text-[var(--surface)] transition-opacity hover:opacity-90 cursor-pointer"
            >
              <span>Check {activeOrgan.shortLabel} symptoms</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </aside>
      </div>

      {/* Secondary Disclosure: Normal vs. Warning Cat Sounds */}
      <details className="atlas-card group overflow-hidden rounded-2xl">
        <summary className="atlas-summary flex min-h-[52px] items-center justify-between gap-3 px-5 py-3.5 cursor-pointer hover:bg-[var(--surface-subtle)]/60 transition-colors">
          <div className="flex items-center gap-2.5">
            <Volume2 className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
            <span className="text-sm font-semibold text-[var(--ink)]">
              Hear normal vs. warning cat sounds
            </span>
            <span className="hidden sm:inline text-xs text-[var(--ink-muted)]">
              Purr, calm breath, asthma wheeze, heartbeat
            </span>
          </div>
          <ChevronDown
            className="h-4 w-4 text-[var(--ink-muted)] transition-transform duration-200 group-open:rotate-180"
            aria-hidden="true"
          />
        </summary>

        <div className="border-t border-[var(--border)] p-4 sm:p-5 space-y-3">
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {BIO_SOUNDS.map((sound) => {
              const isPlaying = activeSound === sound.id;
              return (
                <button
                  key={sound.id}
                  type="button"
                  aria-pressed={isPlaying}
                  onClick={() => handleToggleSound(sound.id)}
                  className={`flex flex-col items-start justify-between gap-2 rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                    isPlaying
                      ? sound.isWarningCue
                        ? 'border-[var(--danger-border)] bg-[var(--danger-soft)] text-[var(--ink)]'
                        : 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)]'
                      : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink)] hover:bg-[var(--surface-subtle)]'
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span className="text-sm font-semibold">{sound.label}</span>
                    {isPlaying ? (
                      <Square className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    ) : (
                      <Play className="h-3.5 w-3.5 shrink-0 opacity-60" aria-hidden="true" />
                    )}
                  </div>
                  <span
                    className={`text-xs ${
                      isPlaying && !sound.isWarningCue
                        ? 'opacity-80'
                        : 'text-[var(--ink-muted)]'
                    }`}
                  >
                    {sound.cadenceSummary}
                  </span>
                </button>
              );
            })}
          </div>

          {activeSoundMeta && (
            <div className="flex flex-col gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs leading-relaxed text-[var(--ink-secondary)]">
                <strong className="text-[var(--ink)]">{activeSoundMeta.label}: </strong>
                {activeSoundMeta.plainMeaning}
              </p>
              <button
                type="button"
                onClick={handleStopSound}
                className="shrink-0 rounded-full border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-1.5 text-xs font-semibold text-[var(--ink)] hover:bg-[var(--surface-hover)] cursor-pointer"
              >
                Stop audio
              </button>
            </div>
          )}

          {audioError && <p className="text-xs text-[var(--danger)]">{audioError}</p>}
        </div>
      </details>
    </section>
  );
}
