'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Play,
  RotateCcw,
  Sparkles,
  Square,
  Volume2,
} from 'lucide-react';
import type { CatBioSoundId, CatEntity, DecodeSubMode } from '@/types/feline';
import {
  BIO_SOUNDS,
  EAR_OPTIONS,
  EYE_OPTIONS,
  MOOD_SPRITES,
  QUICK_MOOD_PRESETS,
  TAIL_OPTIONS,
  translateCatBodyLanguage,
  type EarPoseId,
  type EyePoseId,
  type TailPoseId,
} from '@/data/decodeData';
import { CatBioAudioEngine } from '@/lib/catAudio';
import { cozySfx } from '@/lib/cozyAudio';

interface DecodeCatLabProps {
  cat: CatEntity;
  subMode: DecodeSubMode;
  onChangeSubMode: (mode: DecodeSubMode) => void;
  onOpenCheckup: () => void;
}

type FaceCueKey = 'ears' | 'eyes' | 'muzzle' | 'whiskers' | 'head';
type PainScore = 0 | 1 | 2;

const PAIN_CUES: Array<{
  key: FaceCueKey;
  label: string;
  tip: string;
  options: [
    { score: 0; title: string },
    { score: 1; title: string },
    { score: 2; title: string },
  ];
}> = [
  {
    key: 'ears',
    label: '1. Ears',
    tip: 'Awake & calm',
    options: [
      { score: 0, title: 'Forward' },
      { score: 1, title: 'Angled out' },
      { score: 2, title: 'Flat sideways' },
    ],
  },
  {
    key: 'eyes',
    label: '2. Eyes',
    tip: 'Not sleepy',
    options: [
      { score: 0, title: 'Wide round' },
      { score: 1, title: 'Half-closed' },
      { score: 2, title: 'Squinted' },
    ],
  },
  {
    key: 'muzzle',
    label: '3. Cheeks',
    tip: 'Under nose',
    options: [
      { score: 0, title: 'Soft plump' },
      { score: 1, title: 'Slightly flat' },
      { score: 2, title: 'Tight & flat' },
    ],
  },
  {
    key: 'whiskers',
    label: '4. Whiskers',
    tip: 'Loose vs stiff',
    options: [
      { score: 0, title: 'Loose curve' },
      { score: 1, title: 'Straighter' },
      { score: 2, title: 'Stiff forward' },
    ],
  },
  {
    key: 'head',
    label: '5. Head Height',
    tip: 'Vs shoulders',
    options: [
      { score: 0, title: 'Held high' },
      { score: 1, title: 'Level' },
      { score: 2, title: 'Hanging low' },
    ],
  },
];

const DEFAULT_PAIN_SCORES: Record<FaceCueKey, PainScore> = {
  ears: 0,
  eyes: 0,
  muzzle: 0,
  whiskers: 0,
  head: 0,
};

