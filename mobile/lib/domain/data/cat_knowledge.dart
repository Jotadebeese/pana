enum DecodeGroup {
  all('All'),
  tail('Tail'),
  face('Face'),
  posture('Posture');

  const DecodeGroup(this.label);
  final String label;
}

enum MoodTone { happy, calm, alert, stress }

class DecodeCue {
  const DecodeCue({
    required this.id,
    required this.group,
    required this.title,
    required this.shortCue,
    required this.meaning,
    required this.actionNow,
    required this.spriteAsset,
    required this.tone,
  });

  final String id;
  final DecodeGroup group;
  final String title;
  final String shortCue;
  final String meaning;
  final String actionNow;
  final String spriteAsset;
  final MoodTone tone;
}

const List<DecodeCue> kDecodeCues = [
  DecodeCue(
    id: 'tail_happy',
    group: DecodeGroup.tail,
    title: 'Question-Mark Tail',
    shortCue: 'Upright with curved tip',
    meaning: 'Friendly greeting — your cat feels safe and happy to see you.',
    actionNow: 'Offer a slow hand to sniff and give gentle cheek or chin scratches.',
    spriteAsset: 'assets/sprites/decode-tail-happy.webp',
    tone: MoodTone.happy,
  ),
  DecodeCue(
    id: 'eyes_blink',
    group: DecodeGroup.face,
    title: 'Slow Blink',
    shortCue: 'Soft half-closed eyes',
    meaning: 'A feline “I love you” — total trust with zero threat.',
    actionNow: 'Slow-blink right back! Most cats will blink back a second time.',
    spriteAsset: 'assets/sprites/decode-eyes-blink.webp',
    tone: MoodTone.happy,
  ),
  DecodeCue(
    id: 'posture_loaf',
    group: DecodeGroup.posture,
    title: 'Cozy Loaf',
    shortCue: 'Paws tucked neatly under',
    meaning: 'Warm, relaxed, and comfortable — resting without feeling guarded.',
    actionNow: 'Let them nap undisturbed or softly talk nearby.',
    spriteAsset: 'assets/sprites/decode-posture-loaf.webp',
    tone: MoodTone.calm,
  ),
  DecodeCue(
    id: 'posture_belly',
    group: DecodeGroup.posture,
    title: 'Belly-Up Roll',
    shortCue: 'Showing soft belly',
    meaning: 'Deep trust — not always an invitation for a belly rub!',
    actionNow: 'Pet their head or cheeks first; belly rubs often trigger playful kicks.',
    spriteAsset: 'assets/sprites/decode-posture-belly.webp',
    tone: MoodTone.happy,
  ),
  DecodeCue(
    id: 'posture_knead',
    group: DecodeGroup.posture,
    title: 'Making Biscuits',
    shortCue: 'Rhythmic paw kneading',
    meaning: 'Deep kitten-like comfort, scent-marking you as family.',
    actionNow: 'Keep a soft blanket on your lap and enjoy the purrs.',
    spriteAsset: 'assets/sprites/decode-posture-knead.webp',
    tone: MoodTone.calm,
  ),
  DecodeCue(
    id: 'posture_hunt',
    group: DecodeGroup.posture,
    title: 'Wiggle & Crouch',
    shortCue: 'Low body, focused eyes',
    meaning: 'Playful hunting energy building up — ready to pounce!',
    actionNow: 'Grab a wand or toss a toy away from your hands for 5–10 minutes.',
    spriteAsset: 'assets/sprites/decode-posture-hunt.webp',
    tone: MoodTone.alert,
  ),
  DecodeCue(
    id: 'ears_airplane',
    group: DecodeGroup.face,
    title: 'Airplane Ears',
    shortCue: 'Ears sideways, wide pupils',
    meaning: 'Overstimulated, startled, or uneasy about something nearby.',
    actionNow: 'Pause petting, lower your voice, and give them an easy exit route.',
    spriteAsset: 'assets/sprites/decode-ears-airplane.webp',
    tone: MoodTone.stress,
  ),
  DecodeCue(
    id: 'tail_puffed',
    group: DecodeGroup.tail,
    title: 'Puffed Tail & Arch',
    shortCue: 'Halloween arch, big tail',
    meaning: 'Frightened or defensive — trying to look big to avoid a fight.',
    actionNow: 'Never corner or pick them up; give calm space until fur flattens.',
    spriteAsset: 'assets/sprites/decode-tail-puffed.webp',
    tone: MoodTone.stress,
  ),
];

