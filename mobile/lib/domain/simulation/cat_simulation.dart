import 'dart:math' as math;

import '../models/cat_entity.dart';
import '../models/room_item.dart';
import 'room_floor.dart';

enum CatBehavior {
  idle,
  walking,
  eating,
  drinking,
  playing,
  scratching,
  napping,
  perched,
  sniffing,
  litter,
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

/// Real 2D physics state when the Taiyaki / Yarn toy is flicked or batted across the floor.
class RollingToyState {
  RollingToyState({
    required this.x,
    required this.y,
    this.vx = 0.0,
    this.vy = 0.0,
    this.rotation = 0.0,
  });

  double x;
  double y;
  double vx;
  double vy;
  double rotation;

  bool get isMoving => math.sqrt(vx * vx + vy * vy) > 0.04;
}

/// Tactile dropped treat morsel on the room floor that cats sprint to munch.
class DroppedTreat {
  DroppedTreat({
    required this.id,
    required this.x,
    required this.y,
    this.bounce = 0.06,
  });

  final int id;
  final double x;
  final double y;
  double bounce;
}

class SimCat {
  SimCat({
    required this.id,
    required this.x,
    required this.y,
    required this.facingRight,
    this.behavior = CatBehavior.idle,
    required this.targetX,
    required this.targetY,
    this.targetItemId,
    this.pendingBehavior,
    this.timer = 0.9,
    this.animTime = 0.0,
    this.jumpHeight = 0.0,
    this.speed = 0.23,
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
  CatBehavior behavior;
  double targetX;
  double targetY;
  RoomItemId? targetItemId;
  CatBehavior? pendingBehavior;
  double timer;
  double animTime;
  double jumpHeight;
  double speed;
  double particleCooldown;
  String? emoteText;
  double emoteTimer;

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
      CatBehavior.litter => 'Tidy litter visit',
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

    if (behavior == CatBehavior.playing || behavior == CatBehavior.scratching) {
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
  });

  final SimEventKind kind;
  final String catId;
  final double x;
  final double y;
  final String? text;
  final RoomItemId? itemId;
  final int? treatId;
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
    ItemInteraction.litter => CatBehavior.litter,
    ItemInteraction.sniff => CatBehavior.sniffing,
  };
}

/// Core pure-Dart 60/120fps room simulation engine (zero Flutter widget dependency).
class CatRoomSimulation {
  CatRoomSimulation({math.Random? rng}) : _rng = rng ?? math.Random();

  final math.Random _rng;

  double _randRange(double min, double max) => min + _rng.nextDouble() * (max - min);

