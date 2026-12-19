class RoomPos {
  const RoomPos(this.x, this.y);

  factory RoomPos.fromJson(Map<String, dynamic> json) => RoomPos(
        (json['x'] as num?)?.toDouble() ?? 0.5,
        (json['y'] as num?)?.toDouble() ?? 0.72,
      );

  /// Normalized room coordinates (0.0..1.0).
  final double x;
  final double y;

  Map<String, dynamic> toJson() => {'x': x, 'y': y};
}

enum RoomThemeId {
  kyoto('kyoto'),
  loft('loft'),
  rainyTokyo('rainy_tokyo'),
  sakuraPond('sakura_pond');

  const RoomThemeId(this.id);
  final String id;

  static RoomThemeId fromId(String? value) {
    for (final t in values) {
      if (t.id == value) return t;
    }
    return RoomThemeId.kyoto;
  }
}

class RoomThemeSpec {
  const RoomThemeSpec({
    required this.id,
    required this.label,
    required this.subtitle,
    required this.bgAsset,
    required this.cost,
    required this.isNight,
    required this.hasSakura,
    required this.floorTopY,
    required this.floorBottomY,
    required this.backLeftX,
    required this.backRightX,
    required this.frontLeftX,
    required this.frontRightX,
  });

  final RoomThemeId id;
  final String label;
  final String subtitle;
  final String bgAsset;
  final int cost;
  final bool isNight;
  final bool hasSakura;

  /// Perspective walkable floor trapezoid in normalized 0..1 coordinates.
  final double floorTopY;
  final double floorBottomY;
  final double backLeftX;
  final double backRightX;
  final double frontLeftX;
  final double frontRightX;
}

const List<RoomThemeSpec> kRoomThemes = [
  RoomThemeSpec(
    id: RoomThemeId.kyoto,
    label: 'Kyoto Tatami',
    subtitle: 'Sunlit engawa & sakura',
    bgAsset: 'assets/sprites/room-kyoto-mobile.webp',
    cost: 0,
    isNight: false,
    hasSakura: true,
    floorTopY: 0.54,
    floorBottomY: 0.89,
    backLeftX: 0.28,
    backRightX: 0.88,
    frontLeftX: 0.12,
    frontRightX: 0.90,
  ),
  RoomThemeSpec(
    id: RoomThemeId.loft,
    label: 'Honey Loft',
    subtitle: 'Warm wood & woven rug',
    bgAsset: 'assets/sprites/room-loft.webp',
    cost: 0,
    isNight: false,
    hasSakura: false,
    floorTopY: 0.56,
    floorBottomY: 0.89,
    backLeftX: 0.14,
    backRightX: 0.86,
    frontLeftX: 0.12,
    frontRightX: 0.88,
  ),
  RoomThemeSpec(
    id: RoomThemeId.rainyTokyo,
    label: 'Rainy Tokyo Night',
    subtitle: 'Paper lantern & twilight rain',
    bgAsset: 'assets/sprites/room-night-mobile.webp',
    cost: 20,
    isNight: true,
    hasSakura: false,
    floorTopY: 0.54,
    floorBottomY: 0.89,
    backLeftX: 0.28,
    backRightX: 0.88,
    frontLeftX: 0.12,
    frontRightX: 0.90,
  ),
  RoomThemeSpec(
    id: RoomThemeId.sakuraPond,
    label: 'Sakura Koi Veranda',
    subtitle: 'Koi pond & drifting petals',
    bgAsset: 'assets/sprites/room-sakura-pond.webp',
    cost: 30,
    isNight: false,
    hasSakura: true,
    floorTopY: 0.54,
    floorBottomY: 0.89,
    backLeftX: 0.28,
    backRightX: 0.88,
    frontLeftX: 0.12,
    frontRightX: 0.90,
  ),
];

RoomThemeSpec getRoomThemeSpec(RoomThemeId id) {
  for (final spec in kRoomThemes) {
    if (spec.id == id) return spec;
  }
  return kRoomThemes.first;
}

