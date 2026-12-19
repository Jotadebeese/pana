import 'package:flutter/foundation.dart';

import '../../../../data/repositories/household_repository.dart';
import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';

class CareTaskResult {
  const CareTaskResult({
    required this.earnedCoins,
    required this.bonusAwarded,
    required this.newlyDone,
    this.unlockedMemento,
  });

  final int earnedCoins;
  final bool bonusAwarded;
  final bool newlyDone;
  final MementoMeta? unlockedMemento;
}

/// ViewModel managing persistent household state, care rewards, decor purchases, and multi-cat CRUD.
class RoomViewModel extends ChangeNotifier {
  RoomViewModel({required this.repository});

  final HouseholdRepository repository;

  HouseholdState _state = HouseholdState.initial();
  HouseholdState get state => _state;

  bool _loaded = false;
  bool get loaded => _loaded;

  String? _mementoToast;
  String? get mementoToast => _mementoToast;

  int _laserPounceCount = 0;

  Future<void> init() async {
    _state = await repository.load();
    _loaded = true;
    notifyListeners();
  }

  void _commit(HouseholdState next) {
    _state = next;
    notifyListeners();
    repository.save(next);
  }

  void clearMementoToast() {
    if (_mementoToast == null) return;
    _mementoToast = null;
    notifyListeners();
  }

  void selectCat(String catId) {
    if (_state.activeCatId == catId) return;
    if (!_state.cats.any((c) => c.id == catId)) return;
    _commit(_state.copyWith(activeCatId: catId));
  }

  void saveCat(CatEntity cat, {required bool isNew}) {
    if (isNew) {
      if (_state.cats.length >= kMaxCats) return;
      _commit(_state.copyWith(
        cats: [..._state.cats, cat],
        activeCatId: cat.id,
      ));
    } else {
      _commit(_state.copyWith(
        cats: [
          for (final existing in _state.cats) existing.id == cat.id ? cat : existing,
        ],
      ));
    }
  }

  void deleteCat(String catId) {
    if (_state.cats.length <= 1) return;
    final remaining = _state.cats.where((c) => c.id != catId).toList();
    final nextActive =
        _state.activeCatId == catId ? remaining.first.id : _state.activeCatId;
    _commit(_state.copyWith(cats: remaining, activeCatId: nextActive));
  }

  (CatEntity updated, MementoMeta? unlocked) _applyCatDelta(
    CatEntity cat, {
    int pets = 0,
    int hunger = 0,
    int hydration = 0,
    int joy = 0,
    int xp = 0,
  }) {
    final updated = cat.copyWith(
      petsCount: cat.petsCount + pets,
      hunger: cat.hunger + hunger,
      hydration: cat.hydration + hydration,
      joy: cat.joy + joy,
      bondXp: cat.bondXp + xp,
      lastCareEpochMs: DateTime.now().millisecondsSinceEpoch,
    );
    MementoMeta? unlocked;
    if (updated.mementos.length > cat.mementos.length) {
      final newId = updated.mementos.firstWhere(
        (m) => !cat.mementos.contains(m),
        orElse: () => '',
      );
      for (final meta in kMementos) {
        if (meta.id == newId) {
          unlocked = meta;
          _mementoToast = '${meta.emoji} ${cat.name} gifted you: ${meta.label}!';
          break;
        }
      }
    }
    return (updated, unlocked);
  }

