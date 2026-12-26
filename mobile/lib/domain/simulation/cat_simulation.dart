import 'dart:math' as math;

import '../models/cat_entity.dart';
import '../models/household_state.dart';
import '../models/room_item.dart';
import 'room_floor.dart';

enum CatBehavior {
  idle,
  walking,
  eating,
  drinking,
  playing,
  scratching,
  stretching,
  napping,
  perched,
  sniffing,
  litter,
  litterDig,
  litterPee,
  litterPoop,
  litterBury,
  grooming,
  zoomies,
  chasingLaser,
  chasingBall,
  chasingTreat,
  socialBoop,
}

class PlacedItem {
  const PlacedItem({required this.id, required this.x, required this.y});

  final RoomItemId id;
  final double x;
  final double y;
}

/// Real 3D rigid-body rolling & bouncing state for the Taiyaki / Yarn toy.
/// Operates in synchronized normalized `(x, y)` + 3D height `worldY` / velocities.
class RollingToyState {
  RollingToyState({
    required this.x,
    required this.y,
    this.vx = 0.0,
    this.vy = 0.0,
    this.worldY = 0.0,
    this.verticalVel = 0.0,
    this.rotation = 0.0,
    this.rollX = 0.0,
    this.rollZ = 0.0,
  });

  double x;
  double y;
  double vx;
  double vy;
  double worldY;
  double verticalVel;
  double rotation;
  double rollX;
  double rollZ;

  bool get isMoving =>
      math.sqrt(vx * vx + vy * vy) > 0.035 || worldY > 0.004 || verticalVel.abs() > 0.05;
}

/// Tactile dropped treat morsel on the 3D room floor that cats sprint to munch.
class DroppedTreat {
  DroppedTreat({
    required this.id,
    required this.x,
    required this.y,
    this.bounce = 0.45,
    this.verticalVel = 0.0,
  });

  final int id;
  final double x;
  final double y;
  double bounce;
  double verticalVel;
}

class SimCat {
  SimCat({
    required this.id,
    required this.x,
    required this.y,
    required this.facingRight,
    this.yawRad = 0.0,
    this.worldY = 0.0,
    this.behavior = CatBehavior.idle,
    required this.targetX,
    required this.targetY,
    this.targetItemId,
    this.pendingBehavior,
    this.pendingWasteKind = LitterWasteKind.pee,
    this.timer = 0.9,
    this.animTime = 0.0,
    this.jumpHeight = 0.0,
    this.speed = 0.23,
    this.actualSpeedMps = 0.0,
    this.particleCooldown = 0.5,
    this.emoteText,
    this.emoteTimer = 0.0,
  });

  factory SimCat.initial(String id, RoomPos pos, int index) {
    return SimCat(
      id: id,
      x: pos.x,
      y: pos.y,
      facingRight: index.isEven,
      yawRad: index.isEven ? 0.35 : -0.35,
      targetX: pos.x,
      targetY: pos.y,
      timer: 0.7 + index * 0.55,
      animTime: index * 0.8,
    );
  }

  final String id;
  double x;
  double y;
  bool facingRight;

  /// Smooth continuous 3D heading in radians (glTF space: `0` = facing `+Z` camera,
  /// `+pi/2` = facing `+X` right, `-pi/2` = facing `-X` left, `pi` = facing `-Z` back wall).
  double yawRad;

  /// Current 3D vertical elevation in meters (floor `0.0`, litter bed `0.045`, cat tree `1.15`, jump arc).
  double worldY;

  CatBehavior behavior;
  double targetX;
  double targetY;
  RoomItemId? targetItemId;
  CatBehavior? pendingBehavior;
  LitterWasteKind pendingWasteKind;
  double timer;
  double animTime;
  double jumpHeight;
  double speed;
  double actualSpeedMps;
  double particleCooldown;
  String? emoteText;
  double emoteTimer;

  /// Live estimated feline heart rate (BPM) synced to current activity for 3D X-Ray view.
  int get liveHeartRateBpm {
    return switch (behavior) {
      CatBehavior.napping => 142,
      CatBehavior.idle || CatBehavior.grooming || CatBehavior.perched => 154,
      CatBehavior.eating || CatBehavior.drinking || CatBehavior.sniffing => 162,
      CatBehavior.litter ||
      CatBehavior.litterDig ||
      CatBehavior.litterPee ||
      CatBehavior.litterPoop ||
      CatBehavior.litterBury => 165,
      CatBehavior.walking || CatBehavior.stretching || CatBehavior.socialBoop => 168,
      CatBehavior.playing || CatBehavior.scratching => 176,
      CatBehavior.zoomies ||
      CatBehavior.chasingLaser ||
      CatBehavior.chasingBall ||
      CatBehavior.chasingTreat => 186,
    };
  }

  /// Live estimated respiratory rate (breaths/min) synced to activity for 3D X-Ray view.
  int get liveBreathRateRpm {
    return switch (behavior) {
      CatBehavior.napping => 22,
      CatBehavior.idle || CatBehavior.perched || CatBehavior.grooming => 26,
      CatBehavior.zoomies ||
      CatBehavior.chasingLaser ||
      CatBehavior.chasingBall ||
      CatBehavior.chasingTreat => 34,
      _ => 28,
    };
  }

  /// Exact 3D skeletal glTF animation clip to play for this cat's live behavior.
  CatAnimClip resolveAnimClip({bool isBeingRubbed = false}) {
    if (isBeingRubbed) return CatAnimClip.sit;
    return switch (behavior) {
      CatBehavior.walking => CatAnimClip.walk,
      CatBehavior.zoomies ||
      CatBehavior.chasingLaser ||
      CatBehavior.chasingBall ||
      CatBehavior.chasingTreat => CatAnimClip.run,
      CatBehavior.napping => CatAnimClip.sleep,
      CatBehavior.eating => CatAnimClip.eat,
      CatBehavior.drinking => CatAnimClip.drink,
      CatBehavior.playing => CatAnimClip.play,
      CatBehavior.scratching => CatAnimClip.scratch,
      CatBehavior.stretching => CatAnimClip.stretch,
      CatBehavior.litterDig => CatAnimClip.dig,
      CatBehavior.litterPee => CatAnimClip.pee,
      CatBehavior.litterPoop => CatAnimClip.poop,
      CatBehavior.litterBury => CatAnimClip.bury,
      CatBehavior.litter => CatAnimClip.dig,
      CatBehavior.perched || CatBehavior.grooming || CatBehavior.socialBoop => CatAnimClip.sit,
      CatBehavior.sniffing || CatBehavior.idle => CatAnimClip.idle,
    };
  }

