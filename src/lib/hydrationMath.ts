export type LifeStage = 'kitten' | 'adult' | 'senior' | 'nursing';
export type ActivityLevel = 'sedentary' | 'moderate' | 'active';
export type HealthMode = 'maintenance' | 'urinary_ckd';
export type HydrationDeficitRisk = 'optimal' | 'watch' | 'high_risk';

export interface EnvironmentAuditState {
  wideShallowBowl: boolean;
  circulatingFountain: boolean;
  separatedFromFood: boolean;
  separatedFromLitter: boolean;
  multipleStations: boolean;
  dailyRinseRefill: boolean;
}

export type EnvironmentAuditKey = keyof EnvironmentAuditState;

export interface HydrationInput {
  weightKg: number;
  lifeStage: LifeStage;
  wetFoodGrams: number;
  dryFoodGrams: number;
  brothTopperMl: number;
  ambientTempC: number;
  activityLevel: ActivityLevel;
  healthMode: HealthMode;
  environment: EnvironmentAuditState;
}

export interface PracticalConversions {
  tablespoons: number;
  shots30Ml: number;
  fountainVisits: number;
  estimatedTongueLaps: number;
  cupsUs: number;
}

export interface VesselPercentages {
  wetPct: number;
  dryPct: number;
  topperPct: number;
  remainingPct: number;
  targetLinePct: number;
}

export interface HydrationResult {
  clampedWeightKg: number;
  clampedTempC: number;
  clampedWetFoodGrams: number;
  clampedDryFoodGrams: number;
  clampedBrothTopperMl: number;
  baseMlPerKg: number;
  effectiveMlPerKg: number;
  totalTargetMl: number;
  fromWetFoodMl: number;
  fromDryFoodMl: number;
  fromToppersMl: number;
  dietaryWaterMl: number;
  remainingBowlTargetMl: number;
  surplusMl: number;
  dietaryCoveragePct: number;
  rawCoveragePct: number;
  hydrationDeficitRisk: HydrationDeficitRisk;
  environmentScore: number;
  practicalConversions: PracticalConversions;
  targetConversions: PracticalConversions;
  vesselPercentages: VesselPercentages;
}

export const MIN_WEIGHT_KG = 0.5;
export const MAX_WEIGHT_KG = 15;
export const DEFAULT_WEIGHT_KG = 4.5;

export const MIN_TEMP_C = 10;
export const MAX_TEMP_C = 42;
export const THERMONEUTRAL_TEMP_C = 24;
export const DEFAULT_TEMP_C = 22;

export const MAX_FOOD_GRAMS = 2000;
export const MAX_TOPPER_ML = 1000;

/** Approximate moisture fractions in commercial diets: wet canned (~78%), dry kibble (~9%). */
export const WET_FOOD_MOISTURE_RATIO = 0.78;
export const DRY_KIBBLE_MOISTURE_RATIO = 0.09;

/** Practical household reference measures. */
export const ML_PER_TABLESPOON = 15;
export const ML_PER_SHOT = 30;
/** Average purposeful bowl/fountain visit yields ~12 ml (~120 tongue laps at ~0.1 ml/lap). */
export const ML_PER_FOUNTAIN_VISIT = 12;
export const ML_PER_TONGUE_LAP = 0.1;
export const ML_PER_US_CUP = 236.588;

export const LIFE_STAGE_BASE_ML_PER_KG: Record<LifeStage, number> = {
  kitten: 65,
  adult: 55,
  senior: 60,
  nursing: 85,
};

export const ACTIVITY_MULTIPLIERS: Record<ActivityLevel, number> = {
  sedentary: 0.95,
  moderate: 1.0,
  active: 1.08,
};

export const HEALTH_MODE_MULTIPLIERS: Record<HealthMode, number> = {
  maintenance: 1.0,
  urinary_ckd: 1.22,
};

export const ENVIRONMENT_WEIGHTS: Record<EnvironmentAuditKey, number> = {
  separatedFromFood: 20,
  separatedFromLitter: 20,
  dailyRinseRefill: 20,
  wideShallowBowl: 15,
  circulatingFountain: 15,
  multipleStations: 10,
};

export const DEFAULT_ENVIRONMENT_AUDIT: EnvironmentAuditState = {
  wideShallowBowl: true,
  circulatingFountain: false,
  separatedFromFood: false,
  separatedFromLitter: true,
  multipleStations: false,
  dailyRinseRefill: true,
};

