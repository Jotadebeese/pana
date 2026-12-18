import type {
  CatCoatId,
  CatEntity,
  DailyCareLog,
  DailyTaskKey,
  HouseholdState,
  MementoId,
  RoomPos,
  RoomThemeId,
  ShopDecorId,
} from '@/types/feline';

export const HOUSEHOLD_STORAGE_KEY = 'neko-atlas-household-v2';
export const MAX_CATS = 4;

export interface CatCoatMeta {
  id: Exclude<CatCoatId, 'custom'>;
  label: string;
  jpName: string;
  sprite: string;
  blinkSprite: string;
  walkSprite: string;
  walk2Sprite: string;
  eatSprite: string;
  pounceSprite: string;
  sleepSprite: string;
}

export const PRESET_COATS: CatCoatMeta[] = [
  {
    id: 'tabby',
    label: 'Orange Tabby',
    jpName: 'Chatora',
    sprite: '/sprites/cat-tabby.webp',
    blinkSprite: '/sprites/cat-tabby-blink.webp',
    walkSprite: '/sprites/cat-tabby-walk.webp',
    walk2Sprite: '/sprites/cat-tabby-walk2.webp',
    eatSprite: '/sprites/cat-tabby-eat.webp',
    pounceSprite: '/sprites/cat-tabby-pounce.webp',
    sleepSprite: '/sprites/cat-tabby-sleep.webp',
  },
  {
    id: 'calico',
    label: 'Calico',
    jpName: 'Mi-ke',
    sprite: '/sprites/cat-calico.webp',
    blinkSprite: '/sprites/cat-calico-blink.webp',
    walkSprite: '/sprites/cat-calico-walk.webp',
    walk2Sprite: '/sprites/cat-calico-walk2.webp',
    eatSprite: '/sprites/cat-calico-eat.webp',
    pounceSprite: '/sprites/cat-calico-pounce.webp',
    sleepSprite: '/sprites/cat-calico-sleep.webp',
  },
  {
    id: 'tuxedo',
    label: 'Tuxedo',
    jpName: 'Hachiware',
    sprite: '/sprites/cat-tuxedo.webp',
    blinkSprite: '/sprites/cat-tuxedo-blink.webp',
    walkSprite: '/sprites/cat-tuxedo-walk.webp',
    walk2Sprite: '/sprites/cat-tuxedo-walk2.webp',
    eatSprite: '/sprites/cat-tuxedo-eat.webp',
    pounceSprite: '/sprites/cat-tuxedo-pounce.webp',
    sleepSprite: '/sprites/cat-tuxedo-sleep.webp',
  },
  {
    id: 'blue',
    label: 'British Blue',
    jpName: 'Ao-neko',
    sprite: '/sprites/cat-blue.webp',
    blinkSprite: '/sprites/cat-blue-blink.webp',
    walkSprite: '/sprites/cat-blue-walk.webp',
    walk2Sprite: '/sprites/cat-blue-walk2.webp',
    eatSprite: '/sprites/cat-blue-eat.webp',
    pounceSprite: '/sprites/cat-blue-pounce.webp',
    sleepSprite: '/sprites/cat-blue-sleep.webp',
  },
];

export const COAT_MAP: Record<Exclude<CatCoatId, 'custom'>, CatCoatMeta> = {
  tabby: PRESET_COATS[0],
  calico: PRESET_COATS[1],
  tuxedo: PRESET_COATS[2],
  blue: PRESET_COATS[3],
};

export type CatSpritePose = 'sit' | 'blink' | 'walk' | 'walk1' | 'walk2' | 'eat' | 'pounce' | 'sleep';

