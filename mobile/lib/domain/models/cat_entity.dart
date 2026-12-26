import 'dart:math' as math;

enum CatCoat {
  tabby('tabby', 'Orange Tabby', 'Tabby', 'Chatora'),
  calico('calico', 'Calico', 'Calico', 'Mi-ke'),
  tuxedo('tuxedo', 'Tuxedo', 'Tuxedo', 'Hachiware'),
  blue('blue', 'British Blue', 'Blue', 'Ao-neko');

  const CatCoat(this.id, this.label, this.shortLabel, this.jpName);

  final String id;
  final String label;
  final String shortLabel;
  final String jpName;

  static CatCoat fromId(String? value) {
    for (final coat in values) {
      if (coat.id == value) return coat;
    }
    return CatCoat.tabby;
  }

  String get modelAsset => 'assets/models/cat_$id.glb';

  String get hd2dSheetAsset => 'assets/sprites/hd2d_cat_$id.png';

  String spriteAsset(CatPose pose) {
    final suffix = switch (pose) {
      CatPose.sit => '',
      CatPose.blink => '-blink',
      CatPose.walk1 => '-walk',
      CatPose.walk2 => '-walk2',
      CatPose.eat => '-eat',
      CatPose.pounce => '-pounce',
      CatPose.sleep => '-sleep',
    };
    return 'assets/sprites/cat-$id$suffix.webp';
  }

  List<String> get allSpriteAssets => [
        for (final pose in CatPose.values) spriteAsset(pose),
      ];
}

enum CatPose {
  sit,
  blink,
  walk1,
  walk2,
  eat,
  pounce,
  sleep,
}

/// Exact 14 skeletal glTF animation clip names exported by Blender into every cat_*.glb.
enum CatAnimClip {
  idle('Idle'),
  walk('Walk'),
  run('Run'),
  sit('Sit'),
  sleep('Sleep'),
  eat('Eat'),
  drink('Drink'),
  play('Play'),
  scratch('Scratch'),
  stretch('Stretch'),
  dig('Dig'),
  pee('Pee'),
  poop('Poop'),
  bury('Bury');

  const CatAnimClip(this.clipName);
  final String clipName;
}

enum CatSex {
  boy('boy'),
  girl('girl');

  const CatSex(this.id);
  final String id;

  static CatSex fromId(String? value) => value == 'girl' ? girl : boy;
}

enum CatAgeStage {
  kitten('kitten', 'Kitten (<1 yr)'),
  adult('adult', 'Adult (1–7 yrs)'),
  senior('senior', 'Senior (8+ yrs)');

  const CatAgeStage(this.id, this.label);
  final String id;
  final String label;

  static CatAgeStage fromId(String? value) {
    return switch (value) {
      'kitten' => kitten,
      'senior' => senior,
      _ => adult,
    };
  }
}

class MementoMeta {
  const MementoMeta({
    required this.id,
    required this.emoji,
    required this.spriteAsset,
    required this.modelAsset,
    required this.label,
    required this.xpRequired,
    required this.level,
    required this.note,
  });

  final String id;
  final String emoji;
  final String spriteAsset;
  final String modelAsset;
  final String label;
  final int xpRequired;
  final int level;
  final String note;
}