enum RoomItemId {
  food('food'),
  water('water'),
  toy('toy'),
  box('box'),
  scratcher('scratcher'),
  bed('bed'),
  kotatsu('kotatsu'),
  teaser('teaser'),
  plant('plant'),
  teatable('teatable'),
  bonsai('bonsai'),
  cattree('cattree'),
  litter('litter');

  const RoomItemId(this.id);
  final String id;

  static RoomItemId? tryFromId(String? value) {
    for (final item in values) {
      if (item.id == value) return item;
    }
    return null;
  }
}

enum ItemInteraction {
  eat,
  drink,
  play,
  nap,
  perch,
  scratch,
  sniff,
  litter,
}

class RoomItemMeta {
  const RoomItemMeta({
    required this.id,
    required this.label,
    required this.shortLabel,
    required this.description,
    required this.reaction,
    required this.spriteAsset,
    required this.cost,
    required this.widthFraction,
    required this.defaultPos,
    required this.isFurniture,
    required this.interaction,
    required this.catOffsetX,
    required this.catOffsetY,
  });

  final RoomItemId id;
  final String label;
  final String shortLabel;
  final String description;
  final String reaction;
  final String spriteAsset;
  final int cost;
  final double widthFraction;
  final RoomPos defaultPos;
  final bool isFurniture;
  final ItemInteraction interaction;
  final double catOffsetX;
  final double catOffsetY;
}

