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
    test('every coat, 9:16 room, 31 items, 5 mementos, 11 guide sprites, anatomy plates & 12 WAVs exist on disk', () {
      for (final coat in CatCoat.values) {
        expect(File(coat.hd2dSheetAsset).existsSync(), isTrue,
            reason: 'Missing HD-2D cat sprite sheet: ${coat.hd2dSheetAsset}');
        final paths = coat.allSpriteAssets;
        expect(paths.length, 7);
        for (final p in paths) {
          expect(File(p).existsSync(), isTrue, reason: 'Missing cat sprite: $p');
        }
      }
      expect(File('assets/models/cat_anatomy.glb').existsSync(), isTrue,
          reason: 'Missing 3D anatomy model');
      for (final room in kHouseRooms) {
        expect(File(room.modelAsset).existsSync(), isTrue,
            reason: 'Missing 3D room model: ${room.modelAsset}');
        expect(File(room.bgAsset).existsSync(), isTrue, reason: 'Missing room bg: ${room.bgAsset}');
        if (room.nightBgAsset != null) {
          expect(File(room.nightBgAsset!).existsSync(), isTrue,
              reason: 'Missing night room bg: ${room.nightBgAsset}');
        }
      }
      expect(kRoomItems.length, greaterThanOrEqualTo(31));
      for (final item in kRoomItems) {
        expect(File(item.modelAsset).existsSync(), isTrue,
            reason: 'Missing 3D item model: ${item.modelAsset}');
        expect(File(item.spriteAsset).existsSync(), isTrue,
            reason: 'Missing item sprite: ${item.spriteAsset}');
      }
      expect(File('assets/models/items/litter_pee_clump.glb').existsSync(), isTrue);
      expect(File('assets/models/items/litter_poop.glb').existsSync(), isTrue);
      expect(File('assets/models/items/treat_fish.glb').existsSync(), isTrue);
      for (final m in kMementos) {
        expect(File(m.modelAsset).existsSync(), isTrue,
            reason: 'Missing 3D memento model: ${m.modelAsset}');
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
      expect(File('assets/anatomy/cat-body-inside.webp').existsSync(), isTrue);
      expect(File('assets/anatomy/cat-body-outside.webp').existsSync(), isTrue);
      for (final sfx in PanaSfx.values) {
        expect(File('assets/${sfx.assetPath}').existsSync(), isTrue,
            reason: 'Missing audio asset: assets/${sfx.assetPath}');
      }
      expect(kOrganSystems.length, 9);
    });

    test('CatEntity bond XP, physiology & litter waste roundtrip cleanly through JSON', () {
      final base = CatEntity.fresh(id: 'cat-1', name: 'Mochi', coat: CatCoat.tabby);
      expect(base.bondProgress.level, 1);
      expect(base.mementos, isEmpty);

      final leveled = base.copyWith(
        bondXp: 85,
        stomachFill: 88,
        bladderFill: 76,
        poopNeed: 64,
      );
      expect(leveled.bondProgress.level, 3);
      expect(leveled.mementos, containsAll(<String>['bell', 'origami_fish']));

      final parsed = CatEntity.fromJson(leveled.toJson());
      expect(parsed.name, 'Mochi');
      expect(parsed.bondXp, 85);
      expect(parsed.stomachFill, 88);
      expect(parsed.bladderFill, 76);
      expect(parsed.poopNeed, 64);
      expect(parsed.mementos, containsAll(<String>['bell', 'origami_fish']));
    });

    test('HouseholdState multi-room layouts & litter wastes persist independently per room', () {
      final initial = HouseholdState.initial();
      final updated = initial.copyWith(
        houseName: 'Pana Villa',
        fishCoins: 77,
        activeRoomId: HouseRoomId.atticLoft,
        unlockedRooms: const [HouseRoomId.livingRoom, HouseRoomId.atticLoft],
        roomLayouts: {
          HouseRoomId.livingRoom: const RoomLayout(
            placedItems: [RoomItemId.food, RoomItemId.kotatsu, RoomItemId.litter],
            itemPositions: {RoomItemId.kotatsu: RoomPos(0.55, 0.70)},
          ),
          HouseRoomId.atticLoft: const RoomLayout(
            placedItems: [RoomItemId.vinylPlayer, RoomItemId.cloudBed],
            itemPositions: {RoomItemId.vinylPlayer: RoomPos(0.66, 0.66)},
          ),
        },
        litterWastes: const [
          LitterWaste(
            id: 'w1',
            roomId: HouseRoomId.livingRoom,
            kind: LitterWasteKind.pee,
            localX: 0.08,
            localZ: -0.04,
            createdAtMs: 1000,
          ),
          LitterWaste(
            id: 'w2',
            roomId: HouseRoomId.livingRoom,
            kind: LitterWasteKind.poop,
            localX: -0.09,
            localZ: 0.05,
            createdAtMs: 2000,
          ),
        ],
      );
      final parsed = HouseholdState.fromJson(updated.toJson());
      expect(parsed.houseName, 'Pana Villa');
      expect(parsed.fishCoins, 77);
      expect(parsed.activeRoomId, HouseRoomId.atticLoft);
      expect(parsed.layoutFor(HouseRoomId.livingRoom).placedItems, contains(RoomItemId.kotatsu));
      expect(parsed.layoutFor(HouseRoomId.atticLoft).placedItems, contains(RoomItemId.vinylPlayer));
      expect(parsed.litterWastesInRoom(HouseRoomId.livingRoom).length, 2);
      expect(parsed.litterWastesInRoom(HouseRoomId.atticLoft), isEmpty);
    });
  });

  group('RoomFloor 3D world projection & clamping across all 5 house rooms', () {
    test('clamps arbitrary points strictly inside floor and roundtrips toWorldXZ <-> fromWorldXZ', () {
      for (final room in kHouseRooms) {
        final floor = RoomFloor(room);
        final probes = <RoomPos>[
          const RoomPos(0.0, 0.0),
          const RoomPos(1.0, 0.0),
          const RoomPos(0.02, 0.55),
          const RoomPos(0.99, 0.99),
          const RoomPos(0.50, 0.72),
        ];
        for (final p in probes) {
          final clamped = floor.clampToFloor(p.x, p.y);
          expect(clamped.y, greaterThanOrEqualTo(room.floorTopY));
          expect(clamped.y, lessThanOrEqualTo(room.floorBottomY));
          final (minX, maxX) = floor.horizontalBoundsAt(clamped.y);
          expect(clamped.x, greaterThanOrEqualTo(minX - 1e-9));
          expect(clamped.x, lessThanOrEqualTo(maxX + 1e-9));

          final (wx, wz) = floor.toWorldXZ(clamped.x, clamped.y);
          expect(wx.abs(), lessThanOrEqualTo(RoomFloor.worldHalfWidth + 1e-6));
          expect(wz.abs(), lessThanOrEqualTo(RoomFloor.worldHalfDepth + 1e-6));
          final back = floor.fromWorldXZ(wx, wz);
          expect(back.x, closeTo(clamped.x, 1e-5));
          expect(back.y, closeTo(clamped.y, 1e-5));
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

  group('CatRoomSimulation 3D solid collisions, physics & animated poop/pee loop', () {
    test('resolveAnimClip maps all living states cleanly', () {
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.5, 0.75), 0);
      cat.behavior = CatBehavior.walking;
      expect(cat.resolveAnimClip(), CatAnimClip.walk);
      cat.behavior = CatBehavior.zoomies;
      expect(cat.resolveAnimClip(), CatAnimClip.run);
      cat.behavior = CatBehavior.napping;
      expect(cat.resolveAnimClip(), CatAnimClip.sleep);
      cat.behavior = CatBehavior.litterDig;
      expect(cat.resolveAnimClip(), CatAnimClip.dig);
      cat.behavior = CatBehavior.litterPee;
      expect(cat.resolveAnimClip(), CatAnimClip.pee);
      cat.behavior = CatBehavior.litterPoop;
      expect(cat.resolveAnimClip(), CatAnimClip.poop);
      cat.behavior = CatBehavior.litterBury;
      expect(cat.resolveAnimClip(), CatAnimClip.bury);
      cat.behavior = CatBehavior.stretching;
      expect(cat.resolveAnimClip(), CatAnimClip.stretch);
    });

    test('solid collision avoidance keeps walking cat outside Kotatsu solid radius', () {
      final sim = CatRoomSimulation(rng: math.Random(11));
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final kotatsuPos = floor.fromWorldXZ(0.0, 0.0);
      final kotatsu = PlacedItem(id: RoomItemId.kotatsu, x: kotatsuPos.x, y: kotatsuPos.y);
      final startPos = floor.fromWorldXZ(-1.3, 0.0);
      final endPos = floor.fromWorldXZ(1.3, 0.0);
      final cat = SimCat.initial('cat-mochi', startPos, 0);

      sim.commandCatToPoint(cat, endPos, floor);
      final minClearance = kRoomItemMap[RoomItemId.kotatsu]!.collisionRadius +
          CatRoomSimulation.kCatRadiusM -
          0.03;

      for (var i = 0; i < 160; i++) {
        sim.step(dt: 0.03, cats: [cat], items: [kotatsu], floor: floor);
        final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
        final dist = math.sqrt(cx * cx + cz * cz);
        expect(dist, greaterThanOrEqualTo(minClearance),
            reason: 'Cat clipped inside Kotatsu collider at step $i (dist=$dist)');
      }
    });

    test('full animated litter visit runs Dig -> Pee/Poop -> Bury and spawns waste', () {
      for (final kind in LitterWasteKind.values) {
        final sim = CatRoomSimulation(rng: math.Random(23));
        final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
        final cat = SimCat.initial('cat-mochi', const RoomPos(0.32, 0.78), 0);
        const litter = PlacedItem(id: RoomItemId.litter, x: 0.75, y: 0.68);

        sim.commandCatToLitter(cat, litter, floor, kind: kind);

        var sawDig = false;
        var sawAct = false;
        var sawWaste = false;
        var sawBury = false;

        for (var i = 0; i < 420; i++) {
          final events = sim.step(
            dt: 0.03,
            cats: [cat],
            items: const [litter],
            floor: floor,
          );
          if (cat.behavior == CatBehavior.litterDig) sawDig = true;
          if (kind == LitterWasteKind.pee && cat.behavior == CatBehavior.litterPee) {
            sawAct = true;
          }
          if (kind == LitterWasteKind.poop && cat.behavior == CatBehavior.litterPoop) {
            sawAct = true;
          }
          if (cat.behavior == CatBehavior.litterBury) sawBury = true;
          if (events.any((e) => e.kind == SimEventKind.litterWasteCreated && e.wasteKind == kind)) {
            sawWaste = true;
          }
          if (sawBury && cat.behavior == CatBehavior.walking) break;
        }

        expect(sawDig, isTrue, reason: 'Expected Dig phase for $kind');
        expect(sawAct, isTrue, reason: 'Expected $kind posture phase');
        expect(sawWaste, isTrue, reason: 'Expected litterWasteCreated event for $kind');
        expect(sawBury, isTrue, reason: 'Expected Bury phase for $kind');
      }
    });

    test('cat sprints to dropped treat and emits treatEaten event', () {
      final sim = CatRoomSimulation(rng: math.Random(5));
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.30, 0.78), 0);
      final treats = [DroppedTreat(id: 99, x: 0.56, y: 0.78)];

      var ate = false;
      for (var i = 0; i < 160; i++) {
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
      for (var i = 0; i < 200; i++) {
        final events = sim.step(dt: 0.03, cats: [cat], items: const [bed], floor: floor);
        if (events.any((e) => e.kind == SimEventKind.wiggleItem && e.itemId == RoomItemId.bed)) {
          sawWiggle = true;
        }
        if (cat.behavior == CatBehavior.napping) break;
      }
      expect(cat.behavior, CatBehavior.napping);
      expect(sawWiggle, isTrue);
    });

    test('3D rolling toy obeys bounce physics, floor bounds & cat chases + bats it', () {
      final sim = CatRoomSimulation(rng: math.Random(19));
      final floor = RoomFloor(getHouseRoomSpec(HouseRoomId.livingRoom));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.35, 0.78), 0);
      final toy = RollingToyState(x: 0.44, y: 0.78, vx: 0.55, vy: 0.15, verticalVel: 2.4);

      var batted = false;
      for (var i = 0; i < 160; i++) {
        final events = sim.step(
          dt: 0.03,
          cats: [cat],
          items: const [PlacedItem(id: RoomItemId.toy, x: 0.44, y: 0.78)],
          floor: floor,
          rollingToy: toy,
        );
        final (minX, maxX) = floor.horizontalBoundsAt(toy.y);
        expect(toy.y, greaterThanOrEqualTo(floor.spec.floorTopY));
        expect(toy.y, lessThanOrEqualTo(floor.spec.floorBottomY));
        expect(toy.x, greaterThanOrEqualTo(minX));
        expect(toy.x, lessThanOrEqualTo(maxX));
        expect(toy.worldY, greaterThanOrEqualTo(0.0));
        if (events.any((e) => e.kind == SimEventKind.ballBat)) {
          batted = true;
          break;
        }
      }
      expect(batted, isTrue);
    });
  });
}
