'use client';

import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronDown,
  ClipboardList,
  Copy,
  Search,
  Stethoscope,
  X,
} from 'lucide-react';
import type { IllnessExplorerProps, OrganId, UrgencyLevel } from '@/types/feline';
import {
  ALL_ORGAN_IDS,
  evaluateTriageSymptoms,
  FELINE_ILLNESSES,
  ORGAN_METADATA,
  SYMPTOM_CHECKLIST,
} from '@/data/illnessData';

const URGENCY_STYLES: Record<
  UrgencyLevel,
  { label: string; badgeClass: string; cardClass: string }
> = {
  emergency: {
    label: 'Go to ER now',
    badgeClass: 'bg-[var(--danger)] text-white font-semibold',
    cardClass: 'border-[var(--danger-border)] bg-[var(--danger-soft)]',
  },
  vet_soon: {
    label: 'Call vet (1–2 days)',
    badgeClass:
      'border border-[var(--amber-border)] bg-[var(--amber-soft)] text-[var(--amber)] font-semibold',
    cardClass: 'border-[var(--amber-border)] bg-[var(--amber-soft)]',
  },
  monitor: {
    label: 'Watch at home',
    badgeClass:
      'border border-[var(--sage-border)] bg-[var(--sage-soft)] text-[var(--sage)] font-semibold',
    cardClass: 'border-[var(--border)] bg-[var(--surface)]',
  },
};

function buildVetNoteText(params: {
  selectedIds: Set<string>;
  notes: string;
  headline: string;
  actionWindow: string;
}): string {
  const { selectedIds, notes, headline, actionWindow } = params;
  const items = SYMPTOM_CHECKLIST.filter((s) => selectedIds.has(s.id));
  return [
    'CAT OBSERVATION NOTE FOR VET',
    `Date: ${new Date().toLocaleDateString()}`,
    `Triage summary: ${headline} (${actionWindow})`,
    '',
    'Signs noticed:',
    ...(items.length > 0 ? items.map((i) => `- ${i.label}: ${i.hint}`) : ['- None selected']),
    '',
    'Extra notes (when it started, appetite, litter box):',
    notes.trim() || '(None added)',
  ].join('\n');
}

