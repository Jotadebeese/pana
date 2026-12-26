import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:material_ui/material_ui.dart';

import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/room_item.dart';
import '../../../../domain/simulation/cat_simulation.dart';
import '../../../../domain/simulation/room_floor.dart';
import '../../../core/sprites/sprite_atlas_cache.dart';

enum ParticleKind { text, pixel, dust, water, ripple }

class RoomParticle {
  RoomParticle({
    required this.x,
    required this.y,
    required this.vx,
    required this.vy,
    required this.life,
    required this.maxLife,
    required this.kind,
    required this.color,
    required this.size,
    this.text,
  });

  double x;
  double y;
  double vx;
  double vy;
  double life;
  final double maxLife;
  final ParticleKind kind;
  final Color color;
  final double size;
  final String? text;
}

class LaserTrailPoint {
  LaserTrailPoint({required this.x, required this.y, this.life = 1.0});
  final double x;
  final double y;
  double life;
}

sealed class RoomDragTarget {
  const RoomDragTarget(this.pos);
  final RoomPos pos;
}

class RoomDragCatTarget extends RoomDragTarget {
  const RoomDragCatTarget(this.catId, super.pos);
  final String catId;
}

class RoomDragItemTarget extends RoomDragTarget {
  const RoomDragItemTarget(this.itemId, super.pos);
  final RoomItemId itemId;
}

sealed class CanvasHitResult {
  const CanvasHitResult();
}

class HitRemoveItem extends CanvasHitResult {
  const HitRemoveItem(this.itemId);
  final RoomItemId itemId;
}

class HitCat extends CanvasHitResult {
  const HitCat(this.catId, this.pos);
  final String catId;
  final RoomPos pos;
}

class HitItem extends CanvasHitResult {
  const HitItem(this.itemId, this.pos);
  final RoomItemId itemId;
  final RoomPos pos;
}

enum EffectiveLighting { morning, afternoon, sunset, night }

EffectiveLighting resolveEffectiveLighting(HouseRoomSpec spec, TimeOfDayMode mode) {
  if (spec.alwaysNight) return EffectiveLighting.night;
  return switch (mode) {
    TimeOfDayMode.morning => EffectiveLighting.morning,
    TimeOfDayMode.sunset => EffectiveLighting.sunset,
    TimeOfDayMode.night => EffectiveLighting.night,
    TimeOfDayMode.auto => _lightingFromClock(DateTime.now().hour),
  };
}

EffectiveLighting _lightingFromClock(int hour) {
  if (hour >= 5 && hour < 12) return EffectiveLighting.morning;
  if (hour >= 12 && hour < 17) return EffectiveLighting.afternoon;
  if (hour >= 17 && hour < 20) return EffectiveLighting.sunset;
  return EffectiveLighting.night;
}

class RoomSceneData {
  const RoomSceneData({
    required this.time,
    required this.roomSpec,
    required this.timeMode,
    required this.cats,
    required this.simCats,
    required this.activeCatId,
    required this.items,
    required this.itemWiggles,
    required this.particles,
    required this.shelfMementos,
    required this.treats,
    required this.laserMode,
    required this.laserPos,
    required this.laserTrail,
    required this.rollingToy,
    required this.decorateMode,
    required this.dragTarget,
    required this.rubbedCatId,
    required this.rubProgress,
    required this.catBubbleCatId,
    required this.catBubbleText,
    required this.petBlinkUntil,
  });

  final double time;
  final HouseRoomSpec roomSpec;
  final TimeOfDayMode timeMode;
  final List<CatEntity> cats;
  final List<SimCat> simCats;
  final String activeCatId;
  final List<PlacedItem> items;
  final Map<RoomItemId, double> itemWiggles;
  final List<RoomParticle> particles;
  final List<MementoMeta> shelfMementos;
  final List<DroppedTreat> treats;
  final bool laserMode;
  final RoomPos? laserPos;
  final List<LaserTrailPoint> laserTrail;
  final RollingToyState? rollingToy;
  final bool decorateMode;
  final RoomDragTarget? dragTarget;
  final String? rubbedCatId;
  final double rubProgress;
  final String? catBubbleCatId;
  final String? catBubbleText;
  final Map<String, double> petBlinkUntil;
}

/// Pure GPU Impeller CustomPainter rendering the full-bleed 9:16 Japanese cat house
/// with time-of-day atmosphere, physical wall-shelf mementos, rug layering, grounded shadows,
/// glowing lanterns, dropped treats, and rub-to-pet heart feedback.
class RoomCanvasPainter extends CustomPainter {
  RoomCanvasPainter({
    required this.repaintSignal,
    required this.sceneProvider,
    required this.cache,
  }) : super(repaint: repaintSignal);

  final Listenable repaintSignal;
  final RoomSceneData Function() sceneProvider;
  final SpriteAtlasCache cache;

  static final Paint _pixelPaint = Paint()..filterQuality = FilterQuality.none;

