import type { CatBioSoundId, CheckupAreaId, UrgencyLevel } from '@/types/feline';

export type MoodSpriteId = 'happy' | 'playful' | 'stressed' | 'pain';
export type TailPoseId = 'question' | 'cozy_wrap' | 'swishing' | 'puffed' | 'tucked';
export type EarPoseId = 'forward' | 'airplane' | 'flat';
export type EyePoseId = 'slow_blink' | 'wide_pupils' | 'relaxed' | 'squinted';

export interface MoodTranslation {
  sprite: MoodSpriteId;
  stamp: string;
  tone: 'sage' | 'sky' | 'amber' | 'danger';
  headline: string;
  meaning: string;
  whatToDo: string;
  recommendedSound: CatBioSoundId;
}

export const BIO_SOUNDS: Array<{
  id: CatBioSoundId;
  label: string;
  isWarningCue?: boolean;
}> = [
  { id: 'purr', label: 'Cat Purr (26 Hz)' },
  { id: 'breath_normal', label: 'Calm Sleep Breath' },
  { id: 'breath_wheeze', label: 'Asthma Wheeze', isWarningCue: true },
  { id: 'heart_cadence', label: 'Normal Heartbeat' },
];

export const MOOD_SPRITES: Record<MoodSpriteId, { src: string; alt: string }> = {
  happy: {
    src: '/sprites/mood-happy.webp',
    alt: 'Happy pixel cat with question-mark tail and slow-blinking eyes',
  },
  playful: {
    src: '/sprites/mood-playful.webp',
    alt: 'Playful pixel cat crouched in a pounce stance with wide pupils',
  },
  stressed: {
    src: '/sprites/mood-stressed.webp',
    alt: 'Tense pixel cat with sideways airplane ears and puffed bottle-brush tail',
  },
  pain: {
    src: '/sprites/mood-pain.webp',
    alt: 'Hunched pixel cat holding head low with flattened ears and squinted eyes',
  },
};

export const TAIL_OPTIONS: Array<{ id: TailPoseId; label: string; emoji: string }> = [
  { id: 'question', label: 'High ?-hook', emoji: '❓' },
  { id: 'cozy_wrap', label: 'Cozy wrap', emoji: '🌀' },
  { id: 'swishing', label: 'Fast swish', emoji: '⚡' },
  { id: 'puffed', label: 'Puffed big', emoji: '☁️' },
  { id: 'tucked', label: 'Tucked tight', emoji: '⬇️' },
];

export const EAR_OPTIONS: Array<{ id: EarPoseId; label: string }> = [
  { id: 'forward', label: 'Perky forward' },
  { id: 'airplane', label: 'Airplane out' },
  { id: 'flat', label: 'Flat sideways' },
];

export const EYE_OPTIONS: Array<{ id: EyePoseId; label: string }> = [
  { id: 'slow_blink', label: 'Slow blink ^ ^' },
  { id: 'relaxed', label: 'Soft round' },
  { id: 'wide_pupils', label: 'Huge pupils' },
  { id: 'squinted', label: 'Tightly squinted' },
];

export const QUICK_MOOD_PRESETS: Array<{
  id: string;
  label: string;
  tail: TailPoseId;
  ears: EarPoseId;
  eyes: EyePoseId;
}> = [
  { id: 'love', label: 'Cat Hug', tail: 'question', ears: 'forward', eyes: 'slow_blink' },
  { id: 'play', label: 'Pounce Mode', tail: 'swishing', ears: 'forward', eyes: 'wide_pupils' },
  { id: 'space', label: 'Need Space', tail: 'puffed', ears: 'airplane', eyes: 'wide_pupils' },
  { id: 'hurting', label: 'Hiding Pain', tail: 'tucked', ears: 'flat', eyes: 'squinted' },
];

