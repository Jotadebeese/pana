'use client';

import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import {
  AlertTriangle,
  Home,
  Plus,
  Sparkles,
  Stethoscope,
  Utensils,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { CozyCatRoom } from '@/components/CozyCatRoom';
import { DecodeCatLab } from '@/components/DecodeCatLab';
import { QuickCheckup } from '@/components/QuickCheckup';
import { BowlAndSafeLab } from '@/components/BowlAndSafeLab';
import { CatStudioDialog } from '@/components/CatStudioDialog';
import { RoomShopDialog } from '@/components/RoomShopDialog';
import { CatMiniGame } from '@/components/CatMiniGame';
import {
  computeUnlockedMementos,
  DAILY_ALL_DONE_BONUS,
  DAILY_TASKS,
  DEFAULT_HOUSEHOLD,
  DEFAULT_PLACED_ITEMS,
  getCareLogKey,
  getCatSpriteUrl,
  getEmptyCareLog,
  getTodayKey,
  loadHouseholdState,
  MAX_CATS,
  MEMENTOS,
  saveHouseholdState,
} from '@/lib/catStore';
import { cozySfx } from '@/lib/cozyAudio';
import type {
  AppSection,
  CatEntity,
  CheckupAreaId,
  DailyTaskKey,
  DecodeSubMode,
  HouseholdState,
  MealsSubMode,
  RoomPos,
  RoomThemeId,
  ShopDecorId,
} from '@/types/feline';

interface NavTab {
  id: AppSection;
  label: string;
  icon: React.ComponentType<{ className?: string; 'aria-hidden'?: boolean }>;
}

const NAV_TABS: NavTab[] = [
  { id: 'room', label: 'Room', icon: Home },
  { id: 'decode', label: 'Decode', icon: Sparkles },
  { id: 'checkup', label: 'Checkup', icon: Stethoscope },
  { id: 'meals', label: 'Bowls', icon: Utensils },
];

const EMERGENCY_SIGNS = [
  {
    number: '1',
    title: 'Straining in the litter box with no pee',
    detail:
      'Especially dangerous in boy cats — a blocked urinary tract can become fatal within 24–48 hours.',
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

function useDialogLightDismiss(ref: React.RefObject<HTMLDialogElement | null>) {
  useEffect(() => {
    const dialog = ref.current;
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
  }, [ref]);
}

export default function FelineAtlasPage() {
  const [section, setSection] = useState<AppSection>('room');
  const [decodeMode, setDecodeMode] = useState<DecodeSubMode>('mood');
  const [mealsMode, setMealsMode] = useState<MealsSubMode>('water');
  const [checkupArea, setCheckupArea] = useState<CheckupAreaId | null>(null);
  const [household, setHousehold] = useState<HouseholdState>(DEFAULT_HOUSEHOLD);
  const [sfxOn, setSfxOn] = useState(true);
  const [shopTab, setShopTab] = useState<'decor' | 'rooms'>('decor');
  const [mementoToast, setMementoToast] = useState<string | null>(null);
  const laserPounceCounterRef = useRef(0);
  const mementoTimerRef = useRef<number | null>(null);

  const erDialogRef = useRef<HTMLDialogElement | null>(null);
  const catStudioRef = useRef<HTMLDialogElement | null>(null);
  const roomShopRef = useRef<HTMLDialogElement | null>(null);
  const miniGameRef = useRef<HTMLDialogElement | null>(null);
  const erTitleId = useId();

  const tabRefs = useRef<Record<AppSection, HTMLButtonElement | null>>({
    room: null,
    decode: null,
    checkup: null,
    meals: null,
  });

  useDialogLightDismiss(erDialogRef);
  useDialogLightDismiss(catStudioRef);
  useDialogLightDismiss(roomShopRef);
  useDialogLightDismiss(miniGameRef);

  useEffect(() => {
    setHousehold(loadHouseholdState());
  }, []);

  const commitHousehold = useCallback((updater: (prev: HouseholdState) => HouseholdState) => {
    setHousehold((prev) => {
      const next = updater(prev);
      saveHouseholdState(next);
      return next;
    });
  }, []);

  const activeCat =
    household.cats.find((c) => c.id === household.activeCatId) ?? household.cats[0];
  const todayKey = getTodayKey();
  const todayLog =
    household.careLogs[getCareLogKey(activeCat.id, todayKey)] ?? getEmptyCareLog(todayKey);

  const handleSelectCat = useCallback(
    (catId: string) => {
      commitHousehold((prev) => ({ ...prev, activeCatId: catId }));
    },
    [commitHousehold]
  );

  const handleSaveCat = useCallback(
    (savedCat: CatEntity, isNew: boolean) => {
      commitHousehold((prev) => {
        if (isNew) {
          if (prev.cats.length >= MAX_CATS) return prev;
          return {
            ...prev,
            cats: [...prev.cats, savedCat],
            activeCatId: savedCat.id,
          };
        }
        return {
          ...prev,
          cats: prev.cats.map((c) => (c.id === savedCat.id ? savedCat : c)),
        };
      });
    },
    [commitHousehold]
  );

  const handleDeleteCat = useCallback(
    (catId: string) => {
      commitHousehold((prev) => {
        if (prev.cats.length <= 1) return prev;
        const remaining = prev.cats.filter((c) => c.id !== catId);
        return {
          ...prev,
          cats: remaining,
          activeCatId: prev.activeCatId === catId ? remaining[0].id : prev.activeCatId,
        };
      });
    },
    [commitHousehold]
  );

  const showMementoBanner = useCallback((catName: string, mementoLabel: string, emoji: string) => {
    cozySfx.playLevelUp();
    setMementoToast(`${emoji} ${catName} gifted you: ${mementoLabel}!`);
    if (mementoTimerRef.current !== null) window.clearTimeout(mementoTimerRef.current);
    mementoTimerRef.current = window.setTimeout(() => setMementoToast(null), 3800);
  }, []);

  const applyCatCareDelta = useCallback(
    (
      cat: CatEntity,
      delta: { pets?: number; hunger?: number; hydration?: number; joy?: number; xp?: number }
    ): CatEntity => {
      const nextXp = cat.bondXp + (delta.xp ?? 0);
      const nextMementos = computeUnlockedMementos(nextXp, cat.mementos);
      if (nextMementos.length > cat.mementos.length) {
        const newestId = nextMementos.find((id) => !cat.mementos.includes(id));
        const meta = MEMENTOS.find((m) => m.id === newestId);
        if (meta) {
          window.setTimeout(() => showMementoBanner(cat.name, meta.label, meta.emoji), 120);
        }
      }
      return {
        ...cat,
        petsCount: cat.petsCount + (delta.pets ?? 0),
        hunger: Math.max(25, Math.min(100, cat.hunger + (delta.hunger ?? 0))),
        hydration: Math.max(25, Math.min(100, cat.hydration + (delta.hydration ?? 0))),
        joy: Math.max(35, Math.min(100, cat.joy + (delta.joy ?? 0))),
        bondXp: nextXp,
        mementos: nextMementos,
        lastCareTs: Date.now(),
      };
    },
    [showMementoBanner]
  );

  const handlePetCat = useCallback(
    (catId: string) => {
      commitHousehold((prev) => ({
        ...prev,
        cats: prev.cats.map((c) =>
          c.id === catId ? applyCatCareDelta(c, { pets: 1, joy: 6, xp: 3 }) : c
        ),
      }));
    },
    [applyCatCareDelta, commitHousehold]
  );

  const handleLaserPounceReward = useCallback(
    (catId: string): { earnedCoin: boolean } => {
      laserPounceCounterRef.current += 1;
      const earnedCoin = laserPounceCounterRef.current % 4 === 0;
      commitHousehold((prev) => ({
        ...prev,
        fishCoins: prev.fishCoins + (earnedCoin ? 1 : 0),
        cats: prev.cats.map((c) =>
          c.id === catId ? applyCatCareDelta(c, { joy: 4, xp: 2 }) : c
        ),
      }));
      return { earnedCoin };
    },
    [applyCatCareDelta, commitHousehold]
  );

  const handleUpdateWeight = useCallback(
    (weightKg: number) => {
      commitHousehold((prev) => ({
        ...prev,
        cats: prev.cats.map((c) => (c.id === prev.activeCatId ? { ...c, weightKg } : c)),
      }));
    },
    [commitHousehold]
  );

  const handleCompleteDailyTask = useCallback(
    (
      taskKey: DailyTaskKey,
      opts?: { allowUncheck?: boolean }
    ): { earnedCoins: number; bonusAwarded: boolean; newlyDone: boolean } => {
      const logKey = getCareLogKey(activeCat.id, todayKey);
      const currentLog = household.careLogs[logKey] ?? getEmptyCareLog(todayKey);
      const wasDone = currentLog.completed[taskKey];

      if (wasDone) {
        if (opts?.allowUncheck) {
          commitHousehold((prev) => {
            const cur = prev.careLogs[logKey] ?? getEmptyCareLog(todayKey);
            return {
              ...prev,
              careLogs: {
                ...prev.careLogs,
                [logKey]: {
                  ...cur,
                  completed: { ...cur.completed, [taskKey]: false },
                },
              },
            };
          });
        } else {
          // Even if already logged today, feeding/watering still tops up cozy care meters!
          commitHousehold((prev) => ({
            ...prev,
            cats: prev.cats.map((c) =>
              c.id === activeCat.id
                ? applyCatCareDelta(c, {
                    hunger: taskKey === 'wetMeal' ? 18 : 0,
                    hydration: taskKey === 'water' ? 18 : 0,
                    joy: 4,
                    xp: 2,
                  })
                : c
            ),
          }));
        }
        return { earnedCoins: 0, bonusAwarded: false, newlyDone: false };
      }

      const taskReward = DAILY_TASKS.find((t) => t.key === taskKey)?.reward ?? 5;
      const nextCompleted = { ...currentLog.completed, [taskKey]: true };
      const allFourDone = DAILY_TASKS.every((t) => nextCompleted[t.key]);
      const bonusAwarded = allFourDone && !currentLog.bonusClaimed;
      const earnedCoins = taskReward + (bonusAwarded ? DAILY_ALL_DONE_BONUS : 0);

      commitHousehold((prev) => {
        const cur = prev.careLogs[logKey] ?? getEmptyCareLog(todayKey);
        return {
          ...prev,
          fishCoins: prev.fishCoins + earnedCoins,
          cats: prev.cats.map((c) =>
            c.id === activeCat.id
              ? applyCatCareDelta(c, {
                  hunger: taskKey === 'wetMeal' ? 35 : 0,
                  hydration: taskKey === 'water' ? 35 : 0,
                  joy: taskKey === 'play' ? 25 : 8,
                  xp: 10 + (bonusAwarded ? 12 : 0),
                })
              : c
          ),
          careLogs: {
            ...prev.careLogs,
            [logKey]: {
              ...cur,
              completed: { ...cur.completed, [taskKey]: true },
              bonusClaimed: cur.bonusClaimed || bonusAwarded,
            },
          },
        };
      });

      return { earnedCoins, bonusAwarded, newlyDone: true };
    },
    [activeCat.id, applyCatCareDelta, commitHousehold, household.careLogs, todayKey]
  );

  const handleUnlockDecor = useCallback(
    (id: ShopDecorId, cost: number) => {
      commitHousehold((prev) => {
        if (prev.unlockedDecor.includes(id) || prev.fishCoins < cost) return prev;
        return {
          ...prev,
          fishCoins: prev.fishCoins - cost,
          unlockedDecor: [...prev.unlockedDecor, id],
          placedDecor: prev.placedDecor.includes(id)
            ? prev.placedDecor
            : [...prev.placedDecor, id],
        };
      });
    },
    [commitHousehold]
  );

  const handleToggleDecorPlaced = useCallback(
    (id: ShopDecorId) => {
      commitHousehold((prev) => ({
        ...prev,
        placedDecor: prev.placedDecor.includes(id)
          ? prev.placedDecor.filter((d) => d !== id)
          : [...prev.placedDecor, id],
      }));
    },
    [commitHousehold]
  );

  const handleSelectRoomTheme = useCallback(
    (themeId: RoomThemeId, cost = 0) => {
      commitHousehold((prev) => {
        const alreadyUnlocked =
          themeId === 'custom' || cost === 0 || prev.unlockedThemes.includes(themeId);
        if (!alreadyUnlocked && prev.fishCoins < cost) return prev;
        return {
          ...prev,
          fishCoins: alreadyUnlocked ? prev.fishCoins : prev.fishCoins - cost,
          unlockedThemes: alreadyUnlocked
            ? prev.unlockedThemes
            : [...prev.unlockedThemes, themeId],
          roomTheme: themeId,
        };
      });
    },
    [commitHousehold]
  );

  const handleSaveCustomRoom = useCallback(
    (dataUrl: string) => {
      commitHousehold((prev) => ({
        ...prev,
        customRoomDataUrl: dataUrl,
        roomTheme: 'custom',
      }));
    },
    [commitHousehold]
  );

  const handleMoveCat = useCallback(
    (catId: string, pos: RoomPos) => {
      commitHousehold((prev) => ({
        ...prev,
        catPositions: { ...prev.catPositions, [catId]: pos },
      }));
    },
    [commitHousehold]
  );

  const handleMoveItem = useCallback(
    (itemId: ShopDecorId, pos: RoomPos) => {
      commitHousehold((prev) => ({
        ...prev,
        itemPositions: { ...prev.itemPositions, [itemId]: pos },
      }));
    },
    [commitHousehold]
  );

  const handleResetLayout = useCallback(() => {
    commitHousehold((prev) => ({
      ...prev,
      catPositions: {},
      itemPositions: {},
      placedDecor:
        prev.placedDecor.length > 0 ? prev.placedDecor : [...DEFAULT_PLACED_ITEMS],
    }));
  }, [commitHousehold]);

  const handleFinishMiniGame = useCallback(
    (score: number, earnedCoins: number) => {
      const logKey = getCareLogKey(activeCat.id, todayKey);
      commitHousehold((prev) => {
        const cur = prev.careLogs[logKey] ?? getEmptyCareLog(todayKey);
        const nextCompleted = { ...cur.completed, play: true };
        const allFourDone = DAILY_TASKS.every((t) => nextCompleted[t.key]);
        const bonusAwarded = allFourDone && !cur.bonusClaimed;
        const playTaskBonus = (!cur.completed.play ? 5 : 0) + (bonusAwarded ? DAILY_ALL_DONE_BONUS : 0);

        return {
          ...prev,
          fishCoins: prev.fishCoins + earnedCoins + playTaskBonus,
          miniGameBestScore: Math.max(prev.miniGameBestScore, score),
          cats: prev.cats.map((c) =>
            c.id === activeCat.id
              ? applyCatCareDelta(c, { joy: 28, xp: 14 + Math.min(12, Math.floor(score / 4)) })
              : c
          ),
          careLogs: {
            ...prev.careLogs,
            [logKey]: {
              ...cur,
              completed: nextCompleted,
              bonusClaimed: cur.bonusClaimed || bonusAwarded,
            },
          },
        };
      });
    },
    [activeCat.id, applyCatCareDelta, commitHousehold, todayKey]
  );

  const handleToggleSfx = useCallback(() => {
    setSfxOn((prev) => {
      const next = !prev;
      cozySfx.enabled = next;
      if (next) cozySfx.playTap();
      return next;
    });
  }, []);

  const selectSection = useCallback((target: AppSection, focusTab = false) => {
    setSection(target);
    const btn = tabRefs.current[target];
    if (btn && focusTab) btn.focus();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  const openShopModal = useCallback((initialTab: 'decor' | 'rooms') => {
    setShopTab(initialTab);
    roomShopRef.current?.showModal();
  }, []);

  const handleTabKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
      let nextIdx: number | null = null;
      if (e.key === 'ArrowRight') nextIdx = (index + 1) % NAV_TABS.length;
      else if (e.key === 'ArrowLeft') nextIdx = (index - 1 + NAV_TABS.length) % NAV_TABS.length;
      else if (e.key === 'Home') nextIdx = 0;
      else if (e.key === 'End') nextIdx = NAV_TABS.length - 1;
      if (nextIdx !== null) {
        e.preventDefault();
        cozySfx.playTap();
        selectSection(NAV_TABS[nextIdx].id, true);
      }
    },
    [selectSection]
  );

  return (
    <div className="app-shell">
      <a href="#atlas-main" className="skip-link visually-hidden">
        Skip to main content
      </a>

      {/* COMPACT MOBILE-FIRST TOP BAR: Multi-Cat Switcher + Fish Coins + SFX + ER */}
      <header className="sticky top-0 z-30 border-b-[2.5px] border-[var(--cocoa)] bg-[var(--paper)]">
        <div className="flex items-center justify-between gap-2 px-3 py-2">
          {/* Multi-Cat Quick Switcher Strip */}
          <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto py-0.5 min-w-0">
            {household.cats.map((cat) => {
              const active = cat.id === activeCat.id;
              return (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => {
                    cozySfx.playTap();
                    if (active) catStudioRef.current?.showModal();
                    else handleSelectCat(cat.id);
                  }}
                  title={active ? `Edit ${cat.name}` : `Switch to ${cat.name}`}
                  className={`px-btn inline-flex min-h-[34px] shrink-0 items-center gap-1.5 px-2 py-1 text-xs font-bold ${
                    active
                      ? 'bg-[var(--persimmon)] text-white'
                      : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                  }`}
                >
                  <img
                    src={getCatSpriteUrl(cat)}
                    alt=""
                    className="pixel-art h-5 w-5 rounded object-contain"
                  />
                  <span className="font-pixel max-w-[66px] truncate">{cat.name}</span>
                </button>
              );
            })}

            {household.cats.length < MAX_CATS && (
              <button
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  catStudioRef.current?.showModal();
                }}
                aria-label="Add another cat or upload photo"
                title="Add cat / Photo → Pixel Cat"
                className="px-btn flex h-[34px] w-[34px] shrink-0 items-center justify-center bg-[var(--paper)] text-[var(--matcha)]"
              >
                <Plus className="h-4 w-4 stroke-[2.5]" aria-hidden="true" />
              </button>
            )}
          </div>

          {/* Right Utility Strip */}
          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                cozySfx.playTap();
                openShopModal('decor');
              }}
              title="Fish Coins — tap to open Cozy Shop"
              className="px-btn inline-flex min-h-[34px] items-center gap-1 bg-[var(--yuzu-soft)] px-2 py-1 font-pixel text-xs font-bold text-[var(--ink)] tabular-nums"
            >
              <span aria-hidden="true">🐟</span>
              <span>{household.fishCoins}</span>
            </button>

            <button
              type="button"
              onClick={handleToggleSfx}
              aria-label={sfxOn ? 'Mute sound effects' : 'Enable sound effects'}
              className="px-btn flex h-[34px] w-[34px] items-center justify-center bg-[var(--paper)] text-[var(--ink-soft)]"
            >
              {sfxOn ? (
                <Volume2 className="h-4 w-4" aria-hidden="true" />
              ) : (
                <VolumeX className="h-4 w-4 opacity-55" aria-hidden="true" />
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                cozySfx.playAlert();
                erDialogRef.current?.showModal();
              }}
              className="px-btn inline-flex min-h-[34px] items-center gap-1 bg-[var(--vermilion)] px-2 py-1 font-pixel text-xs font-bold text-white"
            >
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>ER</span>
            </button>
          </div>
        </div>
      </header>

      {/* MEMENTO / BOND LEVEL-UP CELEBRATION BANNER */}
      {mementoToast && (
        <div
          role="status"
          className="fixed top-14 left-1/2 z-50 -translate-x-1/2 whitespace-nowrap rounded-2xl border-[2.5px] border-[var(--cocoa)] bg-[var(--yuzu)] px-4 py-2 font-pixel text-xs font-bold text-white shadow-[0_4px_0_#4a3328]"
        >
          {mementoToast}
        </div>
      )}

      {/* MAIN SCROLLABLE MOBILE CONTENT */}
      <main
        id="atlas-main"
        tabIndex={-1}
        className="flex-1 px-3 pt-3 pb-5 focus:outline-none"
      >
        <div role="tabpanel" id={`panel-${section}`} aria-labelledby={`tab-${section}`}>
          {section === 'room' && (
            <CozyCatRoom
              household={household}
              activeCat={activeCat}
              todayLog={todayLog}
              onSelectCat={handleSelectCat}
              onPetCat={handlePetCat}
              onCompleteDailyTask={handleCompleteDailyTask}
              onLaserPounceReward={handleLaserPounceReward}
              onUnlockDecor={handleUnlockDecor}
              onToggleDecorPlaced={handleToggleDecorPlaced}
              onMoveCat={handleMoveCat}
              onMoveItem={handleMoveItem}
              onResetLayout={handleResetLayout}
              onOpenRoomThemes={() => openShopModal('rooms')}
              onOpenMiniGame={() => miniGameRef.current?.showModal()}
            />
          )}

          {section === 'decode' && (
            <DecodeCatLab
              cat={activeCat}
              subMode={decodeMode}
              onChangeSubMode={setDecodeMode}
              onOpenCheckup={() => selectSection('checkup')}
            />
          )}

          {section === 'checkup' && (
            <QuickCheckup
              household={household}
              cat={activeCat}
              initialArea={checkupArea}
              onClearInitialArea={() => setCheckupArea(null)}
              onOpenErModal={() => erDialogRef.current?.showModal()}
            />
          )}

          {section === 'meals' && (
            <BowlAndSafeLab
              cat={activeCat}
              subMode={mealsMode}
              onChangeSubMode={setMealsMode}
              onUpdateWeight={handleUpdateWeight}
            />
          )}
        </div>
      </main>

      {/* NATIVE MOBILE-APP BOTTOM TAB DOCK */}
      <nav
        aria-label="Primary navigation"
        className="sticky bottom-0 z-30 border-t-[2.5px] border-[var(--cocoa)] bg-[var(--paper)] pb-[env(safe-area-inset-bottom)]"
      >
        <div role="tablist" aria-label="Feline Atlas sections" className="grid grid-cols-4">
          {NAV_TABS.map((tab, idx) => {
            const Icon = tab.icon;
            const active = section === tab.id;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[tab.id] = el;
                }}
                type="button"
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={active}
                tabIndex={active ? 0 : -1}
                onClick={() => {
                  cozySfx.playTap();
                  selectSection(tab.id);
                }}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
                className={`px-dock-tab flex flex-col items-center justify-center gap-0.5 py-2.5 cursor-pointer transition-colors ${
                  active
                    ? 'bg-[var(--persimmon-soft)] text-[var(--persimmon)]'
                    : 'text-[var(--ink-soft)] hover:text-[var(--ink)]'
                }`}
              >
                <Icon className="h-5 w-5 shrink-0" aria-hidden={true} />
                <span className="font-pixel text-[11px] font-bold leading-none">{tab.label}</span>
              </button>
            );
          })}
        </div>
      </nav>

      {/* Native Sheet 1: Multi-Cat Studio & Photo -> Pixel Cat */}
      <CatStudioDialog
        dialogRef={catStudioRef}
        cats={household.cats}
        activeCatId={activeCat.id}
        onSelectCat={handleSelectCat}
        onSaveCat={handleSaveCat}
        onDeleteCat={handleDeleteCat}
      />

      {/* Native Sheet 2: Cozy Room Shop & Photo -> Pixel Room */}
      <RoomShopDialog
        dialogRef={roomShopRef}
        household={household}
        activeTab={shopTab}
        onChangeTab={setShopTab}
        onUnlockDecor={handleUnlockDecor}
        onToggleDecorPlaced={handleToggleDecorPlaced}
        onSelectRoomTheme={handleSelectRoomTheme}
        onSaveCustomRoom={handleSaveCustomRoom}
      />

      {/* Native Modal: Playable Taiyaki Catch Mini-Game */}
      <CatMiniGame
        dialogRef={miniGameRef}
        cat={activeCat}
        bestScore={household.miniGameBestScore}
        onFinishRound={handleFinishMiniGame}
        onOpenShop={() => openShopModal('decor')}
      />

      {/* Native Sheet 3: 3 Never-Wait ER Signs */}
      <dialog
        ref={erDialogRef}
        aria-labelledby={erTitleId}
        {...({ closedby: 'any' } as Record<string, string>)}
      >
        <div className="p-5 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <span className="hanko-stamp bg-[var(--vermilion)] text-white border-[var(--cocoa)]">
                GO TO ER IMMEDIATELY
              </span>
              <h1 id={erTitleId} className="font-pixel text-xl font-bold text-[var(--ink)]">
                3 Signs Never to Wait On
              </h1>
            </div>
            <form method="dialog">
              <button
                type="submit"
                aria-label="Close emergency signs"
                className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)]"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </form>
          </div>

          <ol className="space-y-2.5">
            {EMERGENCY_SIGNS.map((sign) => (
              <li
                key={sign.number}
                className="flex items-start gap-3 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--vermilion-soft)] p-3.5"
              >
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border-2 border-[var(--cocoa)] bg-[var(--vermilion)] font-pixel text-xs font-bold text-white">
                  {sign.number}
                </span>
                <div>
                  <div className="text-sm font-extrabold text-[var(--ink)]">{sign.title}</div>
                  <p className="mt-0.5 text-xs font-semibold leading-relaxed text-[var(--ink-soft)]">
                    {sign.detail}
                  </p>
                </div>
              </li>
            ))}
          </ol>

          <div className="flex items-center gap-2 pt-1">
            <button
              type="button"
              onClick={() => {
                erDialogRef.current?.close();
                selectSection('checkup');
              }}
              className="px-btn min-h-[42px] flex-1 bg-[var(--cocoa)] px-4 py-2 font-pixel text-xs font-bold text-[var(--paper)]"
            >
              Open Guided Checkup
            </button>
            <form method="dialog">
              <button
                type="submit"
                className="px-btn min-h-[42px] bg-[var(--paper-warm)] px-4 py-2 font-pixel text-xs font-bold text-[var(--ink)]"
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