  @override
  void paint(Canvas canvas, Size size) {
    final scene = sceneProvider();
    final w = size.width;
    final h = size.height;
    final t = scene.time;
    final spec = scene.roomSpec;
    final floor = RoomFloor(spec);
    final lighting = resolveEffectiveLighting(spec, scene.timeMode);
    final isNight = lighting == EffectiveLighting.night;

    // 1. Full-bleed 9:16 Room Background (swaps seamlessly to Rainy Night on Kyoto Living!)
    final bgPath =
        (isNight && spec.nightBgAsset != null) ? spec.nightBgAsset! : spec.bgAsset;
    final bgImg = cache.get(bgPath) ?? cache.get(spec.bgAsset);
    if (bgImg != null) {
      _drawCoverImage(canvas, bgImg, size);
    } else {
      canvas.drawRect(
        Rect.fromLTWH(0, 0, w, h),
        Paint()..color = const Color(0xFFEAD8B8),
      );
    }

    // 2. Time-of-day atmosphere (morning sunbeam, sunset warmth, twilight rain & lantern glow)
    _drawAtmosphere(canvas, size, t, spec, lighting, scene.decorateMode);

    // 3. Physical earned Mementos displayed right on the Kyoto wooden wall shelf!
    if (spec.hasWallShelf && scene.shelfMementos.isNotEmpty) {
      _drawWallShelfMementos(canvas, size, scene.shelfMementos, isNight);
    }

    // 4. Walkable floor trapezoid guide in Decorate Mode
    if (scene.decorateMode) {
      _drawWalkableFloorGuide(canvas, size, spec);
    }

    // 5. Render flat floor rugs strictly UNDERNEATH cats & furniture
    for (final item in scene.items) {
      final meta = kRoomItemMap[item.id]!;
      if (!meta.isRug) continue;
      final drag = scene.dragTarget;
      final isDragging = drag is RoomDragItemTarget && drag.itemId == item.id;
      final ix = isDragging ? drag.pos.x : item.x;
      final iy = isDragging ? drag.pos.y : item.y;
      _drawItem(
        canvas,
        size,
        scene,
        floor,
        _RenderEntry.item(
          sortY: iy,
          item: PlacedItem(id: item.id, x: ix, y: iy),
          isDragging: isDragging,
          extraRotation: 0,
        ),
        isNight: isNight,
      );
    }

    // 6. Dropped crunchy treats on the floor
    if (scene.treats.isNotEmpty) {
      _drawTreats(canvas, size, scene.treats);
    }

    // 7. Build depth-sorted render queue (non-rug items + cats)
    final entries = <_RenderEntry>[];

    for (final item in scene.items) {
      if (kRoomItemMap[item.id]!.isRug) continue;
      final drag = scene.dragTarget;
      final isDragging = drag is RoomDragItemTarget && drag.itemId == item.id;
      var ix = isDragging ? drag.pos.x : item.x;
      var iy = isDragging ? drag.pos.y : item.y;
      var rotation = 0.0;

      if (!isDragging && item.id == RoomItemId.toy && scene.rollingToy != null) {
        ix = scene.rollingToy!.x;
        iy = scene.rollingToy!.y;
        rotation = scene.rollingToy!.rotation;
      }

      entries.add(_RenderEntry.item(
        sortY: isDragging ? 2.0 : iy,
        item: PlacedItem(id: item.id, x: ix, y: iy),
        isDragging: isDragging,
        extraRotation: rotation,
      ));
    }

    for (var idx = 0; idx < scene.cats.length; idx++) {
      final cat = scene.cats[idx];
      SimCat? sim;
      for (final s in scene.simCats) {
        if (s.id == cat.id) {
          sim = s;
          break;
        }
      }
      if (sim == null) continue;
      final drag = scene.dragTarget;
      final isDragging = drag is RoomDragCatTarget && drag.catId == cat.id;
      final cx = isDragging ? drag.pos.x : sim.x;
      final cy = isDragging ? drag.pos.y : sim.y;

      var sortY = isDragging ? 2.1 : cy + 0.005;
      if (!isDragging &&
          sim.targetItemId != null &&
          (sim.behavior == CatBehavior.napping || sim.behavior == CatBehavior.perched)) {
        for (final it in scene.items) {
          if (it.id == sim.targetItemId) {
            sortY = math.max(sortY, it.y + 0.015);
            break;
          }
        }
      }

      entries.add(_RenderEntry.cat(
        sortY: sortY,
        cat: cat,
        sim: sim,
        index: idx,
        x: cx,
        y: cy,
        isDragging: isDragging,
      ));
    }

    entries.sort((a, b) => a.sortY.compareTo(b.sortY));

    for (final entry in entries) {
      if (entry.item != null) {
        _drawItem(canvas, size, scene, floor, entry, isNight: isNight);
      } else {
        _drawCat(canvas, size, scene, floor, entry, isNight: isNight);
      }
    }

    // 8. Live Laser Pointer trail & glowing red dot
    if (scene.laserMode) {
      _drawLaser(canvas, size, t, scene.laserPos, scene.laserTrail);
    }

    // 9. Foreground particles
    _drawParticles(canvas, size, scene.particles);

    // 10. Decorate Mode crisp interior frame
    if (scene.decorateMode) {
      _drawDashedRRect(
        canvas,
        RRect.fromRectAndRadius(
          Rect.fromLTWH(8, 8, w - 16, h - 16),
          const Radius.circular(18),
        ),
        Paint()
          ..color = const Color(0xE8FFFAF0)
          ..strokeWidth = 2.2
          ..style = PaintingStyle.stroke,
      );
    }
  }