export function translateCatBodyLanguage(
  tail: TailPoseId,
  ears: EarPoseId,
  eyes: EyePoseId,
  catName: string
): MoodTranslation {
  // Pain / hiding unwell cues take top priority
  if ((ears === 'flat' && eyes === 'squinted') || (tail === 'tucked' && eyes === 'squinted')) {
    return {
      sprite: 'pain',
      stamp: 'CHECK ON ME',
      tone: 'danger',
      headline: `${catName} may be hurting or feeling sick`,
      meaning:
        'Flat ears, squinted eyes while awake, and a tucked body are classic silent pain cues in cats.',
      whatToDo:
        'Switch to the 10-second Pain Check right above, and check if they are still eating and peeing normally.',
      recommendedSound: 'breath_normal',
    };
  }

  // Overstimulated / scared / hands off
  if (
    tail === 'puffed' ||
    ears === 'airplane' ||
    ears === 'flat' ||
    (tail === 'swishing' && eyes !== 'wide_pupils')
  ) {
    return {
      sprite: 'stressed',
      stamp: 'HANDS OFF',
      tone: 'amber',
      headline: `${catName} is tense or overstimulated`,
      meaning:
        'Airplane ears, a puffed tail, or a fast tail thump means "too much noise or petting — give me room!"',
      whatToDo:
        'Stop petting right away, lower your voice, and let them walk to a quiet high perch or safe hiding spot.',
      recommendedSound: 'purr',
    };
  }

  // Playful hunter mode
  if (eyes === 'wide_pupils' || (tail === 'swishing' && ears === 'forward')) {
    return {
      sprite: 'playful',
      stamp: 'PLAY TIME',
      tone: 'sky',
      headline: `${catName} is locked into playful hunter mode!`,
      meaning:
        'Big dilated pupils and perky forward ears mean high excitement — your hands look like prey right now.',
      whatToDo:
        'Grab a wand or plush toy instead of using bare fingers! 10 minutes of chase-and-catch burns zoomies.',
      recommendedSound: 'heart_cadence',
    };
  }

  // Happy, loving, relaxed
  if (eyes === 'slow_blink' || tail === 'question') {
    return {
      sprite: 'happy',
      stamp: 'PURE LOVE',
      tone: 'sage',
      headline: `${catName} feels safe and loves hanging out with you`,
      meaning:
        'A slow blink is a genuine cat kiss, and a tall question-mark tail is their happiest friendly greeting.',
      whatToDo:
        'Slow-blink gently back and offer soft cheek or chin scratches — they trust you completely!',
      recommendedSound: 'purr',
    };
  }

  return {
    sprite: 'happy',
    stamp: 'COZY & CALM',
    tone: 'sage',
    headline: `${catName} is chill and comfortable`,
    meaning:
      'Relaxed forward ears, soft eyes, and a tucked cozy tail mean they are content observing their territory.',
    whatToDo:
      'Keep the vibe calm — this is a great moment to notice their normal resting posture for future reference.',
    recommendedSound: 'purr',
  };
}

export interface GuidedCheckQuestion {
  id: string;
  question: string;
  clue: string;
  urgency: UrgencyLevel;
  verdictTitle: string;
  whyItMatters: string;
  whatToDo: string;
  boyNote?: string;
}

export interface CheckupAreaConfig {
  id: CheckupAreaId;
  label: string;
  shortHint: string;
  sprite?: string;
  emoji: string;
  normalBaseline: string;
  questions: GuidedCheckQuestion[];
}