const List<RoomItemMeta> kRoomItems = [
  RoomItemMeta(
    id: RoomItemId.box,
    label: 'Cardboard Box',
    shortLabel: 'Box',
    description: 'Cats hop inside & curl up for box naps!',
    reaction: 'If I fits, I sits~',
    spriteAsset: 'assets/sprites/shop-box.webp',
    cost: 10,
    widthFraction: 0.21,
    defaultPos: RoomPos(0.32, 0.67),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.04,
  ),
  RoomItemMeta(
    id: RoomItemId.scratcher,
    label: 'Rope Scratcher',
    shortLabel: 'Scratcher',
    description: 'Sisal scratching post with dangling yarn ball.',
    reaction: 'Big stretch & scratch!',
    spriteAsset: 'assets/sprites/shop-scratcher.webp',
    cost: 12,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.29, 0.69),
    isFurniture: true,
    interaction: ItemInteraction.scratch,
    catOffsetX: 0.11,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.bed,
    label: 'Sakura Cat Bed',
    shortLabel: 'Cat Bed',
    description: 'Plush quilted nest for instant donut naps.',
    reaction: 'So soft... zzz~',
    spriteAsset: 'assets/sprites/shop-bed.webp',
    cost: 14,
    widthFraction: 0.24,
    defaultPos: RoomPos(0.49, 0.74),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.teaser,
    label: 'Feather Teaser',
    shortLabel: 'Feather',
    description: 'Spring-mounted feather stand cats love to bat.',
    reaction: 'Bap bap! Catch it!',
    spriteAsset: 'assets/sprites/shop-teaser.webp',
    cost: 15,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.38, 0.79),
    isFurniture: true,
    interaction: ItemInteraction.play,
    catOffsetX: -0.10,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.kotatsu,
    label: 'Warm Kotatsu',
    shortLabel: 'Kotatsu',
    description: 'Heated Japanese blanket table for cozy naps.',
    reaction: 'Toasty under the blanket~',
    spriteAsset: 'assets/sprites/shop-kotatsu.webp',
    cost: 18,
    widthFraction: 0.26,
    defaultPos: RoomPos(0.56, 0.62),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.13,
    catOffsetY: 0.04,
  ),
  RoomItemMeta(
    id: RoomItemId.plant,
    label: 'Spider Plant',
    shortLabel: 'Plant',
    description: '100% cat-safe leafy green to sniff safely.',
    reaction: 'Cat-safe leaves~',
    spriteAsset: 'assets/sprites/prop-plant.webp',
    cost: 10,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.29, 0.59),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: 0.10,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.bonsai,
    label: 'Sakura Bonsai',
    shortLabel: 'Bonsai',
    description: 'Blooming cherry tree that sheds pink petals.',
    reaction: 'Gentle petals~',
    spriteAsset: 'assets/sprites/shop-bonsai.webp',
    cost: 20,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.75, 0.57),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.10,
    catOffsetY: 0.03,
  ),
  RoomItemMeta(
    id: RoomItemId.teatable,
    label: 'Matcha Table',
    shortLabel: 'Tea Table',
    description: 'Low wooden chabudai with warm matcha & taiyaki.',
    reaction: 'Smells like green tea~',
    spriteAsset: 'assets/sprites/shop-teatable.webp',
    cost: 22,
    widthFraction: 0.21,
    defaultPos: RoomPos(0.57, 0.65),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.12,
    catOffsetY: 0.04,
  ),
  RoomItemMeta(
    id: RoomItemId.cattree,
    label: 'Cedar Cat Tree',
    shortLabel: 'Cat Tree',
    description: 'Cats leap onto the high lookout platform!',
    reaction: 'Ruler of the perch!',
    spriteAsset: 'assets/sprites/shop-cattree.webp',
    cost: 28,
    widthFraction: 0.19,
    defaultPos: RoomPos(0.45, 0.58),
    isFurniture: true,
    interaction: ItemInteraction.perch,
    catOffsetX: 0.0,
    catOffsetY: -0.11,
  ),
  RoomItemMeta(
    id: RoomItemId.food,
    label: 'Food Dish',
    shortLabel: 'Food',
    description: 'Cats trot over to lap wet food & refill fullness.',
    reaction: 'Nom nom! Tasty wet food~',
    spriteAsset: 'assets/sprites/prop-food.webp',
    cost: 0,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.81, 0.83),
    isFurniture: false,
    interaction: ItemInteraction.eat,
    catOffsetX: -0.15,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.water,
    label: 'Water Fountain',
    shortLabel: 'Water',
    description: 'Fresh bubbling water — cats walk up to sip.',
    reaction: 'Splish~ cool fresh water!',
    spriteAsset: 'assets/sprites/prop-fountain.webp',
    cost: 0,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.80, 0.64),
    isFurniture: false,
    interaction: ItemInteraction.drink,
    catOffsetX: -0.15,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.toy,
    label: 'Taiyaki Toy',
    shortLabel: 'Fish Toy',
    description: 'Tap or flick to roll across the tatami for your cat to chase!',
    reaction: 'Pounce! Got the fish!',
    spriteAsset: 'assets/sprites/prop-toy.webp',
    cost: 0,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.22, 0.82),
    isFurniture: false,
    interaction: ItemInteraction.play,
    catOffsetX: 0.11,
    catOffsetY: 0.0,
  ),
  RoomItemMeta(
    id: RoomItemId.litter,
    label: 'Litter Tray',
    shortLabel: 'Litter',
    description: 'Optional tidy tray — tap to log daily clumps.',
    reaction: 'Clean litter box checked!',
    spriteAsset: 'assets/sprites/prop-litter.webp',
    cost: 0,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.84, 0.56),
    isFurniture: false,
    interaction: ItemInteraction.litter,
    catOffsetX: -0.11,
    catOffsetY: 0.02,
  ),
];

final Map<RoomItemId, RoomItemMeta> kRoomItemMap = {
  for (final item in kRoomItems) item.id: item,
};

const List<RoomItemId> kStarterUnlockedItems = [
  RoomItemId.food,
  RoomItemId.water,
  RoomItemId.toy,
  RoomItemId.litter,
];

const List<RoomItemId> kDefaultPlacedItems = [
  RoomItemId.food,
  RoomItemId.water,
  RoomItemId.toy,
];

const List<RoomPos> kDefaultCatSpots = [
  RoomPos(0.52, 0.76),
  RoomPos(0.32, 0.70),
  RoomPos(0.68, 0.72),
  RoomPos(0.54, 0.61),
];