class GrimaceLevel {
  const GrimaceLevel({
    required this.score,
    required this.label,
    required this.summary,
    required this.cues,
    required this.guidance,
    required this.spriteAsset,
  });

  final int score;
  final String label;
  final String summary;
  final String cues;
  final String guidance;
  final String spriteAsset;
}

const List<GrimaceLevel> kGrimaceLevels = [
  GrimaceLevel(
    score: 0,
    label: 'Relaxed (0)',
    summary: 'Comfortable & pain-free',
    cues: 'Ears forward · eyes open · round soft muzzle · gently curved whiskers.',
    guidance: 'Looks calm and comfortable. Keep up normal meals, water, and play.',
    spriteAsset: 'assets/sprites/grimace-0-relaxed.webp',
  ),
  GrimaceLevel(
    score: 1,
    label: 'Mild Tension (1)',
    summary: 'Slight discomfort or stress',
    cues: 'Ears slightly tilted · eyes partially narrowed · slight cheek tension.',
    guidance: 'Watch closely over the next few hours. Note appetite, litter, and hiding.',
    spriteAsset: 'assets/sprites/grimace-1-mild.webp',
  ),
  GrimaceLevel(
    score: 2,
    label: 'Pain Sign (2)',
    summary: 'Visible facial pain cues',
    cues: 'Ears rotated flat/outward · eyes tightly squinted · flattened muzzle · straight forward whiskers.',
    guidance: 'Cats hide pain well — if this expression persists while resting, schedule a vet check.',
    spriteAsset: 'assets/sprites/grimace-2-pain.webp',
  ),
];

enum TriageUrgency { green, amber, red }

class SymptomCheck {
  const SymptomCheck({
    required this.id,
    required this.emoji,
    required this.title,
    required this.urgency,
    required this.verdict,
    required this.nextStep,
  });

  final String id;
  final String emoji;
  final String title;
  final TriageUrgency urgency;
  final String verdict;
  final String nextStep;
}

const List<SymptomCheck> kSymptomChecks = [
  SymptomCheck(
    id: 'straining',
    emoji: '🚨',
    title: 'Straining in litter box, little/no pee',
    urgency: TriageUrgency.red,
    verdict: 'Go to ER vet now',
    nextStep: 'Especially urgent in male cats — urinary blockages turn life-threatening within 24 hours.',
  ),
  SymptomCheck(
    id: 'panting',
    emoji: '🚨',
    title: 'Open-mouth breathing or panting at rest',
    urgency: TriageUrgency.red,
    verdict: 'Urgent vet visit',
    nextStep: 'Healthy cats breathe quietly through their nose at rest. Keep them cool and head to a vet.',
  ),
  SymptomCheck(
    id: 'not_eating',
    emoji: '⚠️',
    title: 'Refusing all food for 24+ hours',
    urgency: TriageUrgency.red,
    verdict: 'Call vet today',
    nextStep: 'Cats cannot safely fast — skipping meals for 24–48h risks liver strain (hepatic lipidosis).',
  ),
  SymptomCheck(
    id: 'vomiting',
    emoji: '🟡',
    title: 'Vomited once, acting normal',
    urgency: TriageUrgency.amber,
    verdict: 'Monitor closely',
    nextStep: 'An occasional hairball happens. Call a vet if vomiting repeats >2× in 24h, has blood, or they look lethargic.',
  ),
  SymptomCheck(
    id: 'hiding',
    emoji: '🟡',
    title: 'Hiding more than usual',
    urgency: TriageUrgency.amber,
    verdict: 'Check Grimace Scale & meals',
    nextStep: 'New noise or guests can trigger hiding, but sudden hiding + skipping food is often early pain.',
  ),
  SymptomCheck(
    id: 'sleeping_more',
    emoji: '🟢',
    title: 'Sleeping 14–16 hours a day',
    urgency: TriageUrgency.green,
    verdict: 'Totally normal!',
    nextStep: 'Adult cats naturally sleep 12–16 hours daily (seniors up to 18h). Just watch for sudden energy drops.',
  ),
];

