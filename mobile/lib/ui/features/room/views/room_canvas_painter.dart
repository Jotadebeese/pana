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

class RoomSceneData {
  const RoomSceneData({
    required this.time,
    required this.themeSpec,
    required this.cats,
    required this.simCats,
    required this.activeCatId,
    required this.items,
    required this.itemWiggles,
    required this.particles,
    required this.laserMode,
    required this.laserPos,
    required this.laserTrail,
    required this.rollingToy,
    required this.decorateMode,
    required this.dragTarget,
    required this.catBubbleCatId,
    required this.catBubbleText,
    required this.petBlinkUntil,
  });

  final double time;
  final RoomThemeSpec themeSpec;
  final List<CatEntity> cats;
  final List<SimCat> simCats;
  final String activeCatId;
  final List<PlacedItem> items;
  final Map<RoomItemId, double> itemWiggles;
  final List<RoomParticle> particles;
  final bool laserMode;
  final RoomPos? laserPos;
  final List<LaserTrailPoint> laserTrail;
  final RollingToyState? rollingToy;
  final bool decorateMode;
  final RoomDragTarget? dragTarget;
  final String? catBubbleCatId;
  final String? catBubbleText;
  final Map<String, double> petBlinkUntil;
}

/// Pure GPU Impeller CustomPainter rendering the entire 60/120fps pixel-art world
/// with perspective depth scaling, grounded dual-layer shadows, and live ambient lighting.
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
    final spec = scene.themeSpec;
    final floor = RoomFloor(spec);

    // 1. Background room artwork (crisp pixel cover crop biased slightly toward floor)
    final bgImg = cache.get(spec.bgAsset);
    if (bgImg != null) {
      _drawCoverImage(canvas, bgImg, size);
    } else {
      canvas.drawRect(
        Rect.fromLTWH(0, 0, w, h),
        Paint()..color = const Color(0xFFEAD8B8),
      );
    }

    // 2. Ambient sunbeam / golden motes / twilight rain / sakura petals
    _drawAtmosphere(canvas, size, t, spec, scene.decorateMode);

    // 3. In Decorate Mode, show a clean subtle golden floor trapezoid so placement is obvious!
    if (scene.decorateMode) {
      _drawWalkableFloorGuide(canvas, size, spec);
    }

    // 4. Build depth-sorted render queue (items + cats)
    final entries = <_RenderEntry>[];

    for (final item in scene.items) {
      final drag = scene.dragTarget;
      final isDragging = drag is RoomDragItemTarget && drag.itemId == item.id;
      double ix = isDragging ? drag.pos.x : item.x;
      double iy = isDragging ? drag.pos.y : item.y;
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

    // 5. Render depth-sorted grounded items and animated multi-frame cats
    for (final entry in entries) {
      if (entry.item != null) {
        _drawItem(canvas, size, scene, floor, entry);
      } else {
        _drawCat(canvas, size, scene, floor, entry);
      }
    }

    // 6. Live Laser Pointer trail & glowing red dot
    if (scene.laserMode) {
      _drawLaser(canvas, size, t, scene.laserPos, scene.laserTrail);
    }

    // 7. Foreground particles (hearts, Zzz, water splashes, paw dust, floor ripples)
    _drawParticles(canvas, size, scene.particles);

    // 8. Decorate mode crisp interior frame
    if (scene.decorateMode) {
      _drawDashedRRect(
        canvas,
        RRect.fromRectAndRadius(
          Rect.fromLTWH(8, 8, w - 16, h - 16),
          const Radius.circular(14),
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
      sy = (imgH - sh) * 0.56;
    }

    canvas.drawImageRect(
      img,
      Rect.fromLTWH(sx, sy, sw, sh),
      Rect.fromLTWH(0, 0, size.width, size.height),
      _pixelPaint,
    );
  }

  void _drawAtmosphere(
    Canvas canvas,
    Size size,
    double t,
    RoomThemeSpec spec,
    bool decorateMode,
  ) {
    final w = size.width;
    final h = size.height;

    if (!spec.isNight) {
      // Soft sunlit diagonal beam from open shoji sliding doors
      final alpha = 0.08 + math.sin(t * 0.9) * 0.02;
      final beamPath = Path()
        ..moveTo(w * 0.08, h * 0.10)
        ..lineTo(w * 0.48, h * 0.14)
        ..lineTo(w * 0.88, h * 0.96)
        ..lineTo(w * 0.14, h * 0.96)
        ..close();
      final beamPaint = Paint()
        ..shader = ui.Gradient.linear(
          Offset(0, h * 0.12),
          Offset(w * 0.72, h * 0.85),
          [
            Color.fromRGBO(255, 246, 206, alpha * 1.7),
            Color.fromRGBO(255, 238, 185, alpha * 0.85),
            const Color.fromRGBO(255, 238, 185, 0),
          ],
          const [0.0, 0.6, 1.0],
        );
      canvas.drawPath(beamPath, beamPaint);

      // Drifting golden sunlit dust motes
      for (var i = 0; i < 6; i++) {
        final mx =
            ((w * 0.18 + i * 52 + t * (6 + (i % 3) * 2.4)) % (w * 0.64)) + w * 0.08;
        final my = h * 0.24 + ((i * 55 + math.sin(t * 0.8 + i) * 16) % (h * 0.44));
        final moteA = (0.24 + math.sin(t * 1.8 + i * 1.4) * 0.18).clamp(0.05, 0.5);
        canvas.drawRect(
          Rect.fromLTWH(mx.roundToDouble(), my.roundToDouble(), 2.8, 2.8),
          Paint()..color = Color.fromRGBO(255, 250, 224, moteA),
        );
      }
    } else {
      // Twilight rain outside the shoji opening on the left
      final rainPaint = Paint()
        ..color = const Color.fromRGBO(182, 214, 248, 0.48)
        ..strokeWidth = 1.4;
      for (var i = 0; i < 12; i++) {
        final rx = w * 0.10 + ((i * 19 + t * 22) % (w * 0.34));
        final ry = h * 0.12 + ((i * 47 + t * 220) % (h * 0.42));
        canvas.drawLine(Offset(rx, ry), Offset(rx - 4, ry + 13), rainPaint);
      }

      // Warm golden paper-lantern glow across the room
      final pulse = 0.12 + math.sin(t * 2.1) * 0.025;
      final glowPaint = Paint()
        ..shader = ui.Gradient.radial(
          Offset(w * 0.58, h * 0.32),
          w * 0.68,
          [
            Color.fromRGBO(255, 200, 110, pulse * 1.6),
            Color.fromRGBO(255, 170, 82, pulse * 0.55),
            const Color.fromRGBO(255, 170, 82, 0),
          ],
          const [0.0, 0.55, 1.0],
        );
      canvas.drawRect(Rect.fromLTWH(0, 0, w, h), glowPaint);
    }

    if (spec.hasSakura && !decorateMode) {
      for (var i = 0; i < 5; i++) {
        final cycle = (t * (0.11 + (i % 3) * 0.02) + i * 0.23) % 1.0;
        final px = w * 0.12 + cycle * w * 0.42 + math.sin(t * 2.2 + i) * 14;
        final py = h * 0.14 + cycle * h * 0.54;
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

  void _drawWalkableFloorGuide(Canvas canvas, Size size, RoomThemeSpec spec) {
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

    // 1. Soft directional sunlight shadow cast away from left window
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

    // 2. Tight dark ambient-occlusion floor contact oval right under paws/base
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
    _RenderEntry entry,
  ) {
    final item = entry.item!;
    final meta = kRoomItemMap[item.id]!;
    final img = cache.get(meta.spriteAsset);
    final depthScale = floor.depthScaleForY(item.y);

    final cx = item.x * size.width;
    final cy = item.y * size.height;
    final drawW = meta.widthFraction * size.width * depthScale * (entry.isDragging ? 1.08 : 1.0);
    final aspect = img != null ? img.height / math.max(1, img.width) : 1.0;
    final drawH = drawW * aspect;
    final baseY = cy + drawH * 0.40;

    _drawGroundedShadow(
      canvas,
      cx,
      baseY,
      drawW * 0.45,
      math.max(4.5, drawH * 0.13),
      isNight: scene.themeSpec.isNight,
      jumpHeightNorm: entry.isDragging ? 0.06 : 0.0,
    );

    // Warm Kotatsu glowing under-blanket heat aura
    if (item.id == RoomItemId.kotatsu && !scene.decorateMode) {
      final pulse = 0.22 + math.sin(scene.time * 2.4) * 0.06;
      final glowPaint = Paint()
        ..shader = ui.Gradient.radial(
          Offset(cx, baseY - 2),
          drawW * 0.56,
          [
            Color.fromRGBO(255, 146, 54, pulse),
            const Color.fromRGBO(255, 146, 54, 0),
          ],
        );
      canvas.drawOval(
        Rect.fromCenter(center: Offset(cx, baseY), width: drawW * 1.1, height: drawH * 0.52),
        glowPaint,
      );
    }

    // Per-item lively animation (wiggle, feather spring sway, or rolling toy spin)
    final wiggle = scene.itemWiggles[item.id] ?? 0.0;
    var rot = entry.extraRotation;
    var sx = 1.0;
    var sy = 1.0;
    if (wiggle > 0) {
      final p = wiggle / 0.45;
      rot += math.sin(p * math.pi * 4) * 0.14 * p;
      sx = 1.0 + math.sin(p * math.pi * 2) * 0.07;
      sy = 1.0 - math.sin(p * math.pi * 2) * 0.05;
    } else if (item.id == RoomItemId.teaser && !scene.decorateMode) {
      rot = math.sin(scene.time * 2.5) * 0.055;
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
        ..colorFilter = scene.themeSpec.isNight
            ? const ColorFilter.mode(Color.fromRGBO(255, 190, 118, 0.10), BlendMode.srcATop)
            : null;
      canvas.drawImageRect(
        img,
        Rect.fromLTWH(0, 0, img.width.toDouble(), img.height.toDouble()),
        Rect.fromLTWH(-drawW * 0.5, topOffset, drawW, drawH),
        paint,
      );
    }

    // Animated rippling water & glint on Water Fountain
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
      if (math.sin(scene.time * 5.2) > 0.3) {
        canvas.drawRect(
          Rect.fromLTWH(-drawW * 0.06, -drawH * 0.55, 2.8, 2.8),
          Paint()..color = Colors.white,
        );
      }
    }

    canvas.restore();

    // Decorate Mode grab ring + crisp red × remove button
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
        canvas.drawCircle(Offset(bx, by), 9.5, Paint()..color = const Color(0xFFC93B37));
        canvas.drawCircle(
          Offset(bx, by),
          9.5,
          Paint()
            ..color = const Color(0xFF4A3328)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2.0,
        );
        final xPaint = Paint()
          ..color = Colors.white
          ..strokeWidth = 2.0
          ..strokeCap = StrokeCap.round;
        canvas.drawLine(Offset(bx - 3.2, by - 3.2), Offset(bx + 3.2, by + 3.2), xPaint);
        canvas.drawLine(Offset(bx + 3.2, by - 3.2), Offset(bx - 3.2, by + 3.2), xPaint);
      }
    }
  }

  void _drawCat(
    Canvas canvas,
    Size size,
    RoomSceneData scene,
    RoomFloor floor,
    _RenderEntry entry,
  ) {
    final cat = entry.cat!;
    final sim = entry.sim!;
    final pose = scene.decorateMode
        ? CatPose.sit
        : sim.resolvePose(scene.time, scene.petBlinkUntil[cat.id] ?? 0.0);
    final img = cache.get(cat.coat.spriteAsset(pose)) ??
        cache.get(cat.coat.spriteAsset(CatPose.sit));

    final depthScale = floor.depthScaleForY(entry.y);
    final inNest = pose == CatPose.sleep &&
        (sim.targetItemId == RoomItemId.bed || sim.targetItemId == RoomItemId.box);
    final baseFrac = entry.index == 0 ? 0.225 : 0.205;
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
      isNight: scene.themeSpec.isNight,
      jumpHeightNorm: entry.isDragging ? 0.06 : sim.jumpHeight,
    );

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
      if (pose == CatPose.sleep) {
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
        ..colorFilter = scene.themeSpec.isNight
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

    // Nameplate pill in multi-cat or Decorate Mode
    if (scene.cats.length > 1 || scene.decorateMode) {
      final isSelected = cat.id == scene.activeCatId;
      _drawPillLabel(
        canvas,
        text: cat.name,
        center: Offset(cx, footY + 11),
        bg: isSelected ? const Color(0xFFD96236) : const Color(0xF0FFFAF0),
        fg: isSelected ? Colors.white : const Color(0xFF3A261B),
        fontSize: 10,
      );
    }

    // Speech / Emote bubble above cat
    final bubbleText = !scene.decorateMode
        ? (scene.catBubbleCatId == cat.id ? scene.catBubbleText : sim.emoteText)
        : null;
    if (bubbleText != null && bubbleText.isNotEmpty) {
      final by = (footY - jumpPx - drawH - 18).clamp(52.0, size.height - 20);
      _drawPillLabel(
        canvas,
        text: bubbleText,
        center: Offset(cx.clamp(56.0, size.width - 56.0), by),
        bg: const Color(0xFFFFFAF0),
        fg: const Color(0xFF3A261B),
        fontSize: 10.5,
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
          fontFamily: 'monospace',
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();

    final pw = tp.width + 14;
    final ph = tp.height + 8;
    final rect = Rect.fromCenter(center: center, width: pw, height: ph);
    final rrect = RRect.fromRectAndRadius(rect, const Radius.circular(8));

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
    tp.paint(canvas, Offset(rect.left + 7, rect.top + 4));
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
              fontFamily: 'monospace',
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
              fontFamily: 'monospace',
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
  final floor = RoomFloor(scene.themeSpec);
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
      final baseY = item.y * size.height + drawH * 0.40;
      final bx = cx + drawW * 0.5 + 3;
      final by = baseY - drawH * 0.93 - 2;
      if ((Offset(px, py) - Offset(bx, by)).distance <= 17) {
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
    final drawW = (idx == 0 ? 0.225 : 0.205) * size.width * depthScale;
    final cx = sim.x * size.width;
    final cy = (sim.y - (scene.decorateMode ? 0 : sim.jumpHeight)) * size.height;
    if ((px - cx).abs() <= drawW * 0.52 && (py - cy).abs() <= drawW * 0.54) {
      return HitCat(sim.id, RoomPos(sim.x, sim.y));
    }
  }

  // Front-most item next
  final sortedItems = List<PlacedItem>.from(scene.items)
    ..sort((a, b) => b.y.compareTo(a.y));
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