export function getCatSpriteUrl(cat: CatEntity, pose: CatSpritePose = 'sit'): string {
  if (cat.coat === 'custom') {
    const cs = cat.customSprites;
    if (cs) {
      if (pose === 'sleep' && cs.sleep) return cs.sleep;
      if (pose === 'walk2' && cs.walk2) return cs.walk2;
      if ((pose === 'walk' || pose === 'walk1' || pose === 'eat' || pose === 'pounce') && cs.walk1) {
        return cs.walk1;
      }
      if (cs.sit) return cs.sit;
    }
    if (cat.customSpriteDataUrl) return cat.customSpriteDataUrl;
  }
  const key = cat.coat === 'custom' ? 'tabby' : cat.coat;
  const meta = COAT_MAP[key];
  switch (pose) {
    case 'blink':
      return meta.blinkSprite;
    case 'walk':
    case 'walk1':
      return meta.walkSprite;
    case 'walk2':
      return meta.walk2Sprite;
    case 'eat':
      return meta.eatSprite;
    case 'pounce':
      return meta.pounceSprite;
    case 'sleep':
      return meta.sleepSprite;
    case 'sit':
    default:
      return meta.sprite;
  }
}

export function getAllCatSpriteUrls(cat: CatEntity): string[] {
  const poses: CatSpritePose[] = ['sit', 'blink', 'walk1', 'walk2', 'eat', 'pounce', 'sleep'];
  return Array.from(new Set(poses.map((p) => getCatSpriteUrl(cat, p))));
}

export function getCatCoatLabel(cat: CatEntity): string {
  if (cat.coat === 'custom') return 'Custom Pixel';
  return COAT_MAP[cat.coat].label;
}

export interface MementoMeta {
  id: MementoId;
  emoji: string;
  label: string;
  xpRequired: number;
  level: number;
  note: string;
}

export const MEMENTOS: MementoMeta[] = [
  {
    id: 'bell',
    emoji: '🔔',
    label: 'Warm Collar Bell',
    xpRequired: 30,
    level: 2,
    note: 'A tiny brass bell that chimes softly.',
  },
  {
    id: 'origami_fish',
    emoji: '🐟',
    label: 'Origami Taiyaki',
    xpRequired: 80,
    level: 3,
    note: 'Folded from warm washi paper.',
  },
  {
    id: 'sakura_petal',
    emoji: '🌸',
    label: 'Pressed Sakura Petal',
    xpRequired: 160,
    level: 4,
    note: 'Picked from the sunlit engawa.',
  },
  {
    id: 'matcha_whisk',
    emoji: '🍵',
    label: 'Mini Matcha Whisk',
    xpRequired: 260,
    level: 5,
    note: 'Smells faintly of Kyoto green tea.',
  },
  {
    id: 'golden_maneki',
    emoji: '🏮',
    label: 'Golden Lucky Charm',
    xpRequired: 400,
    level: 6,
    note: 'Your cat’s highest mark of trust!',
  },
];

export function getCatBondLevel(bondXp: number): {
  level: number;
  nextXp: number | null;
  progressPct: number;
} {
  let level = 1;
  let prevThreshold = 0;
  for (const m of MEMENTOS) {
    if (bondXp >= m.xpRequired) {
      level = m.level;
      prevThreshold = m.xpRequired;
    } else {
      const span = Math.max(1, m.xpRequired - prevThreshold);
      return {
        level,
        nextXp: m.xpRequired,
        progressPct: Math.min(100, Math.round(((bondXp - prevThreshold) / span) * 100)),
      };
    }
  }
  return { level, nextXp: null, progressPct: 100 };
}

export function computeUnlockedMementos(bondXp: number, existing: MementoId[]): MementoId[] {
  const unlocked = new Set<MementoId>(existing);
  for (const m of MEMENTOS) {
    if (bondXp >= m.xpRequired) unlocked.add(m.id);
  }
  return Array.from(unlocked);
}

export function applyGentleNeedsDecay(cat: CatEntity, nowTs = Date.now()): CatEntity {
  const hours = Math.max(0, (nowTs - (cat.lastCareTs || nowTs)) / (1000 * 60 * 60));
  if (hours < 0.25) return cat;
  return {
    ...cat,
    hunger: Math.max(25, Math.round(cat.hunger - hours * 4.5)),
    hydration: Math.max(25, Math.round(cat.hydration - hours * 4.0)),
    joy: Math.max(35, Math.round(cat.joy - hours * 3.0)),
    lastCareTs: nowTs,
  };
}

