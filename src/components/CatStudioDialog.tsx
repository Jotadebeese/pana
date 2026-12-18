'use client';

import React, { useEffect, useId, useRef, useState } from 'react';
import { Camera, Loader2, Plus, RefreshCw, Sparkles, Trash2, X } from 'lucide-react';
import type {
  CatAgeStage,
  CatCoatId,
  CatEntity,
  CatSex,
  CustomCatSprites,
  MementoId,
} from '@/types/feline';
import {
  createFreshCat,
  getCatBondLevel,
  getCatSpriteUrl,
  MAX_CATS,
  MEMENTOS,
  PRESET_COATS,
  type CatSpritePose,
} from '@/lib/catStore';
import { preparePhotoForAI } from '@/lib/pixelConverter';
import { cozySfx } from '@/lib/cozyAudio';

type PreviewPose = 'sit' | 'walk' | 'sleep';

const PREVIEW_POSES: Array<{ id: PreviewPose; label: string }> = [
  { id: 'sit', label: 'Sit' },
  { id: 'walk', label: 'Walk' },
  { id: 'sleep', label: 'Sleep' },
];

const MEMENTO_SHORT_NAME: Record<MementoId, string> = {
  bell: 'Bell',
  origami_fish: 'Taiyaki',
  sakura_petal: 'Sakura',
  matcha_whisk: 'Matcha',
  golden_maneki: 'Charm',
};

interface CatStudioDialogProps {
  dialogRef: React.RefObject<HTMLDialogElement | null>;
  cats: CatEntity[];
  activeCatId: string;
  onSelectCat: (catId: string) => void;
  onSaveCat: (cat: CatEntity, isNew: boolean) => void;
  onDeleteCat: (catId: string) => void;
}

