export type SafetyLevel = 'deadly' | 'avoid' | 'safe';
export type SafetyCategory = 'food' | 'plant' | 'home';

export interface SafeToxicItem {
  id: string;
  name: string;
  category: SafetyCategory;
  level: SafetyLevel;
  emoji: string;
  oneLiner: string;
  aliases: string[];
}

export const SAFE_TOXIC_ITEMS: SafeToxicItem[] = [
  // DEADLY / ER
  {
    id: 'lilies',
    name: 'Lilies (True & Daylilies)',
    category: 'plant',
    level: 'deadly',
    emoji: '🌺',
    oneLiner:
      'EXTREME ER: Even a tiny brush of pollen or sipping vase water can cause fatal kidney failure.',
    aliases: ['flower', 'bouquet', 'easter lily', 'asiatic lily', 'pollen'],
  },
  {
    id: 'onion_garlic',
    name: 'Onion, Garlic & Chives',
    category: 'food',
    level: 'deadly',
    emoji: '🧄',
    oneLiner:
      'Damages red blood cells — even cooked, powdered, or hidden in broth and baby food.',
    aliases: ['scallion', 'leek', 'shallot', 'seasoning', 'garlic powder'],
  },
  {
    id: 'painkillers',
    name: 'Tylenol, Ibuprofen & Aspirin',
    category: 'home',
    level: 'deadly',
    emoji: '💊',
    oneLiner:
      'Human painkillers are severely toxic to cat livers and kidneys. Never give without a vet.',
    aliases: ['paracetamol', 'acetaminophen', 'advil', 'medicine', 'pills'],
  },
  {
    id: 'grapes_raisins',
    name: 'Grapes & Raisins',
    category: 'food',
    level: 'deadly',
    emoji: '🍇',
    oneLiner: 'Can trigger sudden acute kidney failure even in small amounts.',
    aliases: ['sultana', 'currant', 'fruit'],
  },
  {
    id: 'dog_flea',
    name: 'Dog Flea Meds (Permethrin)',
    category: 'home',
    level: 'deadly',
    emoji: '🧴',
    oneLiner:
      'Spot-on flea treatments made for dogs can cause life-threatening tremors and seizures in cats.',
    aliases: ['flea', 'tick', 'permethrin', 'dog'],
  },
  {
    id: 'antifreeze',
    name: 'Antifreeze (Ethylene Glycol)',
    category: 'home',
    level: 'deadly',
    emoji: '⚠️',
    oneLiner: 'Tastes sweet to cats, but even a few drops are rapidly fatal to kidneys.',
    aliases: ['garage', 'coolant', 'car'],
  },
  {
    id: 'sago_palm',
    name: 'Sago Palm & Tulips',
    category: 'plant',
    level: 'deadly',
    emoji: '🌴',
    oneLiner: 'Bulbs and seeds can cause severe liver failure or heart rhythm trouble.',
    aliases: ['palm', 'tulip', 'daffodil', 'azalea', 'oleander'],
  },

  // AVOID
  {
    id: 'chocolate',
    name: 'Chocolate & Cocoa',
    category: 'food',
    level: 'avoid',
    emoji: '🍫',
    oneLiner: 'Contains theobromine & caffeine — dark and baking chocolate are the most dangerous.',
    aliases: ['cocoa', 'brownie', 'cake', 'candy'],
  },
  {
    id: 'milk_dairy',
    name: 'Cow’s Milk & Cream',
    category: 'food',
    level: 'avoid',
    emoji: '🥛',
    oneLiner: 'Most adult cats are lactose intolerant; milk causes upset stomachs and diarrhea.',
    aliases: ['cheese', 'yogurt', 'butter', 'dairy', 'cream'],
  },
  {
    id: 'essential_oils',
    name: 'Essential Oil Diffusers',
    category: 'home',
    level: 'avoid',
    emoji: '🕯️',
    oneLiner:
      'Tea tree, eucalyptus, peppermint, and citrus oils irritate cat airways and cannot be cleared well by their liver.',
    aliases: ['tea tree', 'lavender', 'eucalyptus', 'diffuser', 'air freshener'],
  },
  {
    id: 'pothos_monstera',
    name: 'Monstera, Pothos & Peace Lily',
    category: 'plant',
    level: 'avoid',
    emoji: '🌿',
    oneLiner:
      'Chewing leaves releases tiny crystal needles that burn the mouth and cause drooling or vomiting.',
    aliases: ['philodendron', 'ivy', 'houseplant', 'aloe'],
  },
  {
    id: 'caffeine',
    name: 'Coffee, Matcha & Tea',
    category: 'food',
    level: 'avoid',
    emoji: '☕',
    oneLiner: 'Even small licks of caffeinated drinks can make a cat restless with a racing heart.',
    aliases: ['espresso', 'green tea', 'energy drink'],
  },
  {
    id: 'tuna_only',
    name: 'Human Canned Tuna (Daily)',
    category: 'food',
    level: 'avoid',
    emoji: '🐟',
    oneLiner:
      'A tiny flake is fine, but feeding it regularly lacks taurine and risks high mercury or salt.',
    aliases: ['fish', 'canned tuna', 'sashimi'],
  },
  {
    id: 'raw_dough',
    name: 'Raw Yeast Bread Dough',
    category: 'food',
    level: 'avoid',
    emoji: '🍞',
    oneLiner: 'Expands in a warm stomach and produces alcohol as yeast ferments.',
    aliases: ['bread', 'pizza dough', 'yeast', 'alcohol'],
  },
  {
    id: 'string_ribbon',
    name: 'Ribbon, Yarn & Hair Ties (Unattended)',
    category: 'home',
    level: 'avoid',
    emoji: '🧶',
    oneLiner:
      'Barbed cat tongues make swallowed strings impossible to spit out, risking painful gut tangles.',
    aliases: ['thread', 'tinsel', 'floss', 'hair tie'],
  },

  // SAFE TREATS & PLANTS
  {
    id: 'cooked_chicken',
    name: 'Plain Cooked Chicken or Turkey',
    category: 'food',
    level: 'safe',
    emoji: '🍗',
    oneLiner: 'Boiled or baked with ZERO salt, oil, onion, garlic, or bones — a top-tier treat.',
    aliases: ['meat', 'poultry', 'turkey', 'protein'],
  },
  {
    id: 'cooked_salmon',
    name: 'Plain Cooked Salmon',
    category: 'food',
    level: 'safe',
    emoji: '🍣',
    oneLiner: 'Great omega-3 treat in small boneless, unseasoned pieces.',
    aliases: ['fish', 'seafood', 'omega'],
  },
  {
    id: 'pumpkin',
    name: 'Plain Canned Pumpkin',
    category: 'food',
    level: 'safe',
    emoji: '🎃',
    oneLiner: '100% pure pumpkin (NOT spiced pie filling) — gentle fiber for mild tummy upsets.',
    aliases: ['fiber', 'constipation', 'digestion'],
  },
  {
    id: 'plain_broth',
    name: 'Unsalted Chicken Broth (No Onion/Garlic)',
    category: 'food',
    level: 'safe',
    emoji: '🥣',
    oneLiner: 'Awesome hydration booster poured over wet food — double-check ingredients for onion.',
    aliases: ['bone broth', 'soup', 'water'],
  },
  {
    id: 'spider_plant',
    name: 'Spider Plant',
    category: 'plant',
    level: 'safe',
    emoji: '🪴',
    oneLiner: '100% non-toxic to cats! Some cats love batting at its bouncy arching leaves.',
    aliases: ['houseplant', 'safe plant', 'chlorophytum'],
  },
  {
    id: 'cat_grass',
    name: 'Cat Grass & Catnip',
    category: 'plant',
    level: 'safe',
    emoji: '🌱',
    oneLiner: 'Wheatgrass, oat grass, and catnip are safe, enriching greens cats love to nibble.',
    aliases: ['wheatgrass', 'silvervine', 'herb'],
  },
  {
    id: 'calathea_parlor',
    name: 'Calathea & Parlor Palm',
    category: 'plant',
    level: 'safe',
    emoji: '🍃',
    oneLiner: 'Stylish indoor greenery that stays safe even if your cat steals a curious chew.',
    aliases: ['prayer plant', 'boston fern', 'orchid', 'safe plant'],
  },
  {
    id: 'blueberries',
    name: 'Blueberries & Watermelon (Seedless)',
    category: 'food',
    level: 'safe',
    emoji: '🫐',
    oneLiner: 'Safe tiny crunchy/hydrating nibbles, though most cats prefer meaty treats.',
    aliases: ['fruit', 'berries', 'melon'],
  },
  {
    id: 'cooked_egg',
    name: 'Plain Cooked Egg',
    category: 'food',
    level: 'safe',
    emoji: '🥚',
    oneLiner: 'Fully cooked scrambled or boiled egg with no butter or salt is a safe protein bite.',
    aliases: ['breakfast', 'protein'],
  },
];