const List<MementoMeta> kMementos = [
  MementoMeta(
    id: 'bell',
    emoji: '🔔',
    spriteAsset: 'assets/sprites/memento-bell.webp',
    modelAsset: 'assets/models/items/memento_bell.glb',
    label: 'Warm Collar Bell',
    xpRequired: 25,
    level: 2,
    note: 'A tiny brass bell displayed on your living room shelf.',
  ),
  MementoMeta(
    id: 'origami_fish',
    emoji: '🐟',
    spriteAsset: 'assets/sprites/memento-origami.webp',
    modelAsset: 'assets/models/items/memento_origami_fish.glb',
    label: 'Origami Taiyaki',
    xpRequired: 70,
    level: 3,
    note: 'Folded from warm golden washi paper.',
  ),
  MementoMeta(
    id: 'sakura_petal',
    emoji: '🌸',
    spriteAsset: 'assets/sprites/memento-sakura.webp',
    modelAsset: 'assets/models/items/memento_sakura_petal.glb',
    label: 'Pressed Sakura',
    xpRequired: 140,
    level: 4,
    note: 'Picked from the sunlit Kyoto engawa.',
  ),
  MementoMeta(
    id: 'matcha_whisk',
    emoji: '🍵',
    spriteAsset: 'assets/sprites/memento-matcha.webp',
    modelAsset: 'assets/models/items/memento_matcha_whisk.glb',
    label: 'Mini Matcha Whisk',
    xpRequired: 230,
    level: 5,
    note: 'Smells faintly of Kyoto green tea.',
  ),
  MementoMeta(
    id: 'golden_maneki',
    emoji: '🏮',
    spriteAsset: 'assets/sprites/memento-maneki.webp',
    modelAsset: 'assets/models/items/memento_golden_maneki.glb',
    label: 'Golden Lucky Charm',
    xpRequired: 360,
    level: 6,
    note: 'Your pet’s highest mark of trust!',
  ),
];

class BondProgress {
  const BondProgress({
    required this.level,
    required this.nextXp,
    required this.progress,
  });

  final int level;
  final int? nextXp;
  final double progress;
}

class CatEntity {
  const CatEntity({
    required this.id,
    required this.name,
    required this.coat,
    required this.sex,
    required this.ageStage,
    required this.weightKg,
    required this.petsCount,
    required this.hunger,
    required this.hydration,
    required this.joy,
    required this.stomachFill,
    required this.bladderFill,
    required this.poopNeed,
    required this.bondXp,
    required this.mementos,
    required this.lastCareEpochMs,
  });

  factory CatEntity.fresh({
    required String id,
    required String name,
    required CatCoat coat,
    CatSex sex = CatSex.boy,
    CatAgeStage ageStage = CatAgeStage.adult,
    double weightKg = 4.5,
  }) {
    return CatEntity(
      id: id,
      name: name,
      coat: coat,
      sex: sex,
      ageStage: ageStage,
      weightKg: weightKg,
      petsCount: 0,
      hunger: 80,
      hydration: 82,
      joy: 86,
      stomachFill: 52,
      bladderFill: 44,
      poopNeed: 36,
      bondXp: 0,
      mementos: const [],
      lastCareEpochMs: DateTime.now().millisecondsSinceEpoch,
    );
  }

  factory CatEntity.fromJson(Map<String, dynamic> json) {
    final xp = (json['bondXp'] as num?)?.toInt() ?? 0;
    final rawMementos = (json['mementos'] as List<dynamic>?)
            ?.whereType<String>()
            .toList() ??
        const <String>[];
    return CatEntity(
      id: (json['id'] as String?) ?? 'cat-mochi',
      name: ((json['name'] as String?) ?? 'Mochi').trim(),
      coat: CatCoat.fromId(json['coat'] as String?),
      sex: CatSex.fromId(json['sex'] as String?),
      ageStage: CatAgeStage.fromId(json['ageStage'] as String?),
      weightKg: ((json['weightKg'] as num?)?.toDouble() ?? 4.5).clamp(0.8, 14.0),
      petsCount: math.max(0, (json['petsCount'] as num?)?.toInt() ?? 0),
      hunger: ((json['hunger'] as num?)?.toInt() ?? 80).clamp(25, 100),
      hydration: ((json['hydration'] as num?)?.toInt() ?? 82).clamp(25, 100),
      joy: ((json['joy'] as num?)?.toInt() ?? 86).clamp(35, 100),
      stomachFill: ((json['stomachFill'] as num?)?.toInt() ?? 52).clamp(0, 100),
      bladderFill: ((json['bladderFill'] as num?)?.toInt() ?? 44).clamp(0, 100),
      poopNeed: ((json['poopNeed'] as num?)?.toInt() ?? 36).clamp(0, 100),
      bondXp: math.max(0, xp),
      mementos: computeUnlockedMementos(xp, rawMementos),
      lastCareEpochMs: (json['lastCareEpochMs'] as num?)?.toInt() ??
          DateTime.now().millisecondsSinceEpoch,
    );
  }