  String get statusLabel {
    return switch (behavior) {
      CatBehavior.eating => 'Munching tasty food',
      CatBehavior.drinking => 'Sipping fresh water',
      CatBehavior.playing => switch (targetItemId) {
          RoomItemId.tunnel => 'Peekaboo in tunnel!',
          RoomItemId.bellStand => 'Chiming brass bell',
          RoomItemId.yarnBasket => 'Unraveling yarn!',
          _ => 'Batting toy!',
        },
      CatBehavior.scratching => 'Stretching & scratching',
      CatBehavior.stretching => 'Big cozy stretch~',
      CatBehavior.napping => switch (targetItemId) {
          RoomItemId.box => 'Box nap~',
          RoomItemId.kotatsu => 'Toasty kotatsu nap',
          RoomItemId.bed => 'Curled in sakura bed',
          RoomItemId.wickerBed => 'Wicker basket nap',
          RoomItemId.cloudBed => 'Cloud pillow nap',
          RoomItemId.zabuton => 'Zabuton sunbeam nap',
          RoomItemId.hibachi => 'Warming by hibachi',
          _ => 'Sunbeam nap',
        },
      CatBehavior.perched => 'Surveying from cat tree',
      CatBehavior.sniffing => switch (targetItemId) {
          RoomItemId.vinylPlayer => 'Vibing to lo-fi ♪',
          RoomItemId.catnipPot => 'Sniffing fresh catnip!',
          RoomItemId.bonsai => 'Watching sakura petals',
          RoomItemId.groomBasket => 'Brushy spa mood',
          _ => 'Exploring room',
        },
      CatBehavior.litter || CatBehavior.litterDig => 'Digging in litter box',
      CatBehavior.litterPee => 'Peeing in litter box',
      CatBehavior.litterPoop => 'Pooping in litter box',
      CatBehavior.litterBury => 'Burying litter tidily',
      CatBehavior.grooming => 'Grooming paws',
      CatBehavior.zoomies => 'ZOOMIES!!',
      CatBehavior.chasingLaser => 'Chasing laser dot!',
      CatBehavior.chasingBall => 'Chasing rolling toy!',
      CatBehavior.chasingTreat => 'Sprinting for treats!',
      CatBehavior.socialBoop => 'Nose boop! ♥',
      CatBehavior.walking => targetItemId != null
          ? 'Heading to ${kRoomItemMap[targetItemId]?.shortLabel ?? 'item'}'
          : 'Strolling around',
      CatBehavior.idle => 'Relaxing',
    };
  }

  CatPose resolvePose(double nowSec, double petBlinkUntilSec, {bool isBeingRubbed = false}) {
    if (isBeingRubbed) return CatPose.blink;
    if (behavior == CatBehavior.napping) return CatPose.sleep;

    if (behavior == CatBehavior.walking ||
        behavior == CatBehavior.zoomies ||
        behavior == CatBehavior.chasingLaser ||
        behavior == CatBehavior.chasingBall ||
        behavior == CatBehavior.chasingTreat) {
      final fps = (behavior == CatBehavior.zoomies ||
              behavior == CatBehavior.chasingLaser ||
              behavior == CatBehavior.chasingBall ||
              behavior == CatBehavior.chasingTreat)
          ? 10.0
          : 7.2;
      return (animTime * fps).floor().isEven ? CatPose.walk1 : CatPose.walk2;
    }

    if (behavior == CatBehavior.eating || behavior == CatBehavior.drinking) {
      return (animTime * 3.8).floor().isEven ? CatPose.eat : CatPose.walk1;
    }

    if (behavior == CatBehavior.playing ||
        behavior == CatBehavior.scratching ||
        behavior == CatBehavior.litterDig ||
        behavior == CatBehavior.litterBury) {
      return (animTime * 5.4).floor().isEven ? CatPose.pounce : CatPose.walk1;
    }

    if (nowSec < petBlinkUntilSec || behavior == CatBehavior.socialBoop) {
      return CatPose.blink;
    }

    final phaseOffset = (id.codeUnits.isEmpty ? 0 : id.codeUnits.last % 5) * 0.7;
    final blinkCycle = (animTime + phaseOffset) % 3.5;
    if (blinkCycle > 3.28) return CatPose.blink;

    return CatPose.sit;
  }
}

enum SimEventKind {
  particle,
  pawDust,
  wiggleItem,
  laserCatch,
  ballBat,
  treatEaten,
  socialBoop,
  litterDig,
  litterWasteCreated,
}

class SimEvent {
  const SimEvent({
    required this.kind,
    required this.catId,
    required this.x,
    required this.y,
    this.text,
    this.itemId,
    this.treatId,
    this.wasteKind,
    this.wasteLocalX = 0.0,
    this.wasteLocalZ = 0.0,
  });

  final SimEventKind kind;
  final String catId;
  final double x;
  final double y;
  final String? text;
  final RoomItemId? itemId;
  final int? treatId;
  final LitterWasteKind? wasteKind;
  final double wasteLocalX;
  final double wasteLocalZ;
}

CatBehavior behaviorForItem(RoomItemId itemId) {
  final meta = kRoomItemMap[itemId]!;
  return switch (meta.interaction) {
    ItemInteraction.eat => CatBehavior.eating,
    ItemInteraction.drink => CatBehavior.drinking,
    ItemInteraction.play => CatBehavior.playing,
    ItemInteraction.scratch => CatBehavior.scratching,
    ItemInteraction.nap => CatBehavior.napping,
    ItemInteraction.perch => CatBehavior.perched,
    ItemInteraction.litter => CatBehavior.litterDig,
    ItemInteraction.sniff => CatBehavior.sniffing,
  };
}

/// Core pure-Dart 60/120fps 3D room physics & living cat simulation engine.
///
/// Features:
/// - True 3D world-space solid collision avoidance around furniture (zero clipping!).
/// - Cat-to-cat separation so multi-cat rooms stay clean and organic.
/// - 3D rolling & bouncing toy physics with gravity, floor restitution, wall & furniture bounce.
/// - Full 3-phase animated litter box loop (`Dig` → `Pee` / `Poop` → `Bury`) synced with physiology.
class CatRoomSimulation {
  CatRoomSimulation({math.Random? rng}) : _rng = rng ?? math.Random();