export function IllnessExplorer({
  filterOrgan,
  onClearOrganFilter,
  onInspectOrganIn3D,
}: IllnessExplorerProps) {
  const searchInputId = useId();
  const notesInputId = useId();
  const vetDialogTitleId = useId();
  const vetDialogRef = useRef<HTMLDialogElement | null>(null);
  const copyTimerRef = useRef<number | null>(null);

  const [selectedSymptoms, setSelectedSymptoms] = useState<string[]>([]);
  const [notes, setNotes] = useState('');
  const [copied, setCopied] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [localOrganFilter, setLocalOrganFilter] = useState<OrganId | 'all'>(filterOrgan ?? 'all');

  useEffect(() => {
    setLocalOrganFilter(filterOrgan ?? 'all');
  }, [filterOrgan]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    };
  }, []);

  // Light-dismiss pointer fallback for browsers without native closedby="any"
  useEffect(() => {
    const dialog = vetDialogRef.current;
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return;

    const outside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };
    let pressedOutside = false;
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dialog.close();
      pressedOutside = false;
    };
    dialog.addEventListener('pointerdown', onDown);
    dialog.addEventListener('pointerup', onUp);
    return () => {
      dialog.removeEventListener('pointerdown', onDown);
      dialog.removeEventListener('pointerup', onUp);
    };
  }, []);

  const selectedSet = useMemo(() => new Set(selectedSymptoms), [selectedSymptoms]);
  const triage = useMemo(() => evaluateTriageSymptoms(selectedSymptoms), [selectedSymptoms]);

  const emergencyItems = useMemo(
    () => SYMPTOM_CHECKLIST.filter((s) => s.urgency === 'emergency'),
    []
  );
  const commonItems = useMemo(
    () => SYMPTOM_CHECKLIST.filter((s) => s.urgency !== 'emergency'),
    []
  );

  const toggleSymptom = (id: string) => {
    setSelectedSymptoms((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleCopyNote = async () => {
    const text = buildVetNoteText({
      selectedIds: selectedSet,
      notes,
      headline: triage.headline,
      actionWindow: triage.actionWindow,
    });
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
      copyTimerRef.current = window.setTimeout(() => setCopied(false), 2200);
    } catch {
      // Clipboard blocked in restricted contexts
    }
  };

  const filteredIllnesses = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return FELINE_ILLNESSES.filter((illness) => {
      if (localOrganFilter !== 'all' && illness.organId !== localOrganFilter) {
        return false;
      }
      if (!q) return true;
      return (
        illness.name.toLowerCase().includes(q) ||
        illness.overview.toLowerCase().includes(q) ||
        illness.aliases.some((a) => a.toLowerCase().includes(q)) ||
        illness.homeClues.some((c) => c.toLowerCase().includes(q))
      );
    });
  }, [localOrganFilter, searchQuery]);

  const urgencyMeta = URGENCY_STYLES[triage.urgency];

  return (
    <section aria-label="Symptom Checker and Common Cat Conditions" className="space-y-8">
      {/* Compact Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-[28px] font-bold text-[var(--ink)] leading-tight">
            Symptom Check
          </h1>
          <p className="text-sm text-[var(--ink-secondary)]">
            Tap what you see right now to know whether to watch at home, call your vet, or go to ER.
          </p>
        </div>
        {selectedSymptoms.length > 0 && (
          <button
            type="button"
            onClick={() => setSelectedSymptoms([])}
            className="self-start sm:self-auto rounded-full border border-[var(--border)] bg-[var(--surface)] px-3.5 py-1.5 text-xs font-semibold text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)] cursor-pointer"
          >
            Clear selected ({selectedSymptoms.length})
          </button>
        )}
      </div>

      {/* Main Two-Column Triage Flow */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        {/* Left: Calm Two-Group Checklist */}
        <div className="lg:col-span-7 space-y-5">
          {/* Group 1: Check Urgent Signs First */}
          <div className="rounded-2xl border border-[var(--danger-border)] bg-[var(--danger-soft)]/70 p-4 sm:p-5 space-y-3">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--danger)]">
              <AlertOctagon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Check these 3 urgent signs first</span>
            </div>

            <div className="grid grid-cols-1 gap-2">
              {emergencyItems.map((item) => {
                const checked = selectedSet.has(item.id);
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="checkbox"
                    aria-checked={checked}
                    onClick={() => toggleSymptom(item.id)}
                    className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                      checked
                        ? 'border-[var(--danger)] bg-[var(--danger)] text-white'
                        : 'border-[var(--danger-border)] bg-[var(--surface)] text-[var(--ink)] hover:bg-[var(--danger-soft)]'
                    }`}
                  >
                    <span
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                        checked
                          ? 'border-white/70 bg-white text-[var(--danger)]'
                          : 'border-[var(--danger-border)] bg-[var(--surface)]'
                      }`}
                      aria-hidden="true"
                    >
                      {checked && <Check className="h-3 w-3 stroke-[3]" />}
                    </span>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold leading-snug">{item.label}</div>
                      <p
                        className={`mt-0.5 text-xs leading-snug ${
                          checked ? 'text-white/85' : 'text-[var(--ink-secondary)]'
                        }`}
                      >
                        {item.hint}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Group 2: Other Common Signs */}
          <div className="atlas-card rounded-2xl p-4 sm:p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Other common signs
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {commonItems.map((item) => {
                const checked = selectedSet.has(item.id);
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="checkbox"
                    aria-checked={checked}
                    onClick={() => toggleSymptom(item.id)}
                    className={`flex items-start gap-2.5 rounded-xl border p-3 text-left transition-colors cursor-pointer ${
                      checked
                        ? 'border-[var(--ink)] bg-[var(--ink)] text-[var(--surface)]'
                        : 'border-[var(--border)] bg-[var(--surface)] text-[var(--ink)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-subtle)]/60'
                    }`}
                  >
                    <span
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                        checked
                          ? 'border-transparent bg-[var(--surface)] text-[var(--ink)]'
                          : 'border-[var(--border-strong)] bg-[var(--surface)]'
                      }`}
                      aria-hidden="true"
                    >
                      {checked && <Check className="h-3 w-3 stroke-[3]" />}
                    </span>
                    <div className="min-w-0">
                      <div className="text-[13px] font-semibold leading-snug">{item.label}</div>
                      <p
                        className={`mt-0.5 text-xs leading-snug ${
                          checked ? 'opacity-80' : 'text-[var(--ink-muted)]'
                        }`}
                      >
                        {item.hint}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right: Sticky Calm Verdict Card */}
        <div className="lg:col-span-5 lg:sticky lg:top-[84px] space-y-4">
          <div className={`rounded-2xl border p-5 sm:p-6 space-y-4 transition-colors ${urgencyMeta.cardClass}`}>
            <div className="flex items-center gap-2">
              {triage.urgency === 'emergency' ? (
                <AlertOctagon className="h-5 w-5 text-[var(--danger)] shrink-0" aria-hidden="true" />
              ) : triage.urgency === 'vet_soon' ? (
                <AlertTriangle className="h-5 w-5 text-[var(--amber)] shrink-0" aria-hidden="true" />
              ) : (
                <Stethoscope className="h-5 w-5 text-[var(--sage)] shrink-0" aria-hidden="true" />
              )}
              <span className={`rounded-full px-2.5 py-0.5 text-xs ${urgencyMeta.badgeClass}`}>
                {selectedSymptoms.length === 0 ? 'Ready' : urgencyMeta.label}
              </span>
            </div>

            <div className="space-y-1.5">
              <h2 className="text-xl sm:text-2xl font-bold text-[var(--ink)]">
                {triage.headline}
              </h2>
              <p className="text-sm leading-relaxed text-[var(--ink-secondary)]">
                {triage.guidance}
              </p>
            </div>

            {triage.triggeredEmergencyRules.length > 0 && (
              <div className="space-y-2">
                {triage.triggeredEmergencyRules.map((rule) => (
                  <div
                    key={rule.id}
                    className="rounded-xl border border-[var(--danger-border)] bg-[var(--surface)] p-3 text-xs leading-relaxed text-[var(--ink-secondary)]"
                  >
                    <p className="font-semibold text-[var(--danger)]">{rule.title}</p>
                    <p className="mt-0.5">{rule.detail}</p>
                  </div>
                ))}
              </div>
            )}

            {triage.matchedOrgans.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-xs text-[var(--ink-muted)] mr-1">Related area:</span>
                {triage.matchedOrgans.map((organId) => (
                  <button
                    key={organId}
                    type="button"
                    onClick={() => onInspectOrganIn3D(organId)}
                    className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] cursor-pointer"
                  >
                    <span>{ORGAN_METADATA[organId].shortLabel}</span>
                    <ArrowRight className="h-3 w-3 text-[var(--ink-muted)]" aria-hidden="true" />
                  </button>
                ))}
              </div>
            )}

            {/* Clean action button opens Vet Note modal without cluttering main layout */}
            <div className="border-t border-[var(--border)] pt-4">
              <button
                type="button"
                onClick={() => vetDialogRef.current?.showModal()}
                className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-[var(--ink)] px-4 py-2.5 text-sm font-semibold text-[var(--surface)] transition-opacity hover:opacity-90 cursor-pointer"
              >
                <ClipboardList className="h-4 w-4" aria-hidden="true" />
                <span>Prepare summary note for my vet</span>
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Secondary Lookup: Common Cat Conditions */}
      <div className="space-y-4 border-t border-[var(--border)] pt-7">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-0.5">
            <h2 className="text-lg font-bold text-[var(--ink)]">Common cat conditions</h2>
            <p className="text-xs text-[var(--ink-secondary)]">
              Tap any condition to see home clues and why cats hide it.
            </p>
          </div>

          <div className="relative w-full sm:w-64">
            <label htmlFor={searchInputId} className="sr-only">
              Search cat conditions
            </label>
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[var(--ink-muted)]"
              aria-hidden="true"
            />
            <input
              id={searchInputId}
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search (asthma, pee, teeth...)"
              className="min-h-[40px] w-full rounded-full border border-[var(--border)] bg-[var(--surface)] pr-4 pl-9 text-xs text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>
        </div>

        {/* Area Filter Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setLocalOrganFilter('all');
              onClearOrganFilter();
            }}
            className={`min-h-[34px] rounded-full px-3.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
              localOrganFilter === 'all'
                ? 'bg-[var(--ink)] text-[var(--surface)] font-semibold'
                : 'border border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] hover:text-[var(--ink)]'
            }`}
          >
            All ({FELINE_ILLNESSES.length})
          </button>
          {ALL_ORGAN_IDS.map((organId) => {
            const active = localOrganFilter === organId;
            return (
              <button
                key={organId}
                type="button"
                onClick={() => setLocalOrganFilter(organId)}
                className={`min-h-[34px] rounded-full px-3.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? 'bg-[var(--ink)] text-[var(--surface)] font-semibold'
                    : 'border border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] hover:text-[var(--ink)]'
                }`}
              >
                {ORGAN_METADATA[organId].shortLabel}
              </button>
            );
          })}
        </div>

        {/* Compact Expandable <details> Condition Rows */}
        {filteredIllnesses.length === 0 ? (
          <div className="atlas-card rounded-2xl p-6 text-center text-sm text-[var(--ink-muted)]">
            No conditions match &ldquo;{searchQuery}&rdquo;. Try a simpler word like &ldquo;pee&rdquo;,
            &ldquo;cough&rdquo;, or &ldquo;vomiting&rdquo;.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            {filteredIllnesses.map((illness) => {
              const style = URGENCY_STYLES[illness.urgencyBaseline];
              return (
                <details
                  key={illness.id}
                  className="atlas-card group overflow-hidden rounded-2xl"
                >
                  <summary className="atlas-summary flex items-center justify-between gap-3 p-4 cursor-pointer hover:bg-[var(--surface-subtle)]/60 transition-colors">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`rounded-full px-2 py-0.5 text-[11px] ${style.badgeClass}`}>
                          {style.label}
                        </span>
                        <span className="text-[11px] text-[var(--ink-muted)]">
                          {ORGAN_METADATA[illness.organId].shortLabel}
                        </span>
                      </div>
                      <h3 className="text-sm font-semibold text-[var(--ink)]">{illness.name}</h3>
                    </div>
                    <ChevronDown
                      className="h-4 w-4 shrink-0 text-[var(--ink-muted)] transition-transform duration-200 group-open:rotate-180"
                      aria-hidden="true"
                    />
                  </summary>

                  <div className="border-t border-[var(--border)] p-4 space-y-3 text-xs">
                    <p className="text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                      {illness.overview}
                    </p>

                    {illness.sexAlert && (
                      <div className="rounded-xl border border-[var(--amber-border)] bg-[var(--amber-soft)] p-3 text-[var(--ink)]">
                        {illness.sexAlert}
                      </div>
                    )}

                    <div className="space-y-1.5">
                      <div className="font-semibold uppercase tracking-wider text-[11px] text-[var(--ink-muted)]">
                        Clues at home
                      </div>
                      <ul className="space-y-1 text-[var(--ink)]">
                        {illness.homeClues.map((clue) => (
                          <li key={clue} className="flex items-start gap-2">
                            <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent)]" />
                            <span>{clue}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <p className="leading-relaxed text-[var(--ink-secondary)]">
                      <strong className="text-[var(--ink)]">Why cats hide it: </strong>
                      {illness.whyCatsHideIt}
                    </p>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
                      <span className="font-medium text-[var(--ink)]">
                        {illness.urgencySummary}
                      </span>
                      <button
                        type="button"
                        onClick={() => onInspectOrganIn3D(illness.organId)}
                        className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 font-semibold text-[var(--ink)] hover:bg-[var(--surface-hover)] cursor-pointer"
                      >
                        <span>Body Map</span>
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                </details>
              );
            })}
          </div>
        )}
      </div>

      {/* Native Modal Dialog: Prepare & Copy Vet Note */}
      <dialog
        ref={vetDialogRef}
        aria-labelledby={vetDialogTitleId}
        {...({ closedby: 'any' } as Record<string, string>)}
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-0.5">
              <h1 id={vetDialogTitleId} className="text-lg font-bold text-[var(--ink)]">
                Summary note for your vet
              </h1>
              <p className="text-xs text-[var(--ink-secondary)]">
                Add any timing or litter-box details, then copy to paste into a text or email.
              </p>
            </div>
            <form method="dialog">
              <button
                type="submit"
                aria-label="Close vet note dialog"
                className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </form>
          </div>

          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs space-y-1">
            <div className="font-semibold text-[var(--ink)]">
              Selected signs ({selectedSymptoms.length}):
            </div>
            {selectedSymptoms.length === 0 ? (
              <p className="text-[var(--ink-muted)]">No signs selected yet.</p>
            ) : (
              <ul className="space-y-0.5 text-[var(--ink-secondary)]">
                {SYMPTOM_CHECKLIST.filter((s) => selectedSet.has(s.id)).map((item) => (
                  <li key={item.id}>• {item.label}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-1.5">
            <label htmlFor={notesInputId} className="block text-xs font-semibold text-[var(--ink)]">
              Extra details (optional)
            </label>
            <textarea
              id={notesInputId}
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="When did it start? Are they still eating, drinking, and peeing?"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 text-sm text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <button
              type="button"
              onClick={handleCopyNote}
              className="inline-flex min-h-[42px] flex-1 items-center justify-center gap-2 rounded-xl bg-[var(--ink)] px-4 py-2 text-xs font-semibold text-[var(--surface)] hover:opacity-90 cursor-pointer"
            >
              {copied ? (
                <>
                  <Check className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                  <span>Copied to clipboard</span>
                </>
              ) : (
                <>
                  <Copy className="h-4 w-4" aria-hidden="true" />
                  <span>Copy note for vet</span>
                </>
              )}
            </button>
            <form method="dialog">
              <button
                type="submit"
                className="inline-flex min-h-[42px] items-center justify-center rounded-xl border border-[var(--border)] px-4 py-2 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] cursor-pointer"
              >
                Done
              </button>
            </form>
          </div>
        </div>
      </dialog>
    </section>
  );
}
