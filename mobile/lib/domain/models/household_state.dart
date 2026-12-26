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
const int kMaxLitterWastesPerRoom = 6;

enum LitterWasteKind {
  pee('pee'),
  poop('poop');

  const LitterWasteKind(this.id);
  final String id;

  static LitterWasteKind fromId(String? value) =>
      value == 'poop' ? LitterWasteKind.poop : LitterWasteKind.pee;
}

/// Persistent 3D pee clump or poop cluster inside a room's litter box sand bed.
class LitterWaste {
  const LitterWaste({
    required this.id,
    required this.roomId,
    required this.kind,
    required this.localX,
    required this.localZ,
    required this.createdAtMs,
  });

  factory LitterWaste.fromJson(Map<String, dynamic> json) => LitterWaste(
        id: (json['id'] as String?) ?? 'waste-0',
        roomId: HouseRoomId.fromId(json['roomId'] as String?),
        kind: LitterWasteKind.fromId(json['kind'] as String?),
        localX: ((json['localX'] as num?)?.toDouble() ?? 0.0).clamp(-0.22, 0.22),
        localZ: ((json['localZ'] as num?)?.toDouble() ?? 0.0).clamp(-0.16, 0.16),
        createdAtMs: (json['createdAtMs'] as num?)?.toInt() ?? 0,
      );

  final String id;
  final HouseRoomId roomId;
  final LitterWasteKind kind;
  final double localX;
  final double localZ;
  final int createdAtMs;

  Map<String, dynamic> toJson() => {
        'id': id,
        'roomId': roomId.id,
        'kind': kind.id,
        'localX': localX,
        'localZ': localZ,
        'createdAtMs': createdAtMs,
      };
}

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

/// Per-room saved furniture placement & custom coordinates.
class RoomLayout {
  const RoomLayout({
    required this.placedItems,
    required this.itemPositions,
  });

  factory RoomLayout.forRoom(HouseRoomId roomId) {
    final spec = getHouseRoomSpec(roomId);
    return RoomLayout(
      placedItems: spec.starterItems,
      itemPositions: const {},
    );
  }

  factory RoomLayout.fromJson(Map<String, dynamic> json, HouseRoomId fallbackRoom) {
    final placed = <RoomItemId>[];
    for (final raw in (json['placedItems'] as List<dynamic>?) ?? const []) {
      final id = RoomItemId.tryFromId(raw as String?);
      if (id != null && !placed.contains(id)) placed.add(id);
    }
    final positions = <RoomItemId, RoomPos>{};
    final rawPos = json['itemPositions'] as Map<String, dynamic>?;
    if (rawPos != null) {
      for (final entry in rawPos.entries) {
        final id = RoomItemId.tryFromId(entry.key);
        if (id != null && entry.value is Map<String, dynamic>) {
          positions[id] = RoomPos.fromJson(entry.value as Map<String, dynamic>);
        }
      }
    }
    return RoomLayout(
      placedItems: placed,
      itemPositions: positions,
    );
  }

  final List<RoomItemId> placedItems;
  final Map<RoomItemId, RoomPos> itemPositions;

  RoomPos posFor(RoomItemId id) => itemPositions[id] ?? kRoomItemMap[id]!.defaultPos;

  RoomLayout copyWith({
    List<RoomItemId>? placedItems,
    Map<RoomItemId, RoomPos>? itemPositions,
  }) =>
      RoomLayout(
        placedItems: placedItems ?? this.placedItems,
        itemPositions: itemPositions ?? this.itemPositions,
      );

  Map<String, dynamic> toJson() => {
        'placedItems': [for (final i in placedItems) i.id],
        'itemPositions': {
          for (final entry in itemPositions.entries) entry.key.id: entry.value.toJson(),
        },
      };
}

class HouseholdState {
  const HouseholdState({
    required this.houseName,
    required this.cats,
    required this.activeCatId,
    required this.fishCoins,
    required this.activeRoomId,
    required this.unlockedRooms,
    required this.roomLayouts,
    required this.catRooms,
    required this.unlockedItems,
    required this.catPositions,
    required this.careLogs,
    required this.miniGameBestScore,
    required this.timeMode,
    required this.soundMuted,
    required this.seenTipDates,
    this.litterWastes = const [],
  });

