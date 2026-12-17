import type {
  ActivityLevel,
  EnvironmentAuditKey,
  EnvironmentAuditState,
  HealthMode,
  LifeStage,
} from '@/lib/hydrationMath';

export interface HydrationEducationCard {
  id: string;
  tag: string;
  title: string;
  metricBadge: string;
  summary: string;
  practicalTakeaway: string;
}

export interface EnvironmentAuditItem {
  key: EnvironmentAuditKey;
  label: string;
  weight: number;
  whyItMatters: string;
  actionableFix: string;
}

export interface HydrationPreset {
  id: string;
  label: string;
  subtitle: string;
  wetFoodGrams: number;
  dryFoodGrams: number;
  brothTopperMl: number;
  healthMode?: HealthMode;
  lifeStage?: LifeStage;
}

export const LIFE_STAGE_OPTIONS: Array<{
  value: LifeStage;
  label: string;
  rateLabel: string;
  note: string;
}> = [
  {
    value: 'kitten',
    label: 'Kitten (under 1 yr)',
    rateLabel: '65 ml/kg',
    note: 'Growing kittens burn energy quickly and need extra water per kg.',
  },
  {
    value: 'adult',
    label: 'Adult (1–7 yrs)',
    rateLabel: '55 ml/kg',
    note: 'Typical healthy adult cat baseline (~50–60 ml per kg a day).',
  },
  {
    value: 'senior',
    label: 'Senior (8+ yrs)',
    rateLabel: '60 ml/kg',
    note: 'Older kidneys hold onto water less well, so extra moisture helps.',
  },
  {
    value: 'nursing',
    label: 'Nursing Mom',
    rateLabel: '85 ml/kg',
    note: 'Making milk takes a lot of extra daily fluid.',
  },
];

export const ACTIVITY_OPTIONS: Array<{
  value: ActivityLevel;
  label: string;
  factorLabel: string;
}> = [
  { value: 'sedentary', label: 'Mostly Naps', factorLabel: '0.95x' },
  { value: 'moderate', label: 'Normal Play', factorLabel: '1.00x' },
  { value: 'active', label: 'Very Playful', factorLabel: '1.08x' },
];

export const HEALTH_MODE_OPTIONS: Array<{
  value: HealthMode;
  label: string;
  subtitle: string;
}> = [
  {
    value: 'maintenance',
    label: 'Healthy Cat',
    subtitle: 'Standard daily water goal',
  },
  {
    value: 'urinary_ckd',
    label: 'Urinary / Kidney Support (+22%)',
    subtitle: 'Extra water goal to help flush crystals or support older kidneys',
  },
];

export const HYDRATION_PRESETS: HydrationPreset[] = [
  {
    id: 'all_dry',
    label: 'Dry Food Only',
    subtitle: '0g wet · 65g dry',
    wetFoodGrams: 0,
    dryFoodGrams: 65,
    brothTopperMl: 0,
    healthMode: 'maintenance',
  },
  {
    id: 'mixed_50_50',
    label: 'Half Wet, Half Dry',
    subtitle: '100g wet · 35g dry',
    wetFoodGrams: 100,
    dryFoodGrams: 35,
    brothTopperMl: 0,
    healthMode: 'maintenance',
  },
  {
    id: 'wet_plus_broth',
    label: 'Mostly Wet + Water Splash',
    subtitle: '220g wet · 10g dry · 30ml splash',
    wetFoodGrams: 220,
    dryFoodGrams: 10,
    brothTopperMl: 30,
    healthMode: 'maintenance',
  },
  {
    id: 'ckd_flush',
    label: 'Extra Kidney / Bladder Support',
    subtitle: '240g wet · 45ml splash',
    wetFoodGrams: 240,
    dryFoodGrams: 0,
    brothTopperMl: 45,
    healthMode: 'urinary_ckd',
  },
];

export const ENVIRONMENT_AUDIT_ITEMS: EnvironmentAuditItem[] = [
  {
    key: 'wideShallowBowl',
    label: 'Wide, shallow ceramic or steel bowl',
    weight: 15,
    whyItMatters:
      'Deep narrow bowls bend sensitive whiskers every time your cat drinks, and plastic bowls can cause chin acne.',
    actionableFix: 'Switch to a wide (15+ cm) shallow ceramic or stainless-steel dish filled near the top.',
  },
  {
    key: 'circulatingFountain',
    label: 'Moving water fountain',
    weight: 15,
    whyItMatters:
      'In nature, still water can carry germs, so many cats instinctively trust gently flowing water more.',
    actionableFix: 'Try a quiet ceramic or stainless fountain and rinse the filter weekly.',
  },
  {
    key: 'separatedFromFood',
    label: 'Water kept at least 1 meter from food',
    weight: 20,
    whyItMatters:
      'Wild cats avoid drinking right next to food so scraps don’t taint their water. Double food+water trays trigger this instinct.',
    actionableFix: 'Separate food and water bowls by at least 1–2 meters.',
  },
  {
    key: 'separatedFromLitter',
    label: 'Water kept far from litter boxes',
    weight: 20,
    whyItMatters:
      'Cats dislike drinking near bathroom smells and will quietly drink less if the bowl sits near a litter tray.',
    actionableFix: 'Keep water stations in a different room or at least 1.5 meters from litter boxes.',
  },
  {
    key: 'multipleStations',
    label: '2 or more water spots around the home',
    weight: 10,
    whyItMatters:
      'Because cats rarely feel strong thirst, they drink mostly when they happen to walk past fresh water.',
    actionableFix: 'Put a second water dish in a quiet hallway or near a favorite sunny nap spot.',
  },
  {
    key: 'dailyRinseRefill',
    label: 'Washed and refilled every day',
    weight: 20,
    whyItMatters:
      'Dust and saliva form a slimy film within 24 hours that cats can smell even when the water looks clear.',
    actionableFix: 'Dump, wipe with warm water, and refill with fresh water once a day.',
  },
];

export const HYDRATION_EDUCATION_CARDS: HydrationEducationCard[] = [
  {
    id: 'desert-evolution',
    tag: 'Why cats barely drink',
    title: 'Cats are built to get water from food, not bowls',
    metricBadge: '~78% water in wet food',
    summary:
      'Wild cats get most of their water from fresh prey (~70–75% moisture), so house cats naturally have a very weak thirst drive.',
    practicalTakeaway:
      'Wet food (~78% water) hydrates naturally; dry kibble (~9% water) leaves almost all the work to the water bowl.',
  },
  {
    id: 'blunted-thirst',
    tag: 'Easy meal trick',
    title: 'A splash of warm water beats a bigger bowl',
    metricBadge: '1–2 tbsp per meal',
    summary:
      'Unlike dogs, cats can become mildly dehydrated before they even feel thirsty enough to walk to a bowl.',
    practicalTakeaway:
      'Stirring 1–2 tablespoons of warm water (or plain unsalted broth with zero onion/garlic) into wet food adds effortless hydration.',
  },
  {
    id: 'urine-concentration',
    tag: 'Bladder protection',
    title: 'More water = diluted urine and fewer crystals',
    metricBadge: 'Flushes bladder naturally',
    summary:
      'When cats drink too little, urine becomes dark and concentrated, making painful bladder crystals and plugs much more likely.',
    practicalTakeaway:
      'Steady wet food plus clean water stations keep pee lighter and help protect both male bladders and senior kidneys.',
  },
];

export function getActionableEnvironmentFixes(
  environment: EnvironmentAuditState
): EnvironmentAuditItem[] {
  return ENVIRONMENT_AUDIT_ITEMS.filter((item) => !environment[item.key]);
}
