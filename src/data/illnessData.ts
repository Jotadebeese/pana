import type { OrganId, UrgencyLevel } from '@/types/feline';

export interface OrganMeta {
  id: OrganId;
  label: string;
  shortLabel: string;
}

export interface SymptomChecklistItem {
  id: string;
  label: string;
  hint: string;
  urgency: UrgencyLevel;
  emergencyRuleTitle?: string;
  emergencyRuleDetail?: string;
  relatedOrgans: OrganId[];
}

export interface FelineIllness {
  id: string;
  name: string;
  aliases: string[];
  organId: OrganId;
  urgencyBaseline: UrgencyLevel;
  urgencySummary: string;
  sexAlert?: string;
  overview: string;
  homeClues: string[];
  whyCatsHideIt: string;
  symptomTags: string[];
}

export interface TriageEvaluation {
  urgency: UrgencyLevel;
  headline: string;
  actionWindow: string;
  guidance: string;
  triggeredEmergencyRules: {
    id: string;
    title: string;
    detail: string;
  }[];
  matchedOrgans: OrganId[];
}

export const ORGAN_METADATA: Record<OrganId, OrganMeta> = {
  urinary_kidneys: {
    id: 'urinary_kidneys',
    label: 'Kidneys & Bladder',
    shortLabel: 'Kidneys & Bladder',
  },
  oral_dental: {
    id: 'oral_dental',
    label: 'Mouth & Teeth',
    shortLabel: 'Mouth & Teeth',
  },
  heart_lungs: {
    id: 'heart_lungs',
    label: 'Heart & Lungs',
    shortLabel: 'Heart & Lungs',
  },
  gi_tract: {
    id: 'gi_tract',
    label: 'Stomach & Gut',
    shortLabel: 'Stomach & Gut',
  },
  musculoskeletal: {
    id: 'musculoskeletal',
    label: 'Spine & Joints',
    shortLabel: 'Spine & Joints',
  },
  brain_ears: {
    id: 'brain_ears',
    label: 'Brain & Ears',
    shortLabel: 'Brain & Ears',
  },
};

export const ALL_ORGAN_IDS: OrganId[] = [
  'urinary_kidneys',
  'oral_dental',
  'heart_lungs',
  'gi_tract',
  'musculoskeletal',
  'brain_ears',
];