  final math.Random _rng;

  static const double kCatRadiusM = 0.23;
  static const double kToyRadiusM = 0.14;

  double _randRange(double min, double max) => min + _rng.nextDouble() * (max - min);

  double _turnToward(double currentYaw, double targetYaw, double maxDelta) {
    var diff = (targetYaw - currentYaw) % (math.pi * 2);
    if (diff > math.pi) diff -= math.pi * 2;
    if (diff < -math.pi) diff += math.pi * 2;
    if (diff.abs() <= maxDelta) return targetYaw;
    return currentYaw + diff.sign * maxDelta;
  }

  /// Computes a clean, collision-free interaction destination for [item] in normalized space.
  RoomPos _destinationForItem(PlacedItem item, SimCat cat, RoomFloor floor) {
    final meta = kRoomItemMap[item.id]!;
    final (ix, iz) = floor.toWorldXZ(item.x, item.y);

    if (meta.catEntersCenter) {
      // Beds, boxes, rugs, litter box, cat tree perch: cat walks cleanly to center.
      return floor.fromWorldXZ(ix, iz);
    }

    // Solid items (bowls, fountain, kotatsu, bookshelf, scratcher, lanterns):
    // stand neatly OUTSIDE the solid radius on the side closest to the cat!
    final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
    var dx = cx - ix;
    var dz = cz - iz;
    var len = math.sqrt(dx * dx + dz * dz);
    if (len < 0.05) {
      dx = ix > 0 ? -1.0 : 1.0;
      dz = 0.35;
      len = math.sqrt(dx * dx + dz * dz);
    }
    final standDist = meta.collisionRadius + kCatRadiusM + 0.06;
    final destX = ix + (dx / len) * standDist;
    final destZ = iz + (dz / len) * standDist;
    final (clampedX, clampedZ) = floor.clampWorldXZ(destX, destZ, margin: 0.12);
    return floor.fromWorldXZ(clampedX, clampedZ);
  }

  void commandCatToItem(
    SimCat cat,
    PlacedItem item,
    RoomFloor floor, {
    String emote = '!',
    LitterWasteKind? litterKind,
  }) {
    final dest = _destinationForItem(item, cat, floor);
    final arrivedBehavior = behaviorForItem(item.id);
    cat
      ..behavior = CatBehavior.walking
      ..targetX = dest.x
      ..targetY = dest.y
      ..targetItemId = item.id
      ..pendingBehavior = arrivedBehavior
      ..pendingWasteKind = litterKind ?? (_rng.nextBool() ? LitterWasteKind.pee : LitterWasteKind.poop)
      ..speed = 0.27
      ..facingRight = dest.x >= cat.x
      ..emoteText = emote.isEmpty ? null : emote
      ..emoteTimer = emote.isEmpty ? 0.0 : 1.5;
  }

  /// Sends [cat] directly into the litter box for a full animated Dig → Pee/Poop → Bury visit!
  void commandCatToLitter(
    SimCat cat,
    PlacedItem litterItem,
    RoomFloor floor, {
    required LitterWasteKind kind,
  }) {
    commandCatToItem(
      cat,
      litterItem,
      floor,
      emote: kind == LitterWasteKind.pee ? '💧' : '✨',
      litterKind: kind,
    );
    cat.speed = 0.30;
  }

  void commandCatToPoint(SimCat cat, RoomPos point, RoomFloor floor) {
    final dest = floor.clampToFloor(point.x, point.y);
    cat
      ..behavior = CatBehavior.walking
      ..targetX = dest.x
      ..targetY = dest.y
      ..targetItemId = null
      ..pendingBehavior = CatBehavior.idle
      ..speed = 0.25
      ..facingRight = dest.x >= cat.x
      ..emoteText = '?'
      ..emoteTimer = 1.1;
  }

  /// Moves [cat] smoothly toward `(goalWx, goalWz)` in 3D world meters while
  /// steering AROUND solid furniture obstacles so it never clips through items.
  void _moveCatWithAvoidance({
    required SimCat cat,
    required double goalWx,
    required double goalWz,
    required double maxStepM,
    required double dt,
    required List<PlacedItem> items,
    required RoomFloor floor,
    required bool allowEnterTarget,
  }) {
    final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
    final toGoalX = goalWx - cx;
    final toGoalZ = goalWz - cz;
    final goalDist = math.sqrt(toGoalX * toGoalX + toGoalZ * toGoalZ);
    if (goalDist < 1e-4) {
      cat.actualSpeedMps = 0.0;
      return;
    }

    var dirX = toGoalX / goalDist;
    var dirZ = toGoalZ / goalDist;

    // Tangential obstacle steering around solid furniture
    var steerX = 0.0;
    var steerZ = 0.0;
    for (final it in items) {
      if (allowEnterTarget && it.id == cat.targetItemId) continue;
      if (it.id == RoomItemId.toy) continue; // Dynamic toy handled by ball separation
      final meta = kRoomItemMap[it.id]!;
      final r = meta.collisionRadius;
      if (r <= 0.01) continue;

      final (ox, oz) = floor.toWorldXZ(it.x, it.y);
      final relX = ox - cx;
      final relZ = oz - cz;
      final dist = math.sqrt(relX * relX + relZ * relZ);
      final safeDist = r + kCatRadiusM + 0.14;
      if (dist < safeDist && dist > 1e-4) {
        final ahead = relX * dirX + relZ * dirZ;
        if (ahead > -0.10) {
          // Pick perpendicular tangent away from obstacle center
          final cross = dirX * relZ - dirZ * relX;
          final side = cross >= 0 ? -1.0 : 1.0;
          final perpX = -dirZ * side;
          final perpZ = dirX * side;
          final weight = ((safeDist - dist) / safeDist).clamp(0.0, 1.0);
          steerX += perpX * weight * 1.45 - (relX / dist) * weight * 0.55;
          steerZ += perpZ * weight * 1.45 - (relZ / dist) * weight * 0.55;
        }
      }
    }

    var moveX = dirX + steerX;
    var moveZ = dirZ + steerZ;
    final moveLen = math.sqrt(moveX * moveX + moveZ * moveZ);
    if (moveLen > 1e-4) {
      moveX /= moveLen;
      moveZ /= moveLen;
    }

    final step = math.min(goalDist, maxStepM);
    var nextWx = cx + moveX * step;
    var nextWz = cz + moveZ * step;

    // Hard solid-body circle separation against non-target furniture
    for (final it in items) {
      if (allowEnterTarget && it.id == cat.targetItemId) continue;
      if (it.id == RoomItemId.toy) continue;
      final meta = kRoomItemMap[it.id]!;
      final r = meta.collisionRadius;
      if (r <= 0.01) continue;
      final (ox, oz) = floor.toWorldXZ(it.x, it.y);
      final dx = nextWx - ox;
      final dz = nextWz - oz;
      final d = math.sqrt(dx * dx + dz * dz);
      final minDist = r + kCatRadiusM;
      if (d < minDist) {
        if (d > 1e-4) {
          nextWx = ox + (dx / d) * minDist;
          nextWz = oz + (dz / d) * minDist;
        } else {
          nextWx = ox + minDist;
        }
      }
    }

    final (clampedX, clampedZ) = floor.clampWorldXZ(nextWx, nextWz, margin: 0.06);
    final movedX = clampedX - cx;
    final movedZ = clampedZ - cz;
    final movedDist = math.sqrt(movedX * movedX + movedZ * movedZ);

    final nextPos = floor.fromWorldXZ(clampedX, clampedZ);
    cat.x = nextPos.x;
    cat.y = nextPos.y;
    cat.actualSpeedMps = movedDist / dt;

    if (movedDist > 0.002) {
      final desiredYaw = math.atan2(movedX, movedZ);
      cat.yawRad = _turnToward(cat.yawRad, desiredYaw, 8.5 * dt);
      if (movedX.abs() > 0.003) cat.facingRight = movedX >= 0;
    }
  }