  void _drawCoverImage(Canvas canvas, ui.Image img, Size size) {
    final imgW = img.width.toDouble();
    final imgH = img.height.toDouble();
    final imgRatio = imgW / imgH;
    final viewRatio = size.width / size.height;

    double sx = 0, sy = 0, sw = imgW, sh = imgH;
    if (imgRatio > viewRatio) {
      sw = imgH * viewRatio;
      sx = (imgW - sw) * 0.5;
    } else {
      sh = imgW / viewRatio;
      sy = (imgH - sh) * 0.52;
    }

    canvas.drawImageRect(
      img,
      Rect.fromLTWH(sx, sy, sw, sh),
      Rect.fromLTWH(0, 0, size.width, size.height),
      _pixelPaint,
    );
  }

  void _drawWallShelfMementos(
    Canvas canvas,
    Size size,
    List<MementoMeta> mementos,
    bool isNight,
  ) {
    // Matches the exact wooden wall shelf in room-kyoto-9x16.webp / room-night-9x16.webp
    final shelfLeft = size.width * 0.455;
    final shelfRight = size.width * 0.655;
    final shelfY = size.height * 0.376;
    final count = mementos.length;
    final itemSize = (size.width * 0.062).clamp(20.0, 30.0);

    for (var i = 0; i < count; i++) {
      final t = count == 1 ? 0.5 : i / (count - 1);
      final cx = shelfLeft + (shelfRight - shelfLeft) * t;
      final img = cache.get(mementos[i].spriteAsset);
      if (img == null) continue;

      // Tiny contact shadow on wooden shelf
      canvas.drawOval(
        Rect.fromCenter(center: Offset(cx, shelfY), width: itemSize * 0.72, height: 3.5),
        Paint()..color = const Color.fromRGBO(52, 33, 21, 0.32),
      );

      final aspect = img.height / math.max(1, img.width);
      final drawW = itemSize;
      final drawH = drawW * aspect;
      final paint = Paint()
        ..filterQuality = FilterQuality.none
        ..colorFilter = isNight
            ? const ColorFilter.mode(Color.fromRGBO(255, 198, 124, 0.14), BlendMode.srcATop)
            : null;
      canvas.drawImageRect(
        img,
        Rect.fromLTWH(0, 0, img.width.toDouble(), img.height.toDouble()),
        Rect.fromLTWH(cx - drawW * 0.5, shelfY - drawH + 1.5, drawW, drawH),
        paint,
      );
    }
  }