export const DEFAULT_HYDRATION_INPUT: HydrationInput = {
  weightKg: DEFAULT_WEIGHT_KG,
  lifeStage: 'adult',
  wetFoodGrams: 110,
  dryFoodGrams: 35,
  brothTopperMl: 15,
  ambientTempC: DEFAULT_TEMP_C,
  activityLevel: 'moderate',
  healthMode: 'maintenance',
  environment: DEFAULT_ENVIRONMENT_AUDIT,
};

function sanitizeNumber(value: number, min: number, max: number, fallback: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return Math.min(max, Math.max(min, fallback));
  }
  return Math.min(max, Math.max(min, value));
}

export function kgToLbs(kg: number): number {
  const safe = sanitizeNumber(kg, 0, 1000, DEFAULT_WEIGHT_KG);
  return Math.round(safe * 2.20462 * 10) / 10;
}

export function lbsToKg(lbs: number): number {
  const safe = sanitizeNumber(lbs, 0, 2200, DEFAULT_WEIGHT_KG * 2.20462);
  return Math.round((safe / 2.20462) * 100) / 100;
}

export function celsiusToFahrenheit(celsius: number): number {
  if (!Number.isFinite(celsius)) return Math.round((DEFAULT_TEMP_C * 9) / 5 + 32);
  return Math.round(((celsius * 9) / 5 + 32) * 10) / 10;
}

export function fahrenheitToCelsius(fahrenheit: number): number {
  if (!Number.isFinite(fahrenheit)) return DEFAULT_TEMP_C;
  return Math.round((((fahrenheit - 32) * 5) / 9) * 10) / 10;
}

/**
 * Computes the feline water station environment score (0–100) from checklist items.
 */
export function calculateEnvironmentScore(
  environment: Partial<EnvironmentAuditState> | undefined | null
): number {
  if (!environment) return 0;
  let score = 0;
  (Object.keys(ENVIRONMENT_WEIGHTS) as EnvironmentAuditKey[]).forEach((key) => {
    if (environment[key] === true) {
      score += ENVIRONMENT_WEIGHTS[key];
    }
  });
  return Math.max(0, Math.min(100, Math.round(score)));
}

/**
 * Converts a fluid volume in milliliters into household and feline behavioral equivalents.
 */
export function computePracticalConversions(ml: number): PracticalConversions {
  const safeMl = sanitizeNumber(ml, 0, 100000, 0);
  if (safeMl <= 0) {
    return {
      tablespoons: 0,
      shots30Ml: 0,
      fountainVisits: 0,
      estimatedTongueLaps: 0,
      cupsUs: 0,
    };
  }
  return {
    tablespoons: Math.round((safeMl / ML_PER_TABLESPOON) * 10) / 10,
    shots30Ml: Math.round((safeMl / ML_PER_SHOT) * 10) / 10,
    fountainVisits: Math.ceil(safeMl / ML_PER_FOUNTAIN_VISIT),
    estimatedTongueLaps: Math.round(safeMl / ML_PER_TONGUE_LAP),
    cupsUs: Math.round((safeMl / ML_PER_US_CUP) * 100) / 100,
  };
}

/**
 * Calculates daily feline water targets, dietary moisture contributions,
 * deficit risk classification, practical equivalents, and SVG vessel ratios.
 */