  void petCat(String catId) {
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == catId) {
        final (updated, _) = _applyCatDelta(c, pets: 1, joy: 6, xp: 3);
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }
    _commit(_state.copyWith(cats: nextCats, activeCatId: catId));
  }

  /// Called on Laser Pointer or Rolling Ball pounces — awards +1 Fish Coin every 4 pounces!
  bool recordPlayPounce(String catId) {
    _laserPounceCount += 1;
    final earnedCoin = _laserPounceCount % 4 == 0;
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == catId) {
        final (updated, _) = _applyCatDelta(c, joy: 4, xp: 2);
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }
    _commit(_state.copyWith(
      fishCoins: _state.fishCoins + (earnedCoin ? 1 : 0),
      cats: nextCats,
    ));
    return earnedCoin;
  }

  CareTaskResult completeDailyTask(
    DailyTaskKey task, {
    bool allowUncheck = false,
  }) {
    final activeId = _state.activeCat.id;
    final logKey = careLogKey(activeId);
    final currentLog = _state.todayLogFor(activeId);
    final wasDone = currentLog.completed[task] ?? false;

    if (wasDone) {
      if (allowUncheck) {
        final nextCompleted = Map<DailyTaskKey, bool>.from(currentLog.completed)
          ..[task] = false;
        final nextLogs = Map<String, DailyCareLog>.from(_state.careLogs)
          ..[logKey] = currentLog.copyWith(completed: nextCompleted);
        _commit(_state.copyWith(careLogs: nextLogs));
      } else {
        // Still top up cozy meters even if already checked off today!
        final nextCats = <CatEntity>[];
        for (final c in _state.cats) {
          if (c.id == activeId) {
            final (updated, _) = _applyCatDelta(
              c,
              hunger: task == DailyTaskKey.wetMeal ? 18 : 0,
              hydration: task == DailyTaskKey.water ? 18 : 0,
              joy: 4,
              xp: 2,
            );
            nextCats.add(updated);
          } else {
            nextCats.add(c);
          }
        }
        _commit(_state.copyWith(cats: nextCats));
      }
      return const CareTaskResult(
        earnedCoins: 0,
        bonusAwarded: false,
        newlyDone: false,
      );
    }

    final nextCompleted = Map<DailyTaskKey, bool>.from(currentLog.completed)
      ..[task] = true;
    final nextLog = currentLog.copyWith(completed: nextCompleted);
    final bonusAwarded = nextLog.allDone && !currentLog.bonusClaimed;
    final earnedCoins = task.reward + (bonusAwarded ? kDailyAllDoneBonus : 0);

    MementoMeta? unlocked;
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == activeId) {
        final (updated, m) = _applyCatDelta(
          c,
          hunger: task == DailyTaskKey.wetMeal ? 35 : 0,
          hydration: task == DailyTaskKey.water ? 35 : 0,
          joy: task == DailyTaskKey.play ? 25 : 8,
          xp: 10 + (bonusAwarded ? 12 : 0),
        );
        unlocked = m;
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }

    final nextLogs = Map<String, DailyCareLog>.from(_state.careLogs)
      ..[logKey] = nextLog.copyWith(bonusClaimed: currentLog.bonusClaimed || bonusAwarded);

    _commit(_state.copyWith(
      fishCoins: _state.fishCoins + earnedCoins,
      cats: nextCats,
      careLogs: nextLogs,
    ));

    return CareTaskResult(
      earnedCoins: earnedCoins,
      bonusAwarded: bonusAwarded,
      newlyDone: true,
      unlockedMemento: unlocked,
    );
  }

  bool unlockAndPlaceItem(RoomItemId id) {
    final meta = kRoomItemMap[id]!;
    final alreadyUnlocked = meta.cost == 0 || _state.unlockedItems.contains(id);
    if (!alreadyUnlocked && _state.fishCoins < meta.cost) return false;

    final nextUnlocked = alreadyUnlocked
        ? _state.unlockedItems
        : [..._state.unlockedItems, id];
    final nextPlaced = _state.placedItems.contains(id)
        ? _state.placedItems
        : [..._state.placedItems, id];

    _commit(_state.copyWith(
      fishCoins: alreadyUnlocked ? _state.fishCoins : _state.fishCoins - meta.cost,
      unlockedItems: nextUnlocked,
      placedItems: nextPlaced,
    ));
    return true;
  }

  void toggleItemPlaced(RoomItemId id) {
    final nextPlaced = _state.placedItems.contains(id)
        ? _state.placedItems.where((i) => i != id).toList()
        : [..._state.placedItems, id];
    _commit(_state.copyWith(placedItems: nextPlaced));
  }

  void moveCat(String catId, RoomPos pos) {
    final nextPos = Map<String, RoomPos>.from(_state.catPositions)..[catId] = pos;
    _commit(_state.copyWith(catPositions: nextPos));
  }

  void moveItem(RoomItemId id, RoomPos pos) {
    final nextPos = Map<RoomItemId, RoomPos>.from(_state.itemPositions)..[id] = pos;
    _commit(_state.copyWith(itemPositions: nextPos));
  }

  void resetLayout() {
    _commit(_state.copyWith(
      catPositions: const {},
      itemPositions: const {},
      placedItems: _state.placedItems.isEmpty ? kDefaultPlacedItems : _state.placedItems,
    ));
  }

  bool selectOrUnlockRoomTheme(RoomThemeId id) {
    final spec = getRoomThemeSpec(id);
    final unlocked = spec.cost == 0 || _state.unlockedThemes.contains(id);
    if (!unlocked && _state.fishCoins < spec.cost) return false;
    _commit(_state.copyWith(
      fishCoins: unlocked ? _state.fishCoins : _state.fishCoins - spec.cost,
      unlockedThemes: unlocked ? _state.unlockedThemes : [..._state.unlockedThemes, id],
      roomTheme: id,
    ));
    return true;
  }
}
