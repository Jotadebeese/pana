import 'package:flutter/foundation.dart';

import '../../../../data/repositories/household_repository.dart';
import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../core/audio/pana_audio.dart';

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

/// ViewModel managing persistent multi-room house state, care rewards, decor purchases,
/// audio settings, and multi-pet CRUD.
class RoomViewModel extends ChangeNotifier {
  RoomViewModel({required this.repository});

  final HouseholdRepository repository;

  HouseholdState _state = HouseholdState.initial();
  HouseholdState get state => _state;

  bool _loaded = false;
  bool get loaded => _loaded;

  String? _mementoToast;
  String? get mementoToast => _mementoToast;

  int _playPounceCount = 0;

  Future<void> init() async {
    _state = await repository.load();
    PanaAudio.instance.setMuted(_state.soundMuted);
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

  void toggleMute() {
    final nextMuted = !_state.soundMuted;
    PanaAudio.instance.setMuted(nextMuted);
    _commit(_state.copyWith(soundMuted: nextMuted));
    if (!nextMuted) {
      PanaAudio.instance.play(PanaSfx.tap);
    }
  }

  void setTimeMode(TimeOfDayMode mode) {
    if (_state.timeMode == mode) return;
    _commit(_state.copyWith(timeMode: mode));
  }

  void renameHouse(String newName) {
    final clean = newName.trim();
    if (clean.isEmpty) return;
    _commit(_state.copyWith(houseName: clean));
  }

  void markTodayTipSeen() {
    final key = todayDateKey();
    if (_state.seenTipDates.contains(key)) return;
    _commit(_state.copyWith(seenTipDates: [..._state.seenTipDates.take(14), key]));
  }

  void selectCat(String catId) {
    if (!_state.cats.any((c) => c.id == catId)) return;
    final catRoom = _state.catRooms[catId] ?? HouseRoomId.livingRoom;
    _commit(_state.copyWith(
      activeCatId: catId,
      activeRoomId: _state.unlockedRooms.contains(catRoom) ? catRoom : _state.activeRoomId,
    ));
  }

  void saveCat(CatEntity cat, {required bool isNew}) {
    if (isNew) {
      if (_state.cats.length >= kMaxCats) return;
      final nextCatRooms = Map<String, HouseRoomId>.from(_state.catRooms)
        ..[cat.id] = _state.activeRoomId;
      _commit(_state.copyWith(
        cats: [..._state.cats, cat],
        activeCatId: cat.id,
        catRooms: nextCatRooms,
      ));
      PanaAudio.instance.play(PanaSfx.unlock);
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
    final nextCatRooms = Map<String, HouseRoomId>.from(_state.catRooms)..remove(catId);
    _commit(_state.copyWith(
      cats: remaining,
      activeCatId: nextActive,
      catRooms: nextCatRooms,
    ));
  }

  void moveCatToRoom(String catId, HouseRoomId roomId) {
    if (!_state.unlockedRooms.contains(roomId)) return;
    final nextCatRooms = Map<String, HouseRoomId>.from(_state.catRooms)
      ..[catId] = roomId;
    _commit(_state.copyWith(catRooms: nextCatRooms));
  }

  bool selectOrUnlockRoom(HouseRoomId id) {
    final spec = getHouseRoomSpec(id);
    final unlocked = spec.cost == 0 || _state.unlockedRooms.contains(id);
    if (!unlocked && _state.fishCoins < spec.cost) return false;

    final nextRooms = unlocked ? _state.unlockedRooms : [..._state.unlockedRooms, id];
    final nextLayouts = Map<HouseRoomId, RoomLayout>.from(_state.roomLayouts);
    final nextUnlockedItems = <RoomItemId>{..._state.unlockedItems};

    if (!unlocked) {
      nextLayouts.putIfAbsent(id, () => RoomLayout.forRoom(id));
      nextUnlockedItems.addAll(spec.starterItems);
      PanaAudio.instance.play(PanaSfx.unlock);
    } else {
      PanaAudio.instance.play(PanaSfx.tap);
    }

    // Bring active cat into newly visited empty room so the house always feels alive!
    final nextCatRooms = Map<String, HouseRoomId>.from(_state.catRooms);
    final hasAnyCatHere = _state.cats.any((c) => (nextCatRooms[c.id] ?? HouseRoomId.livingRoom) == id);
    if (!hasAnyCatHere) {
      nextCatRooms[_state.activeCat.id] = id;
    }

    _commit(_state.copyWith(
      fishCoins: unlocked ? _state.fishCoins : _state.fishCoins - spec.cost,
      activeRoomId: id,
      unlockedRooms: nextRooms,
      roomLayouts: nextLayouts,
      unlockedItems: nextUnlockedItems.toList(growable: false),
      catRooms: nextCatRooms,
    ));
    return true;
  }

  void cycleUnlockedRoom(int delta) {
    if (_state.unlockedRooms.length <= 1) return;
    final ordered = [
      for (final r in kHouseRooms)
        if (_state.unlockedRooms.contains(r.id)) r.id,
    ];
    final idx = ordered.indexOf(_state.activeRoomId);
    final nextIdx = (idx + delta) % ordered.length;
    selectOrUnlockRoom(ordered[nextIdx < 0 ? ordered.length - 1 : nextIdx]);
  }

  (CatEntity updated, MementoMeta? unlocked) _applyCatDelta(
    CatEntity cat, {
    int pets = 0,
    int hunger = 0,
    int hydration = 0,
    int joy = 0,
    int stomach = 0,
    int bladder = 0,
    int poop = 0,
    int xp = 0,
  }) {
    final updated = cat.copyWith(
      petsCount: cat.petsCount + pets,
      hunger: cat.hunger + hunger,
      hydration: cat.hydration + hydration,
      joy: cat.joy + joy,
      stomachFill: cat.stomachFill + stomach,
      bladderFill: cat.bladderFill + bladder,
      poopNeed: cat.poopNeed + poop,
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
          _mementoToast = '${meta.emoji} ${cat.name} placed ${meta.label} on the shelf!';
          PanaAudio.instance.play(PanaSfx.unlock);
          break;
        }
      }
    }
    return (updated, unlocked);
  }

