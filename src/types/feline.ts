export type CatCoatId = 'tabby' | 'calico' | 'tuxedo' | 'blue' | 'custom';
export type CatSex = 'boy' | 'girl';
export type CatAgeStage = 'kitten' | 'adult' | 'senior';
export type RoomThemeId = 'kyoto' | 'rainy_tokyo' | 'loft' | 'sakura_pond' | 'custom';

export type AppSection = 'room' | 'decode' | 'checkup' | 'meals';
export type DecodeSubMode = 'mood' | 'pain';
export type MealsSubMode = 'water' | 'safety';
export type CheckupAreaId =
  | 'litter'
  | 'breathing'
  | 'tummy'
  | 'mouth'
  | 'mobility'
  | 'head_energy';

export type UrgencyLevel = 'monitor' | 'vet_soon' | 'emergency';
export type CatBioSoundId = 'purr' | 'breath_normal' | 'breath_wheeze' | 'heart_cadence';

export type DailyTaskKey = 'water' | 'wetMeal' | 'litterOk' | 'play';

export type ShopDecorId =
  | 'food'
  | 'water'
  | 'toy'
  | 'plant'
  | 'litter'
  | 'box'
  | 'kotatsu'
  | 'bonsai'
  | 'cattree'
  | 'scratcher'
  | 'bed'
  | 'teaser'
  | 'teatable';

export type MementoId = 'bell' | 'origami_fish' | 'sakura_petal' | 'matcha_whisk' | 'golden_maneki';

export interface RoomPos {
  /** Percentage from left edge of room canvas (10..90) */
  x: number;
  /** Percentage from top edge of room canvas (16..90) */
  y: number;
}

export interface CustomCatSprites {
  sit: string;
  walk1?: string;
  walk2?: string;
  sleep?: string;
}

export interface CatEntity {
  id: string;
  name: string;
  coat: CatCoatId;
  /** Primary sitting sprite data URL for custom AI-generated cats */
  customSpriteDataUrl?: string;
  /** Full 4-frame animated sprite set (sit, walk1, walk2, sleep) for custom AI-generated cats */
  customSprites?: CustomCatSprites;
  sex: CatSex;
  ageStage: CatAgeStage;
  weightKg: number;
  petsCount: number;
  /** Gentle cozy care meters (25..100 — cozy, never punishing) */
  hunger: number;
  hydration: number;
  joy: number;
  /** Cumulative bond XP unlocking Cat Levels & collectible Mementos */
  bondXp: number;
  mementos: MementoId[];
  lastCareTs: number;
}

export interface DailyCareLog {
  /** YYYY-MM-DD */
  date: string;
  completed: Record<DailyTaskKey, boolean>;
  bonusClaimed: boolean;
}

export interface HouseholdState {
  cats: CatEntity[];
  activeCatId: string;
  fishCoins: number;
  roomTheme: RoomThemeId;
  unlockedThemes: RoomThemeId[];
  /** Optional base64 WebP/PNG data URL produced by AI Photo -> 16-Bit Room */
  customRoomDataUrl?: string;
  unlockedDecor: ShopDecorId[];
  placedDecor: ShopDecorId[];
  /** Custom user-dragged home coordinates for each cat inside the room */
  catPositions: Record<string, RoomPos>;
  /** Custom user-dragged coordinates for each room item */
  itemPositions: Partial<Record<ShopDecorId, RoomPos>>;
  /** Map of `${catId}:${YYYY-MM-DD}` -> DailyCareLog */
  careLogs: Record<string, DailyCareLog>;
  /** Highest score achieved in the Taiyaki Catch mini-game */
  miniGameBestScore: number;
}
