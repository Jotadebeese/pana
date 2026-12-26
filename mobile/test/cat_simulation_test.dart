import 'dart:io';
import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:pana/domain/data/cat_knowledge.dart';
import 'package:pana/domain/models/cat_entity.dart';
import 'package:pana/domain/models/household_state.dart';
import 'package:pana/domain/models/room_item.dart';
import 'package:pana/domain/simulation/cat_simulation.dart';
import 'package:pana/domain/simulation/room_floor.dart';
import 'package:pana/ui/core/audio/pana_audio.dart';

void main() {
  group('Asset integrity & multi-room domain models', () {
    test('every coat, 9:16 room, 31 items, 5 mementos, 11 guide sprites & 9 WAVs exist on disk', () {
      for (final coat in CatCoat.values) {
        final paths = coat.allSpriteAssets;
        expect(paths.length, 7);
        for (final p in paths) {
          expect(File(p).existsSync(), isTrue, reason: 'Missing cat sprite: $p');
        }
      }
      for (final room in kHouseRooms) {
        expect(File(room.bgAsset).existsSync(), isTrue, reason: 'Missing room bg: ${room.bgAsset}');
        if (room.nightBgAsset != null) {
          expect(File(room.nightBgAsset!).existsSync(), isTrue,
              reason: 'Missing night room bg: ${room.nightBgAsset}');
        }
      }
      expect(kRoomItems.length, greaterThanOrEqualTo(31));
      for (final item in kRoomItems) {
        expect(File(item.spriteAsset).existsSync(), isTrue,
            reason: 'Missing item sprite: ${item.spriteAsset}');
      }
      for (final m in kMementos) {
        expect(File(m.spriteAsset).existsSync(), isTrue,
            reason: 'Missing memento sprite: ${m.spriteAsset}');
      }
      for (final cue in kDecodeCues) {
        expect(File(cue.spriteAsset).existsSync(), isTrue,
            reason: 'Missing decode sprite: ${cue.spriteAsset}');
      }
      for (final g in kGrimaceLevels) {
        expect(File(g.spriteAsset).existsSync(), isTrue,
            reason: 'Missing grimace sprite: ${g.spriteAsset}');
      }
      for (final sfx in PanaSfx.values) {
        expect(File('assets/${sfx.assetPath}').existsSync(), isTrue,
            reason: 'Missing audio asset: assets/${sfx.assetPath}');
      }
    });

    test('CatEntity bond XP unlocks shelf mementos monotonically and roundtrips JSON', () {
      final base = CatEntity.fresh(id: 'cat-1', name: 'Mochi', coat: CatCoat.tabby);
      expect(base.bondProgress.level, 1);
      expect(base.mementos, isEmpty);

      final leveled = base.copyWith(bondXp: 85);
      expect(leveled.bondProgress.level, 3);
      expect(leveled.mementos, containsAll(<String>['bell', 'origami_fish']));

      final parsed = CatEntity.fromJson(leveled.toJson());
      expect(parsed.name, 'Mochi');
      expect(parsed.bondXp, 85);
      expect(parsed.mementos, containsAll(<String>['bell', 'origami_fish']));
    });

    test('HouseholdState multi-room layouts persist independently per room', () {
      final initial = HouseholdState.initial();
      final updated = initial.copyWith(
        houseName: 'Pana Villa',
        fishCoins: 77,
        activeRoomId: HouseRoomId.atticLoft,
        unlockedRooms: const [HouseRoomId.livingRoom, HouseRoomId.atticLoft],
        roomLayouts: {
          HouseRoomId.livingRoom: const RoomLayout(
            placedItems: [RoomItemId.food, RoomItemId.kotatsu],
            itemPositions: {RoomItemId.kotatsu: RoomPos(0.55, 0.70)},
          ),
          HouseRoomId.atticLoft: const RoomLayout(
            placedItems: [RoomItemId.vinylPlayer, RoomItemId.cloudBed],
            itemPositions: {RoomItemId.vinylPlayer: RoomPos(0.66, 0.66)},
          ),
        },
      );
      final parsed = HouseholdState.fromJson(updated.toJson());
      expect(parsed.houseName, 'Pana Villa');
      expect(parsed.fishCoins, 77);
      expect(parsed.activeRoomId, HouseRoomId.atticLoft);
      expect(parsed.layoutFor(HouseRoomId.livingRoom).placedItems, contains(RoomItemId.kotatsu));
      expect(parsed.layoutFor(HouseRoomId.atticLoft).placedItems, contains(RoomItemId.vinylPlayer));
    });
  });

  group('RoomFloor perspective grounding across all 5 house rooms', () {
    test('clamps arbitrary wall/ceiling points strictly into each room floor trapezoid', () {
      for (final room in kHouseRooms) {
        final floor = RoomFloor(room);
        final probes = <RoomPos>[
          const RoomPos(0.0, 0.0),
          const RoomPos(1.0, 0.0),
          const RoomPos(0.02, 0.55),
          const RoomPos(0.99, 0.99),
          const RoomPos(0.50, 0.20),
        ];
        for (final p in probes) {
          final clamped = floor.clampToFloor(p.x, p.y);
          expect(clamped.y, greaterThanOrEqualTo(room.floorTopY));
          expect(clamped.y, lessThanOrEqualTo(room.floorBottomY));
          final (minX, maxX) = floor.horizontalBoundsAt(clamped.y);
          expect(clamped.x, greaterThanOrEqualTo(minX - 1e-9));
          expect(clamped.x, lessThanOrEqualTo(maxX + 1e-9));
        }
      }
    });

    test('depthScaleForY scales monotonically larger from back wall to foreground', () {
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final backScale = floor.depthScaleForY(floor.spec.floorTopY);
      final midScale = floor.depthScaleForY(0.74);
      final frontScale = floor.depthScaleForY(floor.spec.floorBottomY);
      expect(midScale, greaterThan(backScale));
      expect(frontScale, greaterThan(midScale));
    });
  });

  group('CatRoomSimulation animations, treats, rub-to-pet & physics', () {
    test('resolvePose respects rub-to-pet slow-blink and cycles walk1/walk2', () {
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.5, 0.75), 0);
      cat.behavior = CatBehavior.walking;
      expect(cat.resolvePose(0.0, 0.0, isBeingRubbed: true), CatPose.blink);
      cat.animTime = 0.0;
      expect(cat.resolvePose(0.0, 0.0), CatPose.walk1);
      cat.animTime = 0.16;
      expect(cat.resolvePose(0.16, 0.0), CatPose.walk2);
    });

    test('cat sprints to dropped treat and emits treatEaten event', () {
      final sim = CatRoomSimulation(rng: math.Random(5));
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.30, 0.78), 0);
      final treats = [DroppedTreat(id: 99, x: 0.56, y: 0.78)];

      var ate = false;
      for (var i = 0; i < 120; i++) {
        final events = sim.step(
          dt: 0.03,
          cats: [cat],
          items: const [],
          floor: floor,
          treats: treats,
        );
        if (events.any((e) => e.kind == SimEventKind.treatEaten && e.treatId == 99)) {
          ate = true;
          break;
        }
      }
      expect(ate, isTrue);
    });

    test('cat walks to Sakura Bed and settles into napping with wiggle event', () {
      final sim = CatRoomSimulation(rng: math.Random(7));
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.25, 0.80), 0);
      const bed = PlacedItem(id: RoomItemId.bed, x: 0.55, y: 0.75);

      sim.commandCatToItem(cat, bed, floor, emote: '!');
      var sawWiggle = false;
      for (var i = 0; i < 160; i++) {
        final events = sim.step(dt: 0.03, cats: [cat], items: const [bed], floor: floor);
        if (events.any((e) => e.kind == SimEventKind.wiggleItem && e.itemId == RoomItemId.bed)) {
          sawWiggle = true;
        }
        if (cat.behavior == CatBehavior.napping) break;
      }
      expect(cat.behavior, CatBehavior.napping);
      expect(sawWiggle, isTrue);
    });

    test('rolling toy obeys friction & floor bounds and cat chases + bats it', () {
      final sim = CatRoomSimulation(rng: math.Random(19));
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.35, 0.78), 0);
      final toy = RollingToyState(x: 0.42, y: 0.78, vx: 0.55, vy: 0.15);

      var batted = false;
      for (var i = 0; i < 120; i++) {
        final events = sim.step(
          dt: 0.03,
          cats: [cat],
          items: const [PlacedItem(id: RoomItemId.toy, x: 0.42, y: 0.78)],
          floor: floor,
          rollingToy: toy,
        );
        final (minX, maxX) = floor.horizontalBoundsAt(toy.y);
        expect(toy.y, greaterThanOrEqualTo(floor.spec.floorTopY));
        expect(toy.y, lessThanOrEqualTo(floor.spec.floorBottomY));
        expect(toy.x, greaterThanOrEqualTo(minX));
        expect(toy.x, lessThanOrEqualTo(maxX));
        if (events.any((e) => e.kind == SimEventKind.ballBat)) {
          batted = true;
          break;
        }
      }
      expect(batted, isTrue);
    });
  });
}
