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

enum TimeOfDayMode {
  auto('auto', 'Auto'),
  morning('morning', 'Morning'),
  sunset('sunset', 'Sunset'),
  night('night', 'Night');

  const TimeOfDayMode(this.id, this.label);
  final String id;
  final String label;

  static TimeOfDayMode fromId(String? value) {
    for (final m in values) {
      if (m.id == value) return m;
    }
    return TimeOfDayMode.auto;
  }
}

/// Expandable rooms in your 2-story Japanese cat house.
enum HouseRoomId {
  livingRoom('living_room'),
  sakuraGarden('sakura_garden'),
  teaKitchen('tea_kitchen'),
  atticLoft('attic_loft'),
  moonStudy('moon_study');

  const HouseRoomId(this.id);
  final String id;

  static HouseRoomId fromId(String? value) {
    for (final r in values) {
      if (r.id == value) return r;
    }
    // Migrate legacy single-room theme ids cleanly
    return switch (value) {
      'loft' => HouseRoomId.atticLoft,
      'sakura_pond' => HouseRoomId.sakuraGarden,
      'rainy_tokyo' => HouseRoomId.livingRoom,
      _ => HouseRoomId.livingRoom,
    };
  }
}

class HouseRoomSpec {
  const HouseRoomSpec({
    required this.id,
    required this.label,
    required this.subtitle,
    required this.floorLevel,
    required this.slotIndex,
    required this.bgAsset,
    this.nightBgAsset,
    required this.cost,
    required this.alwaysNight,
    required this.hasSakura,
    required this.hasWallShelf,
    required this.floorTopY,
    required this.floorBottomY,
    required this.backLeftX,
    required this.backRightX,
    required this.frontLeftX,
    required this.frontRightX,
    required this.starterItems,
  });

  final HouseRoomId id;
  final String label;
  final String subtitle;

  /// 1 = Ground Floor, 2 = Upstairs Attic/Study.
  final int floorLevel;

  /// Left-to-right column on the 2-story House Blueprint.
  final int slotIndex;

  final String bgAsset;
  final String? nightBgAsset;
  final int cost;
  final bool alwaysNight;
  final bool hasSakura;
  final bool hasWallShelf;

  String get modelAsset => 'assets/models/room_${id.id}.glb';

  /// Perspective walkable floor trapezoid in normalized 0..1 coordinates.
  final double floorTopY;
  final double floorBottomY;
  final double backLeftX;
  final double backRightX;
  final double frontLeftX;
  final double frontRightX;

  /// Default items automatically placed when this room is first unlocked.
  final List<RoomItemId> starterItems;
}