export const SYMPTOM_CHECKLIST: SymptomChecklistItem[] = [
  {
    id: 'straining_no_urine',
    label: 'Straining with no pee',
    hint: 'Repeated box trips with dry litter or just a drop',
    urgency: 'emergency',
    emergencyRuleTitle: 'Possible Blocked Urinary Tract',
    emergencyRuleDetail:
      'Especially in male cats, a blockage becomes life-threatening within 24–48 hours. Go to an ER vet immediately.',
    relatedOrgans: ['urinary_kidneys'],
  },
  {
    id: 'open_mouth_breathing',
    label: 'Open-mouth breathing at rest',
    hint: 'Panting or heavy belly breaths when calm',
    urgency: 'emergency',
    emergencyRuleTitle: 'Severe Breathing Trouble',
    emergencyRuleDetail:
      'Healthy cats never pant while resting. Keep them calm in a carrier and head to an emergency vet now.',
    relatedOrgans: ['heart_lungs'],
  },
  {
    id: 'hiding_anorexia',
    label: 'Not eating for 24+ hours',
    hint: 'Hiding and refusing even favorite treats',
    urgency: 'emergency',
    emergencyRuleTitle: 'Not Eating for 24–48+ Hours',
    emergencyRuleDetail:
      'Cats cannot safely fast — going 1–2 days without food strains the liver quickly. Call a same-day or ER vet.',
    relatedOrgans: ['gi_tract', 'urinary_kidneys', 'oral_dental', 'heart_lungs'],
  },
  {
    id: 'straining_drops',
    label: 'Tiny pee drops or peeing outside box',
    hint: 'Pink urine, coin-sized clumps, or peeing on cool tile',
    urgency: 'vet_soon',
    relatedOrgans: ['urinary_kidneys', 'musculoskeletal'],
  },
  {
    id: 'excessive_thirst',
    label: 'Drinking way more & huge pee clumps',
    hint: 'Hanging near water bowls or faucets constantly',
    urgency: 'vet_soon',
    relatedOrgans: ['urinary_kidneys', 'gi_tract'],
  },
  {
    id: 'dropping_food',
    label: 'Dropping food or sore mouth',
    hint: 'Chewing on one side, pawing mouth, or avoiding dry food',
    urgency: 'vet_soon',
    relatedOrgans: ['oral_dental'],
  },
  {
    id: 'vomiting_frequent',
    label: 'Throwing up often',
    hint: 'More than 1–2× a month, or multiple times today',
    urgency: 'vet_soon',
    relatedOrgans: ['gi_tract', 'urinary_kidneys'],
  },
  {
    id: 'coughing_wheezing',
    label: 'Dry cough (looks like hairball)',
    hint: 'Neck stretched low with dry hacking and nothing coming up',
    urgency: 'vet_soon',
    relatedOrgans: ['heart_lungs'],
  },
  {
    id: 'weight_loss',
    label: 'Losing weight while still eating',
    hint: 'Spine or hip bones feel sharper when petting',
    urgency: 'vet_soon',
    relatedOrgans: ['gi_tract', 'urinary_kidneys'],
  },
  {
    id: 'head_tilt_balance',
    label: 'Head tilt or wobbling',
    hint: 'Leaning on walls, darting eyes, or shaking one ear',
    urgency: 'vet_soon',
    relatedOrgans: ['brain_ears'],
  },
  {
    id: 'stiffness_jumping',
    label: 'Hesitating to jump or matted back fur',
    hint: 'Using chairs as steps or stiff after naps',
    urgency: 'monitor',
    relatedOrgans: ['musculoskeletal'],
  },
  {
    id: 'mild_sneezing',
    label: 'Mild sneezing or watery eyes',
    hint: 'Still eating normally and breathing calmly',
    urgency: 'monitor',
    relatedOrgans: ['heart_lungs', 'brain_ears'],
  },
];