enum SafetyRating {
  safe('SAFE'),
  caution('CAUTION'),
  toxic('TOXIC');

  const SafetyRating(this.badge);
  final String badge;
}

enum SafetyCategory {
  all('All'),
  food('Food'),
  plant('Plants'),
  home('Home');

  const SafetyCategory(this.label);
  final String label;
}

class SafetyItem {
  const SafetyItem({
    required this.name,
    required this.category,
    required this.rating,
    required this.reason,
  });

  final String name;
  final SafetyCategory category;
  final SafetyRating rating;
  final String reason;
}

const List<SafetyItem> kSafetyCatalog = [
  // TOXIC — Most important to find instantly!
  SafetyItem(name: 'Lilies (All True Lilies)', category: SafetyCategory.plant, rating: SafetyRating.toxic, reason: 'Extremely lethal — even tiny lily pollen grains or vase water cause sudden kidney failure.'),
  SafetyItem(name: 'Onions, Garlic & Chives', category: SafetyCategory.food, rating: SafetyRating.toxic, reason: 'Damages red blood cells and causes anemia — raw, cooked, or powdered.'),
  SafetyItem(name: 'Grapes & Raisins', category: SafetyCategory.food, rating: SafetyRating.toxic, reason: 'Can trigger sudden kidney injury even in small quantities.'),
  SafetyItem(name: 'Chocolate & Cocoa', category: SafetyCategory.food, rating: SafetyRating.toxic, reason: 'Theobromine and caffeine cause heart arrhythmias and seizures.'),
  SafetyItem(name: 'Coffee, Tea & Caffeine', category: SafetyCategory.food, rating: SafetyRating.toxic, reason: 'Highly toxic stimulant causing rapid heartbeat and tremors.'),
  SafetyItem(name: 'Xylitol (Sugar-Free Gum)', category: SafetyCategory.food, rating: SafetyRating.toxic, reason: 'Dangerous artificial sweetener — keep all sugar-free snacks locked away.'),
  SafetyItem(name: 'Alcohol & Raw Yeast Dough', category: SafetyCategory.food, rating: SafetyRating.toxic, reason: 'Even tiny sips cause severe intoxication and breathing depression.'),
  SafetyItem(name: 'Ibuprofen / Paracetamol / Advil', category: SafetyCategory.home, rating: SafetyRating.toxic, reason: 'Human painkillers are fatal to cats — never give human meds.'),
  SafetyItem(name: 'Essential Oils (Tea Tree, Eucalyptus, Citrus)', category: SafetyCategory.home, rating: SafetyRating.toxic, reason: 'Cat livers cannot break down concentrated essential oils — avoid diffusers in closed rooms.'),
  SafetyItem(name: 'Monstera & Pothos (Devil’s Ivy)', category: SafetyCategory.plant, rating: SafetyRating.toxic, reason: 'Insoluble calcium oxalates cause mouth burning, drooling, and vomiting.'),
  SafetyItem(name: 'Peace Lily & Sago Palm', category: SafetyCategory.plant, rating: SafetyRating.toxic, reason: 'Sago palm causes severe liver failure; peace lily irritates mouth & throat.'),
  SafetyItem(name: 'Aloe Vera', category: SafetyCategory.plant, rating: SafetyRating.toxic, reason: 'Saponins in the plant sap trigger vomiting and diarrhea.'),
  SafetyItem(name: 'Tulips & Daffodils', category: SafetyCategory.plant, rating: SafetyRating.toxic, reason: 'Bulbs and petals cause severe GI upset and heart effects.'),
  SafetyItem(name: 'Permethrin (Dog Flea Meds)', category: SafetyCategory.home, rating: SafetyRating.toxic, reason: 'Never apply dog flea treatments to cats — causes life-threatening tremors.'),
  SafetyItem(name: 'String, Yarn & Tinsel (Swallowed)', category: SafetyCategory.home, rating: SafetyRating.toxic, reason: 'Always supervise play — swallowed string can tangle intestines.'),

  // CAUTION
  SafetyItem(name: 'Cow’s Milk & Cheese', category: SafetyCategory.food, rating: SafetyRating.caution, reason: 'Most adult cats are lactose intolerant — can cause diarrhea. Stick to water or cat milk.'),
  SafetyItem(name: 'Canned Tuna (Human)', category: SafetyCategory.food, rating: SafetyRating.caution, reason: 'Occasional tiny bite in spring water is okay, not a daily meal (lacks taurine, high mercury).'),
  SafetyItem(name: 'Avocado', category: SafetyCategory.food, rating: SafetyRating.caution, reason: 'High fat upsets tummies; pit and skin contain persin. Better to skip.'),
  SafetyItem(name: 'Raw Fish or Raw Eggs', category: SafetyCategory.food, rating: SafetyRating.caution, reason: 'Risk of bacteria and enzymes that deplete B-vitamins. Always serve cooked.'),
  SafetyItem(name: 'Dog Food', category: SafetyCategory.food, rating: SafetyRating.caution, reason: 'Not immediately poisonous, but misses essential taurine cats need to survive.'),
  SafetyItem(name: 'Catnip (Dried / Fresh)', category: SafetyCategory.plant, rating: SafetyRating.caution, reason: 'Non-toxic and fun! Just limit big piles so they don’t get a mild upset tummy.'),
  SafetyItem(name: 'Cooked Bones', category: SafetyCategory.food, rating: SafetyRating.caution, reason: 'Cooked bones splinter easily and can choke or injure the throat.'),

  // SAFE
  SafetyItem(name: 'Plain Cooked Chicken / Turkey', category: SafetyCategory.food, rating: SafetyRating.safe, reason: 'Lean, unseasoned, boneless cooked poultry is a top-tier treat.'),
  SafetyItem(name: 'Plain Cooked Salmon / Sardines', category: SafetyCategory.food, rating: SafetyRating.safe, reason: 'Rich in omega-3s — serve fully cooked, boneless, and unseasoned.'),
  SafetyItem(name: 'Plain Cooked Pumpkin Puree', category: SafetyCategory.food, rating: SafetyRating.safe, reason: '100% plain pumpkin (not pie filling) gently supports digestion and hairballs.'),
  SafetyItem(name: 'Plain Scrambled or Boiled Egg', category: SafetyCategory.food, rating: SafetyRating.safe, reason: 'Great protein treat when fully cooked with zero oil, salt, or butter.'),
  SafetyItem(name: 'Blueberries & Watermelon (Seedless)', category: SafetyCategory.food, rating: SafetyRating.safe, reason: 'Hydrating, non-toxic occasional bites in tiny amounts.'),
  SafetyItem(name: 'Steamed Peas, Carrots & Zucchini', category: SafetyCategory.food, rating: SafetyRating.safe, reason: 'Safe gentle fiber if your cat happens to like crunchy veggies.'),
  SafetyItem(name: 'Spider Plant', category: SafetyCategory.plant, rating: SafetyRating.safe, reason: '100% cat-safe classic houseplant (some cats even love batting the hanging shoots!).'),
  SafetyItem(name: 'Cat Grass (Wheat / Oat / Barley)', category: SafetyCategory.plant, rating: SafetyRating.safe, reason: 'Safe natural greens that aid digestion and keep cats away from other plants.'),
  SafetyItem(name: 'Calathea & Prayer Plant', category: SafetyCategory.plant, rating: SafetyRating.safe, reason: 'Gorgeous patterned foliage that is completely non-toxic to cats.'),
  SafetyItem(name: 'Boston Fern & Parlor Palm', category: SafetyCategory.plant, rating: SafetyRating.safe, reason: 'Lush, pet-safe greenery for sunny rooms.'),
  SafetyItem(name: 'Orchids (Phalaenopsis)', category: SafetyCategory.plant, rating: SafetyRating.safe, reason: 'Non-toxic flowering alternative to lilies — safe for curious noses.'),
  SafetyItem(name: 'Bamboo Palm & Money Tree', category: SafetyCategory.plant, rating: SafetyRating.safe, reason: 'Cat-safe upright houseplants that fit cozy minimalist interiors.'),
];