const List<HouseRoomSpec> kHouseRooms = [
  HouseRoomSpec(
    id: HouseRoomId.livingRoom,
    label: 'Kyoto Living',
    subtitle: 'Sunlit tatami & shoji garden',
    floorLevel: 1,
    slotIndex: 1,
    bgAsset: 'assets/sprites/room-kyoto-9x16.webp',
    nightBgAsset: 'assets/sprites/room-night-9x16.webp',
    cost: 0,
    alwaysNight: false,
    hasSakura: true,
    hasWallShelf: true,
    floorTopY: 0.60,
    floorBottomY: 0.87,
    backLeftX: 0.24,
    backRightX: 0.88,
    frontLeftX: 0.10,
    frontRightX: 0.90,
    starterItems: [RoomItemId.food, RoomItemId.water, RoomItemId.toy, RoomItemId.litter],
  ),
  HouseRoomSpec(
    id: HouseRoomId.sakuraGarden,
    label: 'Sakura Garden',
    subtitle: 'Koi pond & cedar veranda',
    floorLevel: 1,
    slotIndex: 0,
    bgAsset: 'assets/sprites/room-garden-9x16.webp',
    cost: 25,
    alwaysNight: false,
    hasSakura: true,
    hasWallShelf: false,
    floorTopY: 0.60,
    floorBottomY: 0.87,
    backLeftX: 0.16,
    backRightX: 0.88,
    frontLeftX: 0.10,
    frontRightX: 0.90,
    starterItems: [RoomItemId.bonsai, RoomItemId.zabuton],
  ),
  HouseRoomSpec(
    id: HouseRoomId.teaKitchen,
    label: 'Tea Kitchen',
    subtitle: 'Warm planks & copper kettle',
    floorLevel: 1,
    slotIndex: 2,
    bgAsset: 'assets/sprites/room-kitchen-9x16.webp',
    cost: 30,
    alwaysNight: false,
    hasSakura: false,
    hasWallShelf: false,
    floorTopY: 0.49,
    floorBottomY: 0.87,
    backLeftX: 0.14,
    backRightX: 0.86,
    frontLeftX: 0.10,
    frontRightX: 0.90,
    starterItems: [RoomItemId.bambooBowls, RoomItemId.teatable],
  ),
  HouseRoomSpec(
    id: HouseRoomId.atticLoft,
    label: 'Attic Loft',
    subtitle: 'Sky window & honey wood',
    floorLevel: 2,
    slotIndex: 0,
    bgAsset: 'assets/sprites/room-loft-9x16.webp',
    cost: 40,
    alwaysNight: false,
    hasSakura: false,
    hasWallShelf: false,
    floorTopY: 0.60,
    floorBottomY: 0.87,
    backLeftX: 0.14,
    backRightX: 0.86,
    frontLeftX: 0.10,
    frontRightX: 0.90,
    starterItems: [RoomItemId.tatamiRug, RoomItemId.cloudBed],
  ),
  HouseRoomSpec(
    id: HouseRoomId.moonStudy,
    label: 'Moon Study',
    subtitle: 'Crescent window & quiet tatami',
    floorLevel: 2,
    slotIndex: 1,
    bgAsset: 'assets/sprites/room-study-9x16.webp',
    cost: 50,
    alwaysNight: true,
    hasSakura: false,
    hasWallShelf: false,
    floorTopY: 0.56,
    floorBottomY: 0.87,
    backLeftX: 0.16,
    backRightX: 0.84,
    frontLeftX: 0.10,
    frontRightX: 0.90,
    starterItems: [RoomItemId.bookshelf, RoomItemId.andonLantern],
  ),
];

HouseRoomSpec getHouseRoomSpec(HouseRoomId id) {
  for (final spec in kHouseRooms) {
    if (spec.id == id) return spec;
  }
  return kHouseRooms.first;
}

enum ItemCategory {
  cozy('cozy', 'Cozy'),
  play('play', 'Play'),
  care('care', 'Care'),
  decor('decor', 'Decor');

  const ItemCategory(this.id, this.label);
  final String id;
  final String label;
}

enum RoomItemId {
  // Cozy Spots
  box('box'),
  bed('bed'),
  wickerBed('wicker_bed'),
  cloudBed('cloud_bed'),
  kotatsu('kotatsu'),
  zabuton('zabuton'),
  tatamiRug('tatami_rug'),

  // Play & Climb
  toy('toy'),
  scratcher('scratcher'),
  teaser('teaser'),
  tunnel('tunnel'),
  yarnBasket('yarn_basket'),
  bellStand('bell_stand'),
  cattree('cattree'),

  // Food & Care
  food('food'),
  water('water'),
  bambooBowls('bamboo_bowls'),
  autoFeeder('auto_feeder'),
  groomBasket('groom_basket'),
  litter('litter'),

  // Plants & Decor
  plant('plant'),
  catnipPot('catnip_pot'),
  bonsai('bonsai'),
  teatable('teatable'),
  andonLantern('andon_lantern'),
  bambooLamp('bamboo_lamp'),
  hibachi('hibachi'),
  manekiStatue('maneki_statue'),
  bookshelf('bookshelf'),
  vinylPlayer('vinyl_player'),
  darumaTray('daruma_tray');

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
    required this.category,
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
    this.isRug = false,
    this.hasWarmGlow = false,
    this.emitsMusic = false,
  });

  final RoomItemId id;
  final ItemCategory category;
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

  /// Rugs render strictly underneath cats and floor furniture.
  final bool isRug;
  final bool hasWarmGlow;
  final bool emitsMusic;

  String get modelAsset => 'assets/models/items/${id.id}.glb';

  /// Physical 3D collision radius on the room floor (meters) so cats steer around
  /// furniture and rolling toys bounce off solids without clipping.
  double get collisionRadius {
    if (isRug) return 0.0;
    return switch (id) {
      RoomItemId.kotatsu => 0.56,
      RoomItemId.bookshelf => 0.44,
      RoomItemId.cattree => 0.38,
      RoomItemId.teatable => 0.40,
      RoomItemId.tunnel => 0.38,
      RoomItemId.litter => 0.38,
      RoomItemId.box ||
      RoomItemId.bed ||
      RoomItemId.wickerBed ||
      RoomItemId.cloudBed ||
      RoomItemId.zabuton => 0.34,
      RoomItemId.vinylPlayer || RoomItemId.bambooBowls || RoomItemId.autoFeeder => 0.30,
      RoomItemId.toy => 0.16,
      _ => 0.24,
    };
  }

  /// Target resting Y height (meters) when a cat interacts inside/atop this item.
  double get interactHeight {
    return switch (id) {
      RoomItemId.cattree => 1.15,
      RoomItemId.bed ||
      RoomItemId.wickerBed ||
      RoomItemId.cloudBed ||
      RoomItemId.zabuton ||
      RoomItemId.box => 0.06,
      RoomItemId.litter => 0.045,
      _ => 0.0,
    };
  }

  /// Whether the cat walks onto/inside the object's center when interacting with it.
  bool get catEntersCenter {
    return isRug ||
        id == RoomItemId.litter ||
        id == RoomItemId.cattree ||
        id == RoomItemId.box ||
        id == RoomItemId.bed ||
        id == RoomItemId.wickerBed ||
        id == RoomItemId.cloudBed ||
        id == RoomItemId.zabuton ||
        id == RoomItemId.tunnel;
  }
}