  void petCat(String catId, {bool fullRub = false}) {
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == catId) {
        final (updated, _) = _applyCatDelta(
          c,
          pets: 1,
          joy: fullRub ? 10 : 5,
          xp: fullRub ? 6 : 3,
        );
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }
    _commit(_state.copyWith(
      cats: nextCats,
      activeCatId: catId,
      fishCoins: _state.fishCoins + (fullRub ? 1 : 0),
    ));
  }

  void recordTreatEaten(String catId) {
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == catId) {
        final (updated, _) = _applyCatDelta(
          c,
          hunger: 8,
          joy: 4,
          stomach: 14,
          poop: 10,
          xp: 2,
        );
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }
    _commit(_state.copyWith(cats: nextCats));
  }

  /// Records a completed pee or poop visit inside the active room's 3D litter box.
  void recordLitterWaste({
    required String catId,
    required LitterWasteKind kind,
    required double localX,
    required double localZ,
  }) {
    final waste = LitterWaste(
      id: 'waste-${DateTime.now().microsecondsSinceEpoch}',
      roomId: _state.activeRoomId,
      kind: kind,
      localX: localX.clamp(-0.22, 0.22),
      localZ: localZ.clamp(-0.16, 0.16),
      createdAtMs: DateTime.now().millisecondsSinceEpoch,
    );

    final roomWastes = _state.litterWastesInRoom();
    final otherWastes = [
      for (final w in _state.litterWastes)
        if (w.roomId != _state.activeRoomId) w,
    ];
    final keptRoomWastes = [
      ...roomWastes.length >= kMaxLitterWastesPerRoom
          ? roomWastes.skip(roomWastes.length - kMaxLitterWastesPerRoom + 1)
          : roomWastes,
      waste,
    ];

    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == catId) {
        nextCats.add(c.copyWith(
          joy: c.joy + 6,
          bladderFill: kind == LitterWasteKind.pee ? 8 : c.bladderFill,
          poopNeed: kind == LitterWasteKind.poop ? 6 : c.poopNeed,
          stomachFill: kind == LitterWasteKind.poop
              ? (c.stomachFill - 28).clamp(12, 100)
              : c.stomachFill,
        ));
      } else {
        nextCats.add(c);
      }
    }

    _commit(_state.copyWith(
      cats: nextCats,
      litterWastes: [...otherWastes, ...keptRoomWastes],
    ));
  }

  /// Scoops all visible 3D pee clumps & poop clusters in the active room clean,
  /// playing satisfying audio and completing the daily Litter care task!
  CareTaskResult scoopLitterBox() {
    final hadMess = _state.litterWastesInRoom().isNotEmpty;
    final remaining = [
      for (final w in _state.litterWastes)
        if (w.roomId != _state.activeRoomId) w,
    ];
    PanaAudio.instance.play(PanaSfx.scoop);
    if (hadMess) {
      _commit(_state.copyWith(
        litterWastes: remaining,
        fishCoins: _state.fishCoins + 2,
      ));
    }
    return completeDailyTask(DailyTaskKey.litterOk, allowUncheck: false);
  }

  /// Adjusts active cat's live physiology (used by interactive X-Ray Physiology Simulator).
  void simulatePhysiology({int stomachDelta = 0, int bladderDelta = 0, int poopDelta = 0}) {
    final activeId = _state.activeCat.id;
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == activeId) {
        nextCats.add(c.copyWith(
          stomachFill: c.stomachFill + stomachDelta,
          bladderFill: c.bladderFill + bladderDelta,
          poopNeed: c.poopNeed + poopDelta,
        ));
      } else {
        nextCats.add(c);
      }
    }
    _commit(_state.copyWith(cats: nextCats));
  }

  /// Called on Laser Pointer or Rolling Ball pounces — awards +1 Fish Coin every 4 pounces.
  bool recordPlayPounce(String catId) {
    _playPounceCount += 1;
    final earnedCoin = _playPounceCount % 4 == 0;
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == catId) {
        final (updated, _) = _applyCatDelta(c, joy: 4, xp: 2);
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }
    if (earnedCoin) {
      PanaAudio.instance.play(PanaSfx.coin);
    }
    _commit(_state.copyWith(
      fishCoins: _state.fishCoins + (earnedCoin ? 1 : 0),
      cats: nextCats,
    ));
    return earnedCoin;
  }

  /// Rewards coins, joy, Bond XP & tracks best score after a Taiyaki Catch mini-game round.
  int completeMiniGameRound({required int score, required int coinsEarned}) {
    final nextBest = score > _state.miniGameBestScore ? score : _state.miniGameBestScore;
    final activeId = _state.activeCat.id;
    final nextCats = <CatEntity>[];
    for (final c in _state.cats) {
      if (c.id == activeId) {
        final (updated, _) = _applyCatDelta(
          c,
          joy: 18,
          xp: (score ~/ 5).clamp(4, 24),
        );
        nextCats.add(updated);
      } else {
        nextCats.add(c);
      }
    }

    // Also mark daily play task complete if not done yet!
    final currentLog = _state.todayLogFor(activeId);
    var extraCoins = 0;
    var nextLogs = _state.careLogs;
    if (currentLog.completed[DailyTaskKey.play] != true && score > 0) {
      final nextCompleted = Map<DailyTaskKey, bool>.from(currentLog.completed)
        ..[DailyTaskKey.play] = true;
      final nextLog = currentLog.copyWith(completed: nextCompleted);
      final bonus = nextLog.allDone && !currentLog.bonusClaimed;
      extraCoins = DailyTaskKey.play.reward + (bonus ? kDailyAllDoneBonus : 0);
      nextLogs = Map<String, DailyCareLog>.from(_state.careLogs)
        ..[careLogKey(activeId)] = nextLog.copyWith(
          bonusClaimed: currentLog.bonusClaimed || bonus,
        );
    }

    final totalCoins = coinsEarned + extraCoins;
    if (totalCoins > 0) {
      PanaAudio.instance.play(PanaSfx.unlock);
    }

    _commit(_state.copyWith(
      fishCoins: _state.fishCoins + totalCoins,
      miniGameBestScore: nextBest,
      cats: nextCats,
      careLogs: nextLogs,
    ));
    return totalCoins;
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
        final nextCats = <CatEntity>[];
        for (final c in _state.cats) {
          if (c.id == activeId) {
            final (updated, _) = _applyCatDelta(
              c,
              hunger: task == DailyTaskKey.wetMeal ? 18 : 0,
              hydration: task == DailyTaskKey.water ? 18 : 0,
              stomach: task == DailyTaskKey.wetMeal ? 32 : 0,
              poop: task == DailyTaskKey.wetMeal ? 26 : 0,
              bladder: task == DailyTaskKey.water ? 36 : 0,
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
          stomach: task == DailyTaskKey.wetMeal ? 38 : 0,
          poop: task == DailyTaskKey.wetMeal ? 30 : 0,
          bladder: task == DailyTaskKey.water ? 40 : 0,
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

    PanaAudio.instance.play(bonusAwarded ? PanaSfx.unlock : PanaSfx.coin);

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

    final currentLayout = _state.activeLayout;
    final nextPlaced = currentLayout.placedItems.contains(id)
        ? currentLayout.placedItems
        : [...currentLayout.placedItems, id];
    final nextLayouts = Map<HouseRoomId, RoomLayout>.from(_state.roomLayouts)
      ..[_state.activeRoomId] = currentLayout.copyWith(placedItems: nextPlaced);

    PanaAudio.instance.play(alreadyUnlocked ? PanaSfx.tap : PanaSfx.unlock);

    _commit(_state.copyWith(
      fishCoins: alreadyUnlocked ? _state.fishCoins : _state.fishCoins - meta.cost,
      unlockedItems: nextUnlocked,
      roomLayouts: nextLayouts,
    ));
    return true;
  }

  void toggleItemPlaced(RoomItemId id) {
    final currentLayout = _state.activeLayout;
    final nextPlaced = currentLayout.placedItems.contains(id)
        ? currentLayout.placedItems.where((i) => i != id).toList()
        : [...currentLayout.placedItems, id];
    final nextLayouts = Map<HouseRoomId, RoomLayout>.from(_state.roomLayouts)
      ..[_state.activeRoomId] = currentLayout.copyWith(placedItems: nextPlaced);
    _commit(_state.copyWith(roomLayouts: nextLayouts));
  }

  void moveCat(String catId, RoomPos pos) {
    final nextPos = Map<String, RoomPos>.from(_state.catPositions)..[catId] = pos;
    _commit(_state.copyWith(catPositions: nextPos));
  }

  void moveItem(RoomItemId id, RoomPos pos) {
    final currentLayout = _state.activeLayout;
    final nextPositions = Map<RoomItemId, RoomPos>.from(currentLayout.itemPositions)
      ..[id] = pos;
    final nextLayouts = Map<HouseRoomId, RoomLayout>.from(_state.roomLayouts)
      ..[_state.activeRoomId] = currentLayout.copyWith(itemPositions: nextPositions);
    _commit(_state.copyWith(roomLayouts: nextLayouts));
  }

  void resetCurrentRoomLayout() {
    final fresh = RoomLayout.forRoom(_state.activeRoomId);
    final nextLayouts = Map<HouseRoomId, RoomLayout>.from(_state.roomLayouts)
      ..[_state.activeRoomId] = fresh;
    _commit(_state.copyWith(
      catPositions: const {},
      roomLayouts: nextLayouts,
    ));
  }
}
