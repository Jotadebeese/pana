'use client';

import React, { useEffect, useId, useRef, useState } from 'react';
import { Camera, Check, Loader2, Lock, RefreshCw, Sparkles, X } from 'lucide-react';
import type { HouseholdState, RoomThemeId, ShopDecorId } from '@/types/feline';
import { PRESET_ROOMS, SHOP_DECOR_ITEMS } from '@/lib/catStore';
import { convertPhotoToPixelRoom, preparePhotoForAI } from '@/lib/pixelConverter';
import { cozySfx } from '@/lib/cozyAudio';

interface RoomShopDialogProps {
  dialogRef: React.RefObject<HTMLDialogElement | null>;
  household: HouseholdState;
  activeTab: 'decor' | 'rooms';
  onChangeTab: (tab: 'decor' | 'rooms') => void;
  onUnlockDecor: (id: ShopDecorId, cost: number) => void;
  onToggleDecorPlaced: (id: ShopDecorId) => void;
  onSelectRoomTheme: (themeId: RoomThemeId, cost?: number) => void;
  onSaveCustomRoom: (dataUrl: string) => void;
}

export function RoomShopDialog({
  dialogRef,
  household,
  activeTab,
  onChangeTab,
  onUnlockDecor,
  onToggleDecorPlaced,
  onSelectRoomTheme,
  onSaveCustomRoom,
}: RoomShopDialogProps) {
  const titleId = useId();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const tab = activeTab;
  const setTab = onChangeTab;
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [sourceThumbUrl, setSourceThumbUrl] = useState<string | null>(null);
  const [previewRoomUrl, setPreviewRoomUrl] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [roomError, setRoomError] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const generatePixelRoomFromBase64 = async (imageBase64: string) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setGenerating(true);
    setRoomError(null);

    try {
      const res = await fetch('/api/pixel-art', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: 'room', imageBase64 }),
        signal: controller.signal,
      });

      const data = (await res.json()) as { dataUrl?: string; error?: string };
      if (!res.ok || !data.dataUrl) {
        throw new Error(data.error || 'Could not paint your pixel room right now.');
      }

      setPreviewRoomUrl(data.dataUrl);
      cozySfx.playBell();
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      setRoomError(
        err instanceof Error
          ? err.message
          : 'Could not paint your room right now — try again or use the offline filter.'
      );
    } finally {
      setGenerating(false);
    }
  };

  const handleRoomFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    cozySfx.playTap();
    setSourceFile(file);
    setPreviewRoomUrl(null);
    setRoomError(null);
    setGenerating(true);

    try {
      const compactBase64 = await preparePhotoForAI(file, 768);
      setSourceThumbUrl(compactBase64);
      await generatePixelRoomFromBase64(compactBase64);
    } catch {
      setGenerating(false);
      setRoomError('Could not read that photo — please try a JPG or PNG.');
    }
  };

  const handleOfflineFallback = async () => {
    if (!sourceFile) return;
    cozySfx.playTap();
    setRoomError(null);
    setGenerating(true);
    try {
      const dataUrl = await convertPhotoToPixelRoom(sourceFile, {
        palette: 'kyoto_warm',
        chunkiness: 'cozy',
      });
      setPreviewRoomUrl(dataUrl);
    } catch {
      setRoomError('Could not process that photo.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="mobile-sheet"
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="max-h-[88dvh] overflow-y-auto p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 id={titleId} className="font-pixel text-xl font-bold text-[var(--ink)]">
                Cozy Room Shop
              </h1>
              <span className="inline-flex items-center gap-1 rounded-lg border-2 border-[var(--cocoa)] bg-[var(--yuzu-soft)] px-2 py-0.5 font-pixel text-xs font-bold text-[var(--ink)] tabular-nums">
                🐟 {household.fishCoins}
              </span>
            </div>
            <p className="text-xs font-semibold text-[var(--ink-muted)]">
              Spend Fish Coins from Taiyaki Catch &amp; daily care, or paint your own room!
            </p>
          </div>

          <form method="dialog">
            <button
              type="submit"
              aria-label="Close room shop"
              className="px-btn flex h-8 w-8 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </form>
        </div>

        {/* Sub-tabs */}
        <div className="grid grid-cols-2 gap-1.5 rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] p-1">
          <button
            type="button"
            onClick={() => {
              cozySfx.playTap();
              setTab('decor');
            }}
            className={`min-h-[36px] rounded-lg font-pixel text-xs font-bold cursor-pointer ${
              tab === 'decor'
                ? 'bg-[var(--persimmon)] text-white shadow-[0_2px_0_#4a3328]'
                : 'text-[var(--ink-soft)]'
            }`}
          >
            🛋️ Furniture &amp; Toys
          </button>
          <button
            type="button"
            onClick={() => {
              cozySfx.playTap();
              setTab('rooms');
            }}
            className={`min-h-[36px] rounded-lg font-pixel text-xs font-bold cursor-pointer ${
              tab === 'rooms'
                ? 'bg-[var(--persimmon)] text-white shadow-[0_2px_0_#4a3328]'
                : 'text-[var(--ink-soft)]'
            }`}
          >
            🏡 Rooms &amp; Upload
          </button>
        </div>

        {tab === 'decor' ? (
          <div className="grid grid-cols-2 gap-2.5">
            {SHOP_DECOR_ITEMS.map((item) => {
              const unlocked = item.cost === 0 || household.unlockedDecor.includes(item.id);
              const placed = household.placedDecor.includes(item.id);
              const canAfford = household.fishCoins >= item.cost;

              return (
                <div
                  key={item.id}
                  className={`px-card flex flex-col justify-between p-3 space-y-2.5 ${
                    placed ? 'bg-[var(--matcha-soft)]' : 'bg-[var(--paper)]'
                  }`}
                >
                  <div className="flex flex-col items-center text-center gap-1.5">
                    <div className="flex h-20 w-20 items-center justify-center rounded-xl border-2 border-[var(--cocoa)]/20 bg-white/80 p-1.5">
                      <img
                        src={item.sprite}
                        alt=""
                        className="pixel-art h-full w-full object-contain"
                      />
                    </div>
                    <div className="font-pixel text-xs font-bold text-[var(--ink)]">
                      {item.label}
                    </div>
                    <p className="text-[11px] font-semibold leading-snug text-[var(--ink-muted)]">
                      {item.description}
                    </p>
                  </div>

                  {unlocked ? (
                    <button
                      type="button"
                      onClick={() => {
                        cozySfx.playTap();
                        onToggleDecorPlaced(item.id);
                      }}
                      className={`px-btn inline-flex min-h-[34px] w-full items-center justify-center gap-1 font-pixel text-xs font-bold ${
                        placed
                          ? 'bg-[var(--matcha)] text-white'
                          : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                      }`}
                    >
                      {placed ? (
                        <>
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>In Room</span>
                        </>
                      ) : (
                        <span>Place in Room</span>
                      )}
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={!canAfford}
                      onClick={() => {
                        cozySfx.playBell();
                        onUnlockDecor(item.id, item.cost);
                      }}
                      className={`px-btn inline-flex min-h-[34px] w-full items-center justify-center gap-1 font-pixel text-xs font-bold ${
                        canAfford
                          ? 'bg-[var(--yuzu)] text-white'
                          : 'bg-[var(--paper-warm)] text-[var(--ink-muted)] opacity-65 cursor-not-allowed'
                      }`}
                    >
                      {!canAfford && <Lock className="h-3 w-3" aria-hidden="true" />}
                      <span>Buy · 🐟 {item.cost}</span>
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="space-y-4">
            {/* AI Photo -> Cozy 16-Bit Pixel Room */}
            <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--persimmon-soft)] p-3.5 space-y-3">
              <div className="flex items-center justify-between gap-2.5">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 font-pixel text-xs font-bold text-[var(--ink)]">
                    <Sparkles className="h-3.5 w-3.5 text-[var(--persimmon)]" aria-hidden="true" />
                    <span>AI Photo → 16-Bit Pixel Room</span>
                  </div>
                  <p className="mt-0.5 text-[11px] font-semibold leading-snug text-[var(--ink-soft)]">
                    Upload your living room, windowsill, or garden — AI redraws it as cozy Japanese
                    pixel art!
                  </p>
                </div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  onChange={handleRoomFileChange}
                  className="hidden"
                />
                <button
                  type="button"
                  disabled={generating}
                  onClick={() => fileInputRef.current?.click()}
                  className="px-btn shrink-0 inline-flex min-h-[38px] items-center gap-1.5 bg-[var(--persimmon)] px-3 py-1.5 font-pixel text-xs font-bold text-white disabled:opacity-60"
                >
                  {generating ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{generating ? 'Painting...' : 'Photo'}</span>
                </button>
              </div>

              {generating && (
                <div className="flex items-center gap-3 rounded-xl border-2 border-[var(--cocoa)]/20 bg-white/85 p-3">
                  {sourceThumbUrl && (
                    <img
                      src={sourceThumbUrl}
                      alt="Uploaded room"
                      className="h-16 w-12 shrink-0 rounded-lg border-2 border-[var(--cocoa)] object-cover opacity-70"
                    />
                  )}
                  <div className="space-y-1">
                    <div className="flex items-center gap-1.5 font-pixel text-xs font-bold text-[var(--persimmon)]">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      <span>Painting your 16-bit cozy room...</span>
                    </div>
                    <p className="text-[11px] font-semibold text-[var(--ink-muted)]">
                      Takes ~10–14s · keeping floor space tidy for your cats!
                    </p>
                  </div>
                </div>
              )}

              {previewRoomUrl && !generating && (
                <div className="space-y-2.5 border-t border-[var(--cocoa)]/15 pt-3">
                  <div className="flex items-start gap-3">
                    <img
                      src={previewRoomUrl}
                      alt="AI 16-bit pixel room preview"
                      className="pixel-art h-32 w-24 shrink-0 rounded-lg border-2 border-[var(--cocoa)] object-cover shadow-[0_3px_0_#4a3328]"
                    />
                    <div className="flex-1 space-y-2">
                      <div className="font-pixel text-xs font-bold text-[var(--matcha)]">
                        ★ Your 16-bit room is ready!
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          cozySfx.playPet();
                          onSaveCustomRoom(previewRoomUrl);
                          setSourceFile(null);
                          setSourceThumbUrl(null);
                          setPreviewRoomUrl(null);
                          dialogRef.current?.close();
                        }}
                        className="px-btn min-h-[38px] w-full bg-[var(--matcha)] py-1.5 font-pixel text-xs font-bold text-white"
                      >
                        Use My Pixel Room!
                      </button>
                      {sourceThumbUrl && (
                        <button
                          type="button"
                          onClick={() => {
                            cozySfx.playTap();
                            generatePixelRoomFromBase64(sourceThumbUrl);
                          }}
                          className="px-btn inline-flex min-h-[32px] w-full items-center justify-center gap-1 bg-[var(--paper-warm)] py-1 font-pixel text-[11px] font-bold text-[var(--ink)]"
                        >
                          <RefreshCw className="h-3 w-3" aria-hidden="true" />
                          <span>Redraw Another Take</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {roomError && (
                <div className="rounded-lg border-2 border-[var(--vermilion)]/40 bg-[var(--vermilion-soft)] p-2.5 space-y-1.5">
                  <p className="text-xs font-bold text-[var(--vermilion)]">{roomError}</p>
                  {sourceFile && (
                    <button
                      type="button"
                      onClick={handleOfflineFallback}
                      className="font-pixel text-[11px] font-bold text-[var(--ink)] underline cursor-pointer"
                    >
                      Use instant offline pixel filter instead
                    </button>
                  )}
                </div>
              )}
            </div>

            {/* Built-In Cozy Pixel Rooms */}
            <div className="grid grid-cols-2 gap-2.5">
              {PRESET_ROOMS.map((theme) => {
                const unlocked = theme.cost === 0 || household.unlockedThemes.includes(theme.id);
                const active = household.roomTheme === theme.id;
                const canAfford = household.fishCoins >= theme.cost;

                return (
                  <div
                    key={theme.id}
                    className={`px-card overflow-hidden p-2 space-y-2 ${
                      active ? 'bg-[var(--persimmon-soft)]' : 'bg-[var(--paper)]'
                    }`}
                  >
                    <img
                      src={theme.bgImage}
                      alt=""
                      className="pixel-art h-24 w-full rounded-lg border-2 border-[var(--cocoa)] object-cover"
                    />
                    <div className="px-0.5">
                      <div className="font-pixel text-xs font-bold text-[var(--ink)]">
                        {theme.label}
                      </div>
                      <div className="text-[10px] font-semibold text-[var(--ink-muted)] truncate">
                        {theme.subtitle}
                      </div>
                    </div>
                    {unlocked ? (
                      <button
                        type="button"
                        onClick={() => {
                          cozySfx.playTap();
                          onSelectRoomTheme(theme.id);
                        }}
                        className={`px-btn min-h-[32px] w-full font-pixel text-xs font-bold ${
                          active
                            ? 'bg-[var(--persimmon)] text-white'
                            : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                        }`}
                      >
                        {active ? 'Active' : 'Use Room'}
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={!canAfford}
                        onClick={() => {
                          cozySfx.playBell();
                          onSelectRoomTheme(theme.id, theme.cost);
                        }}
                        className={`px-btn min-h-[32px] w-full font-pixel text-xs font-bold ${
                          canAfford
                            ? 'bg-[var(--yuzu)] text-white'
                            : 'bg-[var(--paper-warm)] text-[var(--ink-muted)] opacity-65'
                        }`}
                      >
                        Unlock · 🐟 {theme.cost}
                      </button>
                    )}
                  </div>
                );
              })}

              {household.customRoomDataUrl && (
                <div
                  className={`px-card overflow-hidden p-2 space-y-2 ${
                    household.roomTheme === 'custom'
                      ? 'bg-[var(--persimmon-soft)]'
                      : 'bg-[var(--paper)]'
                  }`}
                >
                  <img
                    src={household.customRoomDataUrl}
                    alt=""
                    className="pixel-art h-24 w-full rounded-lg border-2 border-[var(--cocoa)] object-cover"
                  />
                  <div className="px-0.5">
                    <div className="font-pixel text-xs font-bold text-[var(--ink)]">
                      My Photo Room
                    </div>
                    <div className="text-[10px] font-semibold text-[var(--ink-muted)]">
                      Custom 16-bit art
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      cozySfx.playTap();
                      onSelectRoomTheme('custom');
                    }}
                    className={`px-btn min-h-[32px] w-full font-pixel text-xs font-bold ${
                      household.roomTheme === 'custom'
                        ? 'bg-[var(--persimmon)] text-white'
                        : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                    }`}
                  >
                    {household.roomTheme === 'custom' ? 'Active' : 'Use Room'}
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </dialog>
  );
}
