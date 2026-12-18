'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  ArrowLeft,
  CalendarDays,
  Check,
  CheckCircle2,
  Copy,
  Sparkles,
} from 'lucide-react';
import type { CatEntity, CheckupAreaId, HouseholdState, UrgencyLevel } from '@/types/feline';
import { CHECKUP_AREAS, type GuidedCheckQuestion } from '@/data/decodeData';
import { getCatSpriteUrl, getRecentCareDays } from '@/lib/catStore';
import { cozySfx } from '@/lib/cozyAudio';

interface QuickCheckupProps {
  household: HouseholdState;
  cat: CatEntity;
  initialArea?: CheckupAreaId | null;
  onClearInitialArea?: () => void;
  onOpenErModal: () => void;
}

const URGENCY_THEME: Record<
  UrgencyLevel,
  { stamp: string; bgClass: string; badgeClass: string }
> = {
  emergency: {
    stamp: 'GO TO ER NOW',
    bgClass: 'bg-[var(--vermilion-soft)]',
    badgeClass: 'bg-[var(--vermilion)] text-white border-[var(--cocoa)]',
  },
  vet_soon: {
    stamp: 'CALL VET (1–2 DAYS)',
    bgClass: 'bg-[var(--yuzu-soft)]',
    badgeClass: 'bg-[var(--yuzu)] text-white border-[var(--cocoa)]',
  },
  monitor: {
    stamp: 'WATCH AT HOME',
    bgClass: 'bg-[var(--matcha-soft)]',
    badgeClass: 'bg-[var(--matcha)] text-white border-[var(--cocoa)]',
  },
};

