import '../models/room_item.dart';

/// Unified 3D room floor projection & boundary contract.
///
/// Maps normalized [RoomPos] (0..1) cleanly onto our Blender 3D miniature room
/// interior floor (`Y = 0.0`, `X ∈ [-1.76, +1.76]`, `Z ∈ [-1.50, +1.50]`) so
/// every cat, furniture piece, rolling 3D toy, and treat shares ONE exact
/// 3D world space with zero wall clipping or floating.
class RoomFloor {
  const RoomFloor(this.spec);

  final HouseRoomSpec spec;

  /// Safe walkable half-extents in 3D world meters (walls sit at ±2.10 X, ±1.90 Z).
  static const double worldHalfWidth = 1.74;
  static const double worldHalfDepth = 1.48;

  double _depthT(double y) {
    final span = spec.floorBottomY - spec.floorTopY;
    if (span <= 0.001) return 0.5;
    return ((y - spec.floorTopY) / span).clamp(0.0, 1.0);
  }

  /// Horizontal left/right walkable bounds at a given normalized depth [y].
  (double minX, double maxX) horizontalBoundsAt(double y) {
    final t = _depthT(y);
    final minX = spec.backLeftX + (spec.frontLeftX - spec.backLeftX) * t;
    final maxX = spec.backRightX + (spec.frontRightX - spec.backRightX) * t;
    return (minX, maxX);
  }

  /// Projects any normalized point cleanly inside the room's walkable floor bounds.
  RoomPos clampToFloor(double x, double y) {
    final clampedY = y.clamp(spec.floorTopY, spec.floorBottomY);
    final (minX, maxX) = horizontalBoundsAt(clampedY);
    final clampedX = x.clamp(minX, maxX);
    return RoomPos(clampedX, clampedY);
  }

  /// Converts a normalized room coordinate `(nx, ny)` into glTF/flutter_scene 3D
  /// world floor coordinates `(worldX, worldZ)` in meters (`Y = 0` is floor).
  (double x, double z) toWorldXZ(double nx, double ny) {
    final t = _depthT(ny);
    final (minX, maxX) = horizontalBoundsAt(ny);
    final spanX = (maxX - minX).abs() < 0.001 ? 1.0 : (maxX - minX);
    final u = ((nx - minX) / spanX).clamp(0.0, 1.0);
    final wx = (u * 2.0 - 1.0) * worldHalfWidth;
    final wz = (t * 2.0 - 1.0) * worldHalfDepth;
    return (wx, wz);
  }

  /// Exact inverse of [toWorldXZ]: converts 3D world meters `(wx, wz)` back into
  /// a clamped normalized [RoomPos] for persistent storage.
  RoomPos fromWorldXZ(double wx, double wz) {
    final u = ((wx.clamp(-worldHalfWidth, worldHalfWidth) / worldHalfWidth) + 1.0) * 0.5;
    final t = ((wz.clamp(-worldHalfDepth, worldHalfDepth) / worldHalfDepth) + 1.0) * 0.5;
    final ny = spec.floorTopY + t * (spec.floorBottomY - spec.floorTopY);
    final (minX, maxX) = horizontalBoundsAt(ny);
    final nx = minX + u * (maxX - minX);
    return RoomPos(nx, ny);
  }

  /// Clamps a 3D world `(wx, wz)` coordinate strictly inside the walkable floor
  /// with optional [margin] (meters) for larger furniture or cat radius.
  (double x, double z) clampWorldXZ(double wx, double wz, {double margin = 0.0}) {
    final maxW = (worldHalfWidth - margin).clamp(0.2, worldHalfWidth);
    final maxD = (worldHalfDepth - margin).clamp(0.2, worldHalfDepth);
    return (wx.clamp(-maxW, maxW), wz.clamp(-maxD, maxD));
  }

  /// Perspective depth scale retained for compatibility with 2D fallback / tests.
  double depthScaleForY(double y) {
    final t = _depthT(y);
    return 0.76 + t * 0.34;
  }
}
