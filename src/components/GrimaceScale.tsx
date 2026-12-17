'use client';

import React, { useMemo, useState } from 'react';
import { AlertTriangle, ArrowRight, CheckCircle2, Info, RotateCcw } from 'lucide-react';
import type { GrimaceScaleProps } from '@/types/feline';

type FaceCueKey = 'ears' | 'eyes' | 'muzzle' | 'whiskers' | 'head';
type PainScore = 0 | 1 | 2;

interface FaceCueOption {
  score: PainScore;
  title: string;
}

interface FaceCueConfig {
  key: FaceCueKey;
  label: string;
  tip: string;
  options: [FaceCueOption, FaceCueOption, FaceCueOption];
}

const PAIN_THRESHOLD = 4;

const REFERENCE_FACES: Array<{
  level: PainScore;
  badge: string;
  title: string;
  caption: string;
  image: string;
  alt: string;
}> = [
  {
    level: 0,
    badge: '0 · Relaxed',
    title: 'Comfortable',
    caption: 'Ears upright, wide eyes, soft round cheeks',
    image: '/images/cat-pain-0.webp',
    alt: 'Relaxed British Shorthair cat with upright ears, wide round amber eyes, and soft cheeks',
  },
  {
    level: 1,
    badge: '1 · Tension',
    title: 'Mild tension',
    caption: 'Ears angled out, eyelids half-closed',
    image: '/images/cat-pain-1.webp',
    alt: 'Mildly tense British Shorthair cat with ears angled outward and half-closed eyes',
  },
  {
    level: 2,
    badge: '2 · Pain',
    title: 'Clear pain',
    caption: 'Ears flat sideways, tightly squinted eyes',
    image: '/images/cat-pain-2.webp',
    alt: 'British Shorthair cat showing clear facial pain with flattened sideways ears and tightly squinted eyes',
  },
];

const FACE_CUES: FaceCueConfig[] = [
  {
    key: 'ears',
    label: '1. Ears',
    tip: 'Look while awake and calm',
    options: [
      { score: 0, title: 'Facing forward' },
      { score: 1, title: 'Angled out' },
      { score: 2, title: 'Flat sideways' },
    ],
  },
  {
    key: 'eyes',
    label: '2. Eyes',
    tip: 'Not sleepy or slow-blinking',
    options: [
      { score: 0, title: 'Wide & round' },
      { score: 1, title: 'Half-closed' },
      { score: 2, title: 'Tightly squinted' },
    ],
  },
  {
    key: 'muzzle',
    label: '3. Cheeks & Mouth',
    tip: 'Soft pads under the nose',
    options: [
      { score: 0, title: 'Soft & plump' },
      { score: 1, title: 'Slightly flat' },
      { score: 2, title: 'Tight & stretched' },
    ],
  },
  {
    key: 'whiskers',
    label: '4. Whiskers',
    tip: 'Loose curve vs. stiff',
    options: [
      { score: 0, title: 'Loose & curved' },
      { score: 1, title: 'Straighter' },
      { score: 2, title: 'Stiff & forward' },
    ],
  },
  {
    key: 'head',
    label: '5. Head Height',
    tip: 'Compared to shoulders',
    options: [
      { score: 0, title: 'Above shoulders' },
      { score: 1, title: 'Level with back' },
      { score: 2, title: 'Hanging low' },
    ],
  },
];

const DEFAULT_SCORES: Record<FaceCueKey, PainScore> = {
  ears: 0,
  eyes: 0,
  muzzle: 0,
  whiskers: 0,
  head: 0,
};

/**
 * Minimalist, immediately legible vector cue glyph so cat owners can match by sight without reading paragraphs.
 */