export function CatStudioDialog({
  dialogRef,
  cats,
  activeCatId,
  onSelectCat,
  onSaveCat,
  onDeleteCat,
}: CatStudioDialogProps) {
  const titleId = useId();
  const nameInputId = useId();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const activeCat = cats.find((c) => c.id === activeCatId) ?? cats[0];

  const [isAddingNew, setIsAddingNew] = useState(false);
  const [draftName, setDraftName] = useState(activeCat.name);
  const [draftCoat, setDraftCoat] = useState<CatCoatId>(activeCat.coat);
  const [draftCustomUrl, setDraftCustomUrl] = useState<string | undefined>(
    activeCat.customSpriteDataUrl
  );
  const [draftCustomSprites, setDraftCustomSprites] = useState<CustomCatSprites | undefined>(
    activeCat.customSprites
  );
  const [draftSex, setDraftSex] = useState<CatSex>(activeCat.sex);
  const [draftAge, setDraftAge] = useState<CatAgeStage>(activeCat.ageStage);

  const [previewPose, setPreviewPose] = useState<PreviewPose>('sit');
  const [walkFrame, setWalkFrame] = useState<0 | 1>(0);
  const [isBlinking, setIsBlinking] = useState(false);
  const [isDialogOpen, setIsDialogOpen] = useState(false);

  const [sourceThumbUrl, setSourceThumbUrl] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [justGenerated, setJustGenerated] = useState(false);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [selectedMementoId, setSelectedMementoId] = useState<MementoId | null>(null);

  // Track native <dialog open> attribute so preview timers pause while closed
  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    const syncOpen = () => setIsDialogOpen(el.open);
    syncOpen();
    const observer = new MutationObserver(syncOpen);
    observer.observe(el, { attributes: true, attributeFilter: ['open'] });
    return () => observer.disconnect();
  }, [dialogRef]);

  useEffect(() => {
    if (!isAddingNew && activeCat) {
      setDraftName(activeCat.name);
      setDraftCoat(activeCat.coat);
      setDraftCustomUrl(activeCat.customSpriteDataUrl);
      setDraftCustomSprites(activeCat.customSprites);
      setDraftSex(activeCat.sex);
      setDraftAge(activeCat.ageStage);
      setPreviewPose('sit');
      setSourceThumbUrl(null);
      setJustGenerated(false);
      setPhotoError(null);
    }
  }, [activeCat, isAddingNew]);

  useEffect(() => {
    setSelectedMementoId(null);
  }, [activeCat.id, isAddingNew]);

  // Cycle walk1 <-> walk2 live when Walk preview or the 3-pose custom strip is visible
  useEffect(() => {
    if (!isDialogOpen || generating) return;
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      setWalkFrame(0);
      return;
    }

    const customHasWalkCycle = Boolean(draftCustomSprites?.walk1 && draftCustomSprites?.walk2);
    const topNeedsWalkCycle =
      previewPose === 'walk' && (draftCoat !== 'custom' || customHasWalkCycle);
    const stripNeedsWalkCycle = customHasWalkCycle;

    if (!topNeedsWalkCycle && !stripNeedsWalkCycle) {
      setWalkFrame(0);
      return;
    }

    const id = window.setInterval(() => {
      setWalkFrame((prev) => (prev === 0 ? 1 : 0));
    }, 260);
    return () => window.clearInterval(id);
  }, [isDialogOpen, generating, previewPose, draftCoat, draftCustomSprites]);

  // Gentle periodic eye blink on preset coats while sitting in preview
  useEffect(() => {
    if (!isDialogOpen || generating || previewPose !== 'sit' || draftCoat === 'custom') {
      setIsBlinking(false);
      return;
    }
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      setIsBlinking(false);
      return;
    }

    let timeoutId: number | undefined;
    const intervalId = window.setInterval(() => {
      setIsBlinking(true);
      timeoutId = window.setTimeout(() => setIsBlinking(false), 170);
    }, 3400);
    return () => {
      window.clearInterval(intervalId);
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
      setIsBlinking(false);
    };
  }, [isDialogOpen, generating, previewPose, draftCoat]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const generatePixelCatFromBase64 = async (imageBase64: string) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setGenerating(true);
    setJustGenerated(false);
    setPhotoError(null);

    try {
      const res = await fetch('/api/pixel-art', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: 'cat', imageBase64 }),
        signal: controller.signal,
      });

      const data = (await res.json()) as {
        dataUrl?: string;
        sprites?: CustomCatSprites;
        error?: string;
      };
      const primaryUrl = data.dataUrl ?? data.sprites?.sit;
      if (!res.ok || !primaryUrl) {
        throw new Error(data.error || 'Could not generate pixel cat right now.');
      }

      setDraftCustomUrl(primaryUrl);
      setDraftCustomSprites(data.sprites);
      setDraftCoat('custom');
      setPreviewPose(data.sprites?.walk1 ? 'walk' : 'sit');
      setJustGenerated(true);
      cozySfx.playBell();
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      setPhotoError(
        err instanceof Error
          ? err.message
          : 'Could not generate your pixel cat — try another clear photo.'
      );
    } finally {
      setGenerating(false);
    }
  };

  const handleStartAddCat = () => {
    abortRef.current?.abort();
    cozySfx.playBell();
    setIsAddingNew(true);
    setDraftName('');
    setDraftCoat(PRESET_COATS[cats.length % PRESET_COATS.length].id);
    setDraftCustomUrl(undefined);
    setDraftCustomSprites(undefined);
    setDraftSex('girl');
    setDraftAge('adult');
    setPreviewPose('sit');
    setSourceThumbUrl(null);
    setGenerating(false);
    setJustGenerated(false);
    setPhotoError(null);
  };

  const handlePickExistingCat = (cat: CatEntity) => {
    abortRef.current?.abort();
    cozySfx.playTap();
    setGenerating(false);
    setIsAddingNew(false);
    onSelectCat(cat.id);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    cozySfx.playTap();
    setPhotoError(null);
    setGenerating(true);

    try {
      const compactBase64 = await preparePhotoForAI(file, 768);
      setSourceThumbUrl(compactBase64);
      await generatePixelCatFromBase64(compactBase64);
    } catch {
      setGenerating(false);
      setPhotoError('Could not read that photo — please try a JPG or PNG.');
    }
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (generating) return;

    const cleanName = draftName.trim().slice(0, 16) || (isAddingNew ? 'Yuzu' : activeCat.name);
    const resolvedCustomUrl = draftCustomUrl ?? draftCustomSprites?.sit;
    const resolvedCoat: CatCoatId =
      draftCoat === 'custom' && resolvedCustomUrl
        ? 'custom'
        : draftCoat === 'custom'
          ? 'tabby'
          : draftCoat;
    const resolvedCustomSprites = draftCoat === 'custom' ? draftCustomSprites : undefined;

    const saved: CatEntity = isAddingNew
      ? createFreshCat({
          id: `cat-${Date.now()}`,
          name: cleanName,
          coat: resolvedCoat,
          customSpriteDataUrl: resolvedCustomUrl,
          customSprites: resolvedCustomSprites,
          sex: draftSex,
          ageStage: draftAge,
          weightKg: draftAge === 'kitten' ? 2.2 : 4.4,
          petsCount: 0,
        })
      : {
          ...activeCat,
          name: cleanName,
          coat: resolvedCoat,
          customSpriteDataUrl: resolvedCustomUrl,
          customSprites: resolvedCustomSprites,
          sex: draftSex,
          ageStage: draftAge,
        };

    cozySfx.playPet();
    onSaveCat(saved, isAddingNew);
    setIsAddingNew(false);
    dialogRef.current?.close();
  };

  const handleDialogClose = () => {
    abortRef.current?.abort();
    setGenerating(false);
    setIsAddingNew(false);
    setSelectedMementoId(null);
    setDraftName(activeCat.name);
    setDraftCoat(activeCat.coat);
    setDraftCustomUrl(activeCat.customSpriteDataUrl);
    setDraftCustomSprites(activeCat.customSprites);
    setDraftSex(activeCat.sex);
    setDraftAge(activeCat.ageStage);
    setPreviewPose('sit');
    setSourceThumbUrl(null);
    setJustGenerated(false);
    setPhotoError(null);
  };

  const bond = getCatBondLevel(activeCat.bondXp);
  const unlockedMementos = new Set<MementoId>(
    MEMENTOS.filter(
      (m) => activeCat.mementos.includes(m.id) || activeCat.bondXp >= m.xpRequired
    ).map((m) => m.id)
  );
  const selectedMemento = selectedMementoId
    ? MEMENTOS.find((m) => m.id === selectedMementoId) ?? null
    : null;
  const selectedMementoUnlocked = selectedMemento
    ? unlockedMementos.has(selectedMemento.id)
    : false;

  const hasMultiPosePreview =
    draftCoat !== 'custom' ||
    Boolean(draftCustomSprites?.walk1 || draftCustomSprites?.walk2 || draftCustomSprites?.sleep);

  const draftPreviewCat: CatEntity = {
    ...activeCat,
    coat: draftCoat,
    customSpriteDataUrl: draftCustomUrl ?? draftCustomSprites?.sit,
    customSprites: draftCustomSprites,
  };

  const resolvedPreviewPose: CatSpritePose = !hasMultiPosePreview
    ? 'sit'
    : previewPose === 'walk'
      ? walkFrame === 0
        ? 'walk1'
        : 'walk2'
      : previewPose === 'sleep'
        ? 'sleep'
        : isBlinking
          ? 'blink'
          : 'sit';

  const previewSprite = getCatSpriteUrl(draftPreviewCat, resolvedPreviewPose);

  const customStripWalkSrc = draftCustomSprites
    ? walkFrame === 0
      ? draftCustomSprites.walk1 ?? draftCustomSprites.sit
      : draftCustomSprites.walk2 ?? draftCustomSprites.walk1 ?? draftCustomSprites.sit
    : undefined;

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={handleDialogClose}
      className="mobile-sheet"
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="max-h-[88dvh] overflow-y-auto p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id={titleId} className="font-pixel text-xl font-bold text-[var(--ink)]">
              My Cats ({cats.length}/{MAX_CATS})
            </h2>
            <p className="text-xs font-semibold text-[var(--ink-muted)]">
              Upload a photo of your real cat to draw their own animated 16-bit pixel sprite set!
            </p>
          </div>
          <form method="dialog">
            <button
              type="submit"
              aria-label="Close cat studio"
              className="px-btn flex h-9 w-9 shrink-0 items-center justify-center bg-[var(--paper-warm)] text-[var(--ink)]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </form>
        </div>

        {/* Multi-Cat Household Strip */}
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Household cats">
          {cats.map((cat) => {
            const selected = !isAddingNew && cat.id === activeCat.id;
            return (
              <button
                key={cat.id}
                type="button"
                aria-pressed={selected}
                onClick={() => handlePickExistingCat(cat)}
                className={`px-btn inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-bold ${
                  selected
                    ? 'bg-[var(--persimmon)] text-white'
                    : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                }`}
              >
                <img
                  src={getCatSpriteUrl(cat)}
                  alt=""
                  className="pixel-art h-6 w-6 rounded object-contain"
                />
                <span className="font-pixel">{cat.name}</span>
              </button>
            );
          })}

          {cats.length < MAX_CATS && (
            <button
              type="button"
              aria-pressed={isAddingNew}
              onClick={handleStartAddCat}
              className={`px-btn inline-flex items-center gap-1 px-2.5 py-1.5 font-pixel text-xs font-bold ${
                isAddingNew
                  ? 'bg-[var(--matcha)] text-white'
                  : 'bg-[var(--paper)] text-[var(--matcha)]'
              }`}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Add Cat</span>
            </button>
          )}
        </div>

        <form
          onSubmit={handleSave}
          className="space-y-4 border-t-2 border-dashed border-[var(--cocoa)]/15 pt-4"
        >
          {/* Live Animated Cat Sprite Preview + Name */}
          <div className="flex items-start gap-3.5">
            <div className="relative flex h-24 w-24 shrink-0 items-center justify-center rounded-2xl border-2 border-[var(--cocoa)] bg-gradient-to-b from-[#FDF5E2] to-[#EAD7B2] p-2 shadow-[0_3px_0_#4a3328]">
              {generating ? (
                <div className="flex flex-col items-center justify-center gap-1.5 text-center">
                  <Loader2
                    className="h-7 w-7 animate-spin text-[var(--persimmon)]"
                    aria-hidden="true"
                  />
                  <span className="font-pixel text-[10px] font-bold text-[var(--ink-soft)]">
                    Drawing...
                  </span>
                </div>
              ) : (
                <img
                  src={previewSprite}
                  alt={`${draftName.trim() || activeCat.name} ${previewPose} preview`}
                  className={`pixel-art h-full w-full object-contain ${
                    hasMultiPosePreview && previewPose === 'sleep'
                      ? 'anim-cat-sleep'
                      : hasMultiPosePreview && previewPose === 'walk'
                        ? ''
                        : 'anim-cat-breathe'
                  }`}
                  style={
                    hasMultiPosePreview && previewPose === 'walk' && walkFrame === 1
                      ? { transform: 'translateY(-1.5px)' }
                      : undefined
                  }
                />
              )}
            </div>

            <div className="min-w-0 flex-1 space-y-1.5">
              <label
                htmlFor={nameInputId}
                className="block font-pixel text-xs font-bold text-[var(--ink)]"
              >
                {isAddingNew ? 'New Cat’s Name' : 'Cat’s Name'}
              </label>
              <input
                id={nameInputId}
                type="text"
                maxLength={16}
                value={draftName}
                onChange={(e) => setDraftName(e.target.value)}
                placeholder="e.g. Mochi, Yuzu, Nori..."
                className="min-h-[42px] w-full rounded-xl border-2 border-[var(--cocoa)] bg-white px-3 text-sm font-bold text-[var(--ink)]"
              />
              {hasMultiPosePreview && !generating && (
                <div
                  className="grid grid-cols-3 gap-1 rounded-lg border-2 border-[var(--cocoa)]/30 bg-[var(--paper-warm)] p-0.5"
                  role="group"
                  aria-label="Live preview pose"
                >
                  {PREVIEW_POSES.map((pose) => {
                    const active = previewPose === pose.id;
                    return (
                      <button
                        key={pose.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => {
                          cozySfx.playTap();
                          setPreviewPose(pose.id);
                        }}
                        className={`rounded-md py-1 font-pixel text-[10px] font-bold leading-none transition-colors cursor-pointer ${
                          active
                            ? 'bg-[var(--persimmon)] text-white shadow-[0_1px_0_#4a3328]'
                            : 'text-[var(--ink-soft)] hover:bg-[var(--paper-deep)]/70'
                        }`}
                      >
                        {pose.label}
                      </button>
                    );
                  })}
                </div>
              )}
              {(draftCustomUrl || draftCustomSprites?.sit) && draftCoat !== 'custom' && (
                <button
                  type="button"
                  onClick={() => {
                    cozySfx.playTap();
                    setDraftCoat('custom');
                  }}
                  className="font-pixel text-[11px] font-bold text-[var(--persimmon)] underline cursor-pointer"
                >
                  Use my AI custom sprite
                </button>
              )}
            </div>
          </div>

          {/* AI Photo -> Animated 4-Frame 16-Bit Pixel Cat Generator */}
          <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--persimmon-soft)] p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2.5">
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 font-pixel text-xs font-bold text-[var(--ink)]">
                  <Sparkles className="h-3.5 w-3.5 text-[var(--persimmon)]" aria-hidden="true" />
                  <span>AI Photo → Animated Pixel Cat</span>
                </div>
                <p className="mt-0.5 text-[11px] font-semibold leading-snug text-[var(--ink-soft)]">
                  Draws a full 4-frame animated pixel sprite sheet (sit, walk &amp; sleep) matching
                  your real cat!
                </p>
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={handleFileChange}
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
                <span>{generating ? 'Working...' : sourceThumbUrl ? 'New Photo' : 'Upload'}</span>
              </button>
            </div>

            {/* Generating status / Before -> After comparison strip */}
            {(sourceThumbUrl || generating) && (
              <div className="flex items-center justify-between gap-2.5 rounded-xl border-2 border-[var(--cocoa)]/20 bg-white/80 p-2.5">
                <div className="flex items-center gap-2 min-w-0">
                  {sourceThumbUrl && (
                    <img
                      src={sourceThumbUrl}
                      alt="Your uploaded cat photo"
                      className="h-11 w-11 shrink-0 rounded-lg border-2 border-[var(--cocoa)] object-cover"
                    />
                  )}
                  <div className="min-w-0">
                    {generating ? (
                      <>
                        <div className="font-pixel text-xs font-bold text-[var(--persimmon)]">
                          Drawing 4 animated poses...
                        </div>
                        <p className="text-[11px] font-semibold text-[var(--ink-muted)]">
                          Takes ~10–15s · sit, walk &amp; sleep frames
                        </p>
                      </>
                    ) : justGenerated ? (
                      <>
                        <div className="font-pixel text-xs font-bold text-[var(--matcha)]">
                          {draftCustomSprites
                            ? '★ 4-frame animated cat ready!'
                            : '★ Custom sprite ready!'}
                        </div>
                        <p className="text-[11px] font-semibold text-[var(--ink-muted)]">
                          Tap Save below to add to your room!
                        </p>
                      </>
                    ) : (
                      <div className="text-[11px] font-semibold text-[var(--ink-muted)]">
                        Photo loaded — tap Redraw to try again
                      </div>
                    )}
                  </div>
                </div>

                {sourceThumbUrl && !generating && (
                  <button
                    type="button"
                    onClick={() => {
                      cozySfx.playTap();
                      generatePixelCatFromBase64(sourceThumbUrl);
                    }}
                    className="px-btn shrink-0 inline-flex items-center gap-1 bg-[var(--paper-warm)] px-2.5 py-1.5 font-pixel text-[11px] font-bold text-[var(--ink)]"
                  >
                    <RefreshCw className="h-3 w-3" aria-hidden="true" />
                    <span>Redraw</span>
                  </button>
                )}
              </div>
            )}

            {/* 3-Pose Animated Mini Strip (Sit / Walk / Sleep) whenever custom 4-frame sprites exist */}
            {!generating && draftCustomSprites && (
              <div
                className="grid grid-cols-3 gap-2"
                role="group"
                aria-label="Custom animated cat poses"
              >
                {(
                  [
                    {
                      id: 'sit' as const,
                      label: 'Sit',
                      src: draftCustomSprites.sit,
                      animClass: 'anim-cat-breathe',
                    },
                    {
                      id: 'walk' as const,
                      label: 'Walk',
                      src: customStripWalkSrc ?? draftCustomSprites.sit,
                      animClass: '',
                    },
                    {
                      id: 'sleep' as const,
                      label: 'Sleep',
                      src: draftCustomSprites.sleep ?? draftCustomSprites.sit,
                      animClass: 'anim-cat-sleep',
                    },
                  ] as const
                ).map((tile) => {
                  const selected = draftCoat === 'custom' && previewPose === tile.id;
                  return (
                    <button
                      key={tile.id}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => {
                        cozySfx.playTap();
                        setDraftCoat('custom');
                        setPreviewPose(tile.id);
                      }}
                      className={`flex flex-col items-center justify-center gap-1 rounded-xl border-2 px-2 py-1.5 text-center transition-colors cursor-pointer ${
                        selected
                          ? 'border-[var(--persimmon)] bg-white ring-1 ring-[var(--persimmon)]'
                          : 'border-[var(--cocoa)]/20 bg-white/80 hover:bg-white'
                      }`}
                    >
                      <img
                        src={tile.src}
                        alt=""
                        className={`pixel-art h-11 w-11 object-contain ${tile.animClass}`}
                        style={
                          tile.id === 'walk' && walkFrame === 1
                            ? { transform: 'translateY(-1px)' }
                            : undefined
                        }
                      />
                      <span className="font-pixel text-[10px] font-bold leading-none text-[var(--ink)]">
                        {tile.label}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            {photoError && (
              <div
                role="alert"
                className="rounded-lg border-2 border-[var(--vermilion)]/40 bg-[var(--vermilion-soft)] px-2.5 py-1.5 text-xs font-bold text-[var(--vermilion)]"
              >
                {photoError}
              </div>
            )}
          </div>

          {/* Preset Pixel Coats */}
          <div className="space-y-1.5">
            <div className="font-pixel text-xs font-bold text-[var(--ink)]">
              Or pick a built-in pixel cat
            </div>
            <div className="grid grid-cols-4 gap-2" role="group" aria-label="Built-in pixel cat coats">
              {PRESET_COATS.map((coat) => {
                const active = draftCoat === coat.id;
                return (
                  <button
                    key={coat.id}
                    type="button"
                    aria-label={coat.label}
                    aria-pressed={active}
                    onClick={() => {
                      cozySfx.playTap();
                      setDraftCoat(coat.id);
                    }}
                    className={`px-btn flex flex-col items-center gap-1 p-2 text-center ${
                      active
                        ? 'bg-[var(--persimmon-soft)] ring-2 ring-[var(--persimmon)]'
                        : 'bg-[var(--paper)] hover:bg-[var(--paper-warm)]'
                    }`}
                  >
                    <img src={coat.sprite} alt="" className="pixel-art h-11 w-11 object-contain" />
                    <span className="font-pixel text-[10px] font-bold text-[var(--ink)] leading-tight">
                      {coat.label.split(' ')[0]}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Boy/Girl & Age */}
          <div className="grid grid-cols-[2fr_3fr] gap-2.5">
            <div className="space-y-1">
              <div className="font-pixel text-xs font-bold text-[var(--ink)]">Sex</div>
              <div className="grid grid-cols-2 gap-1.5" role="group" aria-label="Cat sex">
                {(['boy', 'girl'] as CatSex[]).map((s) => (
                  <button
                    key={s}
                    type="button"
                    aria-pressed={draftSex === s}
                    onClick={() => {
                      cozySfx.playTap();
                      setDraftSex(s);
                    }}
                    className={`px-btn min-h-[36px] py-1.5 font-pixel text-xs font-bold capitalize ${
                      draftSex === s
                        ? 'bg-[var(--cocoa)] text-[var(--paper)]'
                        : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <div className="font-pixel text-xs font-bold text-[var(--ink)]">Age</div>
              <div className="grid grid-cols-3 gap-1" role="group" aria-label="Cat age stage">
                {(['kitten', 'adult', 'senior'] as CatAgeStage[]).map((age) => (
                  <button
                    key={age}
                    type="button"
                    aria-pressed={draftAge === age}
                    onClick={() => {
                      cozySfx.playTap();
                      setDraftAge(age);
                    }}
                    className={`px-btn min-h-[36px] px-1 py-1.5 font-pixel text-[11px] font-bold capitalize ${
                      draftAge === age
                        ? 'bg-[var(--cocoa)] text-[var(--paper)]'
                        : 'bg-[var(--paper-warm)] text-[var(--ink)]'
                    }`}
                  >
                    {age}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Bond & Keepsake Mementos Card (Existing Cats Only) */}
          {!isAddingNew && (
            <div className="rounded-xl border-2 border-[var(--cocoa)] bg-[var(--paper-warm)] p-3 space-y-2.5">
              {/* Bond Level + Progress Bar */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span className="inline-flex items-center gap-1 rounded-md border border-[var(--cocoa)] bg-[var(--yuzu-soft)] px-1.5 py-0.5 font-pixel text-[11px] font-bold text-[var(--ink)]">
                      <span className="text-[var(--yuzu)]" aria-hidden="true">
                        ★
                      </span>
                      <span>Bond Lv.{bond.level}</span>
                    </span>
                    <span className="font-pixel text-[11px] font-bold text-[var(--ink-soft)]">
                      &amp; Mementos
                    </span>
                  </div>
                  <span className="font-pixel text-[10px] font-bold tabular-nums text-[var(--ink-muted)]">
                    {bond.nextXp !== null ? `${activeCat.bondXp}/${bond.nextXp} XP` : 'Max Bond ★'}
                  </span>
                </div>

                <div
                  role="progressbar"
                  aria-label={`${activeCat.name} bond level ${bond.level} progress`}
                  aria-valuenow={bond.progressPct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="h-2 w-full overflow-hidden rounded-full border border-[var(--cocoa)] bg-[var(--paper)]"
                >
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-[var(--yuzu)] to-[var(--persimmon)] transition-[width] duration-300"
                    style={{
                      width: `${bond.progressPct > 0 ? Math.max(6, bond.progressPct) : 0}%`,
                    }}
                  />
                </div>
              </div>

              {/* 3 Compact Need Pills */}
              <div className="grid grid-cols-3 gap-1.5">
                <div className="flex flex-col items-center justify-center rounded-lg border border-[var(--cocoa)]/25 bg-[var(--persimmon-soft)]/70 px-1.5 py-1 text-center">
                  <span className="text-[10px] font-bold text-[var(--ink-soft)] leading-tight whitespace-nowrap">
                    <span aria-hidden="true">🥣</span> Fullness
                  </span>
                  <span className="font-pixel text-xs font-bold tabular-nums text-[var(--ink)] leading-tight">
                    {activeCat.hunger}%
                  </span>
                </div>
                <div className="flex flex-col items-center justify-center rounded-lg border border-[var(--cocoa)]/25 bg-[var(--sky-soft)]/80 px-1.5 py-1 text-center">
                  <span className="text-[10px] font-bold text-[var(--ink-soft)] leading-tight whitespace-nowrap">
                    <span aria-hidden="true">💧</span> Hydration
                  </span>
                  <span className="font-pixel text-xs font-bold tabular-nums text-[var(--ink)] leading-tight">
                    {activeCat.hydration}%
                  </span>
                </div>
                <div className="flex flex-col items-center justify-center rounded-lg border border-[var(--cocoa)]/25 bg-[var(--matcha-soft)]/80 px-1.5 py-1 text-center">
                  <span className="text-[10px] font-bold text-[var(--ink-soft)] leading-tight whitespace-nowrap">
                    <span className="text-[var(--persimmon)]" aria-hidden="true">
                      ♥
                    </span>{' '}
                    Joy
                  </span>
                  <span className="font-pixel text-xs font-bold tabular-nums text-[var(--ink)] leading-tight">
                    {activeCat.joy}%
                  </span>
                </div>
              </div>

              {/* 5-Slot Keepsake Mementos Row */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-pixel text-[10px] font-bold uppercase tracking-wide text-[var(--ink-soft)]">
                    Keepsake Mementos
                  </span>
                  <span className="font-pixel text-[10px] font-bold tabular-nums text-[var(--ink-muted)]">
                    {unlockedMementos.size}/{MEMENTOS.length}
                  </span>
                </div>

                <div className="grid grid-cols-5 gap-1.5" role="group" aria-label="Keepsake mementos">
                  {MEMENTOS.map((m) => {
                    const unlocked = unlockedMementos.has(m.id);
                    const selected = selectedMementoId === m.id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        title={
                          unlocked
                            ? `${m.label} — ${m.note}`
                            : `Locked · Unlock at Bond Lv.${m.level} (${m.xpRequired} XP)`
                        }
                        aria-label={
                          unlocked
                            ? `${m.label}, unlocked: ${m.note}`
                            : `Locked memento, unlocks at Bond Level ${m.level}`
                        }
                        aria-pressed={selected}
                        onClick={() => {
                          cozySfx.playTap();
                          setSelectedMementoId((cur) => (cur === m.id ? null : m.id));
                        }}
                        className={`flex min-h-[52px] flex-col items-center justify-center gap-0.5 rounded-xl border-2 px-1 py-1 text-center transition-transform cursor-pointer active:scale-95 ${
                          unlocked
                            ? 'border-[var(--yuzu)] bg-gradient-to-b from-[var(--paper)] to-[var(--yuzu-soft)] shadow-[0_2px_0_rgba(207,138,29,0.45),0_0_8px_rgba(207,138,29,0.2)]'
                            : 'border-dashed border-[var(--cocoa)]/25 bg-[var(--paper)]/60 text-[var(--ink-muted)]'
                        } ${
                          selected
                            ? 'ring-2 ring-[var(--persimmon)] ring-offset-1 ring-offset-[var(--paper-warm)]'
                            : ''
                        }`}
                      >
                        {unlocked ? (
                          <>
                            <span className="text-base leading-none" aria-hidden="true">
                              {m.emoji}
                            </span>
                            <span className="max-w-full truncate font-pixel text-[9px] font-bold leading-tight text-[var(--ink)]">
                              {MEMENTO_SHORT_NAME[m.id]}
                            </span>
                          </>
                        ) : (
                          <>
                            <span
                              className="font-pixel text-sm font-bold leading-none text-[var(--ink-muted)]/60"
                              aria-hidden="true"
                            >
                              ?
                            </span>
                            <span className="font-pixel text-[9px] font-bold leading-tight text-[var(--ink-muted)]/80">
                              Lv.{m.level}
                            </span>
                          </>
                        )}
                      </button>
                    );
                  })}
                </div>

                <p className="text-[11px] font-semibold leading-snug text-[var(--ink-soft)]" aria-live="polite">
                  {selectedMemento ? (
                    selectedMementoUnlocked ? (
                      <>
                        <span className="font-pixel text-[var(--ink)]">
                          {selectedMemento.emoji} {selectedMemento.label}:
                        </span>{' '}
                        {selectedMemento.note}
                      </>
                    ) : (
                      <>
                        <span className="font-pixel text-[var(--ink)]">
                          Locked (Lv.{selectedMemento.level}):
                        </span>{' '}
                        Pet, feed &amp; play to reach {selectedMemento.xpRequired} XP!
                      </>
                    )
                  ) : unlockedMementos.size === MEMENTOS.length ? (
                    `All ${MEMENTOS.length} keepsakes collected — ${activeCat.name} adores you! ★`
                  ) : (
                    `Pet, feed & play with ${activeCat.name} to unlock keepsakes.`
                  )}
                </p>
              </div>
            </div>
          )}

          {/* Save & Delete */}
          <div className="flex items-center gap-2 pt-1">
            <button
              type="submit"
              disabled={generating}
              className="px-btn min-h-[44px] flex-1 bg-[var(--persimmon)] py-2 font-pixel text-sm font-bold text-white disabled:opacity-60"
            >
              {generating
                ? 'Drawing Pixel Cat...'
                : isAddingNew
                  ? 'Welcome New Cat!'
                  : 'Save Changes'}
            </button>

            {!isAddingNew && cats.length > 1 && (
              <button
                type="button"
                onClick={() => {
                  cozySfx.playTap();
                  onDeleteCat(activeCat.id);
                }}
                aria-label={`Remove ${activeCat.name}`}
                title={`Remove ${activeCat.name}`}
                className="px-btn flex h-[44px] w-[44px] shrink-0 items-center justify-center bg-[var(--vermilion-soft)] text-[var(--vermilion)]"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>
        </form>
      </div>
    </dialog>
  );
}
