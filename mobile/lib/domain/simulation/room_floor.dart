import '../models/room_item.dart';

/// Perspective floor geometry for a room theme.
/// Clamps walking cats, rolling toys, and dragged items strictly onto the
/// walkable tatami trapezoid so nothing ever floats onto walls or windows.
class RoomFloor {
  const RoomFloor(this.spec);

  final RoomThemeSpec spec;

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

  /// Projects any point cleanly inside the room's walkable floor trapezoid.
  RoomPos clampToFloor(double x, double y) {
    final clampedY = y.clamp(spec.floorTopY, spec.floorBottomY);
    final (minX, maxX) = horizontalBoundsAt(clampedY);
    final clampedX = x.clamp(minX, maxX);
    return RoomPos(clampedX, clampedY);
  }

  /// Perspective depth scale (smaller near the back shoji wall, larger up front).
  double depthScaleForY(double y) {
    final t = _depthT(y);
    return 0.75 + t * 0.35;
  }
}