export interface RoomThemeMeta {
  id: Exclude<RoomThemeId, 'custom'>;
  label: string;
  subtitle: string;
  bgImage: string;
  cost: number;
}

export const PRESET_ROOMS: RoomThemeMeta[] = [
  {
    id: 'kyoto',
    label: 'Kyoto Tatami',
    subtitle: 'Sunlit engawa & sakura',
    bgImage: '/sprites/room-kyoto-mobile.webp',
    cost: 0,
  },
  {
    id: 'loft',
    label: 'Honey Loft',
    subtitle: 'Warm wood & woven rug',
    bgImage: '/sprites/room-loft.webp',
    cost: 0,
  },
  {
    id: 'rainy_tokyo',
    label: 'Rainy Tokyo Night',
    subtitle: 'Lantern glow & cozy rain',
    bgImage: '/sprites/room-night-mobile.webp',
    cost: 20,
  },
  {
    id: 'sakura_pond',
    label: 'Sakura Koi Veranda',
    subtitle: 'Spring blossoms & koi pond',
    bgImage: '/sprites/room-sakura-pond.webp',
    cost: 30,
  },
];

export type ItemInteractionKind =
  | 'eat'
  | 'drink'
  | 'play'
  | 'nap'
  | 'perch'
  | 'scratch'
  | 'sniff'
  | 'litter';

export interface ShopDecorMeta {
  id: ShopDecorId;
  label: string;
  shortLabel: string;
  description: string;
  reaction: string;
  sprite: string;
  cost: number;
  widthPct: number;
  defaultPos: RoomPos;
  category: 'essential' | 'furniture';
  interaction: ItemInteractionKind;
  /** Offset relative to item center where the cat settles when using it */
  catOffset: { dx: number; dy: number };
}