  factory HouseholdState.initial() {
    final mochi = CatEntity.fresh(
      id: 'cat-mochi',
      name: 'Mochi',
      coat: CatCoat.tabby,
    );
    return HouseholdState(
      houseName: 'Mochi’s House',
      cats: [mochi],
      activeCatId: mochi.id,
      fishCoins: 45,
      activeRoomId: HouseRoomId.livingRoom,
      unlockedRooms: const [HouseRoomId.livingRoom],
      roomLayouts: {
        HouseRoomId.livingRoom: RoomLayout.forRoom(HouseRoomId.livingRoom),
      },
      catRooms: {mochi.id: HouseRoomId.livingRoom},
      unlockedItems: kStarterUnlockedItems,
      catPositions: const {},
      careLogs: const {},
      miniGameBestScore: 0,
      timeMode: TimeOfDayMode.auto,
      soundMuted: false,
      seenTipDates: const [],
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

    // Parse unlocked rooms (with migration from legacy unlockedThemes)
    final unlockedRoomsSet = <HouseRoomId>{HouseRoomId.livingRoom};
    final rawRooms = (json['unlockedRooms'] as List<dynamic>?) ??
        (json['unlockedThemes'] as List<dynamic>?) ??
        const [];
    for (final raw in rawRooms) {
      unlockedRoomsSet.add(HouseRoomId.fromId(raw as String?));
    }

    final rawActiveRoom = (json['activeRoomId'] as String?) ?? (json['roomTheme'] as String?);
    var activeRoomId = HouseRoomId.fromId(rawActiveRoom);
    if (!unlockedRoomsSet.contains(activeRoomId)) {
      activeRoomId = HouseRoomId.livingRoom;
    }

    // Parse per-room layouts (with migration from legacy top-level placedItems/itemPositions)
    final layouts = <HouseRoomId, RoomLayout>{};
    final rawLayouts = json['roomLayouts'] as Map<String, dynamic>?;
    if (rawLayouts != null) {
      for (final entry in rawLayouts.entries) {
        final roomId = HouseRoomId.fromId(entry.key);
        if (entry.value is Map<String, dynamic>) {
          layouts[roomId] = RoomLayout.fromJson(entry.value as Map<String, dynamic>, roomId);
        }
      }
    } else if (json['placedItems'] != null) {
      // Legacy migration into livingRoom
      layouts[HouseRoomId.livingRoom] = RoomLayout.fromJson(json, HouseRoomId.livingRoom);
    }

    for (final roomId in unlockedRoomsSet) {
      layouts.putIfAbsent(roomId, () => RoomLayout.forRoom(roomId));
    }

    final catRooms = <String, HouseRoomId>{};
    final rawCatRooms = json['catRooms'] as Map<String, dynamic>?;
    if (rawCatRooms != null) {
      for (final entry in rawCatRooms.entries) {
        final r = HouseRoomId.fromId(entry.value as String?);
        catRooms[entry.key] = unlockedRoomsSet.contains(r) ? r : HouseRoomId.livingRoom;
      }
    }
    for (final cat in cats) {
      catRooms.putIfAbsent(cat.id, () => HouseRoomId.livingRoom);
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

    final careLogs = <String, DailyCareLog>{};
    final rawLogs = json['careLogs'] as Map<String, dynamic>?;
    if (rawLogs != null) {
      for (final entry in rawLogs.entries) {
        if (entry.value is Map<String, dynamic>) {
          careLogs[entry.key] = DailyCareLog.fromJson(entry.value as Map<String, dynamic>);
        }
      }
    }

    final seenTips = ((json['seenTipDates'] as List<dynamic>?) ?? const [])
        .whereType<String>()
        .toList();

    final litterWastes = ((json['litterWastes'] as List<dynamic>?) ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(LitterWaste.fromJson)
        .toList(growable: false);

    return HouseholdState(
      houseName: ((json['houseName'] as String?) ?? '${cats.first.name}’s House').trim(),
      cats: cats,
      activeCatId: activeCatId,
      fishCoins: ((json['fishCoins'] as num?)?.toInt() ?? 45).clamp(0, 999999),
      activeRoomId: activeRoomId,
      unlockedRooms: unlockedRoomsSet.toList(growable: false),
      roomLayouts: layouts,
      catRooms: catRooms,
      unlockedItems: unlockedSet.toList(growable: false),
      catPositions: catPositions,
      careLogs: careLogs,
      miniGameBestScore: ((json['miniGameBestScore'] as num?)?.toInt() ?? 0).clamp(0, 999999),
      timeMode: TimeOfDayMode.fromId(json['timeMode'] as String?),
      soundMuted: json['soundMuted'] == true,
      seenTipDates: seenTips,
      litterWastes: litterWastes,
    );
  }

  final String houseName;
  final List<CatEntity> cats;
  final String activeCatId;
  final int fishCoins;
  final HouseRoomId activeRoomId;
  final List<HouseRoomId> unlockedRooms;
  final Map<HouseRoomId, RoomLayout> roomLayouts;
  final Map<String, HouseRoomId> catRooms;
  final List<RoomItemId> unlockedItems;
  final Map<String, RoomPos> catPositions;
  final Map<String, DailyCareLog> careLogs;
  final int miniGameBestScore;
  final TimeOfDayMode timeMode;
  final bool soundMuted;
  final List<String> seenTipDates;
  final List<LitterWaste> litterWastes;

  List<LitterWaste> litterWastesInRoom([HouseRoomId? roomId]) {
    final target = roomId ?? activeRoomId;
    return [
      for (final w in litterWastes)
        if (w.roomId == target) w,
    ];
  }

  CatEntity get activeCat =>
      cats.firstWhere((c) => c.id == activeCatId, orElse: () => cats.first);

  HouseRoomSpec get activeRoomSpec => getHouseRoomSpec(activeRoomId);

  RoomLayout layoutFor(HouseRoomId roomId) =>
      roomLayouts[roomId] ?? RoomLayout.forRoom(roomId);

  RoomLayout get activeLayout => layoutFor(activeRoomId);

  List<RoomItemId> get placedItems => activeLayout.placedItems;

  RoomPos itemPos(RoomItemId id, [HouseRoomId? roomId]) =>
      layoutFor(roomId ?? activeRoomId).posFor(id);

  /// Cats currently visiting or living in [roomId].
  List<CatEntity> catsInRoom(HouseRoomId roomId) {
    final matching = [
      for (final c in cats)
        if ((catRooms[c.id] ?? HouseRoomId.livingRoom) == roomId) c,
    ];
    // If the user enters a newly unlocked room with no cats assigned yet, the active cat visits!
    if (matching.isEmpty && roomId == activeRoomId) {
      return [activeCat];
    }
    return matching;
  }

  /// All unlocked mementos across all cats in the household (displayed on the wall shelf!).
  List<MementoMeta> get shelfMementos {
    final ids = <String>{};
    for (final c in cats) {
      ids.addAll(c.mementos);
    }
    return [
      for (final m in kMementos)
        if (ids.contains(m.id)) m,
    ];
  }

  DailyCareLog todayLogFor(String catId) {
    final key = careLogKey(catId);
    return careLogs[key] ?? DailyCareLog.empty(todayDateKey());
  }

  RoomPos catHomePos(String catId, int index) =>
      catPositions[catId] ?? kDefaultCatSpots[index % kDefaultCatSpots.length];

  bool get hasAffordableNewItem => kRoomItems.any(
        (item) =>
            item.cost > 0 &&
            !unlockedItems.contains(item.id) &&
            fishCoins >= item.cost,
      );

  bool get hasAffordableNewRoom => kHouseRooms.any(
        (room) =>
            room.cost > 0 &&
            !unlockedRooms.contains(room.id) &&
            fishCoins >= room.cost,
      );

  bool get hasUnseenDailyTip => !seenTipDates.contains(todayDateKey());

  HouseholdState copyWith({
    String? houseName,
    List<CatEntity>? cats,
    String? activeCatId,
    int? fishCoins,
    HouseRoomId? activeRoomId,
    List<HouseRoomId>? unlockedRooms,
    Map<HouseRoomId, RoomLayout>? roomLayouts,
    Map<String, HouseRoomId>? catRooms,
    List<RoomItemId>? unlockedItems,
    Map<String, RoomPos>? catPositions,
    Map<String, DailyCareLog>? careLogs,
    int? miniGameBestScore,
    TimeOfDayMode? timeMode,
    bool? soundMuted,
    List<String>? seenTipDates,
    List<LitterWaste>? litterWastes,
  }) {
    return HouseholdState(
      houseName: houseName ?? this.houseName,
      cats: cats ?? this.cats,
      activeCatId: activeCatId ?? this.activeCatId,
      fishCoins: fishCoins ?? this.fishCoins,
      activeRoomId: activeRoomId ?? this.activeRoomId,
      unlockedRooms: unlockedRooms ?? this.unlockedRooms,
      roomLayouts: roomLayouts ?? this.roomLayouts,
      catRooms: catRooms ?? this.catRooms,
      unlockedItems: unlockedItems ?? this.unlockedItems,
      catPositions: catPositions ?? this.catPositions,
      careLogs: careLogs ?? this.careLogs,
      miniGameBestScore: miniGameBestScore ?? this.miniGameBestScore,
      timeMode: timeMode ?? this.timeMode,
      soundMuted: soundMuted ?? this.soundMuted,
      seenTipDates: seenTipDates ?? this.seenTipDates,
      litterWastes: litterWastes ?? this.litterWastes,
    );
  }

  Map<String, dynamic> toJson() => {
        'houseName': houseName,
        'cats': [for (final c in cats) c.toJson()],
        'activeCatId': activeCatId,
        'fishCoins': fishCoins,
        'activeRoomId': activeRoomId.id,
        'unlockedRooms': [for (final r in unlockedRooms) r.id],
        'roomLayouts': {
          for (final entry in roomLayouts.entries) entry.key.id: entry.value.toJson(),
        },
        'catRooms': {
          for (final entry in catRooms.entries) entry.key: entry.value.id,
        },
        'unlockedItems': [for (final i in unlockedItems) i.id],
        'catPositions': {
          for (final entry in catPositions.entries) entry.key: entry.value.toJson(),
        },
        'careLogs': {
          for (final entry in careLogs.entries) entry.key: entry.value.toJson(),
        },
        'miniGameBestScore': miniGameBestScore,
        'timeMode': timeMode.id,
        'soundMuted': soundMuted,
        'seenTipDates': seenTipDates,
        'litterWastes': [for (final w in litterWastes) w.toJson()],
      };
}
