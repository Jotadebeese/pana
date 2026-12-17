import type { AnatomyLayer, CatBioSoundId, OrganId } from '@/types/feline';

export interface OrganHotspot {
  /** Horizontal percent (0–100) on the 3:2 cat anatomy canvas */
  xPct: number;
  /** Vertical percent (0–100) on the 3:2 cat anatomy canvas */
  yPct: number;
  /** Preferred label offset direction so pills never overlap */
  labelSide: 'top' | 'bottom' | 'left' | 'right';
}

export interface OrganAnatomyInfo {
  id: OrganId;
  label: string;
  shortLabel: string;
  colorHex: string;
  hotspot: OrganHotspot;
  plainEnglishFunction: string;
  normalAtHome: string[];
  sexSpecificNote?: {
    male: string;
    female: string;
  };
  earlyWarningSigns: string[];
  emergencyRedFlag: string;
  recommendedSoundId: CatBioSoundId;
}

export interface BioSoundMeta {
  id: CatBioSoundId;
  label: string;
  cadenceSummary: string;
  plainMeaning: string;
  isWarningCue?: boolean;
}

export interface AnatomyLayerMeta {
  id: AnatomyLayer;
  label: string;
}

export const ANATOMY_LAYERS: AnatomyLayerMeta[] = [
  { id: 'inside', label: 'Inside (Organs)' },
  { id: 'outside', label: 'Outside' },
];

export const BIO_SOUNDS: BioSoundMeta[] = [
  {
    id: 'purr',
    label: 'Cat Purr',
    cadenceSummary: 'Soft 26 Hz rumble',
    plainMeaning:
      'Usually means comfort — though stressed or hurting cats also purr to self-soothe.',
  },
  {
    id: 'breath_normal',
    label: 'Calm Sleep Breath',
    cadenceSummary: '15–30 breaths / min',
    plainMeaning:
      'Quiet nose breathing with a gentle belly rise. Count chest rises for 60 seconds while deeply asleep.',
  },
  {
    id: 'breath_wheeze',
    label: 'Asthma Wheeze',
    cadenceSummary: 'Tight whistle on exhale',
    plainMeaning:
      'Narrowed airways make a soft whistle on exhale, often paired with a low cough that looks like a hairball.',
    isWarningCue: true,
  },
  {
    id: 'heart_cadence',
    label: 'Normal Heartbeat',
    cadenceSummary: '140–220 beats / min',
    plainMeaning:
      'Much faster than a human heart — a quick, steady "lub-dub" rhythm.',
  },
];

export const BIO_SOUND_BY_ID: Record<CatBioSoundId, BioSoundMeta> = {
  purr: BIO_SOUNDS[0],
  breath_normal: BIO_SOUNDS[1],
  breath_wheeze: BIO_SOUNDS[2],
  heart_cadence: BIO_SOUNDS[3],
};