export const SHOP_DECOR_ITEMS: ShopDecorMeta[] = [
  {
    id: 'food',
    label: 'Food Dish',
    shortLabel: 'Food',
    description: 'Cats trot over to munch & refill fullness.',
    reaction: 'Nom nom! Tasty wet food~',
    sprite: '/sprites/prop-food.webp',
    cost: 0,
    widthPct: 16,
    defaultPos: { x: 82, y: 84 },
    category: 'essential',
    interaction: 'eat',
    catOffset: { dx: -15, dy: 1 },
  },
  {
    id: 'water',
    label: 'Water Fountain',
    shortLabel: 'Water',
    description: 'Fresh bubbling water — cats walk up to sip.',
    reaction: 'Splish~ cool fresh water!',
    sprite: '/sprites/prop-fountain.webp',
    cost: 0,
    widthPct: 15.5,
    defaultPos: { x: 83, y: 63 },
    category: 'essential',
    interaction: 'drink',
    catOffset: { dx: -15, dy: 1 },
  },
  {
    id: 'toy',
    label: 'Taiyaki Toy',
    shortLabel: 'Fish Toy',
    description: 'Cats pounce & bat it — tap to play Taiyaki Catch!',
    reaction: 'Pounce! Got the fish!',
    sprite: '/sprites/prop-toy.webp',
    cost: 0,
    widthPct: 15,
    defaultPos: { x: 19, y: 84 },
    category: 'essential',
    interaction: 'play',
    catOffset: { dx: 10, dy: -2 },
  },
  {
    id: 'box',
    label: 'Cardboard Box',
    shortLabel: 'Box',
    description: 'Cats hop inside & curl up for box naps!',
    reaction: 'If I fits, I sits~',
    sprite: '/sprites/shop-box.webp',
    cost: 10,
    widthPct: 21,
    defaultPos: { x: 25, y: 65 },
    category: 'furniture',
    interaction: 'nap',
    catOffset: { dx: 0, dy: -5 },
  },
  {
    id: 'scratcher',
    label: 'Rope Scratcher',
    shortLabel: 'Scratcher',
    description: 'Sisal scratching post with dangling yarn ball.',
    reaction: 'Big stretch & scratch!',
    sprite: '/sprites/shop-scratcher.webp',
    cost: 12,
    widthPct: 15.5,
    defaultPos: { x: 17, y: 67 },
    category: 'furniture',
    interaction: 'scratch',
    catOffset: { dx: 10, dy: 3 },
  },
  {
    id: 'bed',
    label: 'Sakura Cat Bed',
    shortLabel: 'Cat Bed',
    description: 'Plush quilted pillow — instant donut naps!',
    reaction: 'So soft... zzz~',
    sprite: '/sprites/shop-bed.webp',
    cost: 14,
    widthPct: 24.5,
    defaultPos: { x: 46, y: 74 },
    category: 'furniture',
    interaction: 'nap',
    catOffset: { dx: 0, dy: -2 },
  },
  {
    id: 'kotatsu',
    label: 'Warm Kotatsu',
    shortLabel: 'Kotatsu',
    description: 'Heated Japanese blanket table for cozy naps.',
    reaction: 'So toasty under the blanket~',
    sprite: '/sprites/shop-kotatsu.webp',
    cost: 18,
    widthPct: 25,
    defaultPos: { x: 54, y: 58 },
    category: 'furniture',
    interaction: 'nap',
    catOffset: { dx: 12, dy: 5 },
  },
  {
    id: 'teaser',
    label: 'Feather Teaser',
    shortLabel: 'Feather',
    description: 'Bouncy spring feather stand cats love to bat!',
    reaction: 'Bap bap! Catch the feather!',
    sprite: '/sprites/shop-teaser.webp',
    cost: 15,
    widthPct: 14.5,
    defaultPos: { x: 34, y: 78 },
    category: 'furniture',
    interaction: 'play',
    catOffset: { dx: -10, dy: 1 },
  },
  {
    id: 'plant',
    label: 'Spider Plant',
    shortLabel: 'Plant',
    description: '100% cat-safe leafy green to sniff safely.',
    reaction: 'Sniff sniff~ cat-safe leaves!',
    sprite: '/sprites/prop-plant.webp',
    cost: 10,
    widthPct: 15,
    defaultPos: { x: 15, y: 53 },
    category: 'furniture',
    interaction: 'sniff',
    catOffset: { dx: 10, dy: 2 },
  },
  {
    id: 'teatable',
    label: 'Matcha Table',
    shortLabel: 'Tea Table',
    description: 'Low chabudai with warm matcha & taiyaki snacks.',
    reaction: 'Smells like warm green tea~',
    sprite: '/sprites/shop-teatable.webp',
    cost: 22,
    widthPct: 21,
    defaultPos: { x: 56, y: 61 },
    category: 'furniture',
    interaction: 'sniff',
    catOffset: { dx: -12, dy: 4 },
  },
  {
    id: 'bonsai',
    label: 'Sakura Bonsai',
    shortLabel: 'Bonsai',
    description: 'Blooming cherry tree that drops gentle petals.',
    reaction: 'Pretty falling petals~',
    sprite: '/sprites/shop-bonsai.webp',
    cost: 20,
    widthPct: 14,
    defaultPos: { x: 74, y: 38 },
    category: 'furniture',
    interaction: 'sniff',
    catOffset: { dx: -10, dy: 5 },
  },
  {
    id: 'cattree',
    label: 'Cedar Cat Tree',
    shortLabel: 'Cat Tree',
    description: 'Cats leap onto the high lookout perch!',
    reaction: 'Ruler of the high perch!',
    sprite: '/sprites/shop-cattree.webp',
    cost: 28,
    widthPct: 18,
    defaultPos: { x: 39, y: 49 },
    category: 'furniture',
    interaction: 'perch',
    catOffset: { dx: 0, dy: -12 },
  },
  {
    id: 'litter',
    label: 'Litter Tray',
    shortLabel: 'Litter',
    description: 'Optional tidy tray — tap to log daily clumps.',
    reaction: 'Clean litter box checked!',
    sprite: '/sprites/prop-litter.webp',
    cost: 0,
    widthPct: 14.5,
    defaultPos: { x: 86, y: 47 },
    category: 'essential',
    interaction: 'litter',
    catOffset: { dx: -10, dy: 2 },
  },
];

