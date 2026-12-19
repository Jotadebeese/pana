import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter/scheduler.dart';
import 'package:flutter/services.dart';

import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../../domain/simulation/cat_simulation.dart';
import '../../../../domain/simulation/room_floor.dart';
import '../../../core/sprites/sprite_atlas_cache.dart';
import '../../../core/theme/atlas_theme.dart';
import 'room_canvas_painter.dart';

class LivingRoomController {
  _LivingRoomStageState? _state;

  void _attach(_LivingRoomStageState state) => _state = state;
  void _detach(_LivingRoomStageState state) {
    if (_state == state) _state = null;
  }

  void sendActiveCatToItem(RoomItemId itemId, {String emote = '!', String? bubble}) {
    _state?._sendActiveCatToItem(itemId, emote: emote, bubble: bubble);
  }

  void flickToy() => _state?._flickRollingToy();

  void showBanner(String message) => _state?._showBanner(message);

  void toggleLaser() => _state?._toggleLaser();

  void toggleDecorate() => _state?._toggleDecorate();

  void exitDecorate({RoomItemId? newlyPlacedItem}) =>
      _state?._exitDecorate(newlyPlacedItem: newlyPlacedItem);
}

class LivingRoomStage extends StatefulWidget {
  const LivingRoomStage({
    super.key,
    required this.controller,
    required this.household,
    required this.decorateMode,
    required this.onDecorateModeChanged,
    required this.onPetCat,
    required this.onTapFood,
    required this.onTapWater,
    required this.onTapLitter,
    required this.onPlayPounce,
    required this.onMoveCat,
    required this.onMoveItem,
    required this.onRemoveItem,
    required this.onOpenRoomThemes,
    required this.onStatusChanged,
  });

  final LivingRoomController controller;
  final HouseholdState household;
  final bool decorateMode;
  final ValueChanged<bool> onDecorateModeChanged;
  final ValueChanged<String> onPetCat;
  final VoidCallback onTapFood;
  final VoidCallback onTapWater;
  final VoidCallback onTapLitter;
  final bool Function(String catId) onPlayPounce;
  final void Function(String catId, RoomPos pos) onMoveCat;
  final void Function(RoomItemId id, RoomPos pos) onMoveItem;
  final ValueChanged<RoomItemId> onRemoveItem;
  final VoidCallback onOpenRoomThemes;
  final ValueChanged<String> onStatusChanged;

  @override
  State<LivingRoomStage> createState() => _LivingRoomStageState();
}