export function calculateHydration(input: HydrationInput): HydrationResult {
  const clampedWeightKg = sanitizeNumber(
    input.weightKg,
    MIN_WEIGHT_KG,
    MAX_WEIGHT_KG,
    DEFAULT_WEIGHT_KG
  );
  const clampedTempC = sanitizeNumber(
    input.ambientTempC,
    MIN_TEMP_C,
    MAX_TEMP_C,
    DEFAULT_TEMP_C
  );
  const clampedWetFoodGrams = sanitizeNumber(input.wetFoodGrams, 0, MAX_FOOD_GRAMS, 0);
  const clampedDryFoodGrams = sanitizeNumber(input.dryFoodGrams, 0, MAX_FOOD_GRAMS, 0);
  const clampedBrothTopperMl = sanitizeNumber(input.brothTopperMl, 0, MAX_TOPPER_ML, 0);

  const baseMlPerKg = LIFE_STAGE_BASE_ML_PER_KG[input.lifeStage] ?? LIFE_STAGE_BASE_ML_PER_KG.adult;
  const activityMultiplier =
    ACTIVITY_MULTIPLIERS[input.activityLevel] ?? ACTIVITY_MULTIPLIERS.moderate;
  const healthMultiplier =
    HEALTH_MODE_MULTIPLIERS[input.healthMode] ?? HEALTH_MODE_MULTIPLIERS.maintenance;

  // Evaporative and panting losses climb progressively above indoor thermoneutrality (24°C).
  const tempOverBaselineC = Math.max(0, clampedTempC - THERMONEUTRAL_TEMP_C);
  const tempMultiplier = 1 + Math.min(0.36, tempOverBaselineC * 0.02);

  const effectiveMlPerKg =
    Math.round(baseMlPerKg * activityMultiplier * tempMultiplier * healthMultiplier * 10) / 10;

  const totalTargetMl = Math.max(
    1,
    Math.round(clampedWeightKg * baseMlPerKg * activityMultiplier * tempMultiplier * healthMultiplier)
  );

  const fromWetFoodMl = Math.round(clampedWetFoodGrams * WET_FOOD_MOISTURE_RATIO);
  const fromDryFoodMl = Math.round(clampedDryFoodGrams * DRY_KIBBLE_MOISTURE_RATIO);
  const fromToppersMl = Math.round(clampedBrothTopperMl);

  const dietaryWaterMl = fromWetFoodMl + fromDryFoodMl + fromToppersMl;
  const remainingBowlTargetMl = Math.max(0, totalTargetMl - dietaryWaterMl);
  const surplusMl = Math.max(0, dietaryWaterMl - totalTargetMl);

  const rawCoveragePct = Math.round((dietaryWaterMl / totalTargetMl) * 100);
  const dietaryCoveragePct = Math.min(100, rawCoveragePct);

  const environmentScore = calculateEnvironmentScore(input.environment);

  const bowlGapRatio = remainingBowlTargetMl / totalTargetMl;
  let hydrationDeficitRisk: HydrationDeficitRisk;

  if (remainingBowlTargetMl === 0) {
    hydrationDeficitRisk = 'optimal';
  } else if (bowlGapRatio <= 0.35 && environmentScore >= 65) {
    hydrationDeficitRisk = 'optimal';
  } else if (bowlGapRatio <= 0.35) {
    hydrationDeficitRisk = 'watch';
  } else if (bowlGapRatio <= 0.55 && environmentScore >= 40) {
    hydrationDeficitRisk = 'watch';
  } else {
    hydrationDeficitRisk = 'high_risk';
  }

  // Scale stacked vessel percentages cleanly whether intake is below or above target.
  const vesselScaleMl = Math.max(totalTargetMl, dietaryWaterMl, 1);
  const wetPct = Math.round((fromWetFoodMl / vesselScaleMl) * 1000) / 10;
  const dryPct = Math.round((fromDryFoodMl / vesselScaleMl) * 1000) / 10;
  const topperPct = Math.round((fromToppersMl / vesselScaleMl) * 1000) / 10;
  const remainingPct =
    remainingBowlTargetMl > 0
      ? Math.max(0, Math.round((100 - wetPct - dryPct - topperPct) * 10) / 10)
      : 0;
  const targetLinePct =
    dietaryWaterMl > totalTargetMl
      ? Math.round((totalTargetMl / vesselScaleMl) * 1000) / 10
      : 100;

  return {
    clampedWeightKg,
    clampedTempC,
    clampedWetFoodGrams,
    clampedDryFoodGrams,
    clampedBrothTopperMl,
    baseMlPerKg,
    effectiveMlPerKg,
    totalTargetMl,
    fromWetFoodMl,
    fromDryFoodMl,
    fromToppersMl,
    dietaryWaterMl,
    remainingBowlTargetMl,
    surplusMl,
    dietaryCoveragePct,
    rawCoveragePct,
    hydrationDeficitRisk,
    environmentScore,
    practicalConversions: computePracticalConversions(remainingBowlTargetMl),
    targetConversions: computePracticalConversions(totalTargetMl),
    vesselPercentages: {
      wetPct,
      dryPct,
      topperPct,
      remainingPct,
      targetLinePct,
    },
  };
}