  void commandCatToItem(
    SimCat cat,
    PlacedItem item,
    RoomFloor floor, {
    String emote = '!',
  }) {
    final meta = kRoomItemMap[item.id]!;
    final rawDest = RoomPos(item.x + meta.catOffsetX, item.y + meta.catOffsetY);
    final dest = meta.interaction == ItemInteraction.perch
        ? RoomPos(rawDest.x.clamp(0.14, 0.86), rawDest.y.clamp(0.28, 0.88))
        : floor.clampToFloor(rawDest.x, rawDest.y);

    cat
      ..behavior = CatBehavior.walking
      ..targetX = dest.x
      ..targetY = dest.y
      ..targetItemId = item.id
      ..pendingBehavior = behaviorForItem(item.id)
      ..speed = 0.27
      ..facingRight = dest.x >= cat.x
      ..emoteText = emote.isEmpty ? null : emote
      ..emoteTimer = emote.isEmpty ? 0.0 : 1.5;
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

  /// Advances rolling toy physics, dropped treats, and all living cats by [dt] seconds.
  List<SimEvent> step({
    required double dt,
    required List<SimCat> cats,
    required List<PlacedItem> items,
    required RoomFloor floor,
    RoomPos? laserPos,
    RollingToyState? rollingToy,
    List<DroppedTreat> treats = const [],
    String? rubbedCatId,
  }) {
    final clampedDt = dt.clamp(0.001, 0.05);
    final events = <SimEvent>[];
    final itemMap = {for (final item in items) item.id: item};

    // Decay treat landing bounce
    for (final tr in treats) {
      if (tr.bounce > 0) {
        tr.bounce = math.max(0.0, tr.bounce - 0.22 * clampedDt);
      }
    }

    // 1. Update physical rolling Taiyaki / Yarn toy (velocity + friction + wall bounce)
    if (rollingToy != null && rollingToy.isMoving) {
      rollingToy.x += rollingToy.vx * clampedDt;
      rollingToy.y += rollingToy.vy * clampedDt;
      rollingToy.rotation += rollingToy.vx * clampedDt * 9.0;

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

      final damping = math.pow(0.26, clampedDt).toDouble();
      rollingToy.vx *= damping;
      rollingToy.vy *= damping;
      if (!rollingToy.isMoving) {
        rollingToy.vx = 0;
        rollingToy.vy = 0;
      }
    }

    final eatenTreatIds = <int>{};

    // 2. Step every cat
    for (final cat in cats) {
      cat.animTime += clampedDt;
      cat.emoteTimer = math.max(0.0, cat.emoteTimer - clampedDt);
      if (cat.emoteTimer <= 0) cat.emoteText = null;
      cat.particleCooldown -= clampedDt;

      // Pause gently while being rubbed/petted directly by the user!
      if (rubbedCatId == cat.id) {
        cat.jumpHeight = math.max(0.0, cat.jumpHeight - 0.16 * clampedDt);
        continue;
      }

      // Clear targetItemId cleanly if item was removed
      if (cat.targetItemId != null && !itemMap.containsKey(cat.targetItemId)) {
        cat.targetItemId = null;
        if (cat.behavior != CatBehavior.idle && cat.behavior != CatBehavior.walking) {
          cat.behavior = CatBehavior.idle;
          cat.timer = 1.2;
          cat.jumpHeight = 0;
        }
      }

      // Priority A: Live Laser Pointer Chase!
      if (laserPos != null) {
        final target = floor.clampToFloor(laserPos.x, laserPos.y);
        final dx = target.x - cat.x;
        final dy = target.y - cat.y;
        final dist = math.sqrt(dx * dx + dy * dy);

        if (cat.behavior != CatBehavior.chasingLaser) {
          cat
            ..behavior = CatBehavior.chasingLaser
            ..targetItemId = null
            ..pendingBehavior = null
            ..emoteText = '!'
            ..emoteTimer = 0.8;
        }

        if (dx.abs() > 0.01) cat.facingRight = dx >= 0;

        if (dist > 0.045) {
          final stepDist = math.min(dist, 0.42 * clampedDt);
          final nextPos = floor.clampToFloor(
            cat.x + (dx / dist) * stepDist,
            cat.y + (dy / dist) * stepDist,
          );
          cat.x = nextPos.x;
          cat.y = nextPos.y;
          cat.jumpHeight = (math.sin(cat.animTime * 15)).abs() * 0.014;
        } else {
          cat.jumpHeight = (math.sin(cat.animTime * 18)).abs() * 0.024;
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
        for (final tr in remainingTreats) {
          final d = math.sqrt(math.pow(tr.x - cat.x, 2) + math.pow(tr.y - cat.y, 2));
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

        final dx = nearest.x - cat.x;
        final dy = nearest.y - cat.y;
        if (dx.abs() > 0.008) cat.facingRight = dx >= 0;

        if (bestDist > 0.045) {
          final stepDist = math.min(bestDist, 0.35 * clampedDt);
          final nextPos = floor.clampToFloor(
            cat.x + (dx / bestDist) * stepDist,
            cat.y + (dy / bestDist) * stepDist,
          );
          cat.x = nextPos.x;
          cat.y = nextPos.y;
          cat.jumpHeight = (math.sin(cat.animTime * 13)).abs() * 0.012;
        } else {
          eatenTreatIds.add(nearest.id);
          cat
            ..behavior = CatBehavior.eating
            ..timer = 1.1
            ..jumpHeight = 0.018
            ..emoteText = 'Nom~'
            ..emoteTimer = 0.9;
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
          ..timer = 1.4;
      }

      // Priority C: Chase a physically rolling Taiyaki / Yarn Toy across the room!
      if (rollingToy != null && rollingToy.isMoving) {
        final dx = rollingToy.x - cat.x;
        final dy = rollingToy.y - cat.y;
        final dist = math.sqrt(dx * dx + dy * dy);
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
          if (dx.abs() > 0.01) cat.facingRight = dx >= 0;
          if (dist > 0.055) {
            final stepDist = math.min(dist, 0.38 * clampedDt);
            final nextPos = floor.clampToFloor(
              cat.x + (dx / dist) * stepDist,
              cat.y + (dy / dist) * stepDist,
            );
            cat.x = nextPos.x;
            cat.y = nextPos.y;
            cat.jumpHeight = (math.sin(cat.animTime * 14)).abs() * 0.015;
          } else {
            final angle = _rng.nextDouble() * math.pi * 2;
            rollingToy.vx = math.cos(angle) * 0.55;
            rollingToy.vy = math.sin(angle) * 0.35;
            cat
              ..behavior = CatBehavior.playing
              ..timer = 1.4
              ..jumpHeight = 0.028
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
          ..timer = 1.4;
      }

      // Movement states: walking / zoomies
      if (cat.behavior == CatBehavior.walking || cat.behavior == CatBehavior.zoomies) {
        if (cat.targetItemId != null) {
          final live = itemMap[cat.targetItemId];
          if (live != null) {
            final meta = kRoomItemMap[live.id]!;
            final raw = RoomPos(live.x + meta.catOffsetX, live.y + meta.catOffsetY);
            final synced = meta.interaction == ItemInteraction.perch
                ? RoomPos(raw.x.clamp(0.14, 0.86), raw.y.clamp(0.28, 0.88))
                : floor.clampToFloor(raw.x, raw.y);
            cat.targetX = synced.x;
            cat.targetY = synced.y;
          }
        }

        final dx = cat.targetX - cat.x;
        final dy = cat.targetY - cat.y;
        final dist = math.sqrt(dx * dx + dy * dy);

        if (dx.abs() > 0.008) cat.facingRight = dx >= 0;

        if (dist > 0.016) {
          final moveDist = math.min(dist, cat.speed * clampedDt);
          cat.x += (dx / dist) * moveDist;
          cat.y += (dy / dist) * moveDist;

          if ((cat.pendingBehavior == CatBehavior.perched ||
                  cat.targetItemId == RoomItemId.box) &&
              dist < 0.14) {
            cat.jumpHeight = math.sin((1.0 - dist / 0.14) * math.pi) * 0.085;
          } else {
            cat.jumpHeight = (math.sin(
                      cat.animTime * (cat.behavior == CatBehavior.zoomies ? 16 : 11),
                    ))
                    .abs() *
                (cat.behavior == CatBehavior.zoomies ? 0.016 : 0.008);
          }

          if (cat.particleCooldown <= 0) {
            cat.particleCooldown = cat.behavior == CatBehavior.zoomies ? 0.16 : 0.30;
            events.add(SimEvent(
              kind: SimEventKind.pawDust,
              catId: cat.id,
              x: cat.x + (cat.facingRight ? -0.04 : 0.04),
              y: cat.y + 0.03,
            ));
          }
        } else {
          cat.x = cat.targetX;
          cat.y = cat.targetY;
          cat.jumpHeight = 0;

          final arrived = cat.pendingBehavior ?? CatBehavior.idle;
          cat.behavior = arrived;
          cat.pendingBehavior = null;

          if (arrived == CatBehavior.napping) {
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
            cat.timer = _randRange(4.5, 6.8);
            cat.particleCooldown = 0.7;
            if (cat.targetItemId != null) {
              final it = itemMap[cat.targetItemId];
              if (it != null) cat.facingRight = it.x >= cat.x;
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
          } else if (arrived == CatBehavior.sniffing || arrived == CatBehavior.litter) {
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
            cat.timer = _randRange(1.5, 2.8);
          }
        }
        continue;
      }

      // Stationary & interactive behaviors
      cat.timer -= clampedDt;
      if (cat.jumpHeight > 0) {
        cat.jumpHeight = math.max(0.0, cat.jumpHeight - 0.16 * clampedDt);
      }

      if (cat.particleCooldown <= 0) {
        switch (cat.behavior) {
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
        _pickNextAction(cat, cats, items, floor);
      }
    }

    return events;
  }

  void _pickNextAction(
    SimCat cat,
    List<SimCat> allCats,
    List<PlacedItem> items,
    RoomFloor floor,
  ) {
    final claimed = <RoomItemId>{};
    for (final other in allCats) {
      if (other.id != cat.id && other.targetItemId != null) {
        claimed.add(other.targetItemId!);
      }
    }
    final available = items.where((it) => !claimed.contains(it.id)).toList();
    final roll = _rng.nextDouble();

    if (available.isNotEmpty && roll < 0.65) {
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
      cat.speed = 0.21 + _rng.nextDouble() * 0.05;
      return;
    }

    if (allCats.length > 1 && roll < 0.77) {
      final friends =
          allCats.where((o) => o.id != cat.id && o.behavior != CatBehavior.perched).toList();
      if (friends.isNotEmpty) {
        final friend = friends[_rng.nextInt(friends.length)];
        final dest = floor.clampToFloor(
          friend.x + (friend.x > 0.5 ? -0.12 : 0.12),
          friend.y,
        );
        cat
          ..behavior = CatBehavior.walking
          ..targetX = dest.x
          ..targetY = dest.y
          ..targetItemId = null
          ..pendingBehavior = CatBehavior.socialBoop
          ..speed = 0.22
          ..facingRight = dest.x >= cat.x;
        return;
      }
    }

    if (roll < 0.86) {
      cat
        ..behavior = CatBehavior.napping
        ..targetItemId = null
        ..pendingBehavior = null
        ..timer = _randRange(4.8, 7.6)
        ..particleCooldown = 0.9
        ..jumpHeight = 0;
      return;
    }

    final isZoom = _rng.nextDouble() < 0.42;
    final y = _randRange(floor.spec.floorTopY + 0.04, floor.spec.floorBottomY - 0.03);
    final (minX, maxX) = floor.horizontalBoundsAt(y);
    final x = _randRange(minX + 0.04, maxX - 0.04);
    cat
      ..behavior = isZoom ? CatBehavior.zoomies : CatBehavior.walking
      ..targetX = x
      ..targetY = y
      ..targetItemId = null
      ..pendingBehavior = CatBehavior.idle
      ..speed = isZoom ? 0.44 : 0.22
      ..facingRight = x >= cat.x
      ..emoteText = isZoom ? 'NYOOM!' : null
      ..emoteTimer = isZoom ? 1.1 : 0.0;
  }
}