export const ITEM_META_MAP: Record<ShopDecorId, ShopDecorMeta> = Object.fromEntries(
  SHOP_DECOR_ITEMS.map((item) => [item.id, item])
) as Record<ShopDecorId, ShopDecorMeta>;

export const FREE_STARTER_UNLOCKED: ShopDecorId[] = ['food', 'water', 'toy', 'litter'];
export const DEFAULT_PLACED_ITEMS: ShopDecorId[] = ['food', 'water', 'toy'];

export const DEFAULT_CAT_SPOTS: RoomPos[] = [
  { x: 52, y: 78 },
  { x: 28, y: 71 },
  { x: 69, y: 74 },
  { x: 60, y: 47 },
];

const VALID_DECOR_IDS = new Set<string>(SHOP_DECOR_ITEMS.map((i) => i.id));
const VALID_MEMENTO_IDS = new Set<string>(MEMENTOS.map((m) => m.id));

export function clampRoomPos(pos: RoomPos): RoomPos {
  return {
    x: Math.round(Math.max(10, Math.min(90, pos.x)) * 10) / 10,
    y: Math.round(Math.max(16, Math.min(90, pos.y)) * 10) / 10,
  };
}

export function getCatPosition(household: HouseholdState, catId: string, idx: number): RoomPos {
  return household.catPositions[catId] ?? DEFAULT_CAT_SPOTS[idx % DEFAULT_CAT_SPOTS.length];
}

export function getItemPosition(household: HouseholdState, itemId: ShopDecorId): RoomPos {
  const custom = household.itemPositions[itemId];
  if (custom) return custom;
  return ITEM_META_MAP[itemId]?.defaultPos ?? { x: 50, y: 65 };
}

export interface DailyTaskMeta {
  key: DailyTaskKey;
  label: string;
  shortLabel: string;
  emoji: string;
  reward: number;
  doneMessage: string;
}

export const DAILY_TASKS: DailyTaskMeta[] = [
  {
    key: 'wetMeal',
    label: 'Served Wet Meal',
    shortLabel: 'Feed',
    emoji: '🥣',
    reward: 5,
    doneMessage: 'Yum! Wet food covers ~78% moisture naturally.',
  },
  {
    key: 'water',
    label: 'Fresh Water Refill',
    shortLabel: 'Water',
    emoji: '💧',
    reward: 5,
    doneMessage: 'Fresh water refilled! Clean daily water boosts drinking.',
  },
  {
    key: 'play',
    label: 'Playtime / Mini-Game',
    shortLabel: 'Play',
    emoji: '🐟',
    reward: 5,
    doneMessage: 'Happy pounce session! Cuts down 3 AM zoomies.',
  },
  {
    key: 'litterOk',
    label: 'Litter Clumps Normal',
    shortLabel: 'Litter OK',
    emoji: '✨',
    reward: 5,
    doneMessage: 'Normal pee clumps logged — #1 daily urinary check!',
  },
];

export const DAILY_ALL_DONE_BONUS = 10;