function PixelCueIcon({ cue, score }: { cue: FaceCueKey; score: PainScore }) {
  if (cue === 'ears') {
    return (
      <svg viewBox="0 0 40 24" fill="none" className="h-5 w-8 shrink-0" aria-hidden="true">
        {score === 0 && (
          <path d="M8 19L12 5L18 14M32 19L28 5L22 14M17 16H23" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        )}
        {score === 1 && (
          <path d="M8 19L5 8L16 14M32 19L35 8L24 14M16 16H24" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        )}
        {score === 2 && (
          <path d="M9 18L3 12L16 14M31 18L37 12L24 14M15 15H25" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        )}
      </svg>
    );
  }
  if (cue === 'eyes') {
    return (
      <svg viewBox="0 0 40 24" fill="none" className="h-5 w-8 shrink-0" aria-hidden="true">
        {score === 0 && (
          <>
            <circle cx="13" cy="12" r="4.8" stroke="currentColor" strokeWidth="2" />
            <circle cx="13" cy="12" r="1.8" fill="currentColor" />
            <circle cx="27" cy="12" r="4.8" stroke="currentColor" strokeWidth="2" />
            <circle cx="27" cy="12" r="1.8" fill="currentColor" />
          </>
        )}
        {score === 1 && (
          <>
            <path d="M8 11H18C17.5 14.8 15.5 16.5 13 16.5C10.5 16.5 8.5 14.8 8 11Z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
            <path d="M22 11H32C31.5 14.8 29.5 16.5 27 16.5C24.5 16.5 22.5 14.8 22 11Z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
          </>
        )}
        {score === 2 && (
          <>
            <path d="M8 12.5Q13 14.5 18 12.5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
            <path d="M22 12.5Q27 14.5 32 12.5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
          </>
        )}
      </svg>
    );
  }
  if (cue === 'muzzle') {
    return (
      <svg viewBox="0 0 40 24" fill="none" className="h-5 w-8 shrink-0" aria-hidden="true">
        <path d="M18 8H22L20 10.5L18 8Z" fill="currentColor" />
        {score === 0 && <path d="M12 14.5C12 18 17.5 18 20 14.5C22.5 18 28 18 28 14.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />}
        {score === 1 && <path d="M11 15C13.5 16.8 17.5 16.8 20 14.5C22.5 16.8 26.5 16.8 29 15" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />}
        {score === 2 && <path d="M10 15.5L20 14L30 15.5" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />}
      </svg>
    );
  }
  if (cue === 'whiskers') {
    return (
      <svg viewBox="0 0 40 24" fill="none" className="h-5 w-8 shrink-0" aria-hidden="true">
        <circle cx="20" cy="11" r="2" fill="currentColor" />
        {score === 0 && (
          <path d="M15 11Q10 12 6 15.5M15 14Q10.5 15.5 7 18.5M25 11Q30 12 34 15.5M25 14Q29.5 15.5 33 18.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        )}
        {score === 1 && (
          <path d="M15 11.5L6 12.5M15 14.5L7 16M25 11.5L34 12.5M25 14.5L33 16" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        )}
        {score === 2 && (
          <path d="M15 11.5L5.5 9M15 13.5L5.5 12M25 11.5L34.5 9M25 13.5L34.5 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        )}
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 40 24" fill="none" className="h-5 w-8 shrink-0" aria-hidden="true">
      <line x1="5" y1="13" x2="35" y2="13" stroke="currentColor" strokeWidth="1.5" strokeDasharray="3 3" opacity="0.6" />
      {score === 0 && <circle cx="20" cy="7.5" r="4.2" stroke="currentColor" strokeWidth="2" />}
      {score === 1 && <circle cx="20" cy="13" r="4.2" stroke="currentColor" strokeWidth="2" />}
      {score === 2 && <circle cx="20" cy="18" r="4.2" stroke="currentColor" strokeWidth="2" />}
    </svg>
  );
}

const TONE_BADGE: Record<'sage' | 'sky' | 'amber' | 'danger', string> = {
  sage: 'bg-[var(--matcha)] text-white border-[var(--cocoa)]',
  sky: 'bg-[var(--sky)] text-white border-[var(--cocoa)]',
  amber: 'bg-[var(--yuzu)] text-white border-[var(--cocoa)]',
  danger: 'bg-[var(--vermilion)] text-white border-[var(--cocoa)]',
};

export function DecodeCatLab({
  cat,
  subMode,
  onChangeSubMode,
  onOpenCheckup,
}: DecodeCatLabProps) {
  const [tail, setTail] = useState<TailPoseId>('question');
  const [ears, setEars] = useState<EarPoseId>('forward');
  const [eyes, setEyes] = useState<EyePoseId>('slow_blink');
  const [activeSound, setActiveSound] = useState<CatBioSoundId | null>(null);
  const [painScores, setPainScores] = useState<Record<FaceCueKey, PainScore>>(DEFAULT_PAIN_SCORES);

  const audioRef = useRef<CatBioAudioEngine | null>(null);

  useEffect(() => {
    audioRef.current = new CatBioAudioEngine();
    return () => {
      audioRef.current?.dispose();
      audioRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (subMode !== 'mood') {
      audioRef.current?.stop();
      setActiveSound(null);
    }
  }, [subMode]);

  const handleToggleBioSound = useCallback(
    async (soundId: CatBioSoundId) => {
      const engine = audioRef.current;
      if (!engine) return;
      if (activeSound === soundId) {
        engine.stop();
        setActiveSound(null);
        return;
      }
      try {
        await engine.start(soundId, { heartRateBpm: 160 });
        setActiveSound(soundId);
      } catch {
        // Ignore browser autoplay block
      }
    },
    [activeSound]
  );

  const moodResult = useMemo(
    () => translateCatBodyLanguage(tail, ears, eyes, cat.name),
    [tail, ears, eyes, cat.name]
  );

  const painTotal = useMemo(
    () =>
      painScores.ears +
      painScores.eyes +
      painScores.muzzle +
      painScores.whiskers +
      painScores.head,
    [painScores]
  );
  const needsVetPain = painTotal >= 4;
  const painVisualSprite =
    painTotal >= 4 ? MOOD_SPRITES.pain : painTotal >= 2 ? MOOD_SPRITES.stressed : MOOD_SPRITES.happy;

  return (
    <section aria-label="Decode My Cat" className="space-y-4">
      {/* Compact Header + Full-Width Mobile Toggle */}
      <div className="space-y-2.5">
        <div>
          <h1 className="font-pixel text-2xl font-bold text-[var(--ink)] leading-tight">
            Decode {cat.name}
          </h1>
          <p className="text-xs font-semibold text-[var(--ink-soft)]">
            Match tail, ears, eyes, or facial cues to read what {cat.name} is telling you.
          </p>
        </div>

        <div
          className="grid grid-cols-2 gap-1.5 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] p-1"
          role="group"
          aria-label="Decode mode"
        >
          <button
            type="button"
            aria-pressed={subMode === 'mood'}
            onClick={() => {
              cozySfx.playTap();
              onChangeSubMode('mood');
            }}
            className={`min-h-[38px] rounded-lg font-pixel text-xs font-bold cursor-pointer ${
              subMode === 'mood'
                ? 'bg-[var(--persimmon)] text-white shadow-[0_2px_0_#4a3328]'
                : 'text-[var(--ink-soft)]'
            }`}
          >
            ✨ Mood &amp; Signals
          </button>
          <button
            type="button"
            aria-pressed={subMode === 'pain'}
            onClick={() => {
              cozySfx.playTap();
              onChangeSubMode('pain');
            }}
            className={`min-h-[38px] rounded-lg font-pixel text-xs font-bold cursor-pointer ${
              subMode === 'pain'
                ? 'bg-[var(--persimmon)] text-white shadow-[0_2px_0_#4a3328]'
                : 'text-[var(--ink-soft)]'
            }`}
          >
            🩹 Pain Check
          </button>
        </div>
      </div>

      {subMode === 'mood' ? (
        <div className="space-y-3.5">
          {/* Live Result Portrait Card */}
          <div className="px-panel p-4 space-y-3">
            <div className="relative flex h-44 items-center justify-center overflow-hidden rounded-xl border-2 border-[var(--cocoa)] bg-gradient-to-b from-[#FDF5E2] to-[#EBD8B2]">
              <span
                className="pointer-events-none absolute bottom-4 h-4 w-32 rounded-full bg-[#4A3328]/15"
                aria-hidden="true"
              />
              <img
                key={moodResult.sprite}
                src={MOOD_SPRITES[moodResult.sprite].src}
                alt={MOOD_SPRITES[moodResult.sprite].alt}
                className="pixel-art anim-cat-breathe relative h-36 w-36 object-contain"
              />
              <span className={`hanko-stamp absolute top-2.5 left-2.5 ${TONE_BADGE[moodResult.tone]}`}>
                {moodResult.stamp}
              </span>
            </div>

            <div className="space-y-1.5" aria-live="polite">
              <h2 className="font-pixel text-base font-bold text-[var(--ink)] leading-snug">
                {moodResult.headline}
              </h2>
              <p className="text-xs font-semibold leading-relaxed text-[var(--ink-soft)]">
                {moodResult.meaning}
              </p>
              <div className="px-inset p-2.5 text-xs font-semibold leading-snug text-[var(--ink)]">
                <span className="font-pixel text-[var(--persimmon)]">TIP: </span>
                {moodResult.whatToDo}
              </div>
            </div>

            {moodResult.tone === 'danger' && (
              <button
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  onChangeSubMode('pain');
                }}
                className="px-btn inline-flex min-h-[40px] w-full items-center justify-center gap-2 bg-[var(--vermilion)] px-4 py-2 font-pixel text-xs font-bold text-white"
              >
                <span>Run 10-second Pain Check</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>

          {/* Quick Presets */}
          <div className="px-card p-3.5 space-y-2">
            <div className="flex items-center gap-1.5 font-pixel text-[11px] font-bold text-[var(--ink-soft)]">
              <Sparkles className="h-3.5 w-3.5 text-[var(--yuzu)]" aria-hidden="true" />
              <span>QUICK EXAMPLES</span>
            </div>
            <div className="grid grid-cols-2 gap-2" role="group" aria-label="Quick mood examples">
              {QUICK_MOOD_PRESETS.map((preset) => {
                const active = tail === preset.tail && ears === preset.ears && eyes === preset.eyes;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      cozySfx.playTap();
                      setTail(preset.tail);
                      setEars(preset.ears);
                      setEyes(preset.eyes);
                    }}
                    className={`px-btn min-h-[38px] px-2 py-2 font-pixel text-xs font-bold ${
                      active
                        ? 'bg-[var(--cocoa)] text-[var(--paper)]'
                        : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Signal Pickers */}
          <div className="px-card p-3.5 space-y-2">
            <div className="font-pixel text-xs font-bold text-[var(--ink)]">1. Tail</div>
            <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Tail posture">
              {TAIL_OPTIONS.map((opt) => {
                const active = tail === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      cozySfx.playTap();
                      setTail(opt.id);
                    }}
                    className={`px-btn flex flex-col items-center gap-0.5 px-2 py-2 text-center ${
                      active
                        ? 'bg-[var(--persimmon)] text-white'
                        : 'bg-[var(--paper)] text-[var(--ink)]'
                    }`}
                  >
                    <span className="text-sm" aria-hidden="true">
                      {opt.emoji}
                    </span>
                    <span className="text-[11px] font-bold leading-tight">{opt.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="px-card p-3.5 space-y-2">
            <div className="font-pixel text-xs font-bold text-[var(--ink)]">2. Ears</div>
            <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Ear position">
              {EAR_OPTIONS.map((opt, idx) => {
                const active = ears === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      cozySfx.playTap();
                      setEars(opt.id);
                    }}
                    className={`px-btn flex flex-col items-center gap-1 px-2 py-2 text-center ${
                      active
                        ? 'bg-[var(--persimmon)] text-white'
                        : 'bg-[var(--paper)] text-[var(--ink)]'
                    }`}
                  >
                    <PixelCueIcon cue="ears" score={idx as PainScore} />
                    <span className="text-[11px] font-bold leading-tight">{opt.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="px-card p-3.5 space-y-2">
            <div className="font-pixel text-xs font-bold text-[var(--ink)]">3. Eyes</div>
            <div className="grid grid-cols-2 gap-1.5" role="group" aria-label="Eye expression">
              {EYE_OPTIONS.map((opt) => {
                const active = eyes === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      cozySfx.playTap();
                      setEyes(opt.id);
                    }}
                    className={`px-btn min-h-[38px] px-2 py-2 text-center text-xs font-bold ${
                      active
                        ? 'bg-[var(--persimmon)] text-white'
                        : 'bg-[var(--paper)] text-[var(--ink)]'
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Soundboard */}
          <div className="px-card p-3.5 space-y-2">
            <div className="flex items-center gap-1.5 font-pixel text-xs font-bold text-[var(--ink)]">
              <Volume2 className="h-4 w-4 text-[var(--persimmon)]" aria-hidden="true" />
              <span>Real Cat Sounds</span>
            </div>
            <div className="grid grid-cols-2 gap-2" role="group" aria-label="Reference cat sounds">
              {BIO_SOUNDS.map((sound) => {
                const playing = activeSound === sound.id;
                return (
                  <button
                    key={sound.id}
                    type="button"
                    aria-pressed={playing}
                    aria-label={`${playing ? 'Stop' : 'Play'} ${sound.label}`}
                    onClick={() => handleToggleBioSound(sound.id)}
                    className={`px-btn flex min-h-[40px] min-w-0 items-center justify-between gap-2 px-2.5 py-2 text-left text-xs font-bold ${
                      playing
                        ? sound.isWarningCue
                          ? 'bg-[var(--vermilion)] text-white'
                          : 'bg-[var(--matcha)] text-white'
                        : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                    }`}
                  >
                    <span className="truncate">{sound.label}</span>
                    {playing ? (
                      <Square className="h-3 w-3 shrink-0 fill-current" aria-hidden="true" />
                    ) : (
                      <Play className="h-3 w-3 shrink-0 fill-current opacity-60" aria-hidden="true" />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        /* PAIN CHECK (Mobile-Optimized Single-Column Flow) */
        <div className="space-y-3.5">
          <div className="px-panel p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2.5" aria-live="polite">
                <img
                  src={painVisualSprite.src}
                  alt={painVisualSprite.alt}
                  className="pixel-art h-14 w-14 shrink-0 rounded-xl border-2 border-[var(--cocoa)] bg-[#FDF5E2] p-1 object-contain"
                />
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    {needsVetPain ? (
                      <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--vermilion)]" aria-hidden="true" />
                    ) : (
                      <CheckCircle2
                        className={`h-4 w-4 shrink-0 ${
                          painTotal >= 2 ? 'text-[var(--yuzu)]' : 'text-[var(--matcha)]'
                        }`}
                        aria-hidden="true"
                      />
                    )}
                    <span className="font-pixel text-sm font-bold text-[var(--ink)] leading-tight">
                      {needsVetPain
                        ? 'Likely hurting'
                        : painTotal >= 2
                          ? 'Mild tension'
                          : 'Comfortable'}
                    </span>
                  </div>
                  <div className="font-pixel text-xs font-bold tabular-nums text-[var(--ink-soft)]">
                    Score: {painTotal}/10 · 4+ call vet
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  setPainScores(DEFAULT_PAIN_SCORES);
                }}
                className="px-btn shrink-0 inline-flex min-h-[34px] items-center gap-1 bg-[var(--paper-warm)] px-2.5 py-1.5 font-pixel text-[11px] font-bold text-[var(--ink)]"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                <span>Reset</span>
              </button>
            </div>

            {/* 10 Chunky Pixel Pips */}
            <div className="grid grid-cols-10 gap-1" aria-hidden="true">
              {Array.from({ length: 10 }, (_, idx) => {
                const filled = idx < painTotal;
                const fillClass = needsVetPain
                  ? 'bg-[var(--vermilion)]'
                  : painTotal >= 2
                    ? 'bg-[var(--yuzu)]'
                    : 'bg-[var(--matcha)]';
                return (
                  <span
                    key={idx}
                    className={`h-3 rounded-[4px] border border-[var(--cocoa)] ${
                      filled ? fillClass : 'bg-white'
                    }`}
                  />
                );
              })}
            </div>

            {needsVetPain && (
              <button
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  onOpenCheckup();
                }}
                className="px-btn inline-flex min-h-[40px] w-full items-center justify-center gap-2 bg-[var(--vermilion)] px-3 py-2 font-pixel text-xs font-bold text-white"
              >
                <span>Run Quick Checkup</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>

          {/* 5 Simple Visual Tap Rows */}
          {PAIN_CUES.map((cue) => (
            <div key={cue.key} className="px-card px-3.5 py-3 space-y-2">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-pixel text-xs font-bold text-[var(--ink)]">{cue.label}</span>
                <span className="text-[11px] font-semibold text-[var(--ink-muted)]">{cue.tip}</span>
              </div>
              <div className="grid grid-cols-3 gap-1.5" role="group" aria-label={cue.label}>
                {cue.options.map((opt) => {
                  const active = painScores[cue.key] === opt.score;
                  return (
                    <button
                      key={opt.score}
                      type="button"
                      aria-pressed={active}
                      onClick={() => {
                        cozySfx.playTap();
                        setPainScores((prev) => ({ ...prev, [cue.key]: opt.score }));
                      }}
                      className={`px-btn flex flex-col items-center gap-1 px-1.5 py-2 text-center ${
                        active
                          ? 'bg-[var(--cocoa)] text-[var(--paper)]'
                          : 'bg-[var(--paper)] text-[var(--ink)]'
                      }`}
                    >
                      <PixelCueIcon cue={cue.key} score={opt.score} />
                      <span className="text-[11px] font-bold leading-tight">{opt.title}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