class DailyCatTip {
  const DailyCatTip({
    required this.title,
    required this.body,
  });

  final String title;
  final String body;
}

const List<DailyCatTip> kDailyCatTips = [
  DailyCatTip(
    title: 'Why I love running water',
    body: 'Cats evolved from desert hunters — moving water instinctively smells fresher, helping protect kidneys long-term.',
  ),
  DailyCatTip(
    title: 'Keep water away from my food',
    body: 'Place water bowls a few feet from food dishes. Many cats drink noticeably more when water isn’t right next to meals.',
  ),
  DailyCatTip(
    title: '10 minutes of play before dinner',
    body: 'Hunt → Catch → Eat → Groom → Sleep is a cat’s natural rhythm, cutting down 3 AM zoomies dramatically.',
  ),
  DailyCatTip(
    title: 'Whisker fatigue is real',
    body: 'Wide, shallow ceramic or steel dishes stop sensitive whiskers from brushing narrow bowl walls while eating.',
  ),
  DailyCatTip(
    title: 'Slow blinks mean “I trust you”',
    body: 'Try squinting slowly and looking slightly away — your cat reads it as a calm, affectionate smile.',
  ),
  DailyCatTip(
    title: 'The N+1 litter box rule',
    body: 'Behaviorists recommend 1 box per cat plus 1 extra, in quiet spots with an easy escape path.',
  ),
  DailyCatTip(
    title: 'Vertical height = calm confidence',
    body: 'A high perch or cat tree lets cats survey the room safely, lowering stress in busy homes.',
  ),
  DailyCatTip(
    title: 'Wet food boosts daily hydration',
    body: 'Wet food is ~75–80% water — even one wet meal a day helps urinary tract health tremendously.',
  ),
];