export const FELINE_ILLNESSES: FelineIllness[] = [
  {
    id: 'urethral-obstruction',
    name: 'Blocked Urinary Tract',
    aliases: ['Urinary blockage', 'Plugged urethra', 'Blocked cat'],
    organId: 'urinary_kidneys',
    urgencyBaseline: 'emergency',
    urgencySummary: 'Go to ER immediately — life-threatening within 24–48 hours.',
    sexAlert: 'Mostly happens in male cats because their urinary tube is narrow and curved.',
    overview:
      'Crystals or mucus block the exit from the bladder so urine cannot get out, causing severe pain and rapid toxin buildup.',
    homeClues: [
      'Repeated litter box trips producing zero urine',
      'Crying in the box or nonstop rear licking',
      'Hiding, vomiting, or a hard, tender belly',
    ],
    whyCatsHideIt:
      'Early on it looks like mild constipation, so owners sometimes wait a day hoping it passes.',
    symptomTags: ['straining_no_urine', 'straining_drops', 'hiding_anorexia', 'vomiting_frequent'],
  },
  {
    id: 'flutd-fic',
    name: 'Bladder Irritation & Crystals (FLUTD)',
    aliases: ['Bladder infection', 'Cystitis', 'UTI', 'Bladder stones'],
    organId: 'urinary_kidneys',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'See a vet within 24 hours (ER right away if peeing stops).',
    sexAlert:
      'In male cats, bladder inflammation can shed debris that blocks urine — verify real clumps.',
    overview:
      'Painful bladder wall swelling often triggered by stress, low water intake, or mineral crystals.',
    homeClues: [
      'Tiny coin-sized pee clumps 5–10+ times a day',
      'Peeing on cool tiles, sinks, or tubs instead of the box',
      'Pink or red tint in urine',
    ],
    whyCatsHideIt:
      'Cats associate pain with the litter box and pee elsewhere, making pain look like "bad behavior."',
    symptomTags: ['straining_drops', 'straining_no_urine'],
  },
  {
    id: 'ckd',
    name: 'Chronic Kidney Disease (CKD)',
    aliases: ['Kidney trouble', 'Senior kidneys'],
    organId: 'urinary_kidneys',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Book a vet blood & urine check within 1–2 days.',
    overview:
      'Common in cats over age 7–10: kidneys gradually lose the ability to filter waste and concentrate urine.',
    homeClues: [
      'Drinking noticeably more water and huge soaked pee clumps',
      'Gradual weight loss or bony spine',
      'Morning clear-foam vomiting or picky appetite',
    ],
    whyCatsHideIt:
      'Healthy kidney tissue compensates until roughly two-thirds of kidney function is lost.',
    symptomTags: ['excessive_thirst', 'weight_loss', 'vomiting_frequent', 'hiding_anorexia'],
  },
  {
    id: 'tooth-resorption',
    name: 'Painful Tooth Erosion (Resorption)',
    aliases: ['Cat cavities', 'Tooth pain'],
    organId: 'oral_dental',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Schedule a vet dental check — exposed nerves ache constantly.',
    overview:
      'The tooth slowly breaks down from the gumline inward, exposing sensitive nerve tissue in over a third of adult cats.',
    homeClues: [
      'Dropping kibble mid-bite or tilting head while eating',
      'Chewing on one side or swallowing kibble whole',
      'Pink tissue creeping onto a tooth at the gumline',
    ],
    whyCatsHideIt:
      'Cats keep eating despite sharp pain, and much of the erosion hides below the gums.',
    symptomTags: ['dropping_food', 'hiding_anorexia'],
  },
  {
    id: 'gingivitis-periodontal',
    name: 'Gum Disease & Tartar',
    aliases: ['Sore gums', 'Gingivitis', 'Stomatitis'],
    organId: 'oral_dental',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Book a vet dental exam before infection reaches tooth roots.',
    overview:
      'Plaque and tartar inflame the gums, leading to tender red mouth tissue and bad breath.',
    homeClues: [
      'Bright red stripe along the gumline',
      'Bad breath, drooling, or pulling away from chin pets',
      'Preferring soft food over dry kibble',
    ],
    whyCatsHideIt:
      'Instead of crying, cats simply swallow food faster and groom slightly less.',
    symptomTags: ['dropping_food', 'hiding_anorexia'],
  },
  {
    id: 'feline-asthma',
    name: 'Cat Asthma',
    aliases: ['Allergic coughing', 'Bronchitis', 'Wheezing'],
    organId: 'heart_lungs',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'See a vet soon for chest X-rays (ER if breathing with mouth open).',
    overview:
      'Inflamed, narrowed airways triggered by dusty litter, smoke, or fragrances make breathing tight.',
    homeClues: [
      'Crouching flat with neck outstretched, making dry hacking coughs',
      'Looks like trying to cough up a hairball — nothing comes out',
      'Soft whistling breath or sleeping faster than 30 breaths/min',
    ],
    whyCatsHideIt: 'Almost every owner mistakes early asthma attacks for harmless hairballs.',
    symptomTags: ['coughing_wheezing', 'open_mouth_breathing'],
  },
  {
    id: 'hcm-heart',
    name: 'Heart Muscle Thickening (HCM)',
    aliases: ['Heart disease', 'Heart murmur'],
    organId: 'heart_lungs',
    urgencyBaseline: 'emergency',
    urgencySummary: 'ER now for open-mouth breathing or weak back legs; prompt vet check for fast sleep breaths.',
    overview:
      'Thickened heart muscle reduces pumping efficiency and can cause fluid around the lungs.',
    homeClues: [
      'Panting or open-mouth breathing at rest (ER)',
      'Sleeping breathing rate stays above 30 breaths/min',
      'Sudden crying with cold or weak back legs (ER)',
    ],
    whyCatsHideIt:
      'Cats just sleep more when tired, and nearly half of cats with HCM have no heart murmur.',
    symptomTags: ['open_mouth_breathing', 'hiding_anorexia'],
  },
  {
    id: 'uri-viral',
    name: 'Cat Cold (Upper Respiratory Bug)',
    aliases: ['Cat flu', 'Herpesvirus', 'Sneezing'],
    organId: 'heart_lungs',
    urgencyBaseline: 'monitor',
    urgencySummary: 'Keep warm and eating if mild; call vet within 24h if squinting or refusing food.',
    overview:
      'Common viral cold causing sneezing, sniffles, and watery eyes — often flares after stress.',
    homeClues: [
      'Frequent sneezing and runny nose',
      'Watery or slightly squinty eyes',
      'Sniffing food and walking away because congestion blocks smell',
    ],
    whyCatsHideIt: 'When cats cannot smell their food, they quietly stop eating.',
    symptomTags: ['mild_sneezing', 'hiding_anorexia'],
  },
  {
    id: 'ibd-hairballs',
    name: 'Sensitive Gut / IBD',
    aliases: ['Chronic vomiting', 'Hairballs', 'Food allergy'],
    organId: 'gi_tract',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Book a vet check — vomiting every week is not normal.',
    overview:
      'Ongoing stomach or intestinal inflammation causes frequent vomiting or soft stool.',
    homeClues: [
      'Throwing up more than once or twice a month (even hair or foam)',
      'Soft, mushy stool or loud tummy gurgles',
      'Slow weight loss or turning suddenly picky',
    ],
    whyCatsHideIt: 'Weekly vomiting is often dismissed as "normal hairballs" for years.',
    symptomTags: ['vomiting_frequent', 'weight_loss', 'hiding_anorexia'],
  },
  {
    id: 'diabetes-mellitus',
    name: 'Cat Diabetes',
    aliases: ['High blood sugar'],
    organId: 'gi_tract',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Vet visit within 1–2 days (ER if vomiting and very weak).',
    overview:
      'Poor insulin response causes sugar to spill into urine, driving heavy thirst and hunger.',
    homeClues: [
      'Drinking lots of water with huge, sticky litter clumps',
      'Always begging for food while losing weight',
      'Walking flat on the back ankles instead of toes',
    ],
    whyCatsHideIt: 'A big appetite looks healthy at first, and fluffy fur hides weight loss.',
    symptomTags: ['excessive_thirst', 'weight_loss', 'stiffness_jumping', 'vomiting_frequent'],
  },
  {
    id: 'hyperthyroidism',
    name: 'Overactive Thyroid',
    aliases: ['High thyroid', 'Senior weight loss'],
    organId: 'gi_tract',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Vet blood test within 1–2 days to protect heart and blood pressure.',
    overview:
      'Common in cats over age 9–10: excess thyroid hormone pushes metabolism and heart rate into overdrive.',
    homeClues: [
      'Older cat eating double portions while getting thinner',
      'Loud night meowing, pacing, or restless energy',
      'Unkempt coat or occasional vomiting',
    ],
    whyCatsHideIt: 'Bursts of energy make older cats seem "young again" while their heart works overtime.',
    symptomTags: ['weight_loss', 'vomiting_frequent', 'excessive_thirst'],
  },
  {
    id: 'osteoarthritis',
    name: 'Joint Stiffness & Arthritis',
    aliases: ['Sore joints', 'Senior stiffness'],
    organId: 'musculoskeletal',
    urgencyBaseline: 'monitor',
    urgencySummary: 'Bring short phone videos of jumping to your next vet visit.',
    overview: 'Worn joint cushions in hips, elbows, or lower back — affects most senior cats.',
    homeClues: [
      'Pausing before jumping or using a chair as a stepping stone',
      'Matted fur near the tail base from stiffness when grooming',
      'Peeing beside a high-sided litter box',
    ],
    whyCatsHideIt: 'Cats rarely limp because both sides ache evenly — they just jump less.',
    symptomTags: ['stiffness_jumping', 'straining_drops'],
  },
  {
    id: 'vestibular-otitis',
    name: 'Ear Infection & Balance Trouble',
    aliases: ['Ear mites', 'Head tilt', 'Vestibular'],
    organId: 'brain_ears',
    urgencyBaseline: 'vet_soon',
    urgencySummary: 'Same-day vet check for sudden head tilt or wobbling.',
    overview: 'Irritation in the ear canal or inner balance center makes the room feel tilted.',
    homeClues: [
      'Tilted head or leaning against walls while walking',
      'Eyes flicking side-to-side',
      'Dark crumbly ear dirt or scratching one ear',
    ],
    whyCatsHideIt: 'Deep ear inflammation builds quietly behind the eardrum until balance tips.',
    symptomTags: ['head_tilt_balance', 'mild_sneezing'],
  },
];