class _LivingRoomStageState extends State<LivingRoomStage>
    with SingleTickerProviderStateMixin {
  final SpriteAtlasCache _cache = SpriteAtlasCache();
  final CatRoomSimulation _simulation = CatRoomSimulation();
  final ValueNotifier<int> _repaintSignal = ValueNotifier<int>(0);
  final math.Random _rng = math.Random();

  late final Ticker _ticker;
  Duration _lastElapsed = Duration.zero;
  double _clockSec = 0.0;
  double _statusSyncAcc = 0.0;

  late List<SimCat> _simCats;
  final List<RoomParticle> _particles = [];
  final Map<RoomItemId, double> _itemWiggles = {};
  final Map<String, double> _petBlinkUntil = {};
  final List<LaserTrailPoint> _laserTrail = [];
  RollingToyState? _rollingToy;

  bool _laserMode = false;
  RoomPos? _laserPos;
  int _laserCatches = 0;
  bool _motionPaused = false;
  RoomDragTarget? _dragTarget;
  String? _bubbleCatId;
  String? _bubbleText;
  double _bubbleUntil = 0.0;
  String? _bannerText;
  int _bannerToken = 0;
  String _lastReportedStatus = '';

  RoomThemeSpec get _themeSpec => getRoomThemeSpec(widget.household.roomTheme);
  RoomFloor get _floor => RoomFloor(_themeSpec);

  List<PlacedItem> get _placedItems => [
        for (final id in widget.household.placedItems)
          PlacedItem(
            id: id,
            x: widget.household.itemPos(id).x,
            y: widget.household.itemPos(id).y,
          ),
      ];

  @override
  void initState() {
    super.initState();
    widget.controller._attach(this);
    _simCats = [
      for (var i = 0; i < widget.household.cats.length; i++)
        SimCat.initial(
          widget.household.cats[i].id,
          _floor.clampToFloor(
            widget.household.catHomePos(widget.household.cats[i].id, i).x,
            widget.household.catHomePos(widget.household.cats[i].id, i).y,
          ),
          i,
        ),
    ];
    _syncRollingToy();
    _preloadAssets();
    _ticker = createTicker(_onTick)..start();
  }

  @override
  void didUpdateWidget(covariant LivingRoomStage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller._detach(this);
      widget.controller._attach(this);
    }
    _syncCatsList();
    _syncRollingToy();
    if (oldWidget.household.roomTheme != widget.household.roomTheme ||
        oldWidget.household.cats.length != widget.household.cats.length) {
      _preloadAssets();
    }
    if (widget.decorateMode && _laserMode) {
      _laserMode = false;
      _laserPos = null;
      _laserTrail.clear();
    }
    _repaintSignal.value++;
  }

  @override
  void dispose() {
    widget.controller._detach(this);
    _ticker.dispose();
    _repaintSignal.dispose();
    _cache.dispose();
    super.dispose();
  }

  void _preloadAssets() {
    final paths = <String>{
      _themeSpec.bgAsset,
      for (final theme in kRoomThemes) theme.bgAsset,
      for (final item in kRoomItems) item.spriteAsset,
      for (final cat in widget.household.cats) ...cat.coat.allSpriteAssets,
    };
    _cache.preloadAll(paths, onLoaded: () {
      if (mounted) _repaintSignal.value++;
    });
  }

  void _syncCatsList() {
    final prev = {for (final c in _simCats) c.id: c};
    _simCats = [
      for (var i = 0; i < widget.household.cats.length; i++)
        prev[widget.household.cats[i].id] ??
            SimCat.initial(
              widget.household.cats[i].id,
              _floor.clampToFloor(
                widget.household.catHomePos(widget.household.cats[i].id, i).x,
                widget.household.catHomePos(widget.household.cats[i].id, i).y,
              ),
              i,
            ),
    ];
  }

  void _syncRollingToy() {
    if (!widget.household.placedItems.contains(RoomItemId.toy)) {
      _rollingToy = null;
      return;
    }
    if (_rollingToy == null) {
      final pos = widget.household.itemPos(RoomItemId.toy);
      _rollingToy = RollingToyState(x: pos.x, y: pos.y);
    }
  }

  void _onTick(Duration elapsed) {
    final dt = _lastElapsed == Duration.zero
        ? 0.016
        : ((elapsed - _lastElapsed).inMicroseconds / 1e6).clamp(0.001, 0.05);
    _lastElapsed = elapsed;

    if (!_motionPaused) {
      _clockSec += dt;
    }

    // Decay item wiggles
    final doneWiggles = <RoomItemId>[];
    for (final entry in _itemWiggles.entries) {
      final rem = entry.value - dt;
      if (rem <= 0) {
        doneWiggles.add(entry.key);
      } else {
        _itemWiggles[entry.key] = rem;
      }
    }
    for (final id in doneWiggles) {
      _itemWiggles.remove(id);
    }

    // Step autonomous cat AI + physical rolling toy
    if (!widget.decorateMode && !_motionPaused) {
      final events = _simulation.step(
        dt: dt,
        cats: _simCats,
        items: _placedItems,
        floor: _floor,
        laserPos: _laserPos,
        rollingToy: _rollingToy,
      );

      for (final ev in events) {
        switch (ev.kind) {
          case SimEventKind.pawDust:
            _spawnPixels(ev.x, ev.y, const Color(0xFFDECAA2), count: 2, kind: ParticleKind.dust);
          case SimEventKind.particle:
            if (ev.text != null) {
              final color = switch (ev.text) {
                'Z' || 'z' => const Color(0xFF5D7AA0),
                '💧' => AtlasColors.sky,
                '♥' => AtlasColors.vermilion,
                '🌸' => const Color(0xFFE07D95),
                '✨' => AtlasColors.matcha,
                _ => AtlasColors.yuzu,
              };
              _spawnText(ev.x, ev.y, ev.text!, color, size: 15);
              if (ev.text == '💧') {
                _spawnPixels(ev.x, ev.y + 0.03, const Color(0xFF6EC1E4),
                    count: 4, kind: ParticleKind.water);
              }
            }
          case SimEventKind.wiggleItem:
            if (ev.itemId != null) _itemWiggles[ev.itemId!] = 0.45;
          case SimEventKind.socialBoop:
            HapticFeedback.selectionClick();
            _spawnText(ev.x, ev.y, '♥', AtlasColors.vermilion, size: 18);
          case SimEventKind.ballBat:
            HapticFeedback.lightImpact();
            _spawnText(ev.x, ev.y, '♪', AtlasColors.yuzu, size: 16);
            _spawnPixels(ev.x, ev.y + 0.02, const Color(0xFFF5B841), count: 5);
            if (widget.onPlayPounce(ev.catId)) {
              _spawnText(ev.x, math.max(0.10, ev.y - 0.06), '+1 🐟', AtlasColors.yuzu, size: 14);
            }
          case SimEventKind.laserCatch:
            HapticFeedback.selectionClick();
            _spawnText(ev.x, ev.y, '✦', AtlasColors.yuzu, size: 17);
            _spawnPixels(ev.x, ev.y + 0.02, const Color(0xFFF5B841), count: 5);
            if (mounted) {
              setState(() => _laserCatches += 1);
            }
            if (widget.onPlayPounce(ev.catId)) {
              _spawnText(ev.x, math.max(0.10, ev.y - 0.06), '+1 🐟', AtlasColors.yuzu, size: 14);
            }
        }
      }
    }

    // Update particles
    _particles.removeWhere((p) {
      p.life -= dt;
      if (p.life <= 0) return true;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      if (p.kind == ParticleKind.pixel || p.kind == ParticleKind.water) {
        p.vy += 0.24 * dt;
      }
      return false;
    });
    if (_particles.length > 60) {
      _particles.removeRange(0, _particles.length - 60);
    }

    // Update laser beam trail
    if (_laserMode && _laserPos != null) {
      _laserTrail.add(LaserTrailPoint(x: _laserPos!.x, y: _laserPos!.y));
    }
    _laserTrail.removeWhere((pt) {
      pt.life -= dt * 3.8;
      return pt.life <= 0;
    });
    if (_laserTrail.length > 18) {
      _laserTrail.removeRange(0, _laserTrail.length - 18);
    }

    if (_bubbleText != null && _clockSec >= _bubbleUntil) {
      _bubbleText = null;
      _bubbleCatId = null;
    }

    // Sync active cat's live status label quietly every ~0.3s
    _statusSyncAcc += dt;
    if (_statusSyncAcc >= 0.30) {
      _statusSyncAcc = 0;
      final active = _activeSimCat();
      if (active != null && active.statusLabel != _lastReportedStatus) {
        _lastReportedStatus = active.statusLabel;
        widget.onStatusChanged(active.statusLabel);
      }
    }

    _repaintSignal.value++;
  }

  SimCat? _activeSimCat() {
    for (final s in _simCats) {
      if (s.id == widget.household.activeCatId) return s;
    }
    return _simCats.isEmpty ? null : _simCats.first;
  }

  RoomSceneData _buildScene() {
    return RoomSceneData(
      time: _clockSec,
      themeSpec: _themeSpec,
      cats: widget.household.cats,
      simCats: _simCats,
      activeCatId: widget.household.activeCatId,
      items: _placedItems,
      itemWiggles: _itemWiggles,
      particles: _particles,
      laserMode: _laserMode,
      laserPos: _laserPos,
      laserTrail: _laserTrail,
      rollingToy: _rollingToy,
      decorateMode: widget.decorateMode,
      dragTarget: _dragTarget,
      catBubbleCatId: _bubbleCatId,
      catBubbleText: _bubbleText,
      petBlinkUntil: _petBlinkUntil,
    );
  }

  void _spawnText(double x, double y, String text, Color color, {double size = 15}) {
    _particles.add(RoomParticle(
      x: x,
      y: y,
      vx: (_rng.nextDouble() - 0.5) * 0.03,
      vy: -0.07 - _rng.nextDouble() * 0.025,
      life: 1.0,
      maxLife: 1.0,
      kind: ParticleKind.text,
      color: color,
      size: size,
      text: text,
    ));
  }

  void _spawnPixels(
    double x,
    double y,
    Color color, {
    int count = 5,
    ParticleKind kind = ParticleKind.pixel,
  }) {
    for (var i = 0; i < count; i++) {
      final angle = (math.pi * 2 * i) / count + _rng.nextDouble() * 0.5;
      final spd = kind == ParticleKind.dust
          ? 0.025 + _rng.nextDouble() * 0.02
          : 0.06 + _rng.nextDouble() * 0.07;
      _particles.add(RoomParticle(
        x: x,
        y: y,
        vx: math.cos(angle) * spd,
        vy: math.sin(angle) * spd - (kind == ParticleKind.dust ? 0.02 : 0.05),
        life: kind == ParticleKind.dust ? 0.45 : 0.65,
        maxLife: kind == ParticleKind.dust ? 0.45 : 0.65,
        kind: kind,
        color: color,
        size: kind == ParticleKind.dust ? 4.5 : 4.0,
      ));
    }
  }

  void _spawnRipple(double x, double y) {
    _particles.add(RoomParticle(
      x: x,
      y: y,
      vx: 0,
      vy: 0,
      life: 0.55,
      maxLife: 0.55,
      kind: ParticleKind.ripple,
      color: AtlasColors.paper,
      size: 10,
    ));
  }

  void _showBubble(String catId, String text) {
    _bubbleCatId = catId;
    _bubbleText = text;
    _bubbleUntil = _clockSec + 2.3;
  }

  void _showBanner(String message) {
    final token = ++_bannerToken;
    setState(() => _bannerText = message);
    Future<void>.delayed(const Duration(milliseconds: 2100), () {
      if (mounted && _bannerToken == token) {
        setState(() => _bannerText = null);
      }
    });
  }

  void _sendActiveCatToItem(RoomItemId itemId, {String emote = '!', String? bubble}) {
    final sim = _activeSimCat();
    if (sim == null) return;
    for (final it in _placedItems) {
      if (it.id == itemId) {
        _itemWiggles[itemId] = 0.45;
        _simulation.commandCatToItem(sim, it, _floor, emote: emote);
        if (bubble != null) _showBubble(sim.id, bubble);
        if (itemId == RoomItemId.food) {
          _spawnPixels(it.x, it.y - 0.02, const Color(0xFFE89B54), count: 5);
        } else if (itemId == RoomItemId.water) {
          _spawnPixels(it.x, it.y - 0.02, const Color(0xFF6EC1E4),
              count: 6, kind: ParticleKind.water);
        }
        return;
      }
    }
  }

  void _flickRollingToy({Offset? velocity}) {
    if (_rollingToy == null) {
      _showBanner('Place the Fish Toy in Decor to roll it!');
      return;
    }
    HapticFeedback.lightImpact();
    if (velocity != null && velocity.distance > 40) {
      _rollingToy!.vx = (velocity.dx / 420).clamp(-0.85, 0.85);
      _rollingToy!.vy = (velocity.dy / 420).clamp(-0.65, 0.65);
    } else {
      final angle = _rng.nextDouble() * math.pi * 2;
      _rollingToy!.vx = math.cos(angle) * 0.65;
      _rollingToy!.vy = math.sin(angle) * 0.40;
    }
    _spawnPixels(_rollingToy!.x, _rollingToy!.y, const Color(0xFFF5B841), count: 6);
  }

  void _toggleLaser() {
    HapticFeedback.mediumImpact();
    if (_laserMode) {
      setState(() {
        _laserMode = false;
        _laserPos = null;
        _laserTrail.clear();
      });
    } else {
      widget.onDecorateModeChanged(false);
      _dragTarget = null;
      _bubbleText = null;
      setState(() {
        _laserCatches = 0;
        _laserMode = true;
        _laserPos = const RoomPos(0.52, 0.70);
      });
      Future<void>.delayed(const Duration(milliseconds: 1400), () {
        if (mounted &&
            _laserMode &&
            _laserPos?.x == 0.52 &&
            _laserPos?.y == 0.70) {
          _laserPos = null;
        }
      });
    }
  }

  void _toggleDecorate() {
    HapticFeedback.mediumImpact();
    if (widget.decorateMode) {
      _exitDecorate();
    } else {
      setState(() {
        _laserMode = false;
        _laserPos = null;
        _laserTrail.clear();
      });
      widget.onDecorateModeChanged(true);
    }
  }

  void _exitDecorate({RoomItemId? newlyPlacedItem}) {
    HapticFeedback.lightImpact();
    _dragTarget = null;
    widget.onDecorateModeChanged(false);
    if (newlyPlacedItem != null &&
        widget.household.placedItems.contains(newlyPlacedItem)) {
      Future<void>.delayed(const Duration(milliseconds: 150), () {
        if (!mounted) return;
        _sendActiveCatToItem(newlyPlacedItem, emote: '!');
        final meta = kRoomItemMap[newlyPlacedItem];
        if (meta != null) {
          _showBanner('${widget.household.activeCat.name} noticed ${meta.shortLabel}!');
        }
      });
    }
  }

  void _petCatById(String catId) {
    HapticFeedback.lightImpact();
    widget.onPetCat(catId);
    _petBlinkUntil[catId] = _clockSec + 1.4;
    for (final s in _simCats) {
      if (s.id == catId) {
        s.jumpHeight = 0.036;
        _spawnText(s.x - 0.04, math.max(0.12, s.y - 0.11), '♥', AtlasColors.vermilion, size: 18);
        _spawnText(s.x + 0.05, math.max(0.10, s.y - 0.14), '♥', const Color(0xFFE86878), size: 15);
        final cat = widget.household.cats.firstWhere(
          (c) => c.id == catId,
          orElse: () => widget.household.activeCat,
        );
        const lines = ['Mrrp~ ♡', 'Purrrr...', '*slow blink*', 'Chin scratches!'];
        _showBubble(catId, lines[cat.petsCount % lines.length]);
        break;
      }
    }
  }

  void _handleTapItem(RoomItemId itemId) {
    if (itemId == RoomItemId.food) {
      widget.onTapFood();
      return;
    }
    if (itemId == RoomItemId.water) {
      widget.onTapWater();
      return;
    }
    if (itemId == RoomItemId.litter) {
      widget.onTapLitter();
      return;
    }
    if (itemId == RoomItemId.toy) {
      _flickRollingToy();
      return;
    }
    HapticFeedback.selectionClick();
    final meta = kRoomItemMap[itemId]!;
    _sendActiveCatToItem(itemId, emote: '!', bubble: meta.reaction);
  }

  RoomPos _offsetToPos(Offset local, Size size) {
    return RoomPos(
      (local.dx / math.max(1.0, size.width)).clamp(0.08, 0.92),
      (local.dy / math.max(1.0, size.height)).clamp(0.14, 0.92),
    );
  }

  @override
  Widget build(BuildContext context) {
    final borderColor = widget.decorateMode
        ? AtlasColors.persimmon
        : _laserMode
            ? AtlasColors.vermilion
            : AtlasColors.cocoa;

    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFFEAD8B8),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: borderColor, width: 3),
        boxShadow: const [
          BoxShadow(
            color: AtlasColors.cocoa,
            offset: Offset(0, 5),
            blurRadius: 0,
          ),
        ],
      ),
      clipBehavior: Clip.antiAlias,
      child: AspectRatio(
        aspectRatio: 5 / 6,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final stageSize = Size(constraints.maxWidth, constraints.maxHeight);
            return Stack(
              fit: StackFit.expand,
              children: [
                GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTapUp: (details) {
                    if (_laserMode) {
                      _laserPos = _offsetToPos(details.localPosition, stageSize);
                      return;
                    }
                    final hit = hitTestRoom(
                      localOffset: details.localPosition,
                      size: stageSize,
                      scene: _buildScene(),
                      cache: _cache,
                    );
                    if (widget.decorateMode) {
                      if (hit is HitRemoveItem) {
                        HapticFeedback.lightImpact();
                        widget.onRemoveItem(hit.itemId);
                      }
                      return;
                    }
                    if (hit is HitCat) {
                      _petCatById(hit.catId);
                    } else if (hit is HitItem) {
                      _handleTapItem(hit.itemId);
                    } else {
                      HapticFeedback.selectionClick();
                      final raw = _offsetToPos(details.localPosition, stageSize);
                      final floorPt = _floor.clampToFloor(raw.x, raw.y);
                      _spawnRipple(floorPt.x, floorPt.y);
                      final active = _activeSimCat();
                      if (active != null) {
                        _simulation.commandCatToPoint(active, floorPt, _floor);
                      }
                    }
                  },
                  onPanStart: (details) {
                    final raw = _offsetToPos(details.localPosition, stageSize);
                    if (_laserMode) {
                      _laserPos = raw;
                      return;
                    }
                    if (widget.decorateMode) {
                      final hit = hitTestRoom(
                        localOffset: details.localPosition,
                        size: stageSize,
                        scene: _buildScene(),
                        cache: _cache,
                      );
                      if (hit is HitCat) {
                        HapticFeedback.selectionClick();
                        _dragTarget = RoomDragCatTarget(hit.catId, hit.pos);
                      } else if (hit is HitItem) {
                        HapticFeedback.selectionClick();
                        _dragTarget = RoomDragItemTarget(hit.itemId, hit.pos);
                      }
                    }
                  },
                  onPanUpdate: (details) {
                    final raw = _offsetToPos(details.localPosition, stageSize);
                    if (_laserMode) {
                      _laserPos = raw;
                      return;
                    }
                    if (widget.decorateMode && _dragTarget != null) {
                      final clamped = _floor.clampToFloor(raw.x, raw.y);
                      final cur = _dragTarget;
                      if (cur is RoomDragCatTarget) {
                        _dragTarget = RoomDragCatTarget(cur.catId, clamped);
                      } else if (cur is RoomDragItemTarget) {
                        _dragTarget = RoomDragItemTarget(cur.itemId, clamped);
                      }
                    }
                  },
                  onPanEnd: (details) {
                    if (_laserMode) {
                      _laserPos = null;
                      return;
                    }
                    if (widget.decorateMode && _dragTarget != null) {
                      final cur = _dragTarget!;
                      HapticFeedback.lightImpact();
                      if (cur is RoomDragCatTarget) {
                        widget.onMoveCat(cur.catId, cur.pos);
                        for (final s in _simCats) {
                          if (s.id == cur.catId) {
                            s
                              ..x = cur.pos.x
                              ..y = cur.pos.y
                              ..targetX = cur.pos.x
                              ..targetY = cur.pos.y
                              ..behavior = CatBehavior.idle
                              ..targetItemId = null
                              ..pendingBehavior = null
                              ..jumpHeight = 0
                              ..timer = 2.0;
                          }
                        }
                      } else if (cur is RoomDragItemTarget) {
                        widget.onMoveItem(cur.itemId, cur.pos);
                        if (cur.itemId == RoomItemId.toy && _rollingToy != null) {
                          _rollingToy!
                            ..x = cur.pos.x
                            ..y = cur.pos.y
                            ..vx = 0
                            ..vy = 0;
                        }
                      }
                      _dragTarget = null;
                      return;
                    }
                    // In normal play mode, a crisp flick across the room tosses the Taiyaki Toy!
                    if (details.velocity.pixelsPerSecond.distance > 260 &&
                        _rollingToy != null) {
                      _flickRollingToy(velocity: details.velocity.pixelsPerSecond);
                    }
                  },
                  child: CustomPaint(
                    painter: RoomCanvasPainter(
                      repaintSignal: _repaintSignal,
                      sceneProvider: _buildScene,
                      cache: _cache,
                    ),
                  ),
                ),

                // Top Overlay Controls
                Positioned(
                  top: 10,
                  left: 10,
                  right: 10,
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: widget.decorateMode
                        ? [
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 6,
                              ),
                              decoration: BoxDecoration(
                                color: AtlasColors.paper.withValues(alpha: 0.96),
                                borderRadius: BorderRadius.circular(11),
                                border: Border.all(color: AtlasColors.cocoa, width: 2),
                                boxShadow: const [
                                  BoxShadow(
                                    color: AtlasColors.cocoa,
                                    offset: Offset(0, 2),
                                  ),
                                ],
                              ),
                              child: Text(
                                '✋ Drag cats or items',
                                style: AtlasText.pixel(size: 10),
                              ),
                            ),
                            PixelButton(
                              backgroundColor: AtlasColors.matcha,
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                                vertical: 6,
                              ),
                              onTap: () => _exitDecorate(),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.check, size: 14, color: Colors.white),
                                  const SizedBox(width: 4),
                                  Text(
                                    'Done',
                                    style: AtlasText.pixel(size: 11, color: Colors.white),
                                  ),
                                ],
                              ),
                            ),
                          ]
                        : _laserMode
                            ? [
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 10,
                                    vertical: 6,
                                  ),
                                  decoration: BoxDecoration(
                                    color: AtlasColors.vermilionSoft,
                                    borderRadius: BorderRadius.circular(11),
                                    border: Border.all(color: AtlasColors.cocoa, width: 2),
                                    boxShadow: const [
                                      BoxShadow(
                                        color: AtlasColors.cocoa,
                                        offset: Offset(0, 2),
                                      ),
                                    ],
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Container(
                                        width: 9,
                                        height: 9,
                                        decoration: const BoxDecoration(
                                          color: Color(0xFFFF3B30),
                                          shape: BoxShape.circle,
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        'Drag anywhere · $_laserCatches',
                                        style: AtlasText.pixel(
                                          size: 10,
                                          color: AtlasColors.vermilion,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                PixelButton(
                                  backgroundColor: AtlasColors.cocoa,
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 12,
                                    vertical: 6,
                                  ),
                                  onTap: _toggleLaser,
                                  child: Text(
                                    'Stop',
                                    style: AtlasText.pixel(
                                      size: 11,
                                      color: AtlasColors.paper,
                                    ),
                                  ),
                                ),
                              ]
                            : [
                                Row(
                                  children: [
                                    PixelButton(
                                      backgroundColor:
                                          AtlasColors.paper.withValues(alpha: 0.95),
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 9,
                                        vertical: 6,
                                      ),
                                      onTap: widget.onOpenRoomThemes,
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          const Icon(
                                            Icons.landscape_outlined,
                                            size: 14,
                                            color: AtlasColors.persimmon,
                                          ),
                                          const SizedBox(width: 4),
                                          Text('Room', style: AtlasText.pixel(size: 10)),
                                        ],
                                      ),
                                    ),
                                    const SizedBox(width: 6),
                                    PixelButton(
                                      backgroundColor:
                                          AtlasColors.paper.withValues(alpha: 0.95),
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 9,
                                        vertical: 6,
                                      ),
                                      onTap: _toggleLaser,
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          Container(
                                            width: 9,
                                            height: 9,
                                            decoration: BoxDecoration(
                                              color: const Color(0xFFE03E36),
                                              shape: BoxShape.circle,
                                              border: Border.all(
                                                color: AtlasColors.cocoa,
                                                width: 1.2,
                                              ),
                                            ),
                                          ),
                                          const SizedBox(width: 4),
                                          Text('Laser', style: AtlasText.pixel(size: 10)),
                                        ],
                                      ),
                                    ),
                                    const SizedBox(width: 6),
                                    PixelButton(
                                      backgroundColor:
                                          AtlasColors.paper.withValues(alpha: 0.92),
                                      padding: const EdgeInsets.all(6),
                                      onTap: () =>
                                          setState(() => _motionPaused = !_motionPaused),
                                      child: Icon(
                                        _motionPaused ? Icons.play_arrow : Icons.pause,
                                        size: 14,
                                        color: AtlasColors.inkSoft,
                                      ),
                                    ),
                                  ],
                                ),
                                Stack(
                                  clipBehavior: Clip.none,
                                  children: [
                                    PixelButton(
                                      backgroundColor:
                                          AtlasColors.paper.withValues(alpha: 0.95),
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 10,
                                        vertical: 6,
                                      ),
                                      onTap: _toggleDecorate,
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          const Icon(
                                            Icons.edit_outlined,
                                            size: 13,
                                            color: AtlasColors.persimmon,
                                          ),
                                          const SizedBox(width: 4),
                                          Text('Decorate', style: AtlasText.pixel(size: 10)),
                                        ],
                                      ),
                                    ),
                                    if (widget.household.hasAffordableNewItem)
                                      Positioned(
                                        top: -3,
                                        right: -3,
                                        child: Container(
                                          width: 10,
                                          height: 10,
                                          decoration: BoxDecoration(
                                            color: AtlasColors.yuzu,
                                            shape: BoxShape.circle,
                                            border: Border.all(
                                              color: AtlasColors.cocoa,
                                              width: 1.5,
                                            ),
                                          ),
                                        ),
                                      ),
                                  ],
                                ),
                              ],
                  ),
                ),

                // Floating Coin / Event Banner (positioned clear of top controls)
                if (_bannerText != null)
                  Positioned(
                    top: 56,
                    left: 16,
                    right: 16,
                    child: IgnorePointer(
                      child: Center(
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 14,
                            vertical: 5,
                          ),
                          decoration: BoxDecoration(
                            color: AtlasColors.yuzu,
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(color: AtlasColors.cocoa, width: 2),
                            boxShadow: const [
                              BoxShadow(
                                color: AtlasColors.cocoa,
                                offset: Offset(0, 3),
                              ),
                            ],
                          ),
                          child: Text(
                            _bannerText!,
                            style: AtlasText.pixel(size: 11, color: Colors.white),
                          ),
                        ),
                      ),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}