DailyCatTip dailyTipForDate(String dateKey) {
  final hash = dateKey.codeUnits.fold<int>(0, (acc, c) => acc * 31 + c);
  return kDailyCatTips[hash.abs() % kDailyCatTips.length];
}

/// Interactive 3D Feline Organ Systems for the X-Ray / Inside-My-Cat Explorer.
/// Each [nodeName] maps 1-to-1 to a sculpted 3D mesh inside `assets/models/cat_anatomy.glb`.
enum OrganSystemId {
  heart,
  lungs,
  stomach,
  intestines,
  kidneys,
  bladder,
  liver,
  brain,
  spine,
}

class OrganSystemInfo {
  const OrganSystemInfo({
    required this.id,
    required this.nodeName,
    required this.title,
    required this.shortLabel,
    required this.emoji,
    required this.accentHex,
    required this.howItWorks,
    required this.watchFor,
    required this.normalStat,
  });

  final OrganSystemId id;
  final String nodeName;
  final String title;
  final String shortLabel;
  final String emoji;
  final int accentHex;
  final String howItWorks;
  final String watchFor;
  final String normalStat;
}

const List<OrganSystemInfo> kOrganSystems = [
  OrganSystemInfo(
    id: OrganSystemId.heart,
    nodeName: 'Organ_Heart',
    title: 'Heart & Circulation',
    shortLabel: 'Heart',
    emoji: '❤️',
    accentHex: 0xFFD92E38,
    howItWorks:
        'A compact 4-chamber engine tucked in the lower-left chest, pumping fast enough to power explosive vertical leaps from a dead rest.',
    watchFor:
        'Open-mouth panting at rest, sudden rear-leg weakness, or pale gums always warrant urgent vet care.',
    normalStat: '140–180 BPM calm',
  ),
  OrganSystemInfo(
    id: OrganSystemId.lungs,
    nodeName: 'Organ_Lungs',
    title: 'Lungs & Purring Airway',
    shortLabel: 'Lungs',
    emoji: '🫁',
    accentHex: 0xFFE87280,
    howItWorks:
        'Quiet nose-breathing lobes paired with vibrating laryngeal muscles that create healing 25–150 Hz purrs on both inhale and exhale.',
    watchFor:
        'Count sleeping breaths: over 30 breaths/minute consistently while deeply asleep should be checked by a vet.',
    normalStat: '20–30 breaths/min asleep',
  ),
  OrganSystemInfo(
    id: OrganSystemId.stomach,
    nodeName: 'Organ_Stomach',
    title: 'Stomach',
    shortLabel: 'Stomach',
    emoji: '🥣',
    accentHex: 0xFFE8985E,
    howItWorks:
        'Designed for small, protein-rich meals (obligate carnivore!). Strongly acidic stomach fluids break down meat rapidly in 3–5 hours.',
    watchFor:
        'Refusing all food for 24+ hours or vomiting repeatedly more than twice in a day needs vet attention.',
    normalStat: 'Empties in ~4 hours',
  ),
  OrganSystemInfo(
    id: OrganSystemId.intestines,
    nodeName: 'Organ_Intestines',
    title: 'Intestines & Digestion',
    shortLabel: 'Digestion',
    emoji: '🌀',
    accentHex: 0xFFD98A7C,
    howItWorks:
        'A short, fast carnivore digestive tract absorbs meat nutrients and forms firm, tidy stools in the colon — usually once every 18–24 hours.',
    watchFor:
        'Swallowed string/yarn is a major hazard; check litter daily for diarrhea, blood, or 48+ hours without stool.',
    normalStat: '1–2 firm stools/day',
  ),
  OrganSystemInfo(
    id: OrganSystemId.kidneys,
    nodeName: 'Organ_Kidneys',
    title: 'Kidneys (Hydration Hub)',
    shortLabel: 'Kidneys',
    emoji: '💧',
    accentHex: 0xFF9C3242,
    howItWorks:
        'Desert-evolved super-concentrating filters! Because cats have a low thirst drive, wet food and flowing water fountains protect their kidneys for life.',
    watchFor:
        'Lilies, grapes, and human painkillers cause rapid kidney failure. Sudden excessive drinking is an early checkup sign.',
    normalStat: '~50 ml water / kg / day',
  ),
  OrganSystemInfo(
    id: OrganSystemId.bladder,
    nodeName: 'Organ_Bladder',
    title: 'Bladder & Urinary Tract',
    shortLabel: 'Bladder',
    emoji: '✨',
    accentHex: 0xFFE5A420,
    howItWorks:
        'Stores urine filtered by the kidneys until your cat visits the litter box, squats low, pees a healthy clump, and buries it cleanly.',
    watchFor:
        'CRITICAL ER SIGN: Frequent trips to the box straining with tiny drops or no pee (especially in male cats) is a 24-hour emergency.',
    normalStat: '2–4 clumps / day',
  ),
  OrganSystemInfo(
    id: OrganSystemId.liver,
    nodeName: 'Organ_Liver',
    title: 'Liver & Detox',
    shortLabel: 'Liver',
    emoji: '🍂',
    accentHex: 0xFF8C3B2B,
    howItWorks:
        'Processes fats and nutrients continuously — but unlike humans, feline livers lack key enzymes to clear essential oils, garlic, or painkillers.',
    watchFor:
        'Never let a cat fast over 24–48 hours (fat mobilization rapidly stresses the liver into hepatic lipidosis).',
    normalStat: 'Needs daily protein',
  ),
  OrganSystemInfo(
    id: OrganSystemId.brain,
    nodeName: 'Organ_Brain',
    title: 'Brain & Whisker Map',
    shortLabel: 'Brain',
    emoji: '🧠',
    accentHex: 0xFFD07592,
    howItWorks:
        'Packed with ~250 million cortical neurons wired for night-vision hunting, ultrasonic hearing (up to 64 kHz!), and ultra-fast spatial balance.',
    watchFor:
        'Play 10 minutes before dinner to channel evening hunting instincts and keep 3 AM zoomies calm!',
    normalStat: '64 kHz hearing range',
  ),
  OrganSystemInfo(
    id: OrganSystemId.spine,
    nodeName: 'Organ_Spine',
    title: 'Flexible Spine & Ribs',
    shortLabel: 'Spine',
    emoji: '🦴',
    accentHex: 0xFFB8A68E,
    howItWorks:
        '53 loosely cushioned vertebrae plus a free-floating collarbone let cats squeeze through tiny gaps, coil like springs, and right themselves mid-air.',
    watchFor:
        'Reluctance to jump onto favorite perches in senior cats is often subtle joint stiffness — talk to a vet about cozy ramps.',
    normalStat: '53 flexible vertebrae',
  ),
];

OrganSystemInfo? organSystemByNodeName(String nodeName) {
  for (final organ in kOrganSystems) {
    if (organ.nodeName == nodeName) return organ;
  }
  return null;
}