export function getTodayKey(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function getCareLogKey(catId: string, dateKey = getTodayKey()): string {
  return `${catId}:${dateKey}`;
}

export function getEmptyCareLog(dateKey = getTodayKey()): DailyCareLog {
  return {
    date: dateKey,
    completed: {
      water: false,
      wetMeal: false,
      litterOk: false,
      play: false,
    },
    bonusClaimed: false,
  };
}

export function getRecentCareDays(
  state: HouseholdState,
  catId: string,
  days = 7
): Array<{ date: string; dayLabel: string; log: DailyCareLog | null }> {
  const result: Array<{ date: string; dayLabel: string; log: DailyCareLog | null }> = [];
  const today = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const dt = new Date(today);
    dt.setDate(today.getDate() - i);
    const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(
      dt.getDate()
    ).padStart(2, '0')}`;
    const label = dt.toLocaleDateString('en-US', { weekday: 'short' }).slice(0, 2);
    result.push({
      date: key,
      dayLabel: label,
      log: state.careLogs[getCareLogKey(catId, key)] ?? null,
    });
  }
  return result;
}

export function createFreshCat(
  partial: Omit<CatEntity, 'hunger' | 'hydration' | 'joy' | 'bondXp' | 'mementos' | 'lastCareTs'>
): CatEntity {
  return {
    ...partial,
    hunger: 78,
    hydration: 80,
    joy: 85,
    bondXp: 0,
    mementos: [],
    lastCareTs: Date.now(),
  };
}

export const DEFAULT_HOUSEHOLD: HouseholdState = {
  cats: [
    createFreshCat({
      id: 'cat-mochi',
      name: 'Mochi',
      coat: 'tabby',
      sex: 'boy',
      ageStage: 'adult',
      weightKg: 4.5,
      petsCount: 0,
    }),
  ],
  activeCatId: 'cat-mochi',
  fishCoins: 24, // Starter coins so you can immediately buy & place furniture and watch cats use it!
  roomTheme: 'kyoto',
  unlockedThemes: ['kyoto', 'loft'],
  unlockedDecor: [...FREE_STARTER_UNLOCKED],
  placedDecor: [...DEFAULT_PLACED_ITEMS],
  catPositions: {},
  itemPositions: {},
  careLogs: {},
  miniGameBestScore: 0,
};

function sanitizePosMap(raw: unknown): Record<string, RoomPos> {
  if (!raw || typeof raw !== 'object') return {};
  const out: Record<string, RoomPos> = {};
  for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
    if (
      v &&
      typeof v === 'object' &&
      typeof (v as RoomPos).x === 'number' &&
      typeof (v as RoomPos).y === 'number'
    ) {
      out[k] = clampRoomPos(v as RoomPos);
    }
  }
  return out;
}

export function loadHouseholdState(): HouseholdState {
  if (typeof window === 'undefined') return DEFAULT_HOUSEHOLD;
  try {
    const raw = window.localStorage.getItem(HOUSEHOLD_STORAGE_KEY);
    if (!raw) return DEFAULT_HOUSEHOLD;
    const parsed = JSON.parse(raw) as Partial<HouseholdState>;
    const nowTs = Date.now();
    const validCats = Array.isArray(parsed.cats)
      ? parsed.cats
          .filter((c) => c && typeof c.id === 'string' && typeof c.name === 'string')
          .slice(0, MAX_CATS)
          .map((c) => {
            const bondXp =
              typeof c.bondXp === 'number' && c.bondXp >= 0
                ? Math.floor(c.bondXp)
                : (typeof c.petsCount === 'number' ? Math.max(0, Math.floor(c.petsCount)) * 2 : 0);
            const savedMementos = Array.isArray(c.mementos)
              ? (c.mementos.filter((m) => VALID_MEMENTO_IDS.has(m)) as MementoId[])
              : [];
            const baseCat: CatEntity = {
              id: c.id,
              name: c.name.trim().slice(0, 16) || 'Mochi',
              coat:
                c.coat === 'calico' ||
                c.coat === 'tuxedo' ||
                c.coat === 'blue' ||
                (c.coat === 'custom' && typeof c.customSpriteDataUrl === 'string')
                  ? c.coat
                  : ('tabby' as CatCoatId),
              customSpriteDataUrl:
                typeof c.customSpriteDataUrl === 'string' ? c.customSpriteDataUrl : undefined,
              customSprites:
                c.customSprites &&
                typeof c.customSprites === 'object' &&
                typeof c.customSprites.sit === 'string'
                  ? {
                      sit: c.customSprites.sit,
                      walk1:
                        typeof c.customSprites.walk1 === 'string'
                          ? c.customSprites.walk1
                          : undefined,
                      walk2:
                        typeof c.customSprites.walk2 === 'string'
                          ? c.customSprites.walk2
                          : undefined,
                      sleep:
                        typeof c.customSprites.sleep === 'string'
                          ? c.customSprites.sleep
                          : undefined,
                    }
                  : undefined,
              sex: c.sex === 'girl' ? ('girl' as const) : ('boy' as const),
              ageStage:
                c.ageStage === 'kitten' || c.ageStage === 'senior'
                  ? c.ageStage
                  : ('adult' as const),
              weightKg:
                typeof c.weightKg === 'number' && c.weightKg >= 0.8 && c.weightKg <= 14
                  ? c.weightKg
                  : 4.5,
              petsCount:
                typeof c.petsCount === 'number' && c.petsCount >= 0 ? Math.floor(c.petsCount) : 0,
              hunger:
                typeof c.hunger === 'number' ? Math.max(25, Math.min(100, Math.round(c.hunger))) : 78,
              hydration:
                typeof c.hydration === 'number'
                  ? Math.max(25, Math.min(100, Math.round(c.hydration)))
                  : 80,
              joy: typeof c.joy === 'number' ? Math.max(35, Math.min(100, Math.round(c.joy))) : 85,
              bondXp,
              mementos: computeUnlockedMementos(bondXp, savedMementos),
              lastCareTs: typeof c.lastCareTs === 'number' ? c.lastCareTs : nowTs,
            };
            return applyGentleNeedsDecay(baseCat, nowTs);
          })
      : DEFAULT_HOUSEHOLD.cats;

    const cats = validCats.length > 0 ? validCats : DEFAULT_HOUSEHOLD.cats;
    const activeCatId = cats.some((c) => c.id === parsed.activeCatId)
      ? (parsed.activeCatId as string)
      : cats[0].id;

    const savedUnlocked = Array.isArray(parsed.unlockedDecor)
      ? (parsed.unlockedDecor.filter((id) => VALID_DECOR_IDS.has(id)) as ShopDecorId[])
      : [];
    const unlockedDecor = Array.from(
      new Set<ShopDecorId>([...FREE_STARTER_UNLOCKED, ...savedUnlocked])
    );

    const hasMigratedPositions = parsed.itemPositions !== undefined;
    const savedPlaced = Array.isArray(parsed.placedDecor)
      ? (parsed.placedDecor.filter((id) => VALID_DECOR_IDS.has(id)) as ShopDecorId[])
      : [];
    const placedDecor = hasMigratedPositions
      ? savedPlaced
      : Array.from(new Set<ShopDecorId>([...DEFAULT_PLACED_ITEMS, ...savedPlaced]));

    return {
      cats,
      activeCatId,
      fishCoins:
        typeof parsed.fishCoins === 'number' && Number.isFinite(parsed.fishCoins) && parsed.fishCoins >= 0
          ? Math.floor(parsed.fishCoins)
          : DEFAULT_HOUSEHOLD.fishCoins,
      roomTheme:
        parsed.roomTheme === 'loft' ||
        parsed.roomTheme === 'rainy_tokyo' ||
        parsed.roomTheme === 'sakura_pond' ||
        (parsed.roomTheme === 'custom' && typeof parsed.customRoomDataUrl === 'string')
          ? parsed.roomTheme
          : 'kyoto',
      unlockedThemes: Array.isArray(parsed.unlockedThemes)
        ? Array.from(
            new Set<RoomThemeId>(['kyoto', 'loft', ...(parsed.unlockedThemes as RoomThemeId[])])
          )
        : ['kyoto', 'loft'],
      customRoomDataUrl:
        typeof parsed.customRoomDataUrl === 'string' ? parsed.customRoomDataUrl : undefined,
      unlockedDecor,
      placedDecor,
      catPositions: sanitizePosMap(parsed.catPositions),
      itemPositions: sanitizePosMap(parsed.itemPositions) as Partial<Record<ShopDecorId, RoomPos>>,
      careLogs:
        parsed.careLogs && typeof parsed.careLogs === 'object' ? parsed.careLogs : {},
      miniGameBestScore:
        typeof parsed.miniGameBestScore === 'number' && parsed.miniGameBestScore >= 0
          ? Math.floor(parsed.miniGameBestScore)
          : 0,
    };
  } catch {
    return DEFAULT_HOUSEHOLD;
  }
}

export function saveHouseholdState(state: HouseholdState): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(HOUSEHOLD_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore localStorage quota/privacy errors
  }
}