export function QuickCheckup({
  household,
  cat,
  initialArea,
  onClearInitialArea,
  onOpenErModal,
}: QuickCheckupProps) {
  const [selectedAreaId, setSelectedAreaId] = useState<CheckupAreaId | null>(initialArea ?? null);
  const [pickedQuestion, setPickedQuestion] = useState<GuidedCheckQuestion | null>(null);
  const [justChecking, setJustChecking] = useState(false);
  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    if (initialArea) {
      setSelectedAreaId(initialArea);
      setPickedQuestion(null);
      setJustChecking(false);
      onClearInitialArea?.();
    }
  }, [initialArea, onClearInitialArea]);

  useEffect(() => {
    setCopied(false);
  }, [cat.id, pickedQuestion]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    };
  }, []);

  const selectedArea = useMemo(
    () => CHECKUP_AREAS.find((a) => a.id === selectedAreaId) ?? null,
    [selectedAreaId]
  );

  const careDays = useMemo(() => getRecentCareDays(household, cat.id, 7), [household, cat.id]);

  const handleCopySummary = async (q: GuidedCheckQuestion) => {
    const litterDaysOk = careDays.filter((d) => d.log?.completed.litterOk).length;
    const text = [
      `VET QUICK NOTE — ${cat.name} (${cat.ageStage} ${cat.sex}, ~${cat.weightKg} kg)`,
      `Date: ${new Date().toLocaleDateString()}`,
      `Area: ${selectedArea?.label ?? 'General'}`,
      `Sign noticed: ${q.question}`,
      `Clues: ${q.clue}`,
      `Suggested urgency: ${q.verdictTitle}`,
      `Recent 7-day normal litter checks logged: ${litterDaysOk}/7`,
    ].join('\n');

    let ok = false;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        ok = true;
      }
    } catch {
      // Fallback below for non-HTTPS local previews
    }

    if (!ok) {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        ok = document.execCommand('copy');
        document.body.removeChild(ta);
      } catch {
        ok = false;
      }
    }

    if (ok) {
      cozySfx.playBell();
      setCopied(true);
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
      copyTimerRef.current = window.setTimeout(() => setCopied(false), 2200);
    }
  };

  return (
    <section aria-label="Is My Cat Okay Quick Checkup" className="space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h1 className="font-pixel text-2xl font-bold text-[var(--ink)] leading-tight">
            Is {cat.name} Okay?
          </h1>
          <p className="text-xs font-semibold text-[var(--ink-soft)]">
            Pick one area for a calm, plain-English next step.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            cozySfx.playAlert();
            onOpenErModal();
          }}
          className="px-btn shrink-0 inline-flex min-h-[36px] items-center gap-1 bg-[var(--vermilion)] px-2.5 py-1 font-pixel text-[11px] font-bold text-white"
        >
          <AlertOctagon className="h-3.5 w-3.5" aria-hidden="true" />
          <span>ER Signs</span>
        </button>
      </div>

      {/* STEP 1: 6 Friendly Tiles */}
      {!selectedArea && (
        <div className="px-panel p-4 space-y-3.5">
          <div className="flex items-center gap-2.5">
            <img
              src={getCatSpriteUrl(cat)}
              alt=""
              className="pixel-art h-10 w-10 shrink-0 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] p-1 object-contain"
            />
            <div className="min-w-0">
              <div className="font-pixel text-sm font-bold text-[var(--ink)]">
                Step 1 · What looks off?
              </div>
              <p className="text-[11px] font-semibold text-[var(--ink-muted)]">
                Tap one box below — takes 10 seconds.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            {CHECKUP_AREAS.map((area) => (
              <button
                key={area.id}
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  setSelectedAreaId(area.id);
                  setPickedQuestion(null);
                  setJustChecking(false);
                }}
                className="px-btn flex flex-col items-start gap-2 bg-[var(--paper)] p-3 text-left hover:bg-[var(--paper-warm)]"
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)]">
                  {area.sprite ? (
                    <img src={area.sprite} alt="" className="pixel-art h-8 w-8 object-contain" />
                  ) : (
                    <span className="text-xl" aria-hidden="true">
                      {area.emoji}
                    </span>
                  )}
                </div>
                <div className="min-w-0">
                  <div className="font-pixel text-xs font-bold text-[var(--ink)] leading-tight">
                    {area.label}
                  </div>
                  <p className="mt-0.5 text-[11px] font-semibold text-[var(--ink-muted)] leading-snug">
                    {area.shortHint}
                  </p>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* STEP 2: 2–3 Simple Questions */}
      {selectedArea && !pickedQuestion && !justChecking && (
        <div className="px-panel p-4 space-y-3.5">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                setSelectedAreaId(null);
              }}
              className="px-btn shrink-0 inline-flex min-h-[34px] items-center gap-1 bg-[var(--paper-warm)] px-2.5 py-1 font-pixel text-xs font-bold text-[var(--ink)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Back</span>
            </button>
            <span className="min-w-0 truncate font-pixel text-xs font-bold text-[var(--persimmon)]">
              {selectedArea.label}
            </span>
          </div>

          <h2 className="font-pixel text-lg font-bold text-[var(--ink)] leading-snug">
            Does any of this match {cat.name}?
          </h2>

          <div className="space-y-2">
            {selectedArea.questions.map((q) => {
              const isEr = q.urgency === 'emergency';
              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => {
                    if (isEr) cozySfx.playAlert();
                    else cozySfx.playTap();
                    setPickedQuestion(q);
                  }}
                  className={`px-btn flex w-full items-start justify-between gap-2.5 p-3.5 text-left ${
                    isEr ? 'bg-[var(--vermilion-soft)]' : 'bg-[var(--paper)]'
                  }`}
                >
                  <div className="min-w-0 space-y-1">
                    {isEr && (
                      <span className="inline-block rounded bg-[var(--vermilion)] px-1.5 py-0.5 font-pixel text-[10px] font-bold text-white">
                        URGENT
                      </span>
                    )}
                    <div className="text-sm font-extrabold text-[var(--ink)] leading-snug">
                      {q.question}
                    </div>
                    <p className="text-xs font-semibold text-[var(--ink-soft)] leading-snug">
                      {q.clue}
                    </p>
                  </div>
                  <span className="shrink-0 font-pixel text-sm font-bold text-[var(--cocoa)]" aria-hidden="true">
                    →
                  </span>
                </button>
              );
            })}

            <button
              type="button"
              onClick={() => {
                cozySfx.playPet();
                setJustChecking(true);
              }}
              className="px-btn flex w-full items-center justify-between gap-2 bg-[var(--matcha-soft)] p-3 text-left"
            >
              <span className="inline-flex min-w-0 items-center gap-1.5 text-xs font-bold text-[var(--matcha)]">
                <Sparkles className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>None of these — just show what&apos;s normal!</span>
              </span>
              <span className="shrink-0 font-pixel text-xs font-bold text-[var(--matcha)]" aria-hidden="true">
                →
              </span>
            </button>
          </div>
        </div>
      )}

      {/* STEP 3A: Clear Verdict Card */}
      {selectedArea && pickedQuestion && (
        <div
          className={`px-panel p-4 space-y-4 ${URGENCY_THEME[pickedQuestion.urgency].bgClass}`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className={`hanko-stamp ${URGENCY_THEME[pickedQuestion.urgency].badgeClass}`}>
              {pickedQuestion.urgency === 'emergency' ? (
                <AlertOctagon className="h-3.5 w-3.5" aria-hidden="true" />
              ) : pickedQuestion.urgency === 'vet_soon' ? (
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {URGENCY_THEME[pickedQuestion.urgency].stamp}
            </span>

            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                setPickedQuestion(null);
              }}
              className="px-btn shrink-0 inline-flex min-h-[34px] items-center gap-1 bg-[var(--paper)] px-2.5 py-1 font-pixel text-xs font-bold text-[var(--ink)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Back</span>
            </button>
          </div>

          <h2 className="font-pixel text-xl font-bold text-[var(--ink)] leading-snug">
            {pickedQuestion.verdictTitle}
          </h2>

          <div className="space-y-2.5">
            <div className="px-card p-3.5 space-y-1">
              <div className="font-pixel text-[11px] font-bold uppercase text-[var(--persimmon)]">
                Why it matters
              </div>
              <p className="text-xs font-semibold leading-relaxed text-[var(--ink)]">
                {pickedQuestion.whyItMatters}
              </p>
            </div>
            <div className="px-card p-3.5 space-y-1">
              <div className="font-pixel text-[11px] font-bold uppercase text-[var(--matcha)]">
                What to do now
              </div>
              <p className="text-xs font-semibold leading-relaxed text-[var(--ink)]">
                {pickedQuestion.whatToDo}
              </p>
            </div>
          </div>

          {pickedQuestion.boyNote && cat.sex === 'boy' && (
            <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper)] p-3 text-xs font-bold text-[var(--vermilion)]">
              Important for {cat.name} (Boy Cat): {pickedQuestion.boyNote}
            </div>
          )}

          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={() => handleCopySummary(pickedQuestion)}
              className="px-btn inline-flex min-h-[42px] w-full items-center justify-center gap-2 bg-[var(--cocoa)] px-4 py-2 font-pixel text-xs font-bold text-[var(--paper)]"
            >
              {copied ? (
                <>
                  <Check className="h-4 w-4 text-[#7AE5A6]" aria-hidden="true" />
                  <span>Copied note for vet!</span>
                </>
              ) : (
                <>
                  <Copy className="h-4 w-4" aria-hidden="true" />
                  <span>Copy 1-tap note for vet</span>
                </>
              )}
            </button>
            <span className="sr-only" role="status" aria-live="polite">
              {copied ? 'Vet summary note copied to clipboard' : ''}
            </span>
            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                setSelectedAreaId(null);
                setPickedQuestion(null);
              }}
              className="px-btn min-h-[38px] w-full bg-[var(--paper)] font-pixel text-xs font-bold text-[var(--ink)]"
            >
              Check another area
            </button>
          </div>
        </div>
      )}

      {/* STEP 3B: Reassuring Normal Baseline */}
      {selectedArea && justChecking && (
        <div className="px-panel bg-[var(--matcha-soft)] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="hanko-stamp bg-[var(--matcha)] text-white border-[var(--cocoa)]">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              LOOKING GOOD
            </span>
            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                setSelectedAreaId(null);
                setJustChecking(false);
              }}
              className="px-btn shrink-0 inline-flex min-h-[34px] items-center gap-1 bg-[var(--paper)] px-2.5 py-1 font-pixel text-xs font-bold text-[var(--ink)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>All areas</span>
            </button>
          </div>
          <div className="px-card p-3.5 space-y-1">
            <div className="font-pixel text-xs font-bold text-[var(--matcha)]">
              Normal for {selectedArea.label}
            </div>
            <p className="text-xs font-semibold leading-relaxed text-[var(--ink)]">
              {selectedArea.normalBaseline}
            </p>
          </div>
        </div>
      )}

      {/* 7-DAY REAL CARE & LITTER TRACKER (Backed by Daily Care Room Mini-Game!) */}
      <div className="px-card p-4 space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5 font-pixel text-xs font-bold text-[var(--ink)]">
            <CalendarDays className="h-4 w-4 shrink-0 text-[var(--persimmon)]" aria-hidden="true" />
            <span className="truncate">{cat.name}&apos;s 7-Day Care Streak</span>
          </div>
          <span className="shrink-0 text-[11px] font-semibold text-[var(--ink-muted)]">
            Logged in Room
          </span>
        </div>

        <ul className="grid grid-cols-7 gap-1.5" aria-label={`${cat.name}'s past 7 days of daily care`}>
          {careDays.map((day, idx) => {
            const count = day.log
              ? Object.values(day.log.completed).filter(Boolean).length
              : 0;
            const litterOk = day.log?.completed.litterOk ?? false;
            const isToday = idx === careDays.length - 1;
            return (
              <li
                key={day.date}
                title={`${day.date}: ${count}/4 tasks${litterOk ? ' · litter normal' : ''}`}
                className={`flex flex-col items-center gap-1 rounded-xl border-2 border-[var(--cocoa)] py-2 ${
                  count === 4
                    ? 'bg-[var(--matcha-soft)]'
                    : count > 0
                      ? 'bg-[var(--yuzu-soft)]'
                      : 'bg-[var(--paper-warm)]/60'
                } ${isToday ? 'ring-2 ring-[var(--persimmon)] ring-offset-1 ring-offset-[var(--paper)]' : ''}`}
              >
                <span className="font-pixel text-[10px] font-bold text-[var(--ink-soft)]">
                  {day.dayLabel}
                </span>
                <span className="text-xs font-bold text-[var(--ink)]" aria-hidden="true">
                  {count === 4 ? '★' : litterOk ? '✓' : count > 0 ? '·' : '–'}
                </span>
                <span className="sr-only">
                  {isToday ? 'Today, ' : ''}
                  {day.date}: {count} of 4 tasks done{litterOk ? ', litter normal' : ''}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