const List<RoomItemMeta> kRoomItems = [
  // ── COZY SPOTS ──
  RoomItemMeta(
    id: RoomItemId.box,
    category: ItemCategory.cozy,
    label: 'Cardboard Box',
    shortLabel: 'Box',
    description: 'Cats hop right in and curl up for box naps.',
    reaction: 'If I fits, I sits~',
    spriteAsset: 'assets/sprites/shop-box.webp',
    cost: 10,
    widthFraction: 0.21,
    defaultPos: RoomPos(0.32, 0.72),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.025,
  ),
  RoomItemMeta(
    id: RoomItemId.bed,
    category: ItemCategory.cozy,
    label: 'Sakura Cat Bed',
    shortLabel: 'Sakura Bed',
    description: 'Plush quilted nest for instant donut naps.',
    reaction: 'So soft... zzz~',
    spriteAsset: 'assets/sprites/shop-bed.webp',
    cost: 14,
    widthFraction: 0.24,
    defaultPos: RoomPos(0.50, 0.75),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.015,
  ),
  RoomItemMeta(
    id: RoomItemId.wickerBed,
    category: ItemCategory.cozy,
    label: 'Wicker Basket',
    shortLabel: 'Wicker Bed',
    description: 'Hand-woven rattan nest with cream cushion.',
    reaction: 'Cozy basket nap~',
    spriteAsset: 'assets/sprites/shop-wicker-bed.webp',
    cost: 16,
    widthFraction: 0.23,
    defaultPos: RoomPos(0.36, 0.76),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.cloudBed,
    category: ItemCategory.cozy,
    label: 'Cloud Cushion',
    shortLabel: 'Cloud Bed',
    description: 'Fluffy cream cloud pillow for deep purrs.',
    reaction: 'Floating on a cloud~',
    spriteAsset: 'assets/sprites/shop-cloud-bed.webp',
    cost: 18,
    widthFraction: 0.25,
    defaultPos: RoomPos(0.52, 0.76),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.015,
  ),
  RoomItemMeta(
    id: RoomItemId.zabuton,
    category: ItemCategory.cozy,
    label: 'Matcha Zabuton',
    shortLabel: 'Zabuton',
    description: 'Plush Kyoto matcha cushion with gold tassel.',
    reaction: 'Best sunbeam spot~',
    spriteAsset: 'assets/sprites/shop-zabuton.webp',
    cost: 14,
    widthFraction: 0.22,
    defaultPos: RoomPos(0.46, 0.74),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.015,
  ),
  RoomItemMeta(
    id: RoomItemId.kotatsu,
    category: ItemCategory.cozy,
    label: 'Warm Kotatsu',
    shortLabel: 'Kotatsu',
    description: 'Heated Japanese blanket table with cozy glow.',
    reaction: 'Toasty under the blanket~',
    spriteAsset: 'assets/sprites/shop-kotatsu.webp',
    cost: 22,
    widthFraction: 0.28,
    defaultPos: RoomPos(0.54, 0.68),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.13,
    catOffsetY: 0.03,
    hasWarmGlow: true,
  ),
  RoomItemMeta(
    id: RoomItemId.tatamiRug,
    category: ItemCategory.cozy,
    label: 'Woven Floor Rug',
    shortLabel: 'Floor Rug',
    description: 'Braided straw mat that layers neatly under pets.',
    reaction: 'Warm woven rug~',
    spriteAsset: 'assets/sprites/shop-tatami-rug.webp',
    cost: 12,
    widthFraction: 0.34,
    defaultPos: RoomPos(0.50, 0.74),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: 0.0,
    catOffsetY: -0.01,
    isRug: true,
  ),

  // ── PLAY & CLIMB ──
  RoomItemMeta(
    id: RoomItemId.toy,
    category: ItemCategory.play,
    label: 'Taiyaki Toy',
    shortLabel: 'Fish Toy',
    description: 'Tap or flick to roll across the floor for chases!',
    reaction: 'Pounce! Got the fish!',
    spriteAsset: 'assets/sprites/prop-toy.webp',
    cost: 0,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.24, 0.81),
    isFurniture: false,
    interaction: ItemInteraction.play,
    catOffsetX: 0.11,
    catOffsetY: 0.0,
  ),
  RoomItemMeta(
    id: RoomItemId.scratcher,
    category: ItemCategory.play,
    label: 'Rope Scratcher',
    shortLabel: 'Scratcher',
    description: 'Sisal scratching post with dangling yarn ball.',
    reaction: 'Big stretch & scratch!',
    spriteAsset: 'assets/sprites/shop-scratcher.webp',
    cost: 12,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.28, 0.70),
    isFurniture: true,
    interaction: ItemInteraction.scratch,
    catOffsetX: 0.11,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.teaser,
    category: ItemCategory.play,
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
    id: RoomItemId.bellStand,
    category: ItemCategory.play,
    label: 'Brass Bell Arch',
    shortLabel: 'Bell Arch',
    description: 'Wooden play arch with a chiming golden bell.',
    reaction: 'Jingle jingle! ♪',
    spriteAsset: 'assets/sprites/shop-bell-stand.webp',
    cost: 16,
    widthFraction: 0.18,
    defaultPos: RoomPos(0.38, 0.72),
    isFurniture: true,
    interaction: ItemInteraction.play,
    catOffsetX: 0.11,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.yarnBasket,
    category: ItemCategory.play,
    label: 'Yarn Basket',
    shortLabel: 'Yarn Box',
    description: 'Woven basket brimming with soft pastel yarn balls.',
    reaction: 'So many yarn balls!',
    spriteAsset: 'assets/sprites/shop-yarn-basket.webp',
    cost: 15,
    widthFraction: 0.18,
    defaultPos: RoomPos(0.28, 0.78),
    isFurniture: true,
    interaction: ItemInteraction.play,
    catOffsetX: 0.11,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.tunnel,
    category: ItemCategory.play,
    label: 'Play Tunnel',
    shortLabel: 'Tunnel',
    description: 'Striped soft tunnel for zoomies and ambushes.',
    reaction: 'Peekaboo zoomies!',
    spriteAsset: 'assets/sprites/shop-tunnel.webp',
    cost: 20,
    widthFraction: 0.26,
    defaultPos: RoomPos(0.42, 0.70),
    isFurniture: true,
    interaction: ItemInteraction.play,
    catOffsetX: -0.13,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.cattree,
    category: ItemCategory.play,
    label: 'Cedar Cat Tree',
    shortLabel: 'Cat Tree',
    description: 'Cats leap onto the high cedar lookout platform!',
    reaction: 'Ruler of the perch!',
    spriteAsset: 'assets/sprites/shop-cattree.webp',
    cost: 28,
    widthFraction: 0.20,
    defaultPos: RoomPos(0.45, 0.64),
    isFurniture: true,
    interaction: ItemInteraction.perch,
    catOffsetX: 0.0,
    catOffsetY: -0.09,
  ),

  // ── FOOD & CARE ──
  RoomItemMeta(
    id: RoomItemId.food,
    category: ItemCategory.care,
    label: 'Food Dish',
    shortLabel: 'Food Dish',
    description: 'Cats trot over to lap wet food & refill fullness.',
    reaction: 'Nom nom! Tasty wet food~',
    spriteAsset: 'assets/sprites/prop-food.webp',
    cost: 0,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.80, 0.82),
    isFurniture: false,
    interaction: ItemInteraction.eat,
    catOffsetX: -0.15,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.water,
    category: ItemCategory.care,
    label: 'Water Fountain',
    shortLabel: 'Fountain',
    description: 'Bubbling fresh water — encourages healthy sipping.',
    reaction: 'Splish~ cool fresh water!',
    spriteAsset: 'assets/sprites/prop-fountain.webp',
    cost: 0,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.79, 0.64),
    isFurniture: false,
    interaction: ItemInteraction.drink,
    catOffsetX: -0.15,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.bambooBowls,
    category: ItemCategory.care,
    label: 'Bamboo Bowls',
    shortLabel: 'Bamboo Set',
    description: 'Elevated whisker-friendly ceramic bowls on bamboo.',
    reaction: 'Comfy whisker height~',
    spriteAsset: 'assets/sprites/shop-bamboo-bowls.webp',
    cost: 16,
    widthFraction: 0.21,
    defaultPos: RoomPos(0.72, 0.78),
    isFurniture: true,
    interaction: ItemInteraction.eat,
    catOffsetX: -0.13,
    catOffsetY: 0.01,
  ),
  RoomItemMeta(
    id: RoomItemId.autoFeeder,
    category: ItemCategory.care,
    label: 'Smart Feeder',
    shortLabel: 'Auto Feeder',
    description: 'Timed portion dispenser for steady daily meals.',
    reaction: 'Crunch crunch! Right on time!',
    spriteAsset: 'assets/sprites/shop-auto-feeder.webp',
    cost: 24,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.78, 0.66),
    isFurniture: true,
    interaction: ItemInteraction.eat,
    catOffsetX: -0.13,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.groomBasket,
    category: ItemCategory.care,
    label: 'Spa Brush Basket',
    shortLabel: 'Spa Basket',
    description: 'Soft wooden cat-ear brush and folded grooming towel.',
    reaction: 'Purr... brushy time~',
    spriteAsset: 'assets/sprites/shop-groom-basket.webp',
    cost: 15,
    widthFraction: 0.18,
    defaultPos: RoomPos(0.68, 0.72),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.11,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.litter,
    category: ItemCategory.care,
    label: 'Litter Tray',
    shortLabel: 'Litter',
    description: 'Tidy litter tray — tap anytime to scoop clean or check.',
    reaction: 'Clean litter box checked!',
    spriteAsset: 'assets/sprites/prop-litter.webp',
    cost: 0,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.24, 0.63),
    isFurniture: false,
    interaction: ItemInteraction.litter,
    catOffsetX: -0.11,
    catOffsetY: 0.02,
  ),

  // ── PLANTS & DECOR ──
  RoomItemMeta(
    id: RoomItemId.plant,
    category: ItemCategory.decor,
    label: 'Spider Plant',
    shortLabel: 'Safe Plant',
    description: '100% cat-safe leafy green to nibble and sniff.',
    reaction: 'Cat-safe leaves~',
    spriteAsset: 'assets/sprites/prop-plant.webp',
    cost: 10,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.28, 0.64),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: 0.10,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.catnipPot,
    category: ItemCategory.decor,
    label: 'Catnip Grass Pot',
    shortLabel: 'Catnip',
    description: 'Fresh organic cat grass & catnip sprouts.',
    reaction: 'Ooooh fresh catnip! ✦',
    spriteAsset: 'assets/sprites/shop-catnip-pot.webp',
    cost: 14,
    widthFraction: 0.15,
    defaultPos: RoomPos(0.30, 0.66),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: 0.10,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.bonsai,
    category: ItemCategory.decor,
    label: 'Sakura Bonsai',
    shortLabel: 'Bonsai',
    description: 'Blooming cherry tree that gently sheds pink petals.',
    reaction: 'Gentle petals~',
    spriteAsset: 'assets/sprites/shop-bonsai.webp',
    cost: 20,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.75, 0.63),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.10,
    catOffsetY: 0.03,
  ),
  RoomItemMeta(
    id: RoomItemId.teatable,
    category: ItemCategory.decor,
    label: 'Matcha Table',
    shortLabel: 'Tea Table',
    description: 'Low wooden chabudai with warm matcha & taiyaki.',
    reaction: 'Smells like green tea~',
    spriteAsset: 'assets/sprites/shop-teatable.webp',
    cost: 20,
    widthFraction: 0.22,
    defaultPos: RoomPos(0.55, 0.68),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.12,
    catOffsetY: 0.03,
  ),
  RoomItemMeta(
    id: RoomItemId.andonLantern,
    category: ItemCategory.decor,
    label: 'Andon Lantern',
    shortLabel: 'Lantern',
    description: 'Traditional wooden paper lantern with warm glow.',
    reaction: 'Warm cozy glow~',
    spriteAsset: 'assets/sprites/shop-andon-lantern.webp',
    cost: 16,
    widthFraction: 0.14,
    defaultPos: RoomPos(0.74, 0.65),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.10,
    catOffsetY: 0.02,
    hasWarmGlow: true,
  ),
  RoomItemMeta(
    id: RoomItemId.bambooLamp,
    category: ItemCategory.decor,
    label: 'Bamboo Lamp',
    shortLabel: 'Floor Lamp',
    description: 'Curved bamboo floor lamp with golden dome shade.',
    reaction: 'Soft golden light~',
    spriteAsset: 'assets/sprites/shop-bamboo-lamp.webp',
    cost: 18,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.26, 0.66),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: 0.10,
    catOffsetY: 0.02,
    hasWarmGlow: true,
  ),
  RoomItemMeta(
    id: RoomItemId.hibachi,
    category: ItemCategory.decor,
    label: 'Warm Hibachi',
    shortLabel: 'Hibachi',
    description: 'Ceramic charcoal brazier radiating gentle warmth.',
    reaction: 'So warm by the embers~',
    spriteAsset: 'assets/sprites/shop-hibachi.webp',
    cost: 22,
    widthFraction: 0.16,
    defaultPos: RoomPos(0.62, 0.68),
    isFurniture: true,
    interaction: ItemInteraction.nap,
    catOffsetX: -0.12,
    catOffsetY: 0.02,
    hasWarmGlow: true,
  ),
  RoomItemMeta(
    id: RoomItemId.manekiStatue,
    category: ItemCategory.decor,
    label: 'Maneki-Neko',
    shortLabel: 'Lucky Cat',
    description: 'Waving ceramic lucky cat on a crimson cushion.',
    reaction: 'Good fortune today!',
    spriteAsset: 'assets/sprites/shop-maneki-statue.webp',
    cost: 18,
    widthFraction: 0.14,
    defaultPos: RoomPos(0.78, 0.65),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.10,
    catOffsetY: 0.02,
  ),
  RoomItemMeta(
    id: RoomItemId.bookshelf,
    category: ItemCategory.decor,
    label: 'Shoji Bookshelf',
    shortLabel: 'Bookshelf',
    description: 'Low cedar bookcase with cozy paperbacks.',
    reaction: 'Checking the book spines~',
    spriteAsset: 'assets/sprites/shop-bookshelf.webp',
    cost: 22,
    widthFraction: 0.22,
    defaultPos: RoomPos(0.34, 0.63),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: 0.13,
    catOffsetY: 0.03,
  ),
  RoomItemMeta(
    id: RoomItemId.vinylPlayer,
    category: ItemCategory.decor,
    label: 'Lo-Fi Record Player',
    shortLabel: 'Vinyl',
    description: 'Vintage cedar turntable spinning mellow lo-fi tunes.',
    reaction: 'Vibing to lo-fi beats ♪',
    spriteAsset: 'assets/sprites/shop-vinyl-player.webp',
    cost: 26,
    widthFraction: 0.18,
    defaultPos: RoomPos(0.68, 0.65),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
    catOffsetX: -0.12,
    catOffsetY: 0.02,
    emitsMusic: true,
  ),
  RoomItemMeta(
    id: RoomItemId.darumaTray,
    category: ItemCategory.decor,
    label: 'Daruma Tea Tray',
    shortLabel: 'Daruma',
    description: 'Wooden tray with red Daruma doll and green tea.',
    reaction: 'Making a cozy wish~',
    spriteAsset: 'assets/sprites/shop-daruma-tray.webp',
    cost: 16,
    widthFraction: 0.17,
    defaultPos: RoomPos(0.46, 0.72),
    isFurniture: true,
    interaction: ItemInteraction.sniff,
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
  RoomItemId.litter,
];

const List<RoomPos> kDefaultCatSpots = [
  RoomPos(0.50, 0.76),
  RoomPos(0.32, 0.72),
  RoomPos(0.68, 0.73),
  RoomPos(0.54, 0.66),
];