const URGENCY_RANK: Record<UrgencyLevel, number> = {
  monitor: 1,
  vet_soon: 2,
  emergency: 3,
};

export function evaluateTriageSymptoms(selectedIds: string[]): TriageEvaluation {
  const selectedSet = new Set(selectedIds);
  const selectedItems = SYMPTOM_CHECKLIST.filter((item) => selectedSet.has(item.id));

  if (selectedItems.length === 0) {
    return {
      urgency: 'monitor',
      headline: 'Tap any signs you notice',
      actionWindow: 'No signs selected yet',
      guidance:
        'Select anything matching your cat to see whether to watch at home, call your vet, or head straight to an emergency clinic.',
      triggeredEmergencyRules: [],
      matchedOrgans: [],
    };
  }

  let highestUrgency: UrgencyLevel = 'monitor';
  const emergencyRules: { id: string; title: string; detail: string }[] = [];
  const organSet = new Set<OrganId>();

  for (const item of selectedItems) {
    if (URGENCY_RANK[item.urgency] > URGENCY_RANK[highestUrgency]) {
      highestUrgency = item.urgency;
    }
    if (item.urgency === 'emergency' && item.emergencyRuleTitle && item.emergencyRuleDetail) {
      emergencyRules.push({
        id: item.id,
        title: item.emergencyRuleTitle,
        detail: item.emergencyRuleDetail,
      });
    }
    for (const organ of item.relatedOrgans) {
      organSet.add(organ);
    }
  }

  if (highestUrgency === 'emergency') {
    return {
      urgency: 'emergency',
      headline: 'Go to an ER vet now',
      actionWindow: 'Seek emergency care today',
      guidance:
        'At least one sign you picked can turn life-threatening quickly in cats. Call your nearest 24-hour emergency clinic now.',
      triggeredEmergencyRules: emergencyRules,
      matchedOrgans: Array.from(organSet),
    };
  }

  if (highestUrgency === 'vet_soon') {
    return {
      urgency: 'vet_soon',
      headline: 'Call your vet (1–2 days)',
      actionWindow: 'Book an exam within 24–48 hours',
      guidance:
        'Cats hide discomfort well, so these signs deserve a prompt vet check. Go to an ER immediately if breathing worsens, eating stops for 24h+, or peeing stops.',
      triggeredEmergencyRules: [],
      matchedOrgans: Array.from(organSet),
    };
  }

  return {
    urgency: 'monitor',
    headline: 'Watch closely at home',
    actionWindow: 'Log changes & mention at routine checkup',
    guidance:
      'As long as your cat is still eating, peeing normally, and breathing calmly, keep a quick note. Call your vet if appetite or breathing changes.',
    triggeredEmergencyRules: [],
    matchedOrgans: Array.from(organSet),
  };
}