export const ANATOMY_DATA: Record<OrganId, OrganAnatomyInfo> = {
  brain_ears: {
    id: 'brain_ears',
    label: 'Brain & Ears',
    shortLabel: 'Brain & Ears',
    colorHex: '#C8841E',
    hotspot: { xPct: 73.2, yPct: 27.5, labelSide: 'top' },
    plainEnglishFunction:
      'Controls sharp hearing, night vision, and the mid-air balance reflex that lets cats land on their feet.',
    normalAtHome: [
      'Both pupils are the same size and react evenly to light.',
      'Ears swivel freely without constant scratching or head shaking.',
      'Walks steadily with a level head.',
    ],
    earlyWarningSigns: [
      'Tilting their head to one side or wobbling when walking',
      'Dark "coffee-ground" gunk in the ears or frequent ear scratching',
      'Eyes flicking side-to-side or sudden confusion at night',
    ],
    emergencyRedFlag:
      'Sudden collapse, seizures, uneven pupil sizes after a fall, or sudden blindness.',
    recommendedSoundId: 'purr',
  },
  oral_dental: {
    id: 'oral_dental',
    label: 'Mouth & Teeth',
    shortLabel: 'Mouth & Teeth',
    colorHex: '#C94B5A',
    hotspot: { xPct: 77.6, yPct: 38.8, labelSide: 'bottom' },
    plainEnglishFunction:
      'Built like scissors for slicing meat. Cats instinctively keep eating even with painful tooth roots.',
    normalAtHome: [
      'Pale pink, moist gums with 30 adult teeth.',
      'Chews evenly without tilting their head or dropping food.',
      'Mild breath (a strong rotten smell is not normal).',
    ],
    earlyWarningSigns: [
      'Dropping kibble, chewing on one side, or pawing at the mouth',
      'A bright red line along the gums or heavy drooling',
      'Suddenly refusing dry food they used to enjoy',
    ],
    emergencyRedFlag:
      'Unable to close their mouth, swelling under an eye, or refusing food for 24+ hours.',
    recommendedSoundId: 'purr',
  },
  heart_lungs: {
    id: 'heart_lungs',
    label: 'Heart & Lungs',
    shortLabel: 'Heart & Lungs',
    colorHex: '#C94436',
    hotspot: { xPct: 60.2, yPct: 52.5, labelSide: 'bottom' },
    plainEnglishFunction:
      'A fast-beating heart and quiet nose breathing tucked inside the ribcage power bursts of speed and climbing.',
    normalAtHome: [
      '15 to 30 breaths per minute while fast asleep.',
      'Quiet nose breathing — healthy cats never pant while resting.',
      'Normal temperature is 38.0–39.2 °C (100.5–102.5 °F).',
    ],
    sexSpecificNote: {
      male: 'Male cats have a slightly higher rate of heart muscle thickening (HCM), so counting sleeping breaths once in a while is an easy habit.',
      female: 'Any cat can develop heart or asthma issues — counting calm sleeping breaths (< 30/min) is the easiest home check.',
    },
    earlyWarningSigns: [
      'Sleeping breathing stays above 30 breaths per minute',
      'Crouching low with a dry cough that looks like a stuck hairball',
      'Wheezing sound or heavy belly movement while breathing',
    ],
    emergencyRedFlag:
      'Open-mouth breathing or panting while resting, pale/blue gums, or sudden weak/cold back legs.',
    recommendedSoundId: 'heart_cadence',
  },
  gi_tract: {
    id: 'gi_tract',
    label: 'Stomach & Gut',
    shortLabel: 'Stomach & Gut',
    colorHex: '#C87128',
    hotspot: { xPct: 48.0, yPct: 57.5, labelSide: 'bottom' },
    plainEnglishFunction:
      'A short digestive tract built for meat. Cats need steady daily meals — skipping food for 1–2 days stresses the liver fast.',
    normalAtHome: [
      '1–2 formed, moist poops per day.',
      'Eats every day (never let a cat fast for 24–48 hours).',
      'Weekly vomiting is NOT normal — even "just hairballs."',
    ],
    earlyWarningSigns: [
      'Skipping all meals for 24 hours or more',
      'Throwing up more than once or twice a month',
      'Losing weight while acting extra hungry, or runny diarrhea',
    ],
    emergencyRedFlag:
      'Not eating for 24–48 hours, repeated dry retching, or yellow tint inside ears or gums.',
    recommendedSoundId: 'breath_normal',
  },
  urinary_kidneys: {
    id: 'urinary_kidneys',
    label: 'Kidneys & Bladder',
    shortLabel: 'Kidneys & Bladder',
    colorHex: '#1E749B',
    hotspot: { xPct: 39.8, yPct: 51.5, labelSide: 'bottom' },
    plainEnglishFunction:
      'Desert-evolved kidneys concentrate urine tightly to save water. Wet food and fresh water help prevent painful crystals.',
    normalAtHome: [
      '2 to 4 medium pee clumps in the litter box every day.',
      'Enters the box calmly without crying or rushing out.',
      'Needs ~50–60 ml of total water per kg daily (mostly from wet food).',
    ],
    sexSpecificNote: {
      male: 'Male cats have a much longer, narrower urinary tube where crystals or mucus can plug completely. Always watch for real pee clumps.',
      female: 'Female cats have a shorter, wider urinary tube so full blockages are much rarer — though bladder irritation and UTIs still need prompt care.',
    },
    earlyWarningSigns: [
      'Many box trips leaving tiny drops — or nothing at all',
      'Peeing on cool tile, sinks, or tubs (avoiding a painful box)',
      'Pink-tinted urine, nonstop rear licking, or huge soaked clumps',
    ],
    emergencyRedFlag:
      'Straining in the litter box with NO pee coming out — especially in male cats — is fatal within 24–48 hours. Go to an ER vet right away.',
    recommendedSoundId: 'breath_wheeze',
  },
  musculoskeletal: {
    id: 'musculoskeletal',
    label: 'Spine & Joints',
    shortLabel: 'Spine & Joints',
    colorHex: '#6B655D',
    hotspot: { xPct: 34.5, yPct: 40.0, labelSide: 'top' },
    plainEnglishFunction:
      'A spring-like spine and floating collarbones let cats leap several times their height and twist smoothly to groom.',
    normalAtHome: [
      'Jumps onto beds or couches in one clean leap.',
      'Twists easily to groom their lower back and tail base.',
      'Steps smoothly into standard litter boxes.',
    ],
    earlyWarningSigns: [
      'Hesitating before jumping or using a chair as a stepping stone',
      'Matted or greasy fur near the tail base (too stiff to reach)',
      'Peeing right outside a tall-sided litter box',
    ],
    emergencyRedFlag:
      'Sudden inability to walk, crying out, or dragging back legs — seek ER care immediately.',
    recommendedSoundId: 'purr',
  },
};

export const ORGAN_ORDER: OrganId[] = [
  'brain_ears',
  'oral_dental',
  'heart_lungs',
  'gi_tract',
  'urinary_kidneys',
  'musculoskeletal',
];

export const ORGAN_LIST: OrganAnatomyInfo[] = ORGAN_ORDER.map((id) => ANATOMY_DATA[id]);
