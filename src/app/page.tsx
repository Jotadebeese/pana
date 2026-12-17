'use client';

import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bone,
  Droplets,
  Moon,
  ScanEye,
  Stethoscope,
  Sun,
  X,
} from 'lucide-react';
import { CatAnatomyViewer } from '@/components/CatAnatomyViewer';
import { HydrationSimulator } from '@/components/HydrationSimulator';
import { IllnessExplorer } from '@/components/IllnessExplorer';
import { GrimaceScale } from '@/components/GrimaceScale';
import type { AppTab, CatSex, OrganId } from '@/types/feline';

interface TabDefinition {
  id: AppTab;
  label: string;
  icon: React.ComponentType<{ className?: string; 'aria-hidden'?: boolean }>;
}

const TABS: TabDefinition[] = [
  { id: 'anatomy', label: 'Body Map', icon: Bone },
  { id: 'illnesses', label: 'Symptoms', icon: Stethoscope },
  { id: 'grimace', label: 'Pain Check', icon: ScanEye },
  { id: 'hydration', label: 'Water', icon: Droplets },
];

const EMERGENCY_SIGNS = [
  {
    number: '1',
    title: 'Straining in the litter box with no pee',
    detail:
      'Especially dangerous in male cats — a blocked urinary tract can become fatal within 24–48 hours.',
  },
  {
    number: '2',
    title: 'Open-mouth breathing or panting at rest',
    detail:
      'Healthy cats breathe quietly through their nose. Panting while calm means they are struggling for air.',
  },
  {
    number: '3',
    title: 'Refusing all food for 24–48 hours',
    detail:
      'Cats cannot safely fast like dogs or humans — skipping meals quickly strains their liver.',
  },
];

function BrandMark() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      className="h-5 w-5"
      aria-hidden="true"
    >
      <path
        d="M5.5 11.2V5.8c0-.7.8-1.1 1.4-.7l2.9 2.2c.7-.2 1.4-.3 2.2-.3s1.5.1 2.2.3l2.9-2.2c.6-.4 1.4 0 1.4.7v5.4c0 4.3-2.9 7.3-6.5 7.3s-6.5-3-6.5-7.3Z"
        fill="currentColor"
      />
      <circle cx="9.6" cy="11.6" r="1.05" fill="var(--surface)" />
      <circle cx="14.4" cy="11.6" r="1.05" fill="var(--surface)" />
      <path
        d="M11.1 13.7h1.8l-.9 1.1-.9-1.1Z"
        fill="var(--surface)"
      />
    </svg>
  );
}