export const CHECKUP_AREAS: CheckupAreaConfig[] = [
  {
    id: 'litter',
    label: 'Litter Box & Pee',
    shortHint: 'Straining, drops, or huge clumps',
    sprite: '/sprites/prop-litter.webp',
    emoji: '🚽',
    normalBaseline: 'Healthy cats usually make 2–4 medium pee clumps and 1–2 formed poops each day.',
    questions: [
      {
        id: 'blocked_pee',
        question: 'Straining in the box with NO pee coming out?',
        clue: 'Going back and forth, crying, or licking down there with dry litter',
        urgency: 'emergency',
        verdictTitle: 'Go to an Emergency Vet NOW',
        whyItMatters:
          'A blocked urinary tract causes toxins to build up fast and becomes life-threatening within 24–48 hours.',
        whatToDo: 'Put them gently in a carrier and head to a 24-hour emergency vet immediately — do not wait overnight.',
        boyNote: 'Male cats have a very narrow curved urinary tube, making blockages an urgent emergency.',
      },
      {
        id: 'tiny_drops',
        question: 'Peeing tiny drops, pink pee, or peeing on cool tile?',
        clue: 'Coin-sized clumps, blood tint, or avoiding the box',
        urgency: 'vet_soon',
        verdictTitle: 'Call your vet within 24 hours',
        whyItMatters:
          'Bladder irritation or crystals make peeing burn, so cats avoid the litter box thinking it caused the pain.',
        whatToDo: 'Book a vet urine check soon, add extra water to wet meals, and go to ER right away if peeing stops.',
      },
      {
        id: 'huge_clumps',
        question: 'Drinking way more water & making huge soaked clumps?',
        clue: 'Hanging near faucets or soaking through litter fast',
        urgency: 'vet_soon',
        verdictTitle: 'Book a vet blood & urine check (1–2 days)',
        whyItMatters:
          'Sudden heavy thirst is an early clue for kidney trouble, diabetes, or thyroid changes — catching it early helps a lot.',
        whatToDo: 'Keep fresh water available (never restrict water) and schedule a standard senior/adult blood & urine test.',
      },
    ],
  },
  {
    id: 'breathing',
    label: 'Breathing & Cough',
    shortHint: 'Panting, coughing, or fast breaths',
    emoji: '🫁',
    normalBaseline: 'Healthy sleeping cats breathe quietly through their nose at 15–30 breaths per minute.',
    questions: [
      {
        id: 'open_mouth',
        question: 'Breathing with mouth open or panting while resting?',
        clue: 'Open mouth, flared nostrils, or heavy belly pumping while calm',
        urgency: 'emergency',
        verdictTitle: 'Go to an Emergency Vet NOW',
        whyItMatters:
          'Cats do not pant at rest like dogs. Open-mouth breathing means they are working hard for oxygen.',
        whatToDo: 'Keep them as calm and cool as possible inside a carrier and head to the nearest ER clinic right away.',
      },
      {
        id: 'dry_cough',
        question: 'Crouching low with a dry cough (looks like a hairball)?',
        clue: 'Neck stretched low to the floor, hacking with nothing coming up',
        urgency: 'vet_soon',
        verdictTitle: 'Call your vet for a chest check (1–2 days)',
        whyItMatters:
          'Most owners think this is a stuck hairball, but repeated dry crouching coughs are the #1 sign of cat asthma.',
        whatToDo: 'Film a quick 10-second phone video for your vet, avoid sprays/scented litter, and book an exam.',
      },
      {
        id: 'mild_sneeze',
        question: 'Occasional sneezing or watery eyes (still eating fine)?',
        clue: 'Clear sniffles without hiding or skipping meals',
        urgency: 'monitor',
        verdictTitle: 'Watch at home & keep warm',
        whyItMatters:
          'Mild cat colds often clear up with rest, as long as they keep smelling their food and eating daily.',
        whatToDo: 'Warm up smelly wet food so they eat well; call your vet if they squint an eye or skip meals for 24h.',
      },
    ],
  },
  {
    id: 'tummy',
    label: 'Food & Tummy',
    shortHint: 'Not eating, vomiting, or weight loss',
    sprite: '/sprites/prop-food.webp',
    emoji: '🍽️',
    normalBaseline: 'Cats should eat every single day — vomiting every week is NOT normal.',
    questions: [
      {
        id: 'no_food_24h',
        question: 'Refusing ALL food for more than 24 hours?',
        clue: 'Hiding, hunched up, turning away even from favorite treats',
        urgency: 'emergency',
        verdictTitle: 'Call a Same-Day or Emergency Vet Today',
        whyItMatters:
          'Unlike humans or dogs, cats cannot fast safely — going 1–2 days without eating can trigger serious liver strain.',
        whatToDo: 'Do not wait another day. Call your vet or urgent care clinic today so they can check what is causing nausea or pain.',
      },
      {
        id: 'vomiting_often',
        question: 'Throwing up multiple times today (or every week)?',
        clue: 'Food, yellow foam, or frequent "hairballs"',
        urgency: 'vet_soon',
        verdictTitle: 'Call your vet (within 24–48 hours)',
        whyItMatters:
          'Repeated vomiting quickly dehydrates cats and often signals sensitive gut (IBD), allergies, or kidney strain.',
        whatToDo: 'Note how often it happens and what it looks like. Go to ER if they keep retching with nothing coming up.',
      },
      {
        id: 'losing_weight',
        question: 'Getting skinnier even though they still eat plenty?',
        clue: 'Spine or hip bones feel sharper when petting',
        urgency: 'vet_soon',
        verdictTitle: 'Book a vet checkup & blood panel',
        whyItMatters:
          'Eating well while losing weight is classic for overactive thyroid (older cats), diabetes, or gut absorption issues.',
        whatToDo: 'Weigh your cat if possible and schedule a routine vet blood test soon.',
      },
    ],
  },
  {
    id: 'mouth',
    label: 'Mouth & Teeth',
    shortHint: 'Dropping food, drooling, or bad breath',
    emoji: '🦷',
    normalBaseline: 'Pale pink moist gums, chewing evenly on both sides, and mild breath.',
    questions: [
      {
        id: 'cant_close_mouth',
        question: 'Swelling under the eye or unable to close their mouth?',
        clue: 'Face swelling, heavy bloody drool, or crying when opening mouth',
        urgency: 'emergency',
        verdictTitle: 'Seek Same-Day / ER Vet Care',
        whyItMatters: 'Sudden cheek swelling or jaw lock can mean a painful tooth root abscess or jaw injury.',
        whatToDo: 'Do not pry the mouth open — call an urgent vet clinic today for safe pain relief.',
      },
      {
        id: 'dropping_kibble',
        question: 'Dropping kibble, chewing on one side, or pawing mouth?',
        clue: 'Suddenly avoiding dry food or red stripe along the gums',
        urgency: 'vet_soon',
        verdictTitle: 'Book a vet dental check soon',
        whyItMatters:
          'Over 1 in 3 adult cats develop painful tooth erosion right at the gumline, yet keep eating to survive.',
        whatToDo: 'Offer soft wet food so eating is gentler and book a vet dental check.',
      },
    ],
  },
  {
    id: 'mobility',
    label: 'Walking & Jumping',
    shortHint: 'Limping, stiff jumps, or back legs',
    emoji: '🐾',
    normalBaseline: 'Smooth single leaps onto beds/couches and easy grooming near the tail.',
    questions: [
      {
        id: 'dragging_legs',
        question: 'Suddenly unable to walk or dragging back legs?',
        clue: 'Crying out, sudden collapse, or cold rear paws',
        urgency: 'emergency',
        verdictTitle: 'Go to an Emergency Vet IMMEDIATELY',
        whyItMatters: 'Sudden rear-leg weakness with pain can be a heart-related blood clot or spinal injury.',
        whatToDo: 'Keep them warm and calm in a carrier and rush straight to the nearest emergency hospital.',
      },
      {
        id: 'hesitating_jump',
        question: 'Hesitating before jumping or matted fur on lower back?',
        clue: 'Using chairs as stepping stones or stiff after naps',
        urgency: 'monitor',
        verdictTitle: 'Mention at your next vet visit',
        whyItMatters:
          'Cats hide joint arthritis evenly on both sides — they rarely limp, they just stop jumping high and struggle to twist to groom.',
        whatToDo: 'Take a 10-second home phone video of them walking/jumping (cats freeze at the clinic) and ask about cozy joint support.',
      },
    ],
  },
  {
    id: 'head_energy',
    label: 'Ears, Eyes & Balance',
    shortHint: 'Head tilt, scratching ears, or hiding',
    emoji: '👂',
    normalBaseline: 'Equal pupil sizes, level head, clean ears, and normal daily social routine.',
    questions: [
      {
        id: 'seizure_collapse',
        question: 'Collapse, seizures, or uneven pupils after a fall?',
        clue: 'Sudden disorientation, falling over repeatedly, or sudden blindness',
        urgency: 'emergency',
        verdictTitle: 'Go to an Emergency Vet NOW',
        whyItMatters: 'Sudden neurological changes need immediate assessment and stabilization.',
        whatToDo: 'Keep lights dim, place gently in a padded carrier, and go directly to an ER vet.',
      },
      {
        id: 'head_tilt',
        question: 'Head tilted to one side, wobbling, or dark ear gunk?',
        clue: 'Leaning on walls, rapid darting eyes, or frantic ear scratching',
        urgency: 'vet_soon',
        verdictTitle: 'Call your vet today or tomorrow',
        whyItMatters: 'Inner ear infections or ear mites disrupt balance and hurt deeply behind the eardrum.',
        whatToDo: 'Avoid pouring home drops in their ears — let your vet check the eardrum safely.',
      },
    ],
  },
];