  final String id;
  final String name;
  final CatCoat coat;
  final CatSex sex;
  final CatAgeStage ageStage;
  final double weightKg;
  final int petsCount;
  final int hunger;
  final int hydration;
  final int joy;

  /// Connected internal physiology (0..100), synced with the 3D X-Ray Anatomy Explorer
  /// and driving natural litter box Pee & Poop cycles.
  final int stomachFill;
  final int bladderFill;
  final int poopNeed;

  final int bondXp;
  final List<String> mementos;
  final int lastCareEpochMs;

  BondProgress get bondProgress {
    var level = 1;
    var prev = 0;
    for (final m in kMementos) {
      if (bondXp >= m.xpRequired) {
        level = m.level;
        prev = m.xpRequired;
      } else {
        final span = math.max(1, m.xpRequired - prev);
        return BondProgress(
          level: level,
          nextXp: m.xpRequired,
          progress: ((bondXp - prev) / span).clamp(0.0, 1.0),
        );
      }
    }
    return BondProgress(level: level, nextXp: null, progress: 1.0);
  }

  CatEntity copyWith({
    String? name,
    CatCoat? coat,
    CatSex? sex,
    CatAgeStage? ageStage,
    double? weightKg,
    int? petsCount,
    int? hunger,
    int? hydration,
    int? joy,
    int? stomachFill,
    int? bladderFill,
    int? poopNeed,
    int? bondXp,
    List<String>? mementos,
    int? lastCareEpochMs,
  }) {
    final nextXp = bondXp ?? this.bondXp;
    return CatEntity(
      id: id,
      name: name ?? this.name,
      coat: coat ?? this.coat,
      sex: sex ?? this.sex,
      ageStage: ageStage ?? this.ageStage,
      weightKg: weightKg ?? this.weightKg,
      petsCount: petsCount ?? this.petsCount,
      hunger: (hunger ?? this.hunger).clamp(25, 100),
      hydration: (hydration ?? this.hydration).clamp(25, 100),
      joy: (joy ?? this.joy).clamp(35, 100),
      stomachFill: (stomachFill ?? this.stomachFill).clamp(0, 100),
      bladderFill: (bladderFill ?? this.bladderFill).clamp(0, 100),
      poopNeed: (poopNeed ?? this.poopNeed).clamp(0, 100),
      bondXp: math.max(0, nextXp),
      mementos: computeUnlockedMementos(nextXp, mementos ?? this.mementos),
      lastCareEpochMs: lastCareEpochMs ?? this.lastCareEpochMs,
    );
  }

  CatEntity withGentleDecay(int nowMs) {
    final hours = (nowMs - lastCareEpochMs) / (1000 * 60 * 60);
    if (hours < 0.25) return this;
    final digested = (hours * 10.0).round();
    return copyWith(
      hunger: math.max(25, (hunger - hours * 4.2).round()),
      hydration: math.max(25, (hydration - hours * 3.8).round()),
      joy: math.max(35, (joy - hours * 2.8).round()),
      stomachFill: math.max(15, stomachFill - digested),
      poopNeed: math.min(92, poopNeed + (digested * 0.7).round()),
      bladderFill: math.min(92, bladderFill + (hours * 8.0).round()),
      lastCareEpochMs: nowMs,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'coat': coat.id,
        'sex': sex.id,
        'ageStage': ageStage.id,
        'weightKg': weightKg,
        'petsCount': petsCount,
        'hunger': hunger,
        'hydration': hydration,
        'joy': joy,
        'stomachFill': stomachFill,
        'bladderFill': bladderFill,
        'poopNeed': poopNeed,
        'bondXp': bondXp,
        'mementos': mementos,
        'lastCareEpochMs': lastCareEpochMs,
      };
}

List<String> computeUnlockedMementos(int bondXp, List<String> existing) {
  final set = <String>{...existing};
  for (final m in kMementos) {
    if (bondXp >= m.xpRequired) set.add(m.id);
  }
  return set.toList(growable: false);
}