function CueGlyph({ cue, score }: { cue: FaceCueKey; score: PainScore }) {
  if (cue === 'ears') {
    return (
      <svg viewBox="0 0 44 26" fill="none" className="h-6 w-10 shrink-0" aria-hidden="true">
        {score === 0 && (
          <>
            <path d="M9 21L13 5L20 15" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M35 21L31 5L24 15" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M18 17.5Q22 15.5 26 17.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </>
        )}
        {score === 1 && (
          <>
            <path d="M9 21L6 8L18 15" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M35 21L38 8L26 15" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M17 17.5Q22 16 27 17.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </>
        )}
        {score === 2 && (
          <>
            <path d="M10 20L3 13L17 15" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M34 20L41 13L27 15" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M15 16H29" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </>
        )}
      </svg>
    );
  }

  if (cue === 'eyes') {
    return (
      <svg viewBox="0 0 44 26" fill="none" className="h-6 w-10 shrink-0" aria-hidden="true">
        {score === 0 && (
          <>
            <ellipse cx="14" cy="13" rx="5.5" ry="5.5" stroke="currentColor" strokeWidth="1.8" />
            <circle cx="14" cy="13" r="2" fill="currentColor" />
            <ellipse cx="30" cy="13" rx="5.5" ry="5.5" stroke="currentColor" strokeWidth="1.8" />
            <circle cx="30" cy="13" r="2" fill="currentColor" />
          </>
        )}
        {score === 1 && (
          <>
            <path d="M8.5 12.5H19.5C19 16.2 16.8 18 14 18C11.2 18 9 16.2 8.5 12.5Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
            <circle cx="14" cy="14.5" r="1.4" fill="currentColor" />
            <path d="M24.5 12.5H35.5C35 16.2 32.8 18 30 18C27.2 18 25 16.2 24.5 12.5Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
            <circle cx="30" cy="14.5" r="1.4" fill="currentColor" />
          </>
        )}
        {score === 2 && (
          <>
            <path d="M8.5 13.5Q14 15.5 19.5 13.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />
            <path d="M24.5 13.5Q30 15.5 35.5 13.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />
          </>
        )}
      </svg>
    );
  }

  if (cue === 'muzzle') {
    return (
      <svg viewBox="0 0 44 26" fill="none" className="h-6 w-10 shrink-0" aria-hidden="true">
        <path d="M20 9H24L22 11.5L20 9Z" fill="currentColor" />
        {score === 0 && (
          <path d="M13 15.5C13 19 19 19.5 22 15.5C25 19.5 31 19 31 15.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        )}
        {score === 1 && (
          <path d="M12 16C14.5 18 19 18 22 15.5C25 18 29.5 18 32 16" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        )}
        {score === 2 && (
          <path d="M10.5 16.5L22 15L33.5 16.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
        )}
      </svg>
    );
  }

  if (cue === 'whiskers') {
    return (
      <svg viewBox="0 0 44 26" fill="none" className="h-6 w-10 shrink-0" aria-hidden="true">
        <circle cx="22" cy="12" r="2" fill="currentColor" />
        {score === 0 && (
          <>
            <path d="M17 12Q11 12.5 7 16M17 15Q11.5 16.5 8 20" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
            <path d="M27 12Q33 12.5 37 16M27 15Q32.5 16.5 36 20" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </>
        )}
        {score === 1 && (
          <>
            <path d="M17 12.5L7 13.5M17 15.5L8 17" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
            <path d="M27 12.5L37 13.5M27 15.5L36 17" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </>
        )}
        {score === 2 && (
          <>
            <path d="M17 12.5L6.5 10M17 14.5L6.5 13" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            <path d="M27 12.5L37.5 10M27 14.5L37.5 13" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </>
        )}
      </svg>
    );
  }

  // Head height relative to dashed shoulder line
  return (
    <svg viewBox="0 0 44 26" fill="none" className="h-6 w-10 shrink-0" aria-hidden="true">
      <line x1="6" y1="15" x2="38" y2="15" stroke="currentColor" strokeWidth="1.3" strokeDasharray="3 3" opacity="0.55" />
      {score === 0 && <circle cx="22" cy="9" r="4.8" stroke="currentColor" strokeWidth="1.8" />}
      {score === 1 && <circle cx="22" cy="14.5" r="4.8" stroke="currentColor" strokeWidth="1.8" />}
      {score === 2 && <circle cx="22" cy="19.5" r="4.8" stroke="currentColor" strokeWidth="1.8" />}
    </svg>
  );
}

export function GrimaceScale({ onJumpToTriage }: GrimaceScaleProps) {
  const [scores, setScores] = useState<Record<FaceCueKey, PainScore>>(DEFAULT_SCORES);

  const totalScore = useMemo(
    () => scores.ears + scores.eyes + scores.muzzle + scores.whiskers + scores.head,
    [scores]
  );

  const needsVet = totalScore >= PAIN_THRESHOLD;
  const activeVisualLevel: PainScore = totalScore >= 4 ? 2 : totalScore >= 2 ? 1 : 0;
  const activeReference = REFERENCE_FACES[activeVisualLevel];

  const handleApplyPreset = (level: PainScore) => {
    setScores({
      ears: level,
      eyes: level,
      muzzle: level,
      whiskers: level,
      head: level,
    });
  };

  return (
    <section aria-label="Visual Cat Pain Check" className="space-y-6">
      {/* Compact Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-[28px] font-bold text-[var(--ink)] leading-tight">
            Face Pain Check
          </h1>
          <p className="text-sm text-[var(--ink-secondary)]">
            Cats hide pain in tiny facial changes. Match your awake cat across the 5 quick cues.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setScores(DEFAULT_SCORES)}
          className="self-start sm:self-auto inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3.5 py-1.5 text-xs font-semibold text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)] cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Reset</span>
        </button>
      </div>

      {/* Main Split: Visual Cat Portrait & Live Verdict (Left) + 5 Visual Tap Cues (Right) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        {/* Left: Editorial Illustrated Reference & Score Result */}
        <div className="lg:col-span-5 lg:sticky lg:top-[84px] space-y-4">
          <div className="atlas-card overflow-hidden rounded-2xl">
            {/* Primary Large Portrait matching current pain band */}
            <div className="bg-white p-5 pb-3 flex flex-col items-center">
              <div className="relative h-[220px] w-[220px] sm:h-[240px] sm:w-[240px]">
                {REFERENCE_FACES.map((face) => (
                  <img
                    key={face.level}
                    src={face.image}
                    alt={face.alt}
                    width={760}
                    height={760}
                    className={`absolute inset-0 h-full w-full object-contain transition-opacity duration-300 ${
                      activeVisualLevel === face.level ? 'opacity-100' : 'opacity-0'
                    }`}
                  />
                ))}
              </div>
              <p className="mt-1 text-center text-xs text-[#57534E]">
                Example look: <strong className="text-[#1C1917]">{activeReference.title}</strong> —{' '}
                {activeReference.caption}
              </p>
            </div>

            {/* 3 Clickable Visual Reference Thumbnails (Side-by-side comparison) */}
            <div className="grid grid-cols-3 gap-2 border-t border-[var(--border)] bg-[var(--surface-subtle)]/70 p-3">
              {REFERENCE_FACES.map((face) => {
                const isCurrent = activeVisualLevel === face.level;
                return (
                  <button
                    key={face.level}
                    type="button"
                    aria-pressed={isCurrent}
                    onClick={() => handleApplyPreset(face.level)}
                    className={`flex flex-col items-center gap-1 rounded-xl border p-2 text-center transition-all cursor-pointer ${
                      isCurrent
                        ? 'border-[var(--ink)] bg-[var(--surface)] shadow-xs'
                        : 'border-[var(--border)] bg-[var(--surface)]/70 opacity-75 hover:opacity-100'
                    }`}
                  >
                    <img
                      src={face.image}
                      alt=""
                      width={120}
                      height={120}
                      className="h-12 w-12 rounded-lg bg-white object-contain"
                    />
                    <span className="text-[11px] font-semibold text-[var(--ink)] leading-tight">
                      {face.title}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Clear Score Verdict Card */}
          <div
            className={`rounded-2xl border p-5 space-y-3 transition-colors ${
              needsVet
                ? 'border-[var(--danger-border)] bg-[var(--danger-soft)]'
                : totalScore >= 2
                  ? 'border-[var(--amber-border)] bg-[var(--amber-soft)]'
                  : 'border-[var(--sage-border)] bg-[var(--sage-soft)]'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {needsVet ? (
                  <AlertTriangle className="h-5 w-5 text-[var(--danger)] shrink-0" aria-hidden="true" />
                ) : (
                  <CheckCircle2
                    className={`h-5 w-5 shrink-0 ${
                      totalScore >= 2 ? 'text-[var(--amber)]' : 'text-[var(--sage)]'
                    }`}
                    aria-hidden="true"
                  />
                )}
                <span className="text-base font-bold text-[var(--ink)]">
                  {needsVet
                    ? 'Likely in pain — call your vet'
                    : totalScore >= 2
                      ? 'Mild tension — watch closely'
                      : 'Looks comfortable'}
                </span>
              </div>
              <span className="text-lg font-bold tabular-nums text-[var(--ink)]">
                {totalScore} / 10
              </span>
            </div>

            {/* Clean 10-step Visual Score Bar with Threshold Mark at 4 */}
            <div className="space-y-1">
              <div className="grid grid-cols-10 gap-1" aria-hidden="true">
                {Array.from({ length: 10 }, (_, i) => {
                  const filled = i < totalScore;
                  const tone =
                    totalScore >= 4
                      ? 'bg-[var(--danger)]'
                      : totalScore >= 2
                        ? 'bg-[var(--amber)]'
                        : 'bg-[var(--sage)]';
                  return (
                    <span
                      key={i}
                      className={`h-2 rounded-full transition-colors ${
                        filled ? tone : 'bg-black/10 dark:bg-white/10'
                      }`}
                    />
                  );
                })}
              </div>
              <div className="flex justify-between text-[11px] text-[var(--ink-muted)] tabular-nums">
                <span>0 Comfortable</span>
                <span>4+ Vet exam needed</span>
              </div>
            </div>

            <p className="text-xs leading-relaxed text-[var(--ink-secondary)]">
              {needsVet
                ? 'A score of 4 or higher on the vet-validated Feline Grimace Scale usually indicates pain that needs veterinary relief.'
                : 'A score under 4 suggests low facial pain right now. Re-check later if they hide, stop eating, or breathe fast.'}
            </p>

            {needsVet && onJumpToTriage && (
              <button
                type="button"
                onClick={onJumpToTriage}
                className="inline-flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-[var(--ink)] px-4 py-2 text-xs font-semibold text-[var(--surface)] hover:opacity-90 cursor-pointer"
              >
                <span>Check other symptoms</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>

        {/* Right: 5 Effortless Visual Tap Rows */}
        <div className="lg:col-span-7 space-y-2.5">
          {FACE_CUES.map((cue) => (
            <div key={cue.key} className="atlas-card rounded-2xl px-4 py-3 space-y-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-[13px] font-bold text-[var(--ink)]">{cue.label}</h2>
                <span className="text-[11px] text-[var(--ink-muted)]">{cue.tip}</span>
              </div>

              <div className="grid grid-cols-3 gap-2">
                {cue.options.map((opt) => {
                  const active = scores[cue.key] === opt.score;
                  return (
                    <button
                      key={opt.score}
                      type="button"
                      aria-pressed={active}
                      onClick={() =>
                        setScores((prev) => ({
                          ...prev,
                          [cue.key]: opt.score,
                        }))
                      }
                      className={`flex flex-col items-center gap-1 rounded-xl border px-2 py-2 text-center transition-colors cursor-pointer ${
                        active
                          ? 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)]'
                          : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-subtle)]/70'
                      }`}
                    >
                      <CueGlyph cue={cue.key} score={opt.score} />
                      <span className="text-xs font-semibold leading-tight">{opt.title}</span>
                      <span
                        className={`text-[10px] tabular-nums ${
                          active ? 'opacity-75' : 'text-[var(--ink-muted)]'
                        }`}
                      >
                        +{opt.score}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}

          <div className="flex items-start gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)]/70 px-4 py-3 text-xs text-[var(--ink-secondary)]">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>
              Check only while your cat is awake — sleeping, grooming, or purring naturally changes
              ear and eye posture.
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
