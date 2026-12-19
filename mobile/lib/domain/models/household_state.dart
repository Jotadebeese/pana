import 'cat_entity.dart';
import 'room_item.dart';

enum DailyTaskKey {
  wetMeal('wetMeal', 'Feed', '🥣', 5),
  water('water', 'Water', '💧', 5),
  play('play', 'Play', '🐟', 5),
  litterOk('litterOk', 'Litter', '✨', 5);

  const DailyTaskKey(this.id, this.shortLabel, this.emoji, this.reward);
  final String id;
  final String shortLabel;
  final String emoji;
  final int reward;
}

const int kDailyAllDoneBonus = 10;
const int kMaxCats = 4;

class DailyCareLog {
  const DailyCareLog({
    required this.dateKey,
    required this.completed,
    required this.bonusClaimed,
  });

  factory DailyCareLog.empty(String dateKey) => DailyCareLog(
        dateKey: dateKey,
        completed: const {
          DailyTaskKey.wetMeal: false,
          DailyTaskKey.water: false,
          DailyTaskKey.play: false,
          DailyTaskKey.litterOk: false,
        },
        bonusClaimed: false,
      );

  factory DailyCareLog.fromJson(Map<String, dynamic> json) {
    final map = (json['completed'] as Map<String, dynamic>?) ?? const {};
    return DailyCareLog(
      dateKey: (json['dateKey'] as String?) ?? todayDateKey(),
      completed: {
        for (final key in DailyTaskKey.values) key: map[key.id] == true,
      },
      bonusClaimed: json['bonusClaimed'] == true,
    );
  }

  final String dateKey;
  final Map<DailyTaskKey, bool> completed;
  final bool bonusClaimed;

  int get completedCount => completed.values.where((v) => v).length;
  bool get allDone => completedCount == DailyTaskKey.values.length;

  DailyCareLog copyWith({
    Map<DailyTaskKey, bool>? completed,
    bool? bonusClaimed,
  }) =>
      DailyCareLog(
        dateKey: dateKey,
        completed: completed ?? this.completed,
        bonusClaimed: bonusClaimed ?? this.bonusClaimed,
      );

  Map<String, dynamic> toJson() => {
        'dateKey': dateKey,
        'completed': {
          for (final entry in completed.entries) entry.key.id: entry.value,
        },
        'bonusClaimed': bonusClaimed,
      };
}

String todayDateKey() {
  final now = DateTime.now();
  final y = now.year.toString().padLeft(4, '0');
  final m = now.month.toString().padLeft(2, '0');
  final d = now.day.toString().padLeft(2, '0');
  return '$y-$m-$d';
}

String careLogKey(String catId, [String? dateKey]) =>
    '$catId:${dateKey ?? todayDateKey()}';

class HouseholdState {
  const HouseholdState({
    required this.cats,
    required this.activeCatId,
    required this.fishCoins,
    required this.roomTheme,
    required this.unlockedThemes,
    required this.unlockedItems,
    required this.placedItems,
    required this.catPositions,
    required this.itemPositions,
    required this.careLogs,
    required this.miniGameBestScore,
  });

  factory HouseholdState.initial() {
    final mochi = CatEntity.fresh(
      id: 'cat-mochi',
      name: 'Mochi',
      coat: CatCoat.tabby,
    );
    return HouseholdState(
      cats: [mochi],
      activeCatId: mochi.id,
      fishCoins: 24,
      roomTheme: RoomThemeId.kyoto,
      unlockedThemes: const [RoomThemeId.kyoto, RoomThemeId.loft],
      unlockedItems: kStarterUnlockedItems,
      placedItems: kDefaultPlacedItems,
      catPositions: const {},
      itemPositions: const {},
      careLogs: const {},
      miniGameBestScore: 0,
    );
  }