  void _drawTreats(Canvas canvas, Size size, List<DroppedTreat> treats) {
    for (final tr in treats) {
      final cx = tr.x * size.width;
      final cy = tr.y * size.height;
      final hopPx = tr.bounce * size.height;

      canvas.drawOval(
        Rect.fromCenter(center: Offset(cx, cy + 3), width: 11, height: 5),
        Paint()..color = const Color.fromRGBO(52, 33, 21, 0.25),
      );
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromCenter(center: Offset(cx, cy - hopPx), width: 9, height: 7),
          const Radius.circular(3),
        ),
        Paint()..color = const Color(0xFFD98738),
      );
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromCenter(center: Offset(cx, cy - hopPx), width: 9, height: 7),
          const Radius.circular(3),
        ),
        Paint()
          ..color = const Color(0xFF4A3328)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.4,
      );
      canvas.drawRect(
        Rect.fromLTWH(cx - 2, cy - hopPx - 1.5, 3, 2),
        Paint()..color = const Color(0xFFFFDE9E),
      );
    }
  }

  void _drawAtmosphere(
    Canvas canvas,
    Size size,
    double t,
    HouseRoomSpec spec,
    EffectiveLighting lighting,
    bool decorateMode,
  ) {
    final w = size.width;
    final h = size.height;

    if (lighting == EffectiveLighting.morning || lighting == EffectiveLighting.afternoon) {
      final intensity = lighting == EffectiveLighting.morning ? 1.0 : 0.72;
      final alpha = (0.075 + math.sin(t * 0.9) * 0.018) * intensity;
      final beamPath = Path()
        ..moveTo(w * 0.04, h * 0.22)
        ..lineTo(w * 0.42, h * 0.26)
        ..lineTo(w * 0.88, h * 0.92)
        ..lineTo(w * 0.10, h * 0.92)
        ..close();
      final beamPaint = Paint()
        ..shader = ui.Gradient.linear(
          Offset(0, h * 0.22),
          Offset(w * 0.72, h * 0.85),
          [
            Color.fromRGBO(255, 246, 206, alpha * 1.7),
            Color.fromRGBO(255, 238, 185, alpha * 0.85),
            const Color.fromRGBO(255, 238, 185, 0),
          ],
          const [0.0, 0.6, 1.0],
        );
      canvas.drawPath(beamPath, beamPaint);

      for (var i = 0; i < 6; i++) {
        final mx =
            ((w * 0.14 + i * 54 + t * (6 + (i % 3) * 2.4)) % (w * 0.68)) + w * 0.08;
        final my = h * 0.28 + ((i * 64 + math.sin(t * 0.8 + i) * 16) % (h * 0.42));
        final moteA = (0.24 + math.sin(t * 1.8 + i * 1.4) * 0.18).clamp(0.05, 0.5);
        canvas.drawRect(
          Rect.fromLTWH(mx.roundToDouble(), my.roundToDouble(), 2.8, 2.8),
          Paint()..color = Color.fromRGBO(255, 250, 224, moteA),
        );
      }
    } else if (lighting == EffectiveLighting.sunset) {
      // Warm coral-gold sunset glaze across the room
      final sunsetPaint = Paint()
        ..shader = ui.Gradient.linear(
          const Offset(0, 0),
          Offset(w, h),
          const [
            Color.fromRGBO(255, 142, 82, 0.20),
            Color.fromRGBO(236, 112, 92, 0.14),
            Color.fromRGBO(94, 58, 98, 0.18),
          ],
          const [0.0, 0.55, 1.0],
        );
      canvas.drawRect(Rect.fromLTWH(0, 0, w, h), sunsetPaint);
    } else {
      // Night atmosphere
      if (spec.nightBgAsset == null && !spec.alwaysNight) {
        // Subtle twilight indigo tint on daytime rooms when user chooses Night mode
        canvas.drawRect(
          Rect.fromLTWH(0, 0, w, h),
          Paint()..color = const Color.fromRGBO(24, 30, 62, 0.34),
        );
      }

      if (spec.id == HouseRoomId.livingRoom) {
        // Twilight rain streaks outside open shoji door on the left
        final rainPaint = Paint()
          ..color = const Color.fromRGBO(182, 214, 248, 0.46)
          ..strokeWidth = 1.4;
        for (var i = 0; i < 12; i++) {
          final rx = w * 0.08 + ((i * 17 + t * 20) % (w * 0.24));
          final ry = h * 0.28 + ((i * 41 + t * 210) % (h * 0.32));
          canvas.drawLine(Offset(rx, ry), Offset(rx - 4, ry + 13), rainPaint);
        }
      }

      // Warm golden paper-lantern glow across the room
      final pulse = 0.11 + math.sin(t * 2.1) * 0.025;
      final glowPaint = Paint()
        ..shader = ui.Gradient.radial(
          Offset(w * 0.60, h * 0.24),
          w * 0.72,
          [
            Color.fromRGBO(255, 200, 110, pulse * 1.55),
            Color.fromRGBO(255, 170, 82, pulse * 0.5),
            const Color.fromRGBO(255, 170, 82, 0),
          ],
          const [0.0, 0.55, 1.0],
        );
      canvas.drawRect(Rect.fromLTWH(0, 0, w, h), glowPaint);
    }

    if (spec.hasSakura && !decorateMode) {
      for (var i = 0; i < 6; i++) {
        final cycle = (t * (0.10 + (i % 3) * 0.02) + i * 0.21) % 1.0;
        final px = w * 0.08 + cycle * w * 0.46 + math.sin(t * 2.1 + i) * 14;
        final py = h * 0.18 + cycle * h * 0.54;
        final alpha = (math.sin(cycle * math.pi) * 0.85).clamp(0.0, 1.0);
        canvas.save();
        canvas.translate(px, py);
        canvas.rotate(t * 1.5 + i);
        canvas.drawRect(
          const Rect.fromLTWH(-3, -2, 6, 4),
          Paint()..color = Color.fromRGBO(247, 178, 190, alpha),
        );
        canvas.drawRect(
          const Rect.fromLTWH(-2, -1, 3, 2),
          Paint()..color = Color.fromRGBO(255, 224, 232, alpha),
        );
        canvas.restore();
      }
    }
  }

  void _drawWalkableFloorGuide(Canvas canvas, Size size, HouseRoomSpec spec) {
    final w = size.width;
    final h = size.height;
    final floorPath = Path()
      ..moveTo(w * spec.backLeftX, h * spec.floorTopY)
      ..lineTo(w * spec.backRightX, h * spec.floorTopY)
      ..lineTo(w * spec.frontRightX, h * spec.floorBottomY)
      ..lineTo(w * spec.frontLeftX, h * spec.floorBottomY)
      ..close();
    canvas.drawPath(
      floorPath,
      Paint()..color = const Color.fromRGBO(255, 245, 200, 0.14),
    );
    canvas.drawPath(
      floorPath,
      Paint()
        ..color = const Color.fromRGBO(255, 250, 240, 0.65)
        ..strokeWidth = 1.6
        ..style = PaintingStyle.stroke,
    );
  }

  void _drawGroundedShadow(
    Canvas canvas,
    double cx,
    double baseY,
    double radiusX,
    double radiusY, {
    required bool isNight,
    double jumpHeightNorm = 0.0,
  }) {
    final shrink = (1.0 - jumpHeightNorm * 4.2).clamp(0.45, 1.0);
    final rx = radiusX * shrink;
    final ry = radiusY * shrink;

    final castPaint = Paint()
      ..color = isNight
          ? const Color.fromRGBO(22, 16, 30, 0.24)
          : const Color.fromRGBO(62, 42, 28, 0.15)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 4.0);
    canvas.drawOval(
      Rect.fromCenter(
        center: Offset(cx + (isNight ? 3 : 7), baseY + 2),
        width: rx * 2.25,
        height: ry * 1.9,
      ),
      castPaint,
    );

    final aoPaint = Paint()
      ..color = isNight
          ? const Color.fromRGBO(20, 14, 26, 0.36)
          : const Color.fromRGBO(52, 33, 21, 0.28)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 1.6);
    canvas.drawOval(
      Rect.fromCenter(
        center: Offset(cx, baseY),
        width: rx * 1.72,
        height: ry * 1.44,
      ),
      aoPaint,
    );
  }

  void _drawItem(
    Canvas canvas,
    Size size,
    RoomSceneData scene,
    RoomFloor floor,
    _RenderEntry entry, {
    required bool isNight,
  }) {
    final item = entry.item!;
    final meta = kRoomItemMap[item.id]!;
    final img = cache.get(meta.spriteAsset);
    final depthScale = floor.depthScaleForY(item.y);

    final cx = item.x * size.width;
    final cy = item.y * size.height;
    final drawW = meta.widthFraction * size.width * depthScale * (entry.isDragging ? 1.08 : 1.0);
    final aspect = img != null ? img.height / math.max(1, img.width) : 1.0;
    final drawH = drawW * aspect;
    final baseY = cy + drawH * (meta.isRug ? 0.32 : 0.40);

    if (!meta.isRug) {
      _drawGroundedShadow(
        canvas,
        cx,
        baseY,
        drawW * 0.45,
        math.max(4.5, drawH * 0.13),
        isNight: isNight,
        jumpHeightNorm: entry.isDragging ? 0.06 : 0.0,
      );
    }

    // Warm golden glow aura for Kotatsu, Andon Lantern, Bamboo Lamp, & Hibachi!
    if (meta.hasWarmGlow && !scene.decorateMode) {
      final nightBoost = isNight ? 1.55 : 0.9;
      final pulse = (0.20 + math.sin(scene.time * 2.4 + item.x * 5) * 0.05) * nightBoost;
      final glowCenter = item.id == RoomItemId.kotatsu
          ? Offset(cx, baseY - 2)
          : Offset(cx, baseY - drawH * 0.48);
      final glowRadius = drawW * (isNight ? 0.95 : 0.62);
      final glowPaint = Paint()
        ..shader = ui.Gradient.radial(
          glowCenter,
          glowRadius,
          [
            Color.fromRGBO(255, 174, 72, pulse.clamp(0.0, 0.48)),
            const Color.fromRGBO(255, 146, 54, 0),
          ],
        );
      canvas.drawCircle(glowCenter, glowRadius, glowPaint);
    }

    final wiggle = scene.itemWiggles[item.id] ?? 0.0;
    var rot = entry.extraRotation;
    var sx = 1.0;
    var sy = 1.0;
    if (wiggle > 0) {
      final p = wiggle / 0.45;
      rot += math.sin(p * math.pi * 4) * 0.14 * p;
      sx = 1.0 + math.sin(p * math.pi * 2) * 0.07;
      sy = 1.0 - math.sin(p * math.pi * 2) * 0.05;
    } else if ((item.id == RoomItemId.teaser || item.id == RoomItemId.bellStand) &&
        !scene.decorateMode) {
      rot = math.sin(scene.time * 2.5) * 0.045;
    }

    canvas.save();
    canvas.translate(cx, item.id == RoomItemId.toy && entry.extraRotation != 0 ? cy : baseY);
    canvas.rotate(rot);
    canvas.scale(sx, sy);

    final topOffset =
        item.id == RoomItemId.toy && entry.extraRotation != 0 ? -drawH * 0.5 : -drawH * 0.92;
    if (img != null) {
      final paint = Paint()
        ..filterQuality = FilterQuality.none
        ..colorFilter = isNight && !meta.hasWarmGlow
            ? const ColorFilter.mode(Color.fromRGBO(255, 190, 118, 0.10), BlendMode.srcATop)
            : null;
      canvas.drawImageRect(
        img,
        Rect.fromLTWH(0, 0, img.width.toDouble(), img.height.toDouble()),
        Rect.fromLTWH(-drawW * 0.5, topOffset, drawW, drawH),
        paint,
      );
    }

    // Animated water ripples on Fountain
    if (item.id == RoomItemId.water && !scene.decorateMode) {
      final rippleR = ((scene.time * 12) % 10) + 2.5;
      final rippleA = ((1.0 - rippleR / 13.0) * 0.7).clamp(0.0, 0.7);
      canvas.drawOval(
        Rect.fromCenter(
          center: Offset(drawW * 0.08, -drawH * 0.34),
          width: rippleR * 2,
          height: rippleR * 0.9,
        ),
        Paint()
          ..color = Color.fromRGBO(232, 250, 255, rippleA)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.4,
      );
    }

    // Floating tiny musical note above Lo-Fi Vinyl Player!
    if (meta.emitsMusic && !scene.decorateMode) {
      final phase = (scene.time * 0.45) % 1.0;
      final noteY = -drawH * 0.95 - phase * 26;
      final noteX = math.sin(scene.time * 2.6) * 7;
      final alpha = math.sin(phase * math.pi).clamp(0.0, 0.9);
      final tp = TextPainter(
        text: TextSpan(
          text: '♪',
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w900,
            color: Color.fromRGBO(217, 98, 54, alpha),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(noteX - tp.width / 2, noteY));
    }

    canvas.restore();

    if (scene.decorateMode) {
      final rect = Rect.fromLTWH(
        cx - drawW * 0.5 - 3,
        baseY - drawH * 0.93 - 2,
        drawW + 6,
        drawH + 5,
      );
      _drawDashedRRect(
        canvas,
        RRect.fromRectAndRadius(rect, const Radius.circular(9)),
        Paint()
          ..color = entry.isDragging
              ? const Color(0xFFD96236)
              : const Color(0xECFFFAF0)
          ..strokeWidth = 2.0
          ..style = PaintingStyle.stroke,
      );

      if (!entry.isDragging) {
        final bx = rect.right;
        final by = rect.top;
        canvas.drawCircle(Offset(bx, by), 10.0, Paint()..color = const Color(0xFFC93B37));
        canvas.drawCircle(
          Offset(bx, by),
          10.0,
          Paint()
            ..color = const Color(0xFF4A3328)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2.0,
        );
        final xPaint = Paint()
          ..color = Colors.white
          ..strokeWidth = 2.0
          ..strokeCap = StrokeCap.round;
        canvas.drawLine(Offset(bx - 3.3, by - 3.3), Offset(bx + 3.3, by + 3.3), xPaint);
        canvas.drawLine(Offset(bx + 3.3, by - 3.3), Offset(bx - 3.3, by + 3.3), xPaint);
      }
    }
  }

  void _drawCat(
    Canvas canvas,
    Size size,
    RoomSceneData scene,
    RoomFloor floor,
    _RenderEntry entry, {
    required bool isNight,
  }) {
    final cat = entry.cat!;
    final sim = entry.sim!;
    final isBeingRubbed = scene.rubbedCatId == cat.id;
    final pose = scene.decorateMode
        ? CatPose.sit
        : sim.resolvePose(
            scene.time,
            scene.petBlinkUntil[cat.id] ?? 0.0,
            isBeingRubbed: isBeingRubbed,
          );
    final img = cache.get(cat.coat.spriteAsset(pose)) ??
        cache.get(cat.coat.spriteAsset(CatPose.sit));

    final depthScale = floor.depthScaleForY(entry.y);
    final inNest = pose == CatPose.sleep &&
        (sim.targetItemId == RoomItemId.bed ||
            sim.targetItemId == RoomItemId.box ||
            sim.targetItemId == RoomItemId.wickerBed ||
            sim.targetItemId == RoomItemId.cloudBed);
    final baseFrac = entry.index == 0 ? 0.23 : 0.21;
    final widthFrac = inNest ? 0.195 : (pose == CatPose.sleep ? baseFrac + 0.015 : baseFrac);

    final cx = entry.x * size.width;
    final groundY = entry.y * size.height;
    final jumpPx = scene.decorateMode ? 0.0 : sim.jumpHeight * size.height;

    final drawW = widthFrac * size.width * depthScale * (entry.isDragging ? 1.09 : 1.0);
    final aspect = img != null ? img.height / math.max(1, img.width) : 1.0;
    final drawH = drawW * aspect;
    final footY = groundY + drawH * 0.36;

    _drawGroundedShadow(
      canvas,
      cx,
      footY,
      drawW * 0.42,
      math.max(4.5, drawH * 0.125),
      isNight: isNight,
      jumpHeightNorm: entry.isDragging ? 0.06 : sim.jumpHeight,
    );

    // Warm rub-to-pet purr aura ring around cat while stroking finger!
    if (isBeingRubbed && scene.rubProgress > 0.02) {
      final auraCenter = Offset(cx, footY - drawH * 0.46);
      final auraRadius = drawW * 0.62;
      canvas.drawCircle(
        auraCenter,
        auraRadius,
        Paint()
          ..shader = ui.Gradient.radial(
            auraCenter,
            auraRadius,
            [
              Color.fromRGBO(255, 130, 146, 0.26 * scene.rubProgress),
              const Color.fromRGBO(255, 130, 146, 0),
            ],
          ),
      );
      final arcRect = Rect.fromCircle(center: auraCenter, radius: drawW * 0.56);
      canvas.drawArc(
        arcRect,
        -math.pi / 2,
        math.pi * 2 * scene.rubProgress.clamp(0.0, 1.0),
        false,
        Paint()
          ..color = const Color(0xFFE05263)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3.5
          ..strokeCap = StrokeCap.round,
      );
    }

    final flipX = ((pose == CatPose.walk1 ||
                pose == CatPose.walk2 ||
                pose == CatPose.eat ||
                pose == CatPose.pounce) &&
            !sim.facingRight)
        ? -1.0
        : 1.0;

    var sx = flipX;
    var sy = 1.0;
    var rot = 0.0;

    if (!scene.decorateMode) {
      if (isBeingRubbed) {
        final purr = math.sin(scene.time * 24.0) * 0.028;
        sx = flipX * (1.04 + purr);
        sy = 0.97 - purr;
      } else if (pose == CatPose.sleep) {
        final b = math.sin(scene.time * 2.1 + entry.index) * 0.035;
        sx = flipX * (1.0 + b);
        sy = 1.0 - b * 0.85;
      } else if (pose == CatPose.walk1 || pose == CatPose.walk2) {
        final stride = math.sin(sim.animTime * 14.0);
        rot = stride * 0.042 * flipX;
        sy = 1.0 + stride.abs() * 0.035;
        sx = flipX * (1.0 - stride.abs() * 0.024);
      } else if (sim.behavior == CatBehavior.eating ||
          sim.behavior == CatBehavior.drinking) {
        final dip = math.sin(sim.animTime * 7.5);
        rot = dip * 0.055 * flipX;
        sy = 1.0 - math.max(0.0, dip) * 0.04;
      } else if (sim.behavior == CatBehavior.playing ||
          sim.behavior == CatBehavior.scratching) {
        final sw = math.sin(sim.animTime * 11.0);
        rot = sw * 0.08 * flipX;
        sy = 1.0 + sw.abs() * 0.055;
      } else {
        final b = math.sin(scene.time * 2.4 + entry.index * 1.1) * 0.02;
        sx = flipX * (1.0 + b);
        sy = 1.0 - b;
      }
    }

    canvas.save();
    canvas.translate(cx, footY - jumpPx);
    canvas.rotate(rot);
    canvas.scale(sx, sy);

    if (img != null) {
      final paint = Paint()
        ..filterQuality = FilterQuality.none
        ..colorFilter = isNight
            ? const ColorFilter.mode(Color.fromRGBO(255, 192, 120, 0.09), BlendMode.srcATop)
            : null;
      canvas.drawImageRect(
        img,
        Rect.fromLTWH(0, 0, img.width.toDouble(), img.height.toDouble()),
        Rect.fromLTWH(-drawW * 0.5, -drawH * 0.94, drawW, drawH),
        paint,
      );
    }
    canvas.restore();

    if (scene.decorateMode) {
      _drawDashedRRect(
        canvas,
        RRect.fromRectAndRadius(
          Rect.fromLTWH(cx - drawW * 0.5 - 3, footY - drawH * 0.95 - 2, drawW + 6, drawH + 5),
          const Radius.circular(11),
        ),
        Paint()
          ..color = const Color(0xFFD96236)
          ..strokeWidth = 2.2
          ..style = PaintingStyle.stroke,
      );
    }

    if (scene.cats.length > 1 || scene.decorateMode) {
      final isSelected = cat.id == scene.activeCatId;
      _drawPillLabel(
        canvas,
        text: cat.name,
        center: Offset(cx, footY + 12),
        bg: isSelected ? const Color(0xFFD96236) : const Color(0xF0FFFAF0),
        fg: isSelected ? Colors.white : const Color(0xFF3A261B),
        fontSize: 10.5,
      );
    }

    final bubbleText = !scene.decorateMode
        ? (scene.catBubbleCatId == cat.id ? scene.catBubbleText : sim.emoteText)
        : null;
    if (bubbleText != null && bubbleText.isNotEmpty) {
      final by = (footY - jumpPx - drawH - 18).clamp(86.0, size.height - 20);
      _drawPillLabel(
        canvas,
        text: bubbleText,
        center: Offset(cx.clamp(62.0, size.width - 62.0), by),
        bg: const Color(0xFFFFFAF0),
        fg: const Color(0xFF3A261B),
        fontSize: 11,
      );
    }
  }

  void _drawPillLabel(
    Canvas canvas, {
    required String text,
    required Offset center,
    required Color bg,
    required Color fg,
    required double fontSize,
  }) {
    final tp = TextPainter(
      text: TextSpan(
        text: text,
        style: TextStyle(
          color: fg,
          fontSize: fontSize,
          fontWeight: FontWeight.w800,
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();

    final pw = tp.width + 16;
    final ph = tp.height + 8;
    final rect = Rect.fromCenter(center: center, width: pw, height: ph);
    final rrect = RRect.fromRectAndRadius(rect, const Radius.circular(10));

    canvas.drawRRect(
      rrect.shift(const Offset(0, 2)),
      Paint()..color = const Color(0xFF4A3328),
    );
    canvas.drawRRect(rrect, Paint()..color = bg);
    canvas.drawRRect(
      rrect,
      Paint()
        ..color = const Color(0xFF4A3328)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.8,
    );
    tp.paint(canvas, Offset(rect.left + 8, rect.top + 4));
  }

  void _drawLaser(
    Canvas canvas,
    Size size,
    double t,
    RoomPos? pos,
    List<LaserTrailPoint> trail,
  ) {
    if (trail.length > 1) {
      for (var i = 1; i < trail.length; i++) {
        final a = trail[i - 1];
        final b = trail[i];
        canvas.drawLine(
          Offset(a.x * size.width, a.y * size.height),
          Offset(b.x * size.width, b.y * size.height),
          Paint()
            ..color = Color.fromRGBO(255, 59, 48, (b.life * 0.55).clamp(0.0, 0.55))
            ..strokeWidth = 3.6 * b.life
            ..strokeCap = StrokeCap.round,
        );
      }
    }

    if (pos != null) {
      final center = Offset(pos.x * size.width, pos.y * size.height);
      final pulse = 1.0 + math.sin(t * 14.0) * 0.16;
      canvas.drawCircle(
        center,
        15 * pulse,
        Paint()
          ..shader = ui.Gradient.radial(center, 15 * pulse, const [
            Color.fromRGBO(255, 59, 48, 0.8),
            Color.fromRGBO(255, 59, 48, 0.25),
            Color.fromRGBO(255, 59, 48, 0),
          ], const [
            0.0,
            0.5,
            1.0,
          ]),
      );
      canvas.drawCircle(center, 4.8 * pulse, Paint()..color = const Color(0xFFFF3B30));
      canvas.drawCircle(center, 2.0, Paint()..color = Colors.white);
    }
  }

  void _drawParticles(Canvas canvas, Size size, List<RoomParticle> particles) {
    for (final p in particles) {
      final alpha = (p.life / math.max(0.01, p.maxLife)).clamp(0.0, 1.0);
      final px = p.x * size.width;
      final py = p.y * size.height;

      if (p.kind == ParticleKind.ripple) {
        final r = 5.0 + (1.0 - alpha) * 20.0;
        canvas.drawOval(
          Rect.fromCenter(center: Offset(px, py), width: r * 2, height: r * 1.1),
          Paint()
            ..color = Color.fromRGBO(255, 250, 240, alpha)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2.2,
        );
      } else if (p.kind == ParticleKind.text && p.text != null) {
        final strokeTp = TextPainter(
          text: TextSpan(
            text: p.text,
            style: TextStyle(
              fontSize: p.size,
              fontWeight: FontWeight.w900,
              foreground: Paint()
                ..style = PaintingStyle.stroke
                ..strokeWidth = 3.0
                ..color = Color.fromRGBO(74, 51, 40, alpha),
            ),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        final fillTp = TextPainter(
          text: TextSpan(
            text: p.text,
            style: TextStyle(
              fontSize: p.size,
              fontWeight: FontWeight.w900,
              color: p.color.withValues(alpha: alpha),
            ),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        final pos = Offset(px - fillTp.width / 2, py - fillTp.height / 2);
        strokeTp.paint(canvas, pos);
        fillTp.paint(canvas, pos);
      } else {
        final s = p.size * (p.kind == ParticleKind.dust ? 0.6 + alpha * 0.6 : 1.0);
        canvas.drawRect(
          Rect.fromCenter(center: Offset(px, py), width: s, height: s),
          Paint()..color = p.color.withValues(alpha: alpha),
        );
      }
    }
  }

  void _drawDashedRRect(Canvas canvas, RRect rrect, Paint paint) {
    final path = Path()..addRRect(rrect);
    for (final metric in path.computeMetrics()) {
      var dist = 0.0;
      const dash = 6.0;
      const gap = 4.5;
      while (dist < metric.length) {
        final end = math.min(dist + dash, metric.length);
        canvas.drawPath(metric.extractPath(dist, end), paint);
        dist += dash + gap;
      }
    }
  }

  @override
  bool shouldRepaint(covariant RoomCanvasPainter oldDelegate) => false;
}

CanvasHitResult? hitTestRoom({
  required Offset localOffset,
  required Size size,
  required RoomSceneData scene,
  required SpriteAtlasCache cache,
}) {
  final floor = RoomFloor(scene.roomSpec);
  final px = localOffset.dx;
  final py = localOffset.dy;

  if (scene.decorateMode) {
    for (final item in scene.items.reversed) {
      final meta = kRoomItemMap[item.id]!;
      final img = cache.get(meta.spriteAsset);
      final depthScale = floor.depthScaleForY(item.y);
      final drawW = meta.widthFraction * size.width * depthScale;
      final drawH = drawW * (img != null ? img.height / math.max(1, img.width) : 1.0);
      final cx = item.x * size.width;
      final baseY = item.y * size.height + drawH * (meta.isRug ? 0.32 : 0.40);
      final bx = cx + drawW * 0.5 + 3;
      final by = baseY - drawH * 0.93 - 2;
      if ((Offset(px, py) - Offset(bx, by)).distance <= 18) {
        return HitRemoveItem(item.id);
      }
    }
  }

  // Front-most cat first
  final sortedCats = <(int, CatEntity, SimCat)>[];
  for (var i = 0; i < scene.cats.length; i++) {
    final cat = scene.cats[i];
    for (final s in scene.simCats) {
      if (s.id == cat.id) {
        sortedCats.add((i, cat, s));
        break;
      }
    }
  }
  sortedCats.sort((a, b) => b.$3.y.compareTo(a.$3.y));

  for (final (idx, _, sim) in sortedCats) {
    final depthScale = floor.depthScaleForY(sim.y);
    final drawW = (idx == 0 ? 0.23 : 0.21) * size.width * depthScale;
    final cx = sim.x * size.width;
    final cy = (sim.y - (scene.decorateMode ? 0 : sim.jumpHeight)) * size.height;
    if ((px - cx).abs() <= drawW * 0.54 && (py - cy).abs() <= drawW * 0.56) {
      return HitCat(sim.id, RoomPos(sim.x, sim.y));
    }
  }

  // Front-most non-rug item next, rugs last
  final sortedItems = List<PlacedItem>.from(scene.items)
    ..sort((a, b) {
      final aRug = kRoomItemMap[a.id]!.isRug ? 0 : 1;
      final bRug = kRoomItemMap[b.id]!.isRug ? 0 : 1;
      if (aRug != bRug) return bRug.compareTo(aRug);
      return b.y.compareTo(a.y);
    });

  for (final item in sortedItems) {
    final meta = kRoomItemMap[item.id]!;
    final img = cache.get(meta.spriteAsset);
    final depthScale = floor.depthScaleForY(item.y);
    final drawW = meta.widthFraction * size.width * depthScale;
    final drawH = drawW * (img != null ? img.height / math.max(1, img.width) : 1.0);
    final ix = (item.id == RoomItemId.toy && scene.rollingToy != null)
        ? scene.rollingToy!.x
        : item.x;
    final iy = (item.id == RoomItemId.toy && scene.rollingToy != null)
        ? scene.rollingToy!.y
        : item.y;
    final cx = ix * size.width;
    final cy = iy * size.height;
    if ((px - cx).abs() <= drawW * 0.54 && (py - cy).abs() <= drawH * 0.54) {
      return HitItem(item.id, RoomPos(ix, iy));
    }
  }

  return null;
}

class _RenderEntry {
  const _RenderEntry.item({
    required this.sortY,
    required this.item,
    required this.isDragging,
    required this.extraRotation,
  })  : cat = null,
        sim = null,
        index = 0,
        x = 0,
        y = 0;

  const _RenderEntry.cat({
    required this.sortY,
    required this.cat,
    required this.sim,
    required this.index,
    required this.x,
    required this.y,
    required this.isDragging,
  })  : item = null,
        extraRotation = 0;

  final double sortY;
  final PlacedItem? item;
  final CatEntity? cat;
  final SimCat? sim;
  final int index;
  final double x;
  final double y;
  final bool isDragging;
  final double extraRotation;
}