export default function FelineAtlasPage() {
  const [activeTab, setActiveTab] = useState<AppTab>('anatomy');
  const [selectedOrgan, setSelectedOrgan] = useState<OrganId>('heart_lungs');
  const [filterOrgan, setFilterOrgan] = useState<OrganId | null>(null);
  const [catSex, setCatSex] = useState<CatSex>('male');
  const [isDark, setIsDark] = useState(false);

  const erDialogRef = useRef<HTMLDialogElement | null>(null);
  const erTitleId = useId();

  const tabRefs = useRef<Record<AppTab, HTMLButtonElement | null>>({
    anatomy: null,
    illnesses: null,
    grimace: null,
    hydration: null,
  });

  useEffect(() => {
    setIsDark(document.documentElement.classList.contains('dark'));
  }, []);

  // Light-dismiss pointer fallback for browsers without native dialog closedby="any" (e.g. Safari)
  useEffect(() => {
    const dialog = erDialogRef.current;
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

  const handleToggleTheme = useCallback(() => {
    const nextDark = !isDark;
    setIsDark(nextDark);
    document.documentElement.classList.toggle('dark', nextDark);
    const meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
    if (meta) meta.content = nextDark ? 'dark' : 'light';
    try {
      localStorage.setItem('feline-atlas-theme', nextDark ? 'dark' : 'light');
    } catch {
      // Ignore storage errors
    }
  }, [isDark]);

  const selectTab = useCallback((tabId: AppTab, focusTab = false) => {
    setActiveTab(tabId);
    const btn = tabRefs.current[tabId];
    if (btn) {
      btn.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      if (focusTab) btn.focus();
    }
  }, []);

  const handleTabKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
      let nextIndex: number | null = null;
      if (e.key === 'ArrowRight') nextIndex = (index + 1) % TABS.length;
      else if (e.key === 'ArrowLeft') nextIndex = (index - 1 + TABS.length) % TABS.length;
      else if (e.key === 'Home') nextIndex = 0;
      else if (e.key === 'End') nextIndex = TABS.length - 1;
      if (nextIndex !== null) {
        e.preventDefault();
        selectTab(TABS[nextIndex].id, true);
      }
    },
    [selectTab]
  );

  const handleOpenIllnessesForOrgan = useCallback(
    (organ: OrganId) => {
      setFilterOrgan(organ);
      selectTab('illnesses');
    },
    [selectTab]
  );

  const handleInspectUrinary = useCallback(() => {
    setSelectedOrgan('urinary_kidneys');
    selectTab('anatomy');
  }, [selectTab]);

  const handleInspectOrganOnMap = useCallback(
    (organ: OrganId) => {
      setSelectedOrgan(organ);
      selectTab('anatomy');
    },
    [selectTab]
  );

  const handleJumpToTriage = useCallback(() => {
    setFilterOrgan(null);
    selectTab('illnesses');
  }, [selectTab]);

  const handleOpenErDialog = useCallback(() => {
    erDialogRef.current?.showModal();
  }, []);

  return (
    <div className="min-h-dvh flex flex-col bg-[var(--canvas)] text-[var(--ink)]">
      <a href="#atlas-main" className="skip-link visually-hidden">
        Skip to main content
      </a>

      {/* Compact Single-Row Top Bar (< 64px on desktop) */}
      <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--surface)]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1160px] flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 sm:px-6 min-h-[60px]">
          {/* Brand */}
          <div className="flex items-center gap-2.5 py-2.5">
            <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[var(--accent)] text-white">
              <BrandMark />
            </span>
            <span className="font-[family-name:var(--font-display)] text-[15px] font-bold tracking-[-0.025em] text-[var(--ink)]">
              Feline Atlas
            </span>
          </div>

          {/* Primary 4-Tab Single-Row Navigation */}
          <nav aria-label="Feline Atlas tools" className="order-3 w-full md:order-2 md:w-auto">
            <div
              role="tablist"
              aria-label="Feline Atlas sections"
              className="atlas-tablist items-center justify-between sm:justify-start gap-0.5 sm:gap-1 border-t border-[var(--border)] pt-1 md:border-t-0 md:pt-0"
            >
              {TABS.map((tab, index) => {
                const Icon = tab.icon;
                const isSelected = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    ref={(el) => {
                      tabRefs.current[tab.id] = el;
                    }}
                    type="button"
                    role="tab"
                    id={`tab-${tab.id}`}
                    aria-selected={isSelected}
                    tabIndex={isSelected ? 0 : -1}
                    onClick={() => selectTab(tab.id)}
                    onKeyDown={(e) => handleTabKeyDown(e, index)}
                    className={`atlas-tab inline-flex items-center gap-1 sm:gap-2 rounded-lg px-1.5 sm:px-3.5 py-2.5 text-[11.5px] sm:text-[13px] font-medium whitespace-nowrap transition-colors cursor-pointer ${
                      isSelected
                        ? 'text-[var(--ink)]'
                        : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                    }`}
                  >
                    <Icon
                      className={`h-3.5 w-3.5 sm:h-4 sm:w-4 shrink-0 ${
                        isSelected ? 'text-[var(--accent)]' : 'text-[var(--ink-muted)]'
                      }`}
                      aria-hidden={true}
                    />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>
          </nav>

          {/* Compact Utility Actions */}
          <div className="order-2 flex items-center gap-2 py-2 md:order-3">
            <button
              type="button"
              onClick={handleOpenErDialog}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full border border-[var(--danger-border)] bg-[var(--danger-soft)] px-3 py-1.5 text-xs font-semibold text-[var(--danger)] transition-colors hover:brightness-95 cursor-pointer"
            >
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>ER Signs</span>
            </button>

            <button
              type="button"
              onClick={handleToggleTheme}
              aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
              title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
              className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)] cursor-pointer"
            >
              {isDark ? (
                <Sun className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main
        id="atlas-main"
        tabIndex={-1}
        className="flex-1 mx-auto w-full max-w-[1160px] px-4 sm:px-6 py-6 sm:py-8 focus:outline-none"
      >
        <div
          role="tabpanel"
          id={`panel-${activeTab}`}
          aria-labelledby={`tab-${activeTab}`}
          className="min-w-0"
        >
          {activeTab === 'anatomy' && (
            <CatAnatomyViewer
              selectedOrgan={selectedOrgan}
              onSelectOrgan={setSelectedOrgan}
              onOpenIllnessesForOrgan={handleOpenIllnessesForOrgan}
              catSex={catSex}
              onChangeSex={setCatSex}
            />
          )}

          {activeTab === 'illnesses' && (
            <IllnessExplorer
              filterOrgan={filterOrgan}
              onClearOrganFilter={() => setFilterOrgan(null)}
              onInspectOrganIn3D={handleInspectOrganOnMap}
            />
          )}

          {activeTab === 'grimace' && (
            <GrimaceScale onJumpToTriage={handleJumpToTriage} />
          )}

          {activeTab === 'hydration' && (
            <HydrationSimulator onInspectUrinary={handleInspectUrinary} />
          )}
        </div>
      </main>

      {/* Quiet, Uncluttered Footer */}
      <footer className="border-t border-[var(--border)] bg-[var(--surface)]/60">
        <div className="mx-auto flex max-w-[1160px] flex-col gap-1.5 px-4 py-4 text-xs text-[var(--ink-muted)] sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <span>
            Educational guide for cat parents — always consult a veterinarian for diagnosis or emergencies.
          </span>
          <span className="shrink-0">
            Feline Atlas ·{' '}
            <a
              href="https://jotadebeese.com"
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-[var(--ink-secondary)] underline decoration-[var(--border-strong)] underline-offset-4 hover:text-[var(--ink)]"
            >
              jotadebeese.com
            </a>
          </span>
        </div>
      </footer>

      {/* Native Modal Dialog: 3 Emergency Vet Red Flags */}
      <dialog
        ref={erDialogRef}
        aria-labelledby={erTitleId}
        {...({ closedby: 'any' } as Record<string, string>)}
      >
        <div className="p-6 space-y-5">
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-1">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--danger-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--danger)]">
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                Go to an ER vet immediately
              </span>
              <h1 id={erTitleId} className="text-xl font-bold text-[var(--ink)]">
                3 signs never to wait on
              </h1>
            </div>
            <form method="dialog">
              <button
                type="submit"
                aria-label="Close emergency guide"
                className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)] cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </form>
          </div>

          <ol className="space-y-3">
            {EMERGENCY_SIGNS.map((sign) => (
              <li
                key={sign.number}
                className="flex items-start gap-3 rounded-xl border border-[var(--danger-border)] bg-[var(--danger-soft)] p-3.5"
              >
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--danger)] text-xs font-bold text-white tabular-nums">
                  {sign.number}
                </span>
                <div className="space-y-0.5">
                  <div className="text-sm font-semibold text-[var(--ink)]">{sign.title}</div>
                  <p className="text-xs leading-relaxed text-[var(--ink-secondary)]">
                    {sign.detail}
                  </p>
                </div>
              </li>
            ))}
          </ol>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <button
              type="button"
              onClick={() => {
                erDialogRef.current?.close();
                handleJumpToTriage();
              }}
              className="inline-flex min-h-[40px] items-center justify-center rounded-xl bg-[var(--ink)] px-4 py-2 text-xs font-semibold text-[var(--surface)] transition-opacity hover:opacity-90 cursor-pointer"
            >
              Open full symptom checker
            </button>
            <form method="dialog">
              <button
                type="submit"
                className="inline-flex min-h-[40px] items-center justify-center rounded-xl border border-[var(--border)] px-4 py-2 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] cursor-pointer"
              >
                Close
              </button>
            </form>
          </div>
        </div>
      </dialog>
    </div>
  );
}