  /// Advances 3D rolling/bouncing toy physics, dropped treats, solid collisions,
  /// physiology-driven litter box visits, and all living cats by [dt] seconds.
  List<SimEvent> step({
    required double dt,
    required List<SimCat> cats,
    required List<PlacedItem> items,
    required RoomFloor floor,
    RoomPos? laserPos,
    RollingToyState? rollingToy,
    List<DroppedTreat> treats = const [],
    String? rubbedCatId,
    Map<String, CatEntity> catEntities = const {},
  }) {
    final clampedDt = dt.clamp(0.001, 0.05);
    final events = <SimEvent>[];
    final itemMap = {for (final item in items) item.id: item};

    // 0. Step dropped treat gravity bounces
    for (final tr in treats) {
      if (tr.bounce > 0 || tr.verticalVel.abs() > 0.01) {
        tr.verticalVel -= 9.2 * clampedDt;
        tr.bounce += tr.verticalVel * clampedDt;
        if (tr.bounce <= 0) {
          tr.bounce = 0;
          if (tr.verticalVel.abs() > 0.45) {
            tr.verticalVel = -tr.verticalVel * 0.42;
          } else {
            tr.verticalVel = 0;
          }
        }
      }
    }

    // 1. Update 3D physical rolling & bouncing Taiyaki / Yarn toy
    if (rollingToy != null) {
      if (rollingToy.isMoving) {
        // Horizontal motion
        rollingToy.x += rollingToy.vx * clampedDt;
        rollingToy.y += rollingToy.vy * clampedDt;
        rollingToy.rotation += rollingToy.vx * clampedDt * 11.0;
        rollingToy.rollX += rollingToy.vy * clampedDt * 12.0;
        rollingToy.rollZ -= rollingToy.vx * clampedDt * 12.0;

        // Vertical gravity & floor bounce!
        rollingToy.verticalVel -= 9.8 * clampedDt;
        rollingToy.worldY += rollingToy.verticalVel * clampedDt;
        if (rollingToy.worldY <= 0.0) {
          rollingToy.worldY = 0.0;
          if (rollingToy.verticalVel.abs() > 0.55) {
            rollingToy.verticalVel = -rollingToy.verticalVel * 0.52;
          } else {
            rollingToy.verticalVel = 0.0;
          }
        }

        // Room wall collisions
        if (rollingToy.y < floor.spec.floorTopY + 0.02) {
          rollingToy.y = floor.spec.floorTopY + 0.02;
          rollingToy.vy = rollingToy.vy.abs() * 0.72;
        } else if (rollingToy.y > floor.spec.floorBottomY - 0.02) {
          rollingToy.y = floor.spec.floorBottomY - 0.02;
          rollingToy.vy = -rollingToy.vy.abs() * 0.72;
        }
        final (minX, maxX) = floor.horizontalBoundsAt(rollingToy.y);
        if (rollingToy.x < minX + 0.02) {
          rollingToy.x = minX + 0.02;
          rollingToy.vx = rollingToy.vx.abs() * 0.75;
        } else if (rollingToy.x > maxX - 0.02) {
          rollingToy.x = maxX - 0.02;
          rollingToy.vx = -rollingToy.vx.abs() * 0.75;
        }

        // Solid furniture bounce so toy NEVER clips through tables, bowls, or litter box!
        var (twx, twz) = floor.toWorldXZ(rollingToy.x, rollingToy.y);
        for (final it in items) {
          if (it.id == RoomItemId.toy) continue;
          final meta = kRoomItemMap[it.id]!;
          final r = meta.collisionRadius;
          if (r <= 0.01) continue;
          final (ox, oz) = floor.toWorldXZ(it.x, it.y);
          final dx = twx - ox;
          final dz = twz - oz;
          final d = math.sqrt(dx * dx + dz * dz);
          final minDist = r + kToyRadiusM;
          if (d < minDist && d > 1e-4) {
            final nx = dx / d;
            final nz = dz / d;
            twx = ox + nx * minDist;
            twz = oz + nz * minDist;
            final pushed = floor.fromWorldXZ(twx, twz);
            rollingToy.x = pushed.x;
            rollingToy.y = pushed.y;
            // Reflect velocity
            final dot = rollingToy.vx * nx + rollingToy.vy * nz;
            if (dot < 0) {
              rollingToy.vx -= 1.75 * dot * nx;
              rollingToy.vy -= 1.75 * dot * nz;
            }
          }
        }

        final damping = math.pow(0.28, clampedDt).toDouble();
        rollingToy.vx *= damping;
        rollingToy.vy *= damping;
        if (!rollingToy.isMoving) {
          rollingToy.vx = 0;
          rollingToy.vy = 0;
          rollingToy.worldY = 0;
          rollingToy.verticalVel = 0;
        }
      }

      // Ensure resting toy NEVER overlaps any cat's body (eliminates fish-on-back bug forever!)
      var (twx, twz) = floor.toWorldXZ(rollingToy.x, rollingToy.y);
      for (final c in cats) {
        if (c.behavior == CatBehavior.chasingBall || c.behavior == CatBehavior.perched) continue;
        final (cx, cz) = floor.toWorldXZ(c.x, c.y);
        final dx = twx - cx;
        final dz = twz - cz;
        final d = math.sqrt(dx * dx + dz * dz);
        final minDist = kCatRadiusM + kToyRadiusM + 0.05;
        if (d < minDist) {
          final nx = d > 1e-4 ? dx / d : 1.0;
          final nz = d > 1e-4 ? dz / d : 0.0;
          twx = cx + nx * minDist;
          twz = cz + nz * minDist;
          final pushed = floor.fromWorldXZ(twx, twz);
          rollingToy.x = pushed.x;
          rollingToy.y = pushed.y;
        }
      }
    }

    final eatenTreatIds = <int>{};

    // 2. Step every cat
    for (final cat in cats) {
      cat.animTime += clampedDt;
      cat.emoteTimer = math.max(0.0, cat.emoteTimer - clampedDt);
      if (cat.emoteTimer <= 0) cat.emoteText = null;
      cat.particleCooldown -= clampedDt;
      cat.actualSpeedMps = 0.0;

      // Pause gently while being rubbed/petted directly by the user!
      if (rubbedCatId == cat.id) {
        cat.jumpHeight = math.max(0.0, cat.jumpHeight - 0.16 * clampedDt);
        cat.worldY = math.max(0.0, cat.worldY - 0.8 * clampedDt);
        // Face slightly toward the camera while enjoying pets!
        cat.yawRad = _turnToward(cat.yawRad, 0.0, 4.5 * clampedDt);
        continue;
      }

      // Clear targetItemId cleanly if item was removed
      if (cat.targetItemId != null && !itemMap.containsKey(cat.targetItemId)) {
        cat.targetItemId = null;
        if (cat.behavior != CatBehavior.idle && cat.behavior != CatBehavior.walking) {
          cat.behavior = CatBehavior.idle;
          cat.timer = 1.2;
          cat.jumpHeight = 0;
          cat.worldY = 0;
        }
      }

      // Never interrupt an active litter visit mid-dig/pee/poop/bury!
      final isBusyInLitter = cat.behavior == CatBehavior.litterDig ||
          cat.behavior == CatBehavior.litterPee ||
          cat.behavior == CatBehavior.litterPoop ||
          cat.behavior == CatBehavior.litterBury;

      if (!isBusyInLitter) {
        // Priority A: Live Laser Pointer Chase!
        if (laserPos != null) {
          final target = floor.clampToFloor(laserPos.x, laserPos.y);
          final (tx, tz) = floor.toWorldXZ(target.x, target.y);
          final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
          final distM = math.sqrt(math.pow(tx - cx, 2) + math.pow(tz - cz, 2));

          if (cat.behavior != CatBehavior.chasingLaser) {
            cat
              ..behavior = CatBehavior.chasingLaser
              ..targetItemId = null
              ..pendingBehavior = null
              ..emoteText = '!'
              ..emoteTimer = 0.8;
          }

          if (distM > 0.24) {
            _moveCatWithAvoidance(
              cat: cat,
              goalWx: tx,
              goalWz: tz,
              maxStepM: 1.55 * clampedDt,
              dt: clampedDt,
              items: items,
              floor: floor,
              allowEnterTarget: false,
            );
            cat.jumpHeight = (math.sin(cat.animTime * 15)).abs() * 0.014;
            cat.worldY = cat.jumpHeight * 3.5;
          } else {
            cat.jumpHeight = (math.sin(cat.animTime * 18)).abs() * 0.024;
            cat.worldY = cat.jumpHeight * 4.5;
            if (cat.particleCooldown <= 0) {
              cat.particleCooldown = 0.52;
              events.add(SimEvent(
                kind: SimEventKind.laserCatch,
                catId: cat.id,
                x: cat.x,
                y: math.max(0.12, cat.y - 0.10),
                text: '✦',
              ));
            }
          }
          continue;
        } else if (cat.behavior == CatBehavior.chasingLaser) {
          cat
            ..behavior = CatBehavior.idle
            ..jumpHeight = 0
            ..worldY = 0
            ..timer = 1.8
            ..emoteText = 'Mrrp~'
            ..emoteTimer = 1.2;
          continue;
        }

        // Priority B: Dropped crunchy treats on the floor!
        final remainingTreats = [
          for (final tr in treats)
            if (!eatenTreatIds.contains(tr.id)) tr,
        ];
        if (remainingTreats.isNotEmpty) {
          DroppedTreat nearest = remainingTreats.first;
          var bestDist = double.infinity;
          final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
          for (final tr in remainingTreats) {
            final (tx, tz) = floor.toWorldXZ(tr.x, tr.y);
            final d = math.sqrt(math.pow(tx - cx, 2) + math.pow(tz - cz, 2));
            if (d < bestDist) {
              bestDist = d;
              nearest = tr;
            }
          }

          if (cat.behavior != CatBehavior.chasingTreat) {
            cat
              ..behavior = CatBehavior.chasingTreat
              ..targetItemId = null
              ..pendingBehavior = null
              ..emoteText = '!'
              ..emoteTimer = 0.7;
          }

          final (tx, tz) = floor.toWorldXZ(nearest.x, nearest.y);
          if (bestDist > 0.22) {
            _moveCatWithAvoidance(
              cat: cat,
              goalWx: tx,
              goalWz: tz,
              maxStepM: 1.35 * clampedDt,
              dt: clampedDt,
              items: items,
              floor: floor,
              allowEnterTarget: false,
            );
            cat.jumpHeight = (math.sin(cat.animTime * 13)).abs() * 0.012;
            cat.worldY = cat.jumpHeight * 3.0;
          } else {
            eatenTreatIds.add(nearest.id);
            cat
              ..behavior = CatBehavior.eating
              ..timer = 1.3
              ..jumpHeight = 0.0
              ..worldY = 0.0
              ..emoteText = 'Nom~'
              ..emoteTimer = 1.0;
            events.add(SimEvent(
              kind: SimEventKind.treatEaten,
              catId: cat.id,
              x: nearest.x,
              y: nearest.y - 0.04,
              text: '♥',
              treatId: nearest.id,
            ));
          }
          continue;
        } else if (cat.behavior == CatBehavior.chasingTreat) {
          cat
            ..behavior = CatBehavior.idle
            ..jumpHeight = 0
            ..worldY = 0
            ..timer = 1.4;
        }

        // Priority C: Chase a physically rolling 3D Taiyaki / Yarn Toy!
        if (rollingToy != null && rollingToy.isMoving) {
          final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
          final (tx, tz) = floor.toWorldXZ(rollingToy.x, rollingToy.y);
          final distM = math.sqrt(math.pow(tx - cx, 2) + math.pow(tz - cz, 2));
          if (cat.behavior != CatBehavior.chasingBall &&
              cat.behavior != CatBehavior.napping) {
            cat
              ..behavior = CatBehavior.chasingBall
              ..targetItemId = null
              ..pendingBehavior = null
              ..emoteText = '!'
              ..emoteTimer = 0.7;
          }
          if (cat.behavior == CatBehavior.chasingBall) {
            if (distM > 0.30) {
              _moveCatWithAvoidance(
                cat: cat,
                goalWx: tx,
                goalWz: tz,
                maxStepM: 1.45 * clampedDt,
                dt: clampedDt,
                items: items,
                floor: floor,
                allowEnterTarget: false,
              );
              cat.jumpHeight = (math.sin(cat.animTime * 14)).abs() * 0.015;
              cat.worldY = cat.jumpHeight * 3.5;
            } else {
              final angle = _rng.nextDouble() * math.pi * 2;
              rollingToy.vx = math.cos(angle) * 0.62;
              rollingToy.vy = math.sin(angle) * 0.36;
              rollingToy.verticalVel = 2.6;
              cat
                ..behavior = CatBehavior.playing
                ..timer = 1.4
                ..jumpHeight = 0.025
                ..worldY = 0.08
                ..emoteText = 'Bap!'
                ..emoteTimer = 0.9;
              events.add(SimEvent(
                kind: SimEventKind.ballBat,
                catId: cat.id,
                x: rollingToy.x,
                y: rollingToy.y - 0.05,
                text: '♪',
              ));
            }
            continue;
          }
        } else if (cat.behavior == CatBehavior.chasingBall) {
          cat
            ..behavior = CatBehavior.idle
            ..jumpHeight = 0
            ..worldY = 0
            ..timer = 1.4;
        }
      }

      // Movement states: walking / zoomies
      if (cat.behavior == CatBehavior.walking || cat.behavior == CatBehavior.zoomies) {
        if (cat.targetItemId != null) {
          final live = itemMap[cat.targetItemId];
          if (live != null) {
            final synced = _destinationForItem(live, cat, floor);
            cat.targetX = synced.x;
            cat.targetY = synced.y;
          }
        }

        final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
        final (tx, tz) = floor.toWorldXZ(cat.targetX, cat.targetY);
        final distM = math.sqrt(math.pow(tx - cx, 2) + math.pow(tz - cz, 2));

        final targetMeta =
            cat.targetItemId != null ? kRoomItemMap[cat.targetItemId] : null;
        final allowEnter = targetMeta?.catEntersCenter ?? false;

        if (distM > 0.11) {
          final worldSpeed = cat.behavior == CatBehavior.zoomies
              ? 1.55
              : (cat.speed * 3.8).clamp(0.75, 1.30);
          _moveCatWithAvoidance(
            cat: cat,
            goalWx: tx,
            goalWz: tz,
            maxStepM: worldSpeed * clampedDt,
            dt: clampedDt,
            items: items,
            floor: floor,
            allowEnterTarget: allowEnter,
          );

          // Smooth hop arc onto Cat Tree perch, Box, Bed, or into Litter Box!
          if ((cat.pendingBehavior == CatBehavior.perched ||
                  cat.targetItemId == RoomItemId.box ||
                  cat.targetItemId == RoomItemId.litter) &&
              distM < 0.55) {
            final t = (1.0 - distM / 0.55).clamp(0.0, 1.0);
            final targetH = targetMeta?.interactHeight ?? 0.05;
            final arc = math.sin(t * math.pi) * (cat.pendingBehavior == CatBehavior.perched ? 0.45 : 0.18);
            cat.worldY = targetH * t + arc;
            cat.jumpHeight = cat.worldY * 0.12;
          } else {
            cat.jumpHeight = 0.0;
            cat.worldY = math.max(0.0, cat.worldY - 2.4 * clampedDt);
          }

          if (cat.particleCooldown <= 0) {
            cat.particleCooldown = cat.behavior == CatBehavior.zoomies ? 0.18 : 0.34;
            events.add(SimEvent(
              kind: SimEventKind.pawDust,
              catId: cat.id,
              x: cat.x + (cat.facingRight ? -0.04 : 0.04),
              y: cat.y + 0.03,
            ));
          }
        } else {
          // Arrived cleanly!
          cat.x = cat.targetX;
          cat.y = cat.targetY;
          cat.jumpHeight = 0.0;
          cat.worldY = targetMeta?.interactHeight ?? 0.0;

          final arrived = cat.pendingBehavior ?? CatBehavior.idle;
          cat.behavior = arrived;
          cat.pendingBehavior = null;

          // Turn gracefully to face the target object (or forward on beds/litter!)
          if (cat.targetItemId != null) {
            final it = itemMap[cat.targetItemId];
            if (it != null) {
              if (targetMeta != null && !targetMeta.catEntersCenter) {
                final (ix, iz) = floor.toWorldXZ(it.x, it.y);
                final (acx, acz) = floor.toWorldXZ(cat.x, cat.y);
                cat.yawRad = math.atan2(ix - acx, iz - acz);
                cat.facingRight = ix >= acx;
              } else {
                // Inside bed / litter / perch: face slightly toward viewer for maximum cuteness!
                cat.yawRad = cat.facingRight ? 0.42 : -0.42;
              }
            }
          }

          if (arrived == CatBehavior.litterDig || arrived == CatBehavior.litter) {
            cat.behavior = CatBehavior.litterDig;
            cat.timer = 1.6;
            cat.particleCooldown = 0.35;
            cat.emoteText = 'Scratch scratch...';
            cat.emoteTimer = 1.5;
            events.add(SimEvent(
              kind: SimEventKind.litterDig,
              catId: cat.id,
              itemId: RoomItemId.litter,
              x: cat.x,
              y: cat.y,
            ));
          } else if (arrived == CatBehavior.napping) {
            cat.timer = _randRange(5.5, 9.5);
            cat.particleCooldown = 0.9;
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
              cat.emoteText = kRoomItemMap[cat.targetItemId]?.reaction ?? 'Zzz~';
              cat.emoteTimer = 2.0;
            }
          } else if (arrived == CatBehavior.perched) {
            cat.timer = _randRange(6.5, 11.0);
            cat.particleCooldown = 1.5;
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
            cat.emoteText = 'King of the perch!';
            cat.emoteTimer = 2.0;
          } else if (arrived == CatBehavior.eating ||
              arrived == CatBehavior.drinking ||
              arrived == CatBehavior.playing ||
              arrived == CatBehavior.scratching) {
            cat.timer = _randRange(4.2, 6.4);
            cat.particleCooldown = 0.7;
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
          } else if (arrived == CatBehavior.socialBoop) {
            cat.timer = 2.8;
            cat.emoteText = 'Boop! ♥';
            cat.emoteTimer = 2.0;
            events.add(SimEvent(
              kind: SimEventKind.socialBoop,
              catId: cat.id,
              x: cat.x,
              y: math.max(0.12, cat.y - 0.08),
              text: '♥',
            ));
          } else if (arrived == CatBehavior.sniffing) {
            cat.timer = _randRange(3.6, 5.4);
            cat.particleCooldown = 0.9;
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
          } else {
            cat.timer = _randRange(1.8, 3.2);
          }
        }
        continue;
      }

      // Stationary & multi-phase interactive behaviors
      cat.timer -= clampedDt;
      if (cat.jumpHeight > 0) {
        cat.jumpHeight = math.max(0.0, cat.jumpHeight - 0.16 * clampedDt);
      }

      // Settle worldY cleanly to target surface height
      final desiredH = (cat.targetItemId != null &&
              (cat.behavior == CatBehavior.perched ||
                  cat.behavior == CatBehavior.napping ||
                  isBusyInLitter))
          ? (kRoomItemMap[cat.targetItemId]?.interactHeight ?? 0.0)
          : 0.0;
      cat.worldY += (desiredH - cat.worldY) * math.min(1.0, clampedDt * 8.0);

      if (cat.particleCooldown <= 0) {
        switch (cat.behavior) {
          case CatBehavior.litterDig:
          case CatBehavior.litterBury:
            cat.particleCooldown = 0.55;
            events.add(SimEvent(
              kind: SimEventKind.litterDig,
              catId: cat.id,
              itemId: RoomItemId.litter,
              x: cat.x,
              y: cat.y,
            ));
          case CatBehavior.litterPee:
            cat.particleCooldown = 1.1;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x,
              y: math.max(0.12, cat.y - 0.07),
              text: '💧',
            ));
          case CatBehavior.litterPoop:
            cat.particleCooldown = 1.1;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x,
              y: math.max(0.12, cat.y - 0.07),
              text: '✨',
            ));
          case CatBehavior.napping:
            cat.particleCooldown = 1.4;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x + 0.04,
              y: math.max(0.10, cat.y - 0.06),
              text: _rng.nextBool() ? 'Z' : 'z',
            ));
          case CatBehavior.eating:
            cat.particleCooldown = 0.9;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x + (cat.facingRight ? 0.06 : -0.06),
              y: math.max(0.12, cat.y - 0.05),
              text: _rng.nextBool() ? '♥' : '✦',
            ));
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
          case CatBehavior.drinking:
            cat.particleCooldown = 0.85;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x + (cat.facingRight ? 0.06 : -0.06),
              y: math.max(0.12, cat.y - 0.05),
              text: '💧',
            ));
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
          case CatBehavior.playing:
            cat.particleCooldown = 0.8;
            cat.jumpHeight = 0.022;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x,
              y: math.max(0.12, cat.y - 0.08),
              text: _rng.nextBool() ? '♪' : '★',
            ));
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
          case CatBehavior.scratching:
            cat.particleCooldown = 0.75;
            cat.jumpHeight = 0.018;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x + (cat.facingRight ? 0.05 : -0.05),
              y: math.max(0.12, cat.y - 0.07),
              text: '✧',
            ));
            if (cat.targetItemId != null) {
              events.add(SimEvent(
                kind: SimEventKind.wiggleItem,
                catId: cat.id,
                itemId: cat.targetItemId,
                x: cat.x,
                y: cat.y,
              ));
            }
          case CatBehavior.sniffing:
          case CatBehavior.grooming:
          case CatBehavior.stretching:
          case CatBehavior.litter:
            cat.particleCooldown = 1.4;
            final sym = switch (cat.targetItemId) {
              RoomItemId.bonsai => '🌸',
              RoomItemId.vinylPlayer => '♪',
              RoomItemId.catnipPot => '✦',
              _ => '✨',
            };
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x,
              y: math.max(0.12, cat.y - 0.07),
              text: sym,
            ));
          case CatBehavior.perched:
            cat.particleCooldown = 2.0;
            events.add(SimEvent(
              kind: SimEventKind.particle,
              catId: cat.id,
              x: cat.x + 0.04,
              y: math.max(0.08, cat.y - 0.08),
              text: '♪',
            ));
          case CatBehavior.idle:
          case CatBehavior.walking:
          case CatBehavior.zoomies:
          case CatBehavior.chasingLaser:
          case CatBehavior.chasingBall:
          case CatBehavior.chasingTreat:
          case CatBehavior.socialBoop:
            break;
        }
      }

      if (cat.timer <= 0) {
        // Multi-phase Litter Box state transitions: Dig -> Pee/Poop -> Bury -> Step Out!
        if (cat.behavior == CatBehavior.litterDig) {
          final isPee = cat.pendingWasteKind == LitterWasteKind.pee;
          cat
            ..behavior = isPee ? CatBehavior.litterPee : CatBehavior.litterPoop
            ..timer = isPee ? 2.3 : 2.6
            ..particleCooldown = 0.9
            ..emoteText = isPee ? 'Peeing...' : 'Pooping...'
            ..emoteTimer = 2.2;
        } else if (cat.behavior == CatBehavior.litterPee ||
            cat.behavior == CatBehavior.litterPoop) {
          final kind = cat.behavior == CatBehavior.litterPee
              ? LitterWasteKind.pee
              : LitterWasteKind.poop;
          events.add(SimEvent(
            kind: SimEventKind.litterWasteCreated,
            catId: cat.id,
            itemId: RoomItemId.litter,
            x: cat.x,
            y: cat.y,
            wasteKind: kind,
            wasteLocalX: _randRange(-0.18, 0.18),
            wasteLocalZ: _randRange(-0.12, 0.12),
          ));
          cat
            ..behavior = CatBehavior.litterBury
            ..timer = 1.6
            ..particleCooldown = 0.45
            ..emoteText = 'Burying tidily~'
            ..emoteTimer = 1.6;
        } else if (cat.behavior == CatBehavior.litterBury) {
          cat
            ..emoteText = 'All tidy! ✨'
            ..emoteTimer = 2.0;
          // Hop cleanly out onto open floor beside the litter box!
          final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
          final outX = cx > 0 ? cx - 0.72 : cx + 0.72;
          final outZ = (cz + 0.35).clamp(-1.3, 1.3);
          final outPos = floor.fromWorldXZ(outX, outZ);
          cat
            ..behavior = CatBehavior.walking
            ..targetX = outPos.x
            ..targetY = outPos.y
            ..targetItemId = null
            ..pendingBehavior = CatBehavior.stretching
            ..speed = 0.24;
        } else {
          _pickNextAction(cat, cats, items, floor, catEntities);
        }
      }
    }

    // 3. Soft Cat-to-Cat separation so multiple cats never clip into each other
    for (var i = 0; i < cats.length; i++) {
      for (var j = i + 1; j < cats.length; j++) {
        final a = cats[i];
        final b = cats[j];
        if (a.behavior == CatBehavior.perched || b.behavior == CatBehavior.perched) continue;
        final (ax, az) = floor.toWorldXZ(a.x, a.y);
        final (bx, bz) = floor.toWorldXZ(b.x, b.y);
        final dx = bx - ax;
        final dz = bz - az;
        final d = math.sqrt(dx * dx + dz * dz);
        final minSep = (a.behavior == CatBehavior.socialBoop || b.behavior == CatBehavior.socialBoop)
            ? 0.36
            : 0.48;
        if (d < minSep && d > 1e-4) {
          final push = (minSep - d) * 0.5;
          final nx = dx / d;
          final nz = dz / d;
          final (naX, naZ) = floor.clampWorldXZ(ax - nx * push, az - nz * push, margin: 0.08);
          final (nbX, nbZ) = floor.clampWorldXZ(bx + nx * push, bz + nz * push, margin: 0.08);
          final pa = floor.fromWorldXZ(naX, naZ);
          final pb = floor.fromWorldXZ(nbX, nbZ);
          a.x = pa.x;
          a.y = pa.y;
          b.x = pb.x;
          b.y = pb.y;
        }
      }
    }

    return events;
  }

  void _pickNextAction(
    SimCat cat,
    List<SimCat> allCats,
    List<PlacedItem> items,
    RoomFloor floor,
    Map<String, CatEntity> catEntities,
  ) {
    final claimed = <RoomItemId>{};
    for (final other in allCats) {
      if (other.id != cat.id && other.targetItemId != null) {
        claimed.add(other.targetItemId!);
      }
    }

    // Check real physiology first: if bladder or poopNeed is high and litter box exists, go!
    final entity = catEntities[cat.id];
    final litterItem = items.where((i) => i.id == RoomItemId.litter).firstOrNull;
    if (entity != null &&
        litterItem != null &&
        !claimed.contains(RoomItemId.litter)) {
      if (entity.bladderFill >= 78) {
        commandCatToLitter(cat, litterItem, floor, kind: LitterWasteKind.pee);
        return;
      }
      if (entity.poopNeed >= 78) {
        commandCatToLitter(cat, litterItem, floor, kind: LitterWasteKind.poop);
        return;
      }
    }

    final available = items.where((it) => !claimed.contains(it.id)).toList();
    final roll = _rng.nextDouble();

    if (available.isNotEmpty && roll < 0.62) {
      final weighted = <PlacedItem>[];
      for (final it in available) {
        final meta = kRoomItemMap[it.id]!;
        final copies = it.id == RoomItemId.litter
            ? 1
            : meta.isFurniture
                ? 3
                : 2;
        for (var i = 0; i < copies; i++) {
          weighted.add(it);
        }
      }
      final chosen = weighted[_rng.nextInt(weighted.length)];
      commandCatToItem(cat, chosen, floor, emote: '');
      cat.speed = 0.22 + _rng.nextDouble() * 0.05;
      return;
    }

    if (allCats.length > 1 && roll < 0.72) {
      final friends =
          allCats.where((o) => o.id != cat.id && o.behavior != CatBehavior.perched).toList();
      if (friends.isNotEmpty) {
        final friend = friends[_rng.nextInt(friends.length)];
        final (fx, fz) = floor.toWorldXZ(friend.x, friend.y);
        final dest = floor.fromWorldXZ(fx + (fx > 0 ? -0.45 : 0.45), fz);
        cat
          ..behavior = CatBehavior.walking
          ..targetX = dest.x
          ..targetY = dest.y
          ..targetItemId = null
          ..pendingBehavior = CatBehavior.socialBoop
          ..speed = 0.23
          ..facingRight = dest.x >= cat.x;
        return;
      }
    }

    if (roll < 0.80) {
      cat
        ..behavior = CatBehavior.stretching
        ..targetItemId = null
        ..pendingBehavior = null
        ..timer = 2.4
        ..emoteText = 'Biiig stretch~'
        ..emoteTimer = 1.8;
      return;
    }

    if (roll < 0.88) {
      cat
        ..behavior = CatBehavior.napping
        ..targetItemId = null
        ..pendingBehavior = null
        ..timer = _randRange(4.8, 7.6)
        ..particleCooldown = 0.9
        ..jumpHeight = 0;
      return;
    }

    final isZoom = _rng.nextDouble() < 0.40;
    final wx = _randRange(-RoomFloor.worldHalfWidth + 0.35, RoomFloor.worldHalfWidth - 0.35);
    final wz = _randRange(-RoomFloor.worldHalfDepth + 0.35, RoomFloor.worldHalfDepth - 0.35);
    final dest = floor.fromWorldXZ(wx, wz);
    cat
      ..behavior = isZoom ? CatBehavior.zoomies : CatBehavior.walking
      ..targetX = dest.x
      ..targetY = dest.y
      ..targetItemId = null
      ..pendingBehavior = CatBehavior.idle
      ..speed = isZoom ? 0.44 : 0.23
      ..facingRight = dest.x >= cat.x
      ..emoteText = isZoom ? 'NYOOM!' : null
      ..emoteTimer = isZoom ? 1.1 : 0.0;
  }
}
