import 'dart:io';
import 'dart:math' as math;

import 'package:feline_atlas/domain/models/cat_entity.dart';
import 'package:feline_atlas/domain/models/household_state.dart';
import 'package:feline_atlas/domain/models/room_item.dart';
import 'package:feline_atlas/domain/simulation/cat_simulation.dart';
import 'package:feline_atlas/domain/simulation/room_floor.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('Asset integrity & domain models', () {
    test('every built-in cat coat has 7 unique sprite WebPs on disk', () {
      for (final coat in CatCoat.values) {
        final paths = coat.allSpriteAssets;
        expect(paths.length, 7);
        expect(paths.toSet().length, 7);
        for (final assetPath in paths) {
          expect(
            File(assetPath).existsSync(),
            isTrue,
            reason: 'Missing cat sprite asset: $assetPath',
          );
        }
      }
    });

    test('every room theme and interactive item sprite exists on disk', () {
      for (final theme in kRoomThemes) {
        expect(
          File(theme.bgAsset).existsSync(),
          isTrue,
          reason: 'Missing room background: ${theme.bgAsset}',
        );
      }
      for (final item in kRoomItems) {
        expect(
          File(item.spriteAsset).existsSync(),
          isTrue,
          reason: 'Missing item sprite: ${item.spriteAsset}',
        );
      }
    });

    test('CatEntity bond XP unlocks mementos monotonically and roundtrips JSON', () {
      final base = CatEntity.fresh(id: 'cat-1', name: 'Mochi', coat: CatCoat.tabby);
      expect(base.bondProgress.level, 1);
      expect(base.mementos, isEmpty);

      final leveled = base.copyWith(bondXp: 85);
      expect(leveled.bondProgress.level, 3);
      expect(leveled.mementos, containsAll(<String>['bell', 'origami_fish']));

      final parsed = CatEntity.fromJson(leveled.toJson());
      expect(parsed.name, 'Mochi');
      expect(parsed.coat, CatCoat.tabby);
      expect(parsed.bondXp, 85);
      expect(parsed.mementos, containsAll(<String>['bell', 'origami_fish']));
    });

    test('HouseholdState JSON roundtrip preserves coins, cats, and custom positions', () {
      final initial = HouseholdState.initial();
      final updated = initial.copyWith(
        fishCoins: 42,
        roomTheme: RoomThemeId.rainyTokyo,
        unlockedThemes: const [RoomThemeId.kyoto, RoomThemeId.loft, RoomThemeId.rainyTokyo],
        itemPositions: const {RoomItemId.food: RoomPos(0.75, 0.80)},
      );
      final parsed = HouseholdState.fromJson(updated.toJson());
      expect(parsed.fishCoins, 42);
      expect(parsed.roomTheme, RoomThemeId.rainyTokyo);
      expect(parsed.itemPos(RoomItemId.food).x, closeTo(0.75, 0.0001));
    });
  });

  group('RoomFloor perspective grounding', () {
    test('clamps arbitrary wall/ceiling points strictly into each room floor trapezoid', () {
      for (final theme in kRoomThemes) {
        final floor = RoomFloor(theme);
        final probes = <RoomPos>[
          const RoomPos(0.0, 0.0),
          const RoomPos(1.0, 0.0),
          const RoomPos(0.02, 0.55),
          const RoomPos(0.99, 0.99),
          const RoomPos(0.50, 0.20),
        ];
        for (final p in probes) {
          final clamped = floor.clampToFloor(p.x, p.y);
          expect(clamped.y, greaterThanOrEqualTo(theme.floorTopY));
          expect(clamped.y, lessThanOrEqualTo(theme.floorBottomY));
          final (minX, maxX) = floor.horizontalBoundsAt(clamped.y);
          expect(clamped.x, greaterThanOrEqualTo(minX - 1e-9));
          expect(clamped.x, lessThanOrEqualTo(maxX + 1e-9));
        }
      }
    });

    test('depthScaleForY scales monotonically larger from back wall to foreground', () {
      final floor = RoomFloor(getRoomThemeSpec(RoomThemeId.kyoto));
      final backScale = floor.depthScaleForY(floor.spec.floorTopY);
      final midScale = floor.depthScaleForY(0.72);
      final frontScale = floor.depthScaleForY(floor.spec.floorBottomY);
      expect(backScale, closeTo(0.75, 0.001));
      expect(frontScale, closeTo(1.10, 0.001));
      expect(midScale, greaterThan(backScale));
      expect(frontScale, greaterThan(midScale));
    });
  });

  group('CatRoomSimulation animations & physics', () {
    test('resolvePose cycles walk1/walk2 while walking and uses sleep/eat/pounce/blink', () {
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.5, 0.72), 0);

      cat.behavior = CatBehavior.walking;
      cat.animTime = 0.0;
      expect(cat.resolvePose(0.0, 0.0), CatPose.walk1);
      cat.animTime = 0.16;
      expect(cat.resolvePose(0.16, 0.0), CatPose.walk2);

      cat.behavior = CatBehavior.napping;
      expect(cat.resolvePose(1.0, 0.0), CatPose.sleep);

      cat.behavior = CatBehavior.eating;
      cat.animTime = 0.0;
      expect(cat.resolvePose(1.0, 0.0), CatPose.eat);

      cat.behavior = CatBehavior.playing;
      cat.animTime = 0.0;
      expect(cat.resolvePose(1.0, 0.0), CatPose.pounce);

      cat.behavior = CatBehavior.idle;
      expect(cat.resolvePose(1.0, 2.0), CatPose.blink);
    });

    test('cat walks to newly placed Sakura Bed and settles into napping with wiggle event', () {
      final sim = CatRoomSimulation(rng: math.Random(7));
      final floor = RoomFloor(getRoomThemeSpec(RoomThemeId.kyoto));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.25, 0.80), 0);
      const bed = PlacedItem(id: RoomItemId.bed, x: 0.55, y: 0.74);

      sim.commandCatToItem(cat, bed, floor, emote: '!');
      expect(cat.behavior, CatBehavior.walking);

      var sawWiggle = false;
      for (var i = 0; i < 160; i++) {
        final events = sim.step(
          dt: 0.03,
          cats: [cat],
          items: const [bed],
          floor: floor,
        );
        if (events.any((e) => e.kind == SimEventKind.wiggleItem && e.itemId == RoomItemId.bed)) {
          sawWiggle = true;
        }
        if (cat.behavior == CatBehavior.napping) break;
      }

      expect(cat.behavior, CatBehavior.napping);
      expect(sawWiggle, isTrue);
      expect(cat.resolvePose(2.0, 0.0), CatPose.sleep);
    });

    test('cat jumps onto Cedar Cat Tree with parabolic jump arc and perches', () {
      final sim = CatRoomSimulation(rng: math.Random(11));
      final floor = RoomFloor(getRoomThemeSpec(RoomThemeId.kyoto));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.45, 0.78), 0);
      const tree = PlacedItem(id: RoomItemId.cattree, x: 0.45, y: 0.58);

      sim.commandCatToItem(cat, tree, floor);
      var peakJump = 0.0;
      for (var i = 0; i < 140; i++) {
        sim.step(dt: 0.03, cats: [cat], items: const [tree], floor: floor);
        peakJump = math.max(peakJump, cat.jumpHeight);
        if (cat.behavior == CatBehavior.perched) break;
      }

      expect(peakJump, greaterThan(0.05));
      expect(cat.behavior, CatBehavior.perched);
    });

    test('cat sprints after live laser dot and emits laserCatch on arrival', () {
      final sim = CatRoomSimulation(rng: math.Random(3));
      final floor = RoomFloor(getRoomThemeSpec(RoomThemeId.kyoto));
      final cat = SimCat.initial('cat-mochi', const RoomPos(0.30, 0.75), 0);
      const laser = RoomPos(0.60, 0.75);

      var caught = false;
      for (var i = 0; i < 120; i++) {
        final events = sim.step(
          dt: 0.03,
          cats: [cat],
          items: const [],
          floor: floor,
          laserPos: laser,
        );
        if (events.any((e) => e.kind == SimEventKind.laserCatch)) {
          caught = true;
          break;
        }
      }

      expect(cat.behavior, CatBehavior.chasingLaser);
      expect(caught, isTrue);
    });

    test('rolling toy obeys friction & wall bounds and cat chases + bats it', () {
      final sim = CatRoomSimulation(rng: math.Random(19));
      final floor = RoomFloor(getRoomThemeSpec(RoomThemeId.kyoto));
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

      expect(toy.rotation.abs(), greaterThan(0.1));
      expect(batted, isTrue);
    });
  });
}