  factory HouseholdState.fromJson(Map<String, dynamic> json) {
    final nowMs = DateTime.now().millisecondsSinceEpoch;
    final parsedCats = ((json['cats'] as List<dynamic>?) ?? const [])
        .whereType<Map<String, dynamic>>()
        .take(kMaxCats)
        .map((m) => CatEntity.fromJson(m).withGentleDecay(nowMs))
        .toList();
    final cats = parsedCats.isEmpty ? HouseholdState.initial().cats : parsedCats;
    final rawActive = json['activeCatId'] as String?;
    final activeCatId = cats.any((c) => c.id == rawActive) ? rawActive! : cats.first.id;

    final unlockedSet = <RoomItemId>{...kStarterUnlockedItems};
    for (final raw in (json['unlockedItems'] as List<dynamic>?) ?? const []) {
      final id = RoomItemId.tryFromId(raw as String?);
      if (id != null) unlockedSet.add(id);
    }

    final placedList = <RoomItemId>[];
    for (final raw in (json['placedItems'] as List<dynamic>?) ?? const []) {
      final id = RoomItemId.tryFromId(raw as String?);
      if (id != null && !placedList.contains(id)) placedList.add(id);
    }

    final unlockedThemes = <RoomThemeId>{RoomThemeId.kyoto, RoomThemeId.loft};
    for (final raw in (json['unlockedThemes'] as List<dynamic>?) ?? const []) {
      unlockedThemes.add(RoomThemeId.fromId(raw as String?));
    }

    final catPositions = <String, RoomPos>{};
    final rawCatPos = json['catPositions'] as Map<String, dynamic>?;
    if (rawCatPos != null) {
      for (final entry in rawCatPos.entries) {
        if (entry.value is Map<String, dynamic>) {
          catPositions[entry.key] = RoomPos.fromJson(entry.value as Map<String, dynamic>);
        }
      }
    }

    final itemPositions = <RoomItemId, RoomPos>{};
    final rawItemPos = json['itemPositions'] as Map<String, dynamic>?;
    if (rawItemPos != null) {
      for (final entry in rawItemPos.entries) {
        final id = RoomItemId.tryFromId(entry.key);
        if (id != null && entry.value is Map<String, dynamic>) {
          itemPositions[id] = RoomPos.fromJson(entry.value as Map<String, dynamic>);
        }
      }
    }

    final careLogs = <String, DailyCareLog>{};
    final rawLogs = json['careLogs'] as Map<String, dynamic>?;
    if (rawLogs != null) {
      for (final entry in rawLogs.entries) {
        if (entry.value is Map<String, dynamic>) {
          careLogs[entry.key] = DailyCareLog.fromJson(entry.value as Map<String, dynamic>);
        }
      }
    }

    return HouseholdState(
      cats: cats,
      activeCatId: activeCatId,
      fishCoins: ((json['fishCoins'] as num?)?.toInt() ?? 24).clamp(0, 999999),
      roomTheme: RoomThemeId.fromId(json['roomTheme'] as String?),
      unlockedThemes: unlockedThemes.toList(growable: false),
      unlockedItems: unlockedSet.toList(growable: false),
      placedItems: placedList.isEmpty ? kDefaultPlacedItems : placedList,
      catPositions: catPositions,
      itemPositions: itemPositions,
      careLogs: careLogs,
      miniGameBestScore: ((json['miniGameBestScore'] as num?)?.toInt() ?? 0).clamp(0, 999999),
    );
  }

  final List<CatEntity> cats;
  final String activeCatId;
  final int fishCoins;
  final RoomThemeId roomTheme;
  final List<RoomThemeId> unlockedThemes;
  final List<RoomItemId> unlockedItems;
  final List<RoomItemId> placedItems;
  final Map<String, RoomPos> catPositions;
  final Map<RoomItemId, RoomPos> itemPositions;
  final Map<String, DailyCareLog> careLogs;
  final int miniGameBestScore;

  CatEntity get activeCat =>
      cats.firstWhere((c) => c.id == activeCatId, orElse: () => cats.first);

  DailyCareLog todayLogFor(String catId) {
    final key = careLogKey(catId);
    return careLogs[key] ?? DailyCareLog.empty(todayDateKey());
  }

  RoomPos catHomePos(String catId, int index) =>
      catPositions[catId] ?? kDefaultCatSpots[index % kDefaultCatSpots.length];

  RoomPos itemPos(RoomItemId id) =>
      itemPositions[id] ?? kRoomItemMap[id]!.defaultPos;

  bool get hasAffordableNewItem => kRoomItems.any(
        (item) =>
            item.cost > 0 &&
            !unlockedItems.contains(item.id) &&
            fishCoins >= item.cost,
      );

  HouseholdState copyWith({
    List<CatEntity>? cats,
    String? activeCatId,
    int? fishCoins,
    RoomThemeId? roomTheme,
    List<RoomThemeId>? unlockedThemes,
    List<RoomItemId>? unlockedItems,
    List<RoomItemId>? placedItems,
    Map<String, RoomPos>? catPositions,
    Map<RoomItemId, RoomPos>? itemPositions,
    Map<String, DailyCareLog>? careLogs,
    int? miniGameBestScore,
  }) {
    return HouseholdState(
      cats: cats ?? this.cats,
      activeCatId: activeCatId ?? this.activeCatId,
      fishCoins: fishCoins ?? this.fishCoins,
      roomTheme: roomTheme ?? this.roomTheme,
      unlockedThemes: unlockedThemes ?? this.unlockedThemes,
      unlockedItems: unlockedItems ?? this.unlockedItems,
      placedItems: placedItems ?? this.placedItems,
      catPositions: catPositions ?? this.catPositions,
      itemPositions: itemPositions ?? this.itemPositions,
      careLogs: careLogs ?? this.careLogs,
      miniGameBestScore: miniGameBestScore ?? this.miniGameBestScore,
    );
  }

  Map<String, dynamic> toJson() => {
        'cats': [for (final c in cats) c.toJson()],
        'activeCatId': activeCatId,
        'fishCoins': fishCoins,
        'roomTheme': roomTheme.id,
        'unlockedThemes': [for (final t in unlockedThemes) t.id],
        'unlockedItems': [for (final i in unlockedItems) i.id],
        'placedItems': [for (final i in placedItems) i.id],
        'catPositions': {
          for (final entry in catPositions.entries) entry.key: entry.value.toJson(),
        },
        'itemPositions': {
          for (final entry in itemPositions.entries) entry.key.id: entry.value.toJson(),
        },
        'careLogs': {
          for (final entry in careLogs.entries) entry.key: entry.value.toJson(),
        },
        'miniGameBestScore': miniGameBestScore,
      };
}
