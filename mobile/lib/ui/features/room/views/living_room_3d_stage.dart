import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/services.dart';
import 'package:flutter_scene/gpu.dart' as gpu;
import 'package:flutter_scene/scene.dart';
import 'package:material_ui/material_ui.dart';
import 'package:vector_math/vector_math.dart' as vm;

import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../../domain/simulation/cat_simulation.dart';
import '../../../../domain/simulation/room_floor.dart';
import '../../../core/audio/pana_audio.dart';
import '../../../core/theme/atlas_theme.dart';

/// Exact lighting features used by the 3D House scene so release builds compile
/// only the minimal required shader variants.
final _kPanaHouseSceneFeatures = SceneFeatures.define(const {
  SceneFeature.shadows,
  SceneFeature.ambientOcclusion,
  SceneFeature.punctualLights,
});

enum RoomCameraMode {
  diorama('Room'),
  followCat('Close-Up');

  const RoomCameraMode(this.label);
  final String label;
}

class LivingRoomController {
  _LivingRoom3DStageState? _state;

  void _attach(_LivingRoom3DStageState state) => _state = state;
  void _detach(_LivingRoom3DStageState state) {
    if (_state == state) _state = null;
  }

  void sendActiveCatToItem(RoomItemId itemId, {String emote = '!', String? bubble}) {
    _state?._sendActiveCatToItem(itemId, emote: emote, bubble: bubble);
  }

  void sendActiveCatToLitter({required LitterWasteKind kind}) {
    _state?._sendActiveCatToLitter(kind: kind);
  }

  void celebrateLitterScoop() => _state?._celebrateLitterScoop();

  void flickToy() => _state?._flickRollingToy();

  void dropTreats() => _state?._dropTreatShower();

  void showBanner(String message) => _state?._showBanner(message);

  void toggleLaser() => _state?._toggleLaser();

  void enterDecorate() => _state?._enterDecorate();

  void exitDecorate({RoomItemId? newlyPlacedItem}) =>
      _state?._exitDecorate(newlyPlacedItem: newlyPlacedItem);

  void toggleCameraMode() => _state?._toggleCameraMode();

  void resetCamera() => _state?._resetCamera();
}

const _kHd2dSpriteSampling = TextureSampling(
  mipmaps: false,
  minFilter: gpu.MinMagFilter.nearest,
  magFilter: gpu.MinMagFilter.nearest,
  mipFilter: gpu.MipFilter.nearest,
  maxAnisotropy: 1,
  addressMode: gpu.SamplerAddressMode.clampToEdge,
);

/// Builds a shared upright 3D HD-2D sprite quad facing `+Z` whose bottom paw row
/// (`y = 122 / 128` inside each sprite cell) sits strictly flush on `Y = 0.000m`.
MeshGeometry _buildHd2dCatQuadGeometry({double size = 0.88}) {
  final hw = size * 0.5;
  const footGutterFrac = 6.0 / 128.0; // matches FOOT_Y = 122 in build_cat_sheets.py
  final yBot = -size * footGutterFrac;
  final yTop = size + yBot;

  // Gently tilted upward normal (+Y 0.34, +Z 0.94) so overhead pendant lamps &
  // angled sunbeams illuminate the pixel-art cat warmly & evenly from every angle.
  const nx = 0.0;
  const ny = 0.34;
  const nz = 0.9404;

  return MeshGeometry.fromArrays(
    positions: Float32List.fromList([
      -hw, yBot, 0.0,
      hw, yBot, 0.0,
      hw, yTop, 0.0,
      -hw, yTop, 0.0,
    ]),
    normals: Float32List.fromList([
      nx, ny, nz,
      nx, ny, nz,
      nx, ny, nz,
      nx, ny, nz,
    ]),
    // glTF convention: v = 0 at image top, v = 1 at image bottom
    texCoords: Float32List.fromList([
      0.0, 1.0,
      1.0, 1.0,
      1.0, 0.0,
      0.0, 0.0,
    ]),
    indices: const [0, 1, 2, 0, 2, 3],
  );
}

/// Manages one HD-2D 3D pixel-art cat standee inside the real 3D room:
/// - Lit 3D PBR cutout quad (`AlphaMode.mask`, nearest-neighbor crisp pixels)
///   that casts real-time animated cat-silhouette 3D shadows & receives 3D lighting!
/// - 16-frame 4x4 sprite atlas animation (`Walk`, `Run`, `Sit`, `Blink`, `Sleep`,
///   `Eat/Drink`, `Play`, `Stretch`, `Dig/Bury`, `Pee`, `Poop`).
/// - Smooth cylindrical camera billboarding + Paper-Mario-style 3D card-flip turns
///   + subtle breathing, gait bounce, and grounded soft contact shadow oval.
class _CatSprite3D {
  _CatSprite3D({
    required this.catId,
    required this.coat,
    required this.rootNode,
    required this.spritePivot,
    required this.shadowDisc,
    required this.material,
    required bool initialFacingRight,
  })  : _desiredFacingRight = initialFacingRight,
        _visualFacingRight = initialFacingRight {
    _applyFrame(0, facingRight: _visualFacingRight);
  }

  final String catId;
  final CatCoat coat;

  /// Outer world-space anchor at `(wx, 0, wz)` carrying the grounded contact shadow.
  final Node rootNode;

  /// Child pivot carrying `worldY`, cylindrical camera yaw, 3D card-flip & gait bounce.
  final Node spritePivot;

  /// Soft elliptical contact shadow disc anchored flush to the surface beneath paws.
  final Node shadowDisc;

  final PhysicallyBasedMaterial material;

  double _animClock = 0.0;
  double _blinkClock = 0.0;
  int _lastFrameIdx = -1;
  bool _lastUvFlip = false;

  bool _desiredFacingRight;
  bool _visualFacingRight;
  double _flipProgress = 1.0; // 1.0 = settled, 0..1 = active 3D card-flip turn

  void update({
    required CatAnimClip clip,
    required bool facingRight,
    required double worldY,
    required double cameraAzimuth,
    required double dt,
    required double speedScale,
    required bool isBeingRubbed,
    required bool isDragging,
  }) {
    _animClock += dt;
    _blinkClock += dt;

    // 1. Trigger silky 3D Paper-Mario card-flip when facing flips left <-> right!
    if (facingRight != _desiredFacingRight) {
      _desiredFacingRight = facingRight;
      _flipProgress = 0.0;
    }
    var flipSpinRad = 0.0;
    if (_flipProgress < 1.0) {
      _flipProgress = (_flipProgress + dt * 5.8).clamp(0.0, 1.0);
      if (_flipProgress < 0.5) {
        flipSpinRad = (_flipProgress * 2.0) * (math.pi * 0.48);
      } else {
        _visualFacingRight = _desiredFacingRight;
        flipSpinRad = -((1.0 - _flipProgress) * 2.0) * (math.pi * 0.48);
      }
    } else {
      _visualFacingRight = _desiredFacingRight;
    }

    // 2. Select crisp pixel frame from our 4x4 (16-frame) HD-2D sprite atlas
    final frameIdx = _resolveFrame(clip, speedScale: speedScale, isBeingRubbed: isBeingRubbed);
    if (frameIdx != _lastFrameIdx || _visualFacingRight != _lastUvFlip) {
      _applyFrame(frameIdx, facingRight: _visualFacingRight);
    }

    // 3. Layered organic 3D secondary motion (bounce, sway, gentle breathing)
    var bounceY = 0.0;
    var tiltZ = 0.0;
    var scaleX = 1.0;
    var scaleY = 1.0;

    if (isBeingRubbed) {
      final purr = math.sin(_animClock * 11.0);
      scaleY = 1.0 + purr * 0.032;
      scaleX = 1.0 - purr * 0.022;
      tiltZ = math.sin(_animClock * 5.5) * 0.035;
    } else {
      switch (clip) {
        case CatAnimClip.walk:
          final phase = _animClock * 8.2 * speedScale.clamp(0.75, 1.5);
          bounceY = math.sin(phase).abs() * 0.024;
          tiltZ = math.cos(phase) * 0.032;
        case CatAnimClip.run:
          final phase = _animClock * 11.0 * speedScale.clamp(0.9, 1.8);
          bounceY = math.sin(phase).abs() * 0.048;
          tiltZ = (_visualFacingRight ? -0.05 : 0.05) + math.cos(phase) * 0.045;
          scaleY = 1.0 + math.sin(phase) * 0.035;
        case CatAnimClip.play:
          final phase = _animClock * 9.5;
          bounceY = math.sin(phase).abs() * 0.042;
          scaleY = 1.0 + math.sin(phase) * 0.04;
        case CatAnimClip.dig || CatAnimClip.bury:
          final rake = math.sin(_animClock * 16.0);
          bounceY = rake.abs() * 0.014;
          tiltZ = (_visualFacingRight ? -0.04 : 0.04) + rake * 0.04;
        case CatAnimClip.pee:
          final calm = math.sin(_animClock * 2.4);
          scaleY = 0.99 + calm * 0.015;
        case CatAnimClip.poop:
          final strain = math.sin(_animClock * 6.5);
          scaleX = 1.0 + strain * 0.016;
          scaleY = 1.0 - strain * 0.016;
        case CatAnimClip.sleep:
          final breath = math.sin(_animClock * 1.9);
          scaleY = 1.0 + breath * 0.026;
          scaleX = 1.0 - breath * 0.012;
        case CatAnimClip.eat || CatAnimClip.drink:
          final lap = math.sin(_animClock * 8.0);
          tiltZ = (_visualFacingRight ? -0.025 : 0.025) + lap * 0.025;
        case CatAnimClip.stretch || CatAnimClip.scratch:
          final lean = math.sin(_animClock * 2.2) * 0.5 + 0.5;
          scaleX = 1.0 + lean * 0.04;
          scaleY = 1.0 - lean * 0.025;
        case CatAnimClip.idle || CatAnimClip.sit:
          final breath = math.sin(_animClock * 2.6);
          scaleY = 1.0 + breath * 0.018;
      }
    }

    final liftY = isDragging ? 0.14 : (worldY + bounceY);
    spritePivot.position = vm.Vector3(0.0, liftY, 0.0);

    // Cylindrical billboard facing the orbiting 3D camera + smooth 3D card-flip + lively tilt!
    final qYaw = vm.Quaternion.axisAngle(vm.Vector3(0, 1, 0), cameraAzimuth + flipSpinRad);
    final qTilt = vm.Quaternion.axisAngle(vm.Vector3(0, 0, 1), tiltZ);
    spritePivot.rotation = qYaw * qTilt;
    spritePivot.scale = vm.Vector3(scaleX, scaleY, 1.0);

    // Soft grounded contact shadow oval beneath paws (shrinks subtly during jumps!)
    final heightAboveGround = isDragging ? 0.14 : (worldY > 0.12 ? 0.0 : worldY + bounceY);
    final shadowScale = (1.0 - heightAboveGround * 0.7).clamp(0.45, 1.0);
    final isSleeping = clip == CatAnimClip.sleep;
    shadowDisc.position = vm.Vector3(0.0, worldY > 0.5 ? worldY + 0.006 : 0.005, 0.0);
    shadowDisc.scale = vm.Vector3(
      (isSleeping ? 1.15 : 1.0) * shadowScale,
      1.0,
      0.58 * shadowScale,
    );
  }

  int _resolveFrame(CatAnimClip clip, {required double speedScale, required bool isBeingRubbed}) {
    if (isBeingRubbed) return 1; // blissful slow-blink purr!
    switch (clip) {
      case CatAnimClip.walk:
        const walkLoop = [4, 5, 6, 5]; // 4-beat fluid stride!
        final idx = ((_animClock * 8.2 * speedScale.clamp(0.75, 1.5)).floor()) % walkLoop.length;
        return walkLoop[idx];
      case CatAnimClip.run:
        const runLoop = [7, 5, 7, 6];
        final idx = ((_animClock * 10.5 * speedScale.clamp(0.9, 1.8)).floor()) % runLoop.length;
        return runLoop[idx];
      case CatAnimClip.sleep:
        return ((_animClock * 1.35).floor().isEven) ? 2 : 15;
      case CatAnimClip.eat || CatAnimClip.drink:
        return ((_animClock * 4.8).floor().isEven) ? 3 : 14;
      case CatAnimClip.play:
        return ((_animClock * 5.2).floor().isEven) ? 8 : 7;
      case CatAnimClip.stretch || CatAnimClip.scratch:
        return 9;
      case CatAnimClip.dig || CatAnimClip.bury:
        return ((_animClock * 7.2).floor().isEven) ? 10 : 13;
      case CatAnimClip.pee:
        return 11;
      case CatAnimClip.poop:
        return 12;
      case CatAnimClip.idle || CatAnimClip.sit:
        // Natural slow-blink every ~3.4 seconds
        final cycle = _blinkClock % 3.4;
        return cycle > 3.05 ? 1 : 0;
    }
  }

  void _applyFrame(int frameIdx, {required bool facingRight}) {
    _lastFrameIdx = frameIdx;
    _lastUvFlip = facingRight;
    final col = frameIdx % 4;
    final row = frameIdx ~/ 4;
    const cell = 0.25;
    const inset = 0.002; // keeps strictly inside the 6px gutter (zero bleed!)
    const span = cell - inset * 2.0;
    final vOff = row * cell + inset;
    if (facingRight) {
      material.baseColorTextureTransform = TextureTransform(
        offset: vm.Vector2(col * cell + inset, vOff),
        scale: vm.Vector2(span, span),
      );
    } else {
      material.baseColorTextureTransform = TextureTransform(
        offset: vm.Vector2((col + 1) * cell - inset, vOff),
        scale: vm.Vector2(-span, span),
      );
    }
  }
}

class _FloatingParticle3D {
  _FloatingParticle3D({
    required this.worldPos,
    required this.vel,
    required this.text,
    required this.color,
    required this.size,
  });

  vm.Vector3 worldPos;
  vm.Vector3 vel;
  final String text;
  final Color color;
  final double size;
  double life = 1.15;
  final double maxLife = 1.15;
}

class _SakuraPetal3D {
  _SakuraPetal3D({
    required this.node,
    required this.x,
    required this.y,
    required this.z,
    required this.speedY,
    required this.phase,
  });

  final Node node;
  double x;
  double y;
  double z;
  final double speedY;
  final double phase;
}

class _DragTarget3D {
  _DragTarget3D.cat(this.catId) : itemId = null;
  _DragTarget3D.item(this.itemId) : catId = null;

  final String? catId;
  final RoomItemId? itemId;
  bool get isCat => catId != null;
}

/// Real-time 3D Japanese Miniature Diorama House rendered via `flutter_scene`
/// (Flutter GPU + Impeller on iOS/Android, WebGL2 on Web) with:
/// - Unified 3D perspective camera, shadows, GTAO ambient occlusion & bloom
/// - 14 smooth 30fps skeletal cat animations including Dig → Pee / Poop → Bury
/// - Real 3D solid collision avoidance & rolling/bouncing toy physics
/// - Interactive 3D touch controls: orbit, close-up follow, rub-to-pet, laser, drag-to-build
class LivingRoom3DStage extends StatefulWidget {
  const LivingRoom3DStage({
    super.key,
    required this.controller,
    required this.household,
    required this.decorateMode,
    required this.onDecorateModeChanged,
    required this.onPetCat,
    required this.onTreatEaten,
    required this.onTapFood,
    required this.onTapWater,
    required this.onTapLitter,
    required this.onLitterWasteCreated,
    required this.onPlayPounce,
    required this.onMoveCat,
    required this.onMoveItem,
    required this.onRemoveItem,
    required this.onVitalsChanged,
  });

  final LivingRoomController controller;
  final HouseholdState household;
  final bool decorateMode;
  final ValueChanged<bool> onDecorateModeChanged;
  final void Function(String catId, {bool fullRub}) onPetCat;
  final ValueChanged<String> onTreatEaten;
  final VoidCallback onTapFood;
  final VoidCallback onTapWater;
  final VoidCallback onTapLitter;
  final void Function({
    required String catId,
    required LitterWasteKind kind,
    required double localX,
    required double localZ,
  }) onLitterWasteCreated;
  final bool Function(String catId) onPlayPounce;
  final void Function(String catId, RoomPos pos) onMoveCat;
  final void Function(RoomItemId id, RoomPos pos) onMoveItem;
  final ValueChanged<RoomItemId> onRemoveItem;
  final void Function(String statusLabel, int heartRateBpm, int breathRateRpm) onVitalsChanged;

  @override
  State<LivingRoom3DStage> createState() => _LivingRoom3DStageState();
}

class _LivingRoom3DStageState extends State<LivingRoom3DStage> {
  Scene? _scene;
  final CatRoomSimulation _simulation = CatRoomSimulation();
  final ValueNotifier<int> _overlayRepaint = ValueNotifier<int>(0);
  final math.Random _rng = math.Random();

  // Intimate full-bleed HD-2D 3/4 interior camera (frames shoji garden + tatami + noren!)
  final Node _cameraNode = Node(name: 'HouseCamera');
  late final CameraComponent _cameraComp;
  RoomCameraMode _cameraMode = RoomCameraMode.diorama;
  double _camAzimuth = 0.10;
  double _camAzimuthGoal = 0.10;
  double _camPolar = 0.27;
  double _camPolarGoal = 0.27;
  double _camDistance = 4.68;
  double _camDistanceGoal = 4.68;
  double _camFovDeg = 72.0;
  double _camFovDegGoal = 72.0;
  vm.Vector3 _camTarget = vm.Vector3(0.0, 0.72, -0.35);
  vm.Vector3 _camTargetGoal = vm.Vector3(0.0, 0.72, -0.35);
  double _pinchStartDistance = 4.68;
  Offset? _lastScaleFocal;

  bool _sceneReady = false;
  bool _gpuFallback = false;
  bool _overlayHadContent = false;
  Size _viewSize = const Size(390, 760);

  // Scene graph containers
  final Node _worldRoot = Node(name: 'WorldRoot');
  final Node _roomContainer = Node(name: 'RoomContainer');
  final Node _itemsContainer = Node(name: 'ItemsContainer');
  final Node _catsContainer = Node(name: 'CatsContainer');
  final Node _wasteContainer = Node(name: 'WasteContainer');
  final Node _treatsContainer = Node(name: 'TreatsContainer');
  final Node _mementosContainer = Node(name: 'MementosContainer');
  final Node _fxContainer = Node(name: 'FxContainer');
  final Node _lightsContainer = Node(name: 'LightsContainer');

  // Active 3D node maps
  HouseRoomId? _loadedRoomId;
  int _roomLoadToken = 0;
  final Map<RoomItemId, Node> _itemNodes = {};
  final Set<RoomItemId> _loadingItems = {};
  final Map<String, _CatSprite3D> _catRigs = {};
  final Set<String> _loadingCats = {};
  final Map<CatCoat, Texture2D> _catSheetCache = {};
  MeshGeometry? _catQuadGeo;
  Geometry? _catShadowGeo;
  UnlitMaterial? _catShadowMat;
  final Map<String, Node> _wasteNodes = {};
  final Map<int, Node> _treatNodes = {};
  final Map<String, Node> _mementoNodes = {};
  final List<_SakuraPetal3D> _sakuraPetals = [];

  Node? _laserDotNode;
  Node? _placementRingNode;
  UnlitMaterial? _placementRingMat;
  bool _dragHasCollision = false;

  // Template cache for lightweight reusable prop GLBs
  final Map<String, Node> _templateCache = {};

  // Simulation state
  double _clockSec = 0.0;
  double _statusSyncAcc = 0.0;
  late List<SimCat> _simCats;
  final List<_FloatingParticle3D> _particles = [];
  final Map<RoomItemId, double> _itemWiggles = {};
  final List<DroppedTreat> _treats = [];
  int _nextTreatId = 1;
  RollingToyState? _rollingToy;

  bool _laserMode = false;
  RoomPos? _laserPos;
  int _laserCatches = 0;
  _DragTarget3D? _dragTarget;
  bool _isOrbiting = false;

  // Rub-to-Pet state
  String? _rubbedCatId;
  double _rubProgress = 0.0;
  Offset? _lastRubOffset;

  String? _bubbleCatId;
  String? _bubbleText;
  double _bubbleUntil = 0.0;
  String? _bannerText;
  int _bannerToken = 0;
  String _lastStatus = '';
  int _lastBpm = 154;

  HouseRoomSpec get _roomSpec => widget.household.activeRoomSpec;
  RoomFloor get _floor => RoomFloor(_roomSpec);
  List<CatEntity> get _roomCats => widget.household.catsInRoom(widget.household.activeRoomId);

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
    _cameraComp = CameraComponent(
      projection: PerspectiveProjection(fovRadiansY: 72 * vm.degrees2Radians),
      activateOnMount: true,
    );
    _cameraNode.addComponent(_cameraComp);

    _rebuildSimCats();
    _syncRollingToy();
    _boot3DScene();
  }

  @override
  void didUpdateWidget(covariant LivingRoom3DStage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller._detach(this);
      widget.controller._attach(this);
    }

    final roomChanged = oldWidget.household.activeRoomId != widget.household.activeRoomId;
    if (roomChanged) {
      _treats.clear();
      _clearTreatNodes();
      _rollingToy = null;
      _laserPos = null;
      _rebuildSimCats();
      if (_sceneReady) {
        _syncRoomModel();
        _syncSakuraPetals();
      }
    } else {
      _syncCatsList();
    }

    _syncRollingToy();

    if (widget.decorateMode != oldWidget.decorateMode) {
      if (widget.decorateMode) {
        _laserMode = false;
        _laserPos = null;
        _applyArchitectCameraGoal();
      } else {
        _dragTarget = null;
        _placementRingNode?.visible = false;
        _applyPlayCameraGoal();
      }
      if (_sceneReady) {
        _applyLightingAndAtmosphere();
      }
    }

    if (_sceneReady) {
      if (oldWidget.household.timeMode != widget.household.timeMode || roomChanged) {
        _applyLightingAndAtmosphere();
      }
      _syncPlacedItemNodes();
      _syncCatNodes();
      _syncLitterWasteNodes();
      _syncMementoNodes();
      _syncItemGlowLights();
    }
  }

  @override
  void dispose() {
    widget.controller._detach(this);
    _overlayRepaint.dispose();
    super.dispose();
  }

  Future<Node> _loadGlb(String assetPath) async {
    Node node;
    try {
      node = await loadScene(assetPath);
    } catch (_) {
      node = await Node.fromGlbAsset(assetPath);
    }
    _applyHd2dPixelFiltering(node);
    return node;
  }

  /// Applies crisp HD-2D nearest-neighbor magnification (`MinMagFilter.nearest`)
  /// with smooth mipmapped minification to every 3D room & prop albedo texture so
  /// close-up pixel texels stay razor-sharp with zero distant plank shimmer!
  void _applyHd2dPixelFiltering(Node root) {
    final mesh = root.mesh;
    if (mesh != null) {
      for (final p in mesh.primitives) {
        final mat = p.material;
        if (mat is PhysicallyBasedMaterial && mat.baseColorTexture != null) {
          final tex = mat.baseColorTexture!.sampledTexture;
          if (tex != null) {
            final mipped = tex.mipLevelCount > 1;
            mat.baseColorTexture = GpuTextureSource(
              tex,
              sampler: gpu.SamplerOptions(
                minFilter: gpu.MinMagFilter.linear,
                magFilter: gpu.MinMagFilter.nearest,
                mipFilter: mipped ? gpu.MipFilter.linear : gpu.MipFilter.nearest,
                widthAddressMode: gpu.SamplerAddressMode.repeat,
                heightAddressMode: gpu.SamplerAddressMode.repeat,
                maxAnisotropy: 1,
              ),
            );
          }
        }
      }
    }
    for (final c in root.children) {
      _applyHd2dPixelFiltering(c);
    }
  }

  Future<Node> _loadCachedClone(String assetPath) async {
    final existing = _templateCache[assetPath];
    if (existing != null) return existing.clone();
    final loaded = await _loadGlb(assetPath);
    _templateCache[assetPath] = loaded;
    return loaded.clone();
  }

  Future<void> _boot3DScene() async {
    try {
      await Scene.initializeStaticResources();
      if (!mounted) return;
      final scene = Scene()
        ..features = _kPanaHouseSceneFeatures
        ..renderScale = kIsWeb ? 0.85 : 1.0
        ..antiAliasingMode = kIsWeb ? AntiAliasingMode.fxaa : AntiAliasingMode.auto;
      scene.renderQuality.tier =
          kIsWeb ? RenderQualityTier.medium : RenderQualityTier.high;
      scene.renderQuality.adaptive = true;
      _scene = scene;

      scene.root.add(_cameraNode);
      scene.root.add(_worldRoot);
      _worldRoot
        ..add(_roomContainer)
        ..add(_itemsContainer)
        ..add(_catsContainer)
        ..add(_wasteContainer)
        ..add(_treatsContainer)
        ..add(_mementosContainer)
        ..add(_fxContainer)
        ..add(_lightsContainer);

      // Build glowing 3D laser dot node (hidden until Laser Mode active)
      final laserMat = UnlitMaterial()
        ..setBaseColor(const Color(0xFFFF3322).toRgba())
        ..displayReferred = true;
      _laserDotNode = Node(
        name: 'LaserDot3D',
        mesh: Mesh(SphereGeometry(radius: 0.055, segments: 14, rings: 10), laserMat),
      )
        ..visible = false
        ..raycastable = false
        ..shadowCastingMode = ShadowCastingMode.off;
      _fxContainer.add(_laserDotNode!);

      // Build Build-Mode 3D placement indicator ring
      _placementRingMat = UnlitMaterial()
        ..setBaseColor(AtlasColors.matcha.toRgba())
        ..alphaMode = AlphaMode.blend
        ..depthLayer = 1;
      _placementRingNode = Node(
        name: 'PlacementRing3D',
        mesh: Mesh(RingGeometry(innerRadius: 0.25, outerRadius: 0.34, segments: 32), _placementRingMat!),
      )
        ..visible = false
        ..raycastable = false
        ..shadowCastingMode = ShadowCastingMode.off;
      _fxContainer.add(_placementRingNode!);

      // Preload initial 3D room, furniture, cats, litter wastes & mementos BEFORE reveal
      // so the complete Japanese diorama appears in one seamless frame (zero pop-in!).
      await Future.wait([
        _syncRoomModel(),
        _syncPlacedItemNodes(),
        _syncCatNodes(),
        _syncLitterWasteNodes(),
        _syncMementoNodes(),
      ]);
      if (!mounted) return;

      _sceneReady = true;
      _applyLightingAndAtmosphere();
      _writeCameraTransform();
      _syncSakuraPetals();
      _syncItemGlowLights();
      setState(() {});
    } catch (_) {
      if (mounted) setState(() => _gpuFallback = true);
    }
  }

  bool get _isNightVisual {
    if (_roomSpec.alwaysNight) return true;
    return switch (widget.household.timeMode) {
      TimeOfDayMode.night => true,
      TimeOfDayMode.morning || TimeOfDayMode.sunset => false,
      TimeOfDayMode.auto => DateTime.now().hour >= 20 || DateTime.now().hour < 6,
    };
  }

  bool get _isSunsetVisual {
    if (_roomSpec.alwaysNight) return false;
    return switch (widget.household.timeMode) {
      TimeOfDayMode.sunset => true,
      TimeOfDayMode.auto => DateTime.now().hour >= 17 && DateTime.now().hour < 20,
      _ => false,
    };
  }

  void _applyLightingAndAtmosphere() {
    final scene = _scene;
    if (!_sceneReady || scene == null) return;
    final night = _isNightVisual;
    final sunset = _isSunsetVisual;
    final shadowRes = kIsWeb ? 512 : 1024;

    if (night) {
      // Warm cozy Ghibli-Kyoto HD-2D lighting + subtle Octopath-style Tilt-Shift DoF!
      scene.skybox = Skybox(
        GradientSkySource(
          zenithColor: const Color(0xFF141E38).toLinearRgb(),
          horizonColor: const Color(0xFF283A5E).toLinearRgb(),
          groundColor: const Color(0xFF121824).toLinearRgb(),
          sunDirection: vm.Vector3(-0.32, 0.65, -0.58),
          sunColor: vm.Vector3(1.2, 1.38, 1.85),
        ),
      );
      scene.hemisphereLight = HemisphereLight(
        skyColor: const Color(0xFF3E5B8E).toLinearRgb(),
        groundColor: const Color(0xFF7D5432).toLinearRgb(),
        intensity: 0.54,
      );
      scene.directionalLight = DirectionalLight(
        direction: vm.Vector3(0.42, -0.78, -0.45),
        color: const Color(0xFFA8C6FF).toLinearRgb(),
        intensity: 1.75,
        castsShadow: true,
        shadowCascadeCount: 1,
        shadowMaxDistance: 10.5,
        shadowMapResolution: shadowRes,
        shadowDepthBias: 0.004,
        shadowNormalBias: 0.014,
        shadowSoftness: 0.08,
        shadowAmbientStrength: 0.22,
      );
      scene.environmentIntensity = 0.44;
      scene.environmentSettings = EnvironmentSettings(
        toneMapping: ToneMappingMode.aces,
        exposure: 0.94,
        colorGradingEnabled: true,
        temperature: -0.06,
        saturation: 1.12,
        contrast: 1.10,
        ambientOcclusionEnabled: true,
        ambientOcclusionMethod: AmbientOcclusionMethod.obscurance,
        ambientOcclusionHalfResolution: true,
        ambientOcclusionIntensity: 0.92,
        ambientOcclusionRadius: 0.28,
        ambientOcclusionMultiBounce: 0.35,
        bloomEnabled: true,
        bloomThreshold: 0.92,
        bloomIntensity: 0.26,
        bloomScatter: 0.68,
        depthOfFieldEnabled: !widget.decorateMode,
        depthOfFieldQuality: DepthOfFieldQuality.low,
        depthOfFieldFocusDistance: _camDistance,
        depthOfFieldFStop: 4.5,
        depthOfFieldMaxBackgroundBlur: 6.0,
        depthOfFieldMaxForegroundBlur: 4.5,
        vignetteEnabled: true,
        vignetteIntensity: 0.28,
      );
    } else if (sunset) {
      // Dreamy Ghibli golden-hour amber sunset with crisp pixel shadows & warm bloom
      scene.skybox = Skybox(
        GradientSkySource(
          zenithColor: const Color(0xFF4A3D64).toLinearRgb(),
          horizonColor: const Color(0xFFD88458).toLinearRgb(),
          groundColor: const Color(0xFF3A251D).toLinearRgb(),
          sunDirection: vm.Vector3(-0.78, 0.28, -0.42),
          sunColor: vm.Vector3(3.0, 1.80, 1.00),
        ),
      );
      scene.hemisphereLight = HemisphereLight(
        skyColor: const Color(0xFFAD8CB4).toLinearRgb(),
        groundColor: const Color(0xFFB56E3B).toLinearRgb(),
        intensity: 0.44,
      );
      scene.directionalLight = DirectionalLight(
        direction: vm.Vector3(0.72, -0.50, 0.34),
        color: const Color(0xFFFFB26E).toLinearRgb(),
        intensity: 2.35,
        castsShadow: true,
        shadowCascadeCount: 1,
        shadowMaxDistance: 10.5,
        shadowMapResolution: shadowRes,
        shadowDepthBias: 0.004,
        shadowNormalBias: 0.014,
        shadowSoftness: 0.06,
      );
      scene.environmentIntensity = 0.50;
      scene.environmentSettings = EnvironmentSettings(
        toneMapping: ToneMappingMode.aces,
        exposure: 0.92,
        colorGradingEnabled: true,
        temperature: 0.11,
        saturation: 1.16,
        contrast: 1.09,
        ambientOcclusionEnabled: true,
        ambientOcclusionMethod: AmbientOcclusionMethod.obscurance,
        ambientOcclusionHalfResolution: true,
        ambientOcclusionIntensity: 0.90,
        ambientOcclusionRadius: 0.28,
        ambientOcclusionMultiBounce: 0.35,
        bloomEnabled: true,
        bloomThreshold: 1.02,
        bloomIntensity: 0.22,
        bloomScatter: 0.65,
        depthOfFieldEnabled: !widget.decorateMode,
        depthOfFieldQuality: DepthOfFieldQuality.low,
        depthOfFieldFocusDistance: _camDistance,
        depthOfFieldFStop: 4.5,
        depthOfFieldMaxBackgroundBlur: 6.0,
        depthOfFieldMaxForegroundBlur: 4.5,
        vignetteEnabled: true,
        vignetteIntensity: 0.22,
      );
    } else {
      // Rich sunlit Studio-Ghibli Kyoto HD-2D morning: deep cozy contrast, crisp non-washed colors!
      scene.skybox = Skybox(
        GradientSkySource(
          zenithColor: const Color(0xFF6B9BB8).toLinearRgb(),
          horizonColor: const Color(0xFFEAD9B7).toLinearRgb(),
          groundColor: const Color(0xFF4D3828).toLinearRgb(),
          sunDirection: vm.Vector3(-0.62, 0.56, 0.32),
          sunColor: vm.Vector3(2.8, 2.55, 2.05),
        ),
      );
      scene.hemisphereLight = HemisphereLight(
        skyColor: const Color(0xFFC2DDF0).toLinearRgb(),
        groundColor: const Color(0xFFB38050).toLinearRgb(),
        intensity: 0.46,
      );
      scene.directionalLight = DirectionalLight(
        direction: vm.Vector3(0.62, -0.72, -0.26),
        color: const Color(0xFFFFEBC8).toLinearRgb(),
        intensity: 2.25,
        castsShadow: true,
        shadowCascadeCount: 1,
        shadowMaxDistance: 10.5,
        shadowMapResolution: shadowRes,
        shadowDepthBias: 0.004,
        shadowNormalBias: 0.014,
        shadowSoftness: 0.06,
      );
      scene.environmentIntensity = 0.50;
      scene.environmentSettings = EnvironmentSettings(
        toneMapping: ToneMappingMode.aces,
        exposure: 0.92,
        colorGradingEnabled: true,
        temperature: 0.05,
        saturation: 1.16,
        contrast: 1.09,
        ambientOcclusionEnabled: true,
        ambientOcclusionMethod: AmbientOcclusionMethod.obscurance,
        ambientOcclusionHalfResolution: true,
        ambientOcclusionIntensity: 0.90,
        ambientOcclusionRadius: 0.28,
        ambientOcclusionMultiBounce: 0.35,
        bloomEnabled: true,
        bloomThreshold: 1.05,
        bloomIntensity: 0.18,
        bloomScatter: 0.62,
        depthOfFieldEnabled: !widget.decorateMode,
        depthOfFieldQuality: DepthOfFieldQuality.low,
        depthOfFieldFocusDistance: _camDistance,
        depthOfFieldFStop: 4.5,
        depthOfFieldMaxBackgroundBlur: 6.0,
        depthOfFieldMaxForegroundBlur: 4.5,
        vignetteEnabled: true,
        vignetteIntensity: 0.20,
      );
    }
  }

  Future<void> _syncRoomModel() async {
    final targetId = widget.household.activeRoomId;
    if (_loadedRoomId == targetId && _roomContainer.children.isNotEmpty) return;

    final token = ++_roomLoadToken;
    final spec = getHouseRoomSpec(targetId);
    try {
      final node = await _loadGlb(spec.modelAsset);
      if (!mounted || token != _roomLoadToken) return;
      _roomContainer.removeAll();
      // Mark static room geometry for cached shadow maps!
      void markStatic(Node n) {
        n.shadowStatic = true;
        for (final c in n.children) {
          markStatic(c);
        }
      }

      markStatic(node);
      _roomContainer.add(node);
      _loadedRoomId = targetId;
    } catch (_) {
      // Non-fatal fallback if a specific room asset is still absent
    }
  }

  Future<void> _syncPlacedItemNodes() async {
    final desired = widget.household.placedItems.toSet();

    // Remove items no longer placed in this room
    final toRemove = _itemNodes.keys.where((k) => !desired.contains(k)).toList();
    for (final id in toRemove) {
      _itemNodes.remove(id)?.detach();
    }

    // Load any newly placed 3D furniture models
    final futures = <Future<void>>[];
    for (final id in desired) {
      if (_itemNodes.containsKey(id) || _loadingItems.contains(id)) continue;
      _loadingItems.add(id);
      final meta = kRoomItemMap[id]!;
      futures.add(() async {
        try {
          final raw = await _loadCachedClone(meta.modelAsset);
          if (!mounted) return;
          if (!widget.household.placedItems.contains(id)) return;
          final wrapper = Node(name: 'Item_${id.id}')..add(raw);
          _itemsContainer.add(wrapper);
          _itemNodes[id] = wrapper;
          _positionSingleItem(id);
        } catch (_) {
          // Skip cleanly if missing
        } finally {
          _loadingItems.remove(id);
        }
      }());
    }
    await Future.wait(futures);

    // Refresh positions of all items
    for (final id in _itemNodes.keys) {
      _positionSingleItem(id);
    }
  }

  void _positionSingleItem(RoomItemId id) {
    final node = _itemNodes[id];
    if (node == null) return;

    double nx;
    double ny;
    double wy = 0.0;
    if (id == RoomItemId.toy && _rollingToy != null) {
      nx = _rollingToy!.x;
      ny = _rollingToy!.y;
      wy = _rollingToy!.worldY;
    } else {
      final pos = widget.household.itemPos(id);
      nx = pos.x;
      ny = pos.y;
    }
    final (wx, wz) = _floor.toWorldXZ(nx, ny);
    final isDragging = widget.decorateMode && _dragTarget?.itemId == id;
    final lift = isDragging ? 0.14 : wy;

    node.position = vm.Vector3(wx, lift, wz);

    // Apply physical rolling rotation for the Taiyaki toy or subtle wiggle when interacted!
    if (id == RoomItemId.toy && _rollingToy != null) {
      final qYaw = vm.Quaternion.axisAngle(vm.Vector3(0, 1, 0), _rollingToy!.rotation);
      final qRoll = vm.Quaternion.axisAngle(
        vm.Vector3(1, 0, 0),
        _rollingToy!.rollX * 0.35,
      );
      node.rotation = qYaw * qRoll;
    } else {
      final wig = _itemWiggles[id] ?? 0.0;
      if (wig > 0) {
        final tilt = math.sin(wig * 36.0) * 0.09 * (wig / 0.45);
        node.rotation = vm.Quaternion.axisAngle(vm.Vector3(0, 0, 1), tilt);
      } else {
        node.rotation = vm.Quaternion.identity();
      }
    }
  }

  void _syncItemGlowLights() {
    if (!_sceneReady) return;
    _lightsContainer.removeAll();
    final night = _isNightVisual;
    final sunset = _isSunsetVisual;
    var lightCount = 0;

    void addWarmPoint(String name, vm.Vector3 pos, Color color, double intensity, double range) {
      if (lightCount >= 5) return;
      lightCount++;
      final light = PointLight(
        color: color.toLinearRgb(),
        intensity: intensity,
        range: range,
        castsShadow: false,
      );
      final lNode = Node(
        name: name,
        localTransform: vm.Matrix4.translation(pos),
      )..addComponent(PointLightComponent(light));
      _lightsContainer.add(lNode);
    }

    // 1. Built-in architectural practical warm lamps (gives every room rich Stray pools of light!)
    final roomIntensity = night ? 3.2 : (sunset ? 2.1 : 1.15);
    switch (widget.household.activeRoomId) {
      case HouseRoomId.livingRoom:
        addWarmPoint('ArchLamp_Pendant', vm.Vector3(0.0, 2.55, -0.25), const Color(0xFFFFC580), roomIntensity, 5.2);
        addWarmPoint('ArchLamp_Garden', vm.Vector3(-2.35, 1.05, -0.65), const Color(0xFFFFAF60), night ? 2.6 : 1.1, 3.8);
      case HouseRoomId.sakuraGarden:
        addWarmPoint('ArchLamp_Toro', vm.Vector3(-1.85, 1.15, -1.25), const Color(0xFFFFB464), night ? 3.4 : 1.5, 4.6);
        addWarmPoint('ArchLamp_Eaves', vm.Vector3(0.8, 2.55, 0.2), const Color(0xFFFFD199), roomIntensity * 0.85, 5.0);
      case HouseRoomId.teaKitchen:
        addWarmPoint('ArchLamp_Counter', vm.Vector3(0.0, 2.25, -1.35), const Color(0xFFFFBE76), roomIntensity * 1.1, 4.8);
      case HouseRoomId.atticLoft:
        addWarmPoint('ArchLamp_Desk', vm.Vector3(1.45, 1.45, -1.25), const Color(0xFFFFBC70), roomIntensity, 4.4);
      case HouseRoomId.moonStudy:
        addWarmPoint('ArchLamp_Sconce', vm.Vector3(1.65, 1.85, -1.45), const Color(0xFFFFB562), 3.6, 4.8);
        addWarmPoint('ArchLamp_Moon', vm.Vector3(0.0, 1.75, -1.85), const Color(0xFF7CA8FF), 2.2, 4.4);
    }

    // 2. Placed glowing furniture (kotatsu, andon lantern, bamboo lamp, hibachi)
    final itemIntensity = night ? 2.6 : (sunset ? 1.5 : 0.85);
    for (final id in widget.household.placedItems) {
      final meta = kRoomItemMap[id]!;
      if (!meta.hasWarmGlow) continue;
      final pos = widget.household.itemPos(id);
      final (wx, wz) = _floor.toWorldXZ(pos.x, pos.y);
      addWarmPoint('Glow_${id.id}', vm.Vector3(wx, 0.55, wz), const Color(0xFFFFB260), itemIntensity, 2.8);
    }
  }

  Future<Texture2D> _loadCatSpriteSheet(CatCoat coat) async {
    final cached = _catSheetCache[coat];
    if (cached != null) return cached;
    final tex = await Texture2D.fromAsset(
      coat.hd2dSheetAsset,
      content: TextureContent.color,
      sampling: _kHd2dSpriteSampling,
    );
    _catSheetCache[coat] = tex;
    return tex;
  }

  Future<void> _syncCatNodes() async {
    final cats = _roomCats;
    final desiredIds = {for (final c in cats) c.id};

    // Remove cats that left this room or changed coat
    for (final id in _catRigs.keys.toList()) {
      final entity = cats.where((c) => c.id == id).firstOrNull;
      if (!desiredIds.contains(id) ||
          (entity != null && _catRigs[id]!.coat != entity.coat)) {
        _catRigs.remove(id)?.rootNode.detach();
      }
    }

    _catQuadGeo ??= _buildHd2dCatQuadGeometry(size: 0.90);
    _catShadowGeo ??= DiscGeometry(radius: 0.25, segments: 24);
    _catShadowMat ??= UnlitMaterial()
      ..setBaseColor(const Color(0x522B1A12).toRgba())
      ..alphaMode = AlphaMode.blend
      ..depthLayer = 1;

    final futures = <Future<void>>[];
    for (final entity in cats) {
      if (_catRigs.containsKey(entity.id) || _loadingCats.contains(entity.id)) continue;
      _loadingCats.add(entity.id);
      futures.add(() async {
        try {
          final sheetTex = await _loadCatSpriteSheet(entity.coat);
          if (!mounted) return;
          if (!_roomCats.any((c) => c.id == entity.id)) return;

          final mat = PhysicallyBasedMaterial(baseColorTexture: sheetTex)
            ..alphaMode = AlphaMode.mask
            ..alphaCutoff = 0.5
            ..doubleSided = true
            ..roughnessFactor = 0.96
            ..metallicFactor = 0.0;

          final spritePivot = Node(
            name: 'CatSprite_${entity.id}',
            mesh: Mesh(_catQuadGeo!, mat),
          )..shadowCastingMode = ShadowCastingMode.doubleSided;

          final shadowDisc = Node(
            name: 'CatShadow_${entity.id}',
            mesh: Mesh(_catShadowGeo!, _catShadowMat!),
          )
            ..raycastable = false
            ..shadowCastingMode = ShadowCastingMode.off;

          final rootNode = Node(name: 'CatRoot_${entity.id}')
            ..add(shadowDisc)
            ..add(spritePivot);

          final simCat = _simCats.where((c) => c.id == entity.id).firstOrNull;
          _catsContainer.add(rootNode);
          _catRigs[entity.id] = _CatSprite3D(
            catId: entity.id,
            coat: entity.coat,
            rootNode: rootNode,
            spritePivot: spritePivot,
            shadowDisc: shadowDisc,
            material: mat,
            initialFacingRight: simCat?.facingRight ?? true,
          );
        } catch (_) {
          // Skip cleanly if missing
        } finally {
          _loadingCats.remove(entity.id);
        }
      }());
    }
    await Future.wait(futures);
  }

  Future<void> _syncLitterWasteNodes() async {
    final hasLitter = widget.household.placedItems.contains(RoomItemId.litter);
    final wastes = hasLitter ? widget.household.litterWastesInRoom() : const <LitterWaste>[];
    final desiredIds = {for (final w in wastes) w.id};

    for (final id in _wasteNodes.keys.toList()) {
      if (!desiredIds.contains(id)) {
        _wasteNodes.remove(id)?.detach();
      }
    }

    if (!hasLitter) return;
    final litterPos = widget.household.itemPos(RoomItemId.litter);
    final (lx, lz) = _floor.toWorldXZ(litterPos.x, litterPos.y);

    for (final waste in wastes) {
      final existing = _wasteNodes[waste.id];
      if (existing != null) {
        existing.position = vm.Vector3(lx + waste.localX, 0.048, lz + waste.localZ);
        continue;
      }
      final asset = waste.kind == LitterWasteKind.poop
          ? 'assets/models/items/litter_poop.glb'
          : 'assets/models/items/litter_pee_clump.glb';
      try {
        final node = await _loadCachedClone(asset);
        if (!mounted) return;
        final wrapper = Node(
          name: 'Waste_${waste.id}',
          localTransform: vm.Matrix4.translation(
            vm.Vector3(lx + waste.localX, 0.048, lz + waste.localZ),
          ),
        )..add(node);
        _wasteContainer.add(wrapper);
        _wasteNodes[waste.id] = wrapper;
      } catch (_) {}
    }
  }

  Future<void> _syncMementoNodes() async {
    if (!_roomSpec.hasWallShelf) {
      _mementosContainer.removeAll();
      _mementoNodes.clear();
      return;
    }
    final mementos = widget.household.shelfMementos;
    final desiredIds = {for (final m in mementos) m.id};

    for (final id in _mementoNodes.keys.toList()) {
      if (!desiredIds.contains(id)) {
        _mementoNodes.remove(id)?.detach();
      }
    }

    for (var i = 0; i < mementos.length; i++) {
      final m = mementos[i];
      final x = -0.44 + i * 0.22;
      final pos = vm.Vector3(x, 1.350, -1.80);
      final existing = _mementoNodes[m.id];
      if (existing != null) {
        existing.position = pos;
        continue;
      }
      try {
        final model = await _loadCachedClone(m.modelAsset);
        if (!mounted) return;
        final wrapper = Node(
          name: 'Memento_${m.id}',
          localTransform: vm.Matrix4.translation(pos),
        )..add(model);
        _mementosContainer.add(wrapper);
        _mementoNodes[m.id] = wrapper;
      } catch (_) {}
    }
  }

  void _syncSakuraPetals() {
    for (final p in _sakuraPetals) {
      p.node.detach();
    }
    _sakuraPetals.clear();
    if (!_sceneReady || !_roomSpec.hasSakura) return;

    final petalMat = PhysicallyBasedMaterial()
      ..setBaseColor(const Color(0xFFFFB7C9).toRgba())
      ..roughnessFactor = 0.72
      ..doubleSided = true;
    final petalGeo = DiscGeometry(radius: 0.022, segments: 8);

    for (var i = 0; i < 10; i++) {
      final x = -2.65 + _rng.nextDouble() * 2.9;
      final y = 0.85 + _rng.nextDouble() * 1.85;
      final z = -1.6 + _rng.nextDouble() * 2.5;
      final node = Node(
        name: 'Petal_$i',
        localTransform: vm.Matrix4.translation(vm.Vector3(x, y, z)),
        mesh: Mesh(petalGeo, petalMat),
      )
        ..raycastable = false
        ..shadowCastingMode = ShadowCastingMode.off;
      _fxContainer.add(node);
      _sakuraPetals.add(_SakuraPetal3D(
        node: node,
        x: x,
        y: y,
        z: z,
        speedY: 0.22 + _rng.nextDouble() * 0.16,
        phase: _rng.nextDouble() * math.pi * 2,
      ));
    }
  }

  void _clearTreatNodes() {
    _treatsContainer.removeAll();
    _treatNodes.clear();
  }

  Future<void> _spawnTreatNode(DroppedTreat treat) async {
    if (!_sceneReady) return;
    try {
      final model = await _loadCachedClone('assets/models/items/treat_fish.glb');
      if (!mounted || !_treats.any((t) => t.id == treat.id)) return;
      final (wx, wz) = _floor.toWorldXZ(treat.x, treat.y);
      final wrapper = Node(
        name: 'Treat_${treat.id}',
        localTransform: vm.Matrix4.translation(vm.Vector3(wx, treat.bounce, wz)),
      )..add(model);
      _treatsContainer.add(wrapper);
      _treatNodes[treat.id] = wrapper;
    } catch (_) {}
  }

  void _rebuildSimCats() {
    final cats = _roomCats;
    _simCats = [
      for (var i = 0; i < cats.length; i++)
        SimCat.initial(
          cats[i].id,
          _floor.clampToFloor(
            widget.household.catHomePos(cats[i].id, i).x,
            widget.household.catHomePos(cats[i].id, i).y,
          ),
          i,
        ),
    ];
  }

  void _syncCatsList() {
    final cats = _roomCats;
    final prev = {for (final c in _simCats) c.id: c};
    _simCats = [
      for (var i = 0; i < cats.length; i++)
        prev[cats[i].id] ??
            SimCat.initial(
              cats[i].id,
              _floor.clampToFloor(
                widget.household.catHomePos(cats[i].id, i).x,
                widget.household.catHomePos(cats[i].id, i).y,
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

  double _portraitAwareWideFov() {
    final aspect = _viewSize.height > 1 ? (_viewSize.width / _viewSize.height) : 0.5;
    return aspect < 0.72 ? 72.0 : 52.0;
  }

  void _applyPlayCameraGoal() {
    if (_cameraMode == RoomCameraMode.followCat) {
      _camDistanceGoal = 1.95;
      _camPolarGoal = 0.24;
      _camFovDegGoal = 50.0;
    } else {
      _camTargetGoal = vm.Vector3(0.0, 0.72, -0.35);
      _camDistanceGoal = 4.68;
      _camPolarGoal = 0.27;
      _camAzimuthGoal = _camAzimuthGoal.clamp(-0.36, 0.36);
      _camFovDegGoal = _portraitAwareWideFov();
    }
  }

  void _applyArchitectCameraGoal() {
    // Eye sits at Y ≈ 2.91m — strictly below all 3.35m ceiling rafters so
    // Build Mode always has a 100% unobstructed view of the entire floor!
    _camTargetGoal = vm.Vector3(0.0, 0.12, -0.25);
    _camDistanceGoal = 4.55;
    _camPolarGoal = 0.66;
    _camAzimuthGoal = 0.0;
    _camFovDegGoal = _portraitAwareWideFov();
  }

  void _toggleCameraMode() {
    HapticFeedback.selectionClick();
    PanaAudio.instance.play(PanaSfx.tap);
    setState(() {
      _cameraMode = _cameraMode == RoomCameraMode.diorama
          ? RoomCameraMode.followCat
          : RoomCameraMode.diorama;
    });
    _applyPlayCameraGoal();
  }

  void _resetCamera() {
    _cameraMode = RoomCameraMode.diorama;
    _camAzimuthGoal = 0.10;
    _applyPlayCameraGoal();
  }

  void _writeCameraTransform() {
    final proj = _cameraComp.projection;
    if (proj is PerspectiveProjection) {
      proj.fovRadiansY = _camFovDeg * vm.degrees2Radians;
    }
    final cosP = math.cos(_camPolar);
    final eye = _camTarget +
        vm.Vector3(
          _camDistance * cosP * math.sin(_camAzimuth),
          _camDistance * math.sin(_camPolar),
          _camDistance * cosP * math.cos(_camAzimuth),
        );
    _cameraNode.lookAtFrom(eye, _camTarget);
  }

  void _onSceneTick(Duration elapsed, double dt) {
    final safeDt = dt.clamp(0.001, 0.05);
    _clockSec += safeDt;

    // 1. Decay item wiggles
    final doneWiggles = <RoomItemId>[];
    for (final entry in _itemWiggles.entries) {
      final rem = entry.value - safeDt;
      if (rem <= 0) {
        doneWiggles.add(entry.key);
      } else {
        _itemWiggles[entry.key] = rem;
      }
    }
    for (final id in doneWiggles) {
      _itemWiggles.remove(id);
    }

    // 2. Step 3D simulation & solid collision physics!
    if (!widget.decorateMode) {
      final entityMap = {for (final c in _roomCats) c.id: c};
      final events = _simulation.step(
        dt: safeDt,
        cats: _simCats,
        items: _placedItems,
        floor: _floor,
        laserPos: _laserPos,
        rollingToy: _rollingToy,
        treats: _treats,
        rubbedCatId: _rubbedCatId,
        catEntities: entityMap,
      );

      for (final ev in events) {
        final (ewx, ewz) = _floor.toWorldXZ(ev.x, ev.y);
        switch (ev.kind) {
          case SimEventKind.pawDust:
            _spawnParticle3D(vm.Vector3(ewx, 0.06, ewz), '•', const Color(0xFFDCC69C), size: 11);
          case SimEventKind.litterDig:
            PanaAudio.instance.play(PanaSfx.litterDig);
            for (var k = 0; k < 3; k++) {
              _spawnParticle3D(
                vm.Vector3(
                  ewx + (_rng.nextDouble() - 0.5) * 0.25,
                  0.14,
                  ewz + (_rng.nextDouble() - 0.5) * 0.25,
                ),
                '·',
                const Color(0xFFD5BE8C),
                size: 16,
              );
            }
          case SimEventKind.litterWasteCreated:
            if (ev.wasteKind != null) {
              HapticFeedback.lightImpact();
              widget.onLitterWasteCreated(
                catId: ev.catId,
                kind: ev.wasteKind!,
                localX: ev.wasteLocalX,
                localZ: ev.wasteLocalZ,
              );
              _spawnParticle3D(
                vm.Vector3(ewx, 0.42, ewz),
                ev.wasteKind == LitterWasteKind.pee ? '💧' : '✨',
                ev.wasteKind == LitterWasteKind.pee ? AtlasColors.sky : AtlasColors.matcha,
                size: 17,
              );
            }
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
              _spawnParticle3D(vm.Vector3(ewx, 0.48, ewz), ev.text!, color, size: 15);
            }
          case SimEventKind.wiggleItem:
            if (ev.itemId != null) _itemWiggles[ev.itemId!] = 0.45;
          case SimEventKind.socialBoop:
            HapticFeedback.selectionClick();
            PanaAudio.instance.play(PanaSfx.chirp);
            _spawnParticle3D(vm.Vector3(ewx, 0.52, ewz), '♥', AtlasColors.vermilion, size: 18);
          case SimEventKind.treatEaten:
            if (ev.treatId != null) {
              _treats.removeWhere((t) => t.id == ev.treatId);
              _treatNodes.remove(ev.treatId)?.detach();
            }
            HapticFeedback.lightImpact();
            PanaAudio.instance.play(PanaSfx.feed);
            _spawnParticle3D(vm.Vector3(ewx, 0.42, ewz), '♥', AtlasColors.vermilion, size: 16);
            widget.onTreatEaten(ev.catId);
          case SimEventKind.ballBat:
            HapticFeedback.lightImpact();
            PanaAudio.instance.play(PanaSfx.bounce);
            _spawnParticle3D(vm.Vector3(ewx, 0.45, ewz), '♪', AtlasColors.yuzu, size: 16);
            if (widget.onPlayPounce(ev.catId)) {
              _spawnParticle3D(vm.Vector3(ewx, 0.65, ewz), '+1 🐟', AtlasColors.yuzu, size: 13);
            }
          case SimEventKind.laserCatch:
            HapticFeedback.selectionClick();
            PanaAudio.instance.play(PanaSfx.bounce);
            _spawnParticle3D(vm.Vector3(ewx, 0.48, ewz), '✦', AtlasColors.yuzu, size: 17);
            if (mounted) setState(() => _laserCatches += 1);
            if (widget.onPlayPounce(ev.catId)) {
              _spawnParticle3D(vm.Vector3(ewx, 0.68, ewz), '+1 🐟', AtlasColors.yuzu, size: 13);
            }
        }
      }
    }

    // 3. Update every HD-2D 3D pixel cat's world position, camera billboarding,
    // 3D card-flip turn, 16-frame sprite animation & dynamic shadow casting!
    for (final simCat in _simCats) {
      final rig = _catRigs[simCat.id];
      if (rig == null) continue;
      final (wx, wz) = _floor.toWorldXZ(simCat.x, simCat.y);
      final isDragging = widget.decorateMode && _dragTarget?.catId == simCat.id;
      rig.rootNode.position = vm.Vector3(wx, 0.0, wz);

      final desiredClip = simCat.resolveAnimClip(isBeingRubbed: _rubbedCatId == simCat.id);
      final speedScale = switch (desiredClip) {
        CatAnimClip.walk => (simCat.actualSpeedMps / 0.85).clamp(0.75, 1.55),
        CatAnimClip.run => (simCat.actualSpeedMps / 1.15).clamp(0.95, 1.85),
        _ => 1.0,
      };
      rig.update(
        clip: desiredClip,
        facingRight: simCat.facingRight,
        worldY: simCat.worldY,
        cameraAzimuth: _camAzimuth,
        dt: safeDt,
        speedScale: speedScale,
        isBeingRubbed: _rubbedCatId == simCat.id,
        isDragging: isDragging,
      );
    }

    // 4. Update ONLY dynamic 3D items (rolling toy, wiggling items, dragged item)
    if (_rollingToy != null && _itemNodes.containsKey(RoomItemId.toy)) {
      _positionSingleItem(RoomItemId.toy);
    }
    if (_itemWiggles.isNotEmpty) {
      for (final id in _itemWiggles.keys) {
        _positionSingleItem(id);
      }
    }
    for (final id in doneWiggles) {
      _positionSingleItem(id);
    }
    if (widget.decorateMode && _dragTarget?.itemId != null) {
      _positionSingleItem(_dragTarget!.itemId!);
    }
    for (final tr in _treats) {
      final node = _treatNodes[tr.id];
      if (node != null) {
        final (wx, wz) = _floor.toWorldXZ(tr.x, tr.y);
        node.position = vm.Vector3(wx, tr.bounce, wz);
        node.rotation = vm.Quaternion.axisAngle(vm.Vector3(0, 1, 0), _clockSec * 1.4 + tr.id);
      }
    }

    // 5. Update 3D laser dot & falling sakura petals
    if (_laserDotNode != null) {
      if (_laserMode && _laserPos != null) {
        final (lx, lz) = _floor.toWorldXZ(_laserPos!.x, _laserPos!.y);
        _laserDotNode!
          ..visible = true
          ..position = vm.Vector3(lx, 0.04, lz);
      } else {
        _laserDotNode!.visible = false;
      }
    }

    for (final p in _sakuraPetals) {
      p.y -= p.speedY * safeDt;
      p.x += math.sin(_clockSec * 1.3 + p.phase) * 0.14 * safeDt;
      p.z += math.cos(_clockSec * 0.9 + p.phase) * 0.08 * safeDt;
      if (p.y < 0.72) {
        p.y = 2.45 + _rng.nextDouble() * 0.4;
        p.x = -2.65 + _rng.nextDouble() * 2.9;
        p.z = -1.6 + _rng.nextDouble() * 2.5;
      }
      p.node.position = vm.Vector3(p.x, p.y, p.z);
      p.node.rotation = vm.Quaternion.euler(
        _clockSec * 1.2 + p.phase,
        _clockSec * 1.6,
        math.sin(_clockSec + p.phase) * 0.6,
      );
    }

    // 6. Smooth follow-cat / orbit / architect camera interpolation
    if (!widget.decorateMode && _cameraMode == RoomCameraMode.followCat && _simCats.isNotEmpty) {
      final active = _simCats.firstWhere(
        (c) => c.id == widget.household.activeCat.id,
        orElse: () => _simCats.first,
      );
      final (ax, az) = _floor.toWorldXZ(active.x, active.y);
      _camTargetGoal = vm.Vector3(ax, 0.25 + active.worldY, az);
    }
    final lerpT = (1.0 - math.exp(-7.5 * safeDt)).clamp(0.0, 1.0);
    _camAzimuth += (_camAzimuthGoal - _camAzimuth) * lerpT;
    _camPolar += (_camPolarGoal - _camPolar) * lerpT;
    _camDistance += (_camDistanceGoal - _camDistance) * lerpT;
    _camFovDeg += (_camFovDegGoal - _camFovDeg) * lerpT;
    _camTarget = _camTarget + (_camTargetGoal - _camTarget) * lerpT;
    _writeCameraTransform();
    if (_scene != null && !widget.decorateMode) {
      _scene!.depthOfField.focusDistance = _camDistance;
    }

    // 7. Update floating projected UI particles
    _particles.removeWhere((p) {
      p.life -= safeDt;
      if (p.life <= 0) return true;
      p.worldPos += p.vel * safeDt;
      return false;
    });
    if (_particles.length > 48) {
      _particles.removeRange(0, _particles.length - 48);
    }

    // 8. Sync live vitals & status to parent screen (~3x/sec)
    _statusSyncAcc += safeDt;
    if (_statusSyncAcc >= 0.35 && _simCats.isNotEmpty) {
      _statusSyncAcc = 0.0;
      final active = _simCats.firstWhere(
        (c) => c.id == widget.household.activeCat.id,
        orElse: () => _simCats.first,
      );
      final label = active.statusLabel;
      final bpm = active.liveHeartRateBpm;
      if (label != _lastStatus || bpm != _lastBpm) {
        _lastStatus = label;
        _lastBpm = bpm;
        widget.onVitalsChanged(label, bpm, active.liveBreathRateRpm);
      }
    }

    // Only trigger 2D overlay repaint when active bubbles, particles, or rub rings exist!
    final hasOverlayContent = _particles.isNotEmpty ||
        _rubbedCatId != null ||
        (_clockSec < _bubbleUntil && _bubbleText != null) ||
        _simCats.any((c) => c.emoteText != null && c.emoteText!.isNotEmpty);
    if (hasOverlayContent || _overlayHadContent) {
      _overlayHadContent = hasOverlayContent;
      _overlayRepaint.value++;
    }
  }

  void _spawnParticle3D(vm.Vector3 pos, String text, Color color, {double size = 15}) {
    _particles.add(_FloatingParticle3D(
      worldPos: pos.clone(),
      vel: vm.Vector3((_rng.nextDouble() - 0.5) * 0.22, 0.55, (_rng.nextDouble() - 0.5) * 0.22),
      text: text,
      color: color,
      size: size,
    ));
  }

  void _showBubble(String catId, String text, {double duration = 2.4}) {
    _bubbleCatId = catId;
    _bubbleText = text;
    _bubbleUntil = _clockSec + duration;
  }

  void _showBanner(String message) {
    final token = ++_bannerToken;
    if (mounted) setState(() => _bannerText = message);
    Future<void>.delayed(const Duration(milliseconds: 2400), () {
      if (mounted && _bannerToken == token) {
        setState(() => _bannerText = null);
      }
    });
  }

  void _sendActiveCatToItem(RoomItemId itemId, {String emote = '!', String? bubble}) {
    if (_simCats.isEmpty) return;
    final activeId = widget.household.activeCat.id;
    final simCat = _simCats.firstWhere((c) => c.id == activeId, orElse: () => _simCats.first);
    final placed = _placedItems.where((it) => it.id == itemId).firstOrNull;
    if (placed != null) {
      _simulation.commandCatToItem(simCat, placed, _floor, emote: emote);
    }
    if (bubble != null) _showBubble(simCat.id, bubble);
  }

  void _sendActiveCatToLitter({required LitterWasteKind kind}) {
    if (_simCats.isEmpty) return;
    final activeId = widget.household.activeCat.id;
    final simCat = _simCats.firstWhere((c) => c.id == activeId, orElse: () => _simCats.first);
    final litterItem = _placedItems.where((it) => it.id == RoomItemId.litter).firstOrNull;
    if (litterItem == null) {
      _showBanner('Place the Litter Tray in Build mode first!');
      return;
    }
    _simulation.commandCatToLitter(simCat, litterItem, _floor, kind: kind);
    _showBubble(
      simCat.id,
      kind == LitterWasteKind.pee ? 'Heading to pee~ 💧' : 'Heading to poop~ ✨',
    );
  }

  void _celebrateLitterScoop() {
    final litterItem = _placedItems.where((it) => it.id == RoomItemId.litter).firstOrNull;
    if (litterItem == null) return;
    final (lx, lz) = _floor.toWorldXZ(litterItem.x, litterItem.y);
    for (var i = 0; i < 5; i++) {
      _spawnParticle3D(
        vm.Vector3(lx + (i - 2) * 0.14, 0.26, lz),
        '✨',
        AtlasColors.matcha,
        size: 16,
      );
    }
  }

  void _flickRollingToy() {
    if (!widget.household.placedItems.contains(RoomItemId.toy)) {
      _showBanner('Place the Fish Toy in Build mode to toss it!');
      return;
    }
    _syncRollingToy();
    final toy = _rollingToy!;
    final angle = _rng.nextDouble() * math.pi * 2;
    toy.vx = math.cos(angle) * 0.72;
    toy.vy = math.sin(angle) * 0.42;
    toy.verticalVel = 3.2;
    PanaAudio.instance.play(PanaSfx.bounce);
    final (wx, wz) = _floor.toWorldXZ(toy.x, toy.y);
    _spawnParticle3D(vm.Vector3(wx, 0.32, wz), '🐟', AtlasColors.yuzu, size: 17);
  }

  void _dropTreatShower() {
    HapticFeedback.lightImpact();
    PanaAudio.instance.play(PanaSfx.tap);
    for (var i = 0; i < 3; i++) {
      final wx = (_rng.nextDouble() - 0.5) * 2.1;
      final wz = (_rng.nextDouble() - 0.5) * 1.7;
      final pos = _floor.fromWorldXZ(wx, wz);
      final treat = DroppedTreat(
        id: _nextTreatId++,
        x: pos.x,
        y: pos.y,
        bounce: 0.75 + i * 0.22,
      );
      _treats.add(treat);
      _spawnTreatNode(treat);
    }
    _showBanner('Tossed crunchy treats on the floor!');
  }

  void _toggleLaser() {
    HapticFeedback.selectionClick();
    PanaAudio.instance.play(PanaSfx.tap);
    setState(() {
      _laserMode = !_laserMode;
      if (!_laserMode) {
        _laserPos = null;
      } else {
        _laserCatches = 0;
        _laserPos = const RoomPos(0.5, 0.75);
      }
    });
  }

  void _enterDecorate() {
    HapticFeedback.mediumImpact();
    PanaAudio.instance.play(PanaSfx.tap);
    setState(() {
      _laserMode = false;
      _laserPos = null;
    });
    widget.onDecorateModeChanged(true);
  }

  void _exitDecorate({RoomItemId? newlyPlacedItem}) {
    HapticFeedback.lightImpact();
    PanaAudio.instance.play(PanaSfx.tap);
    setState(() => _dragTarget = null);
    _placementRingNode?.visible = false;
    widget.onDecorateModeChanged(false);
    if (newlyPlacedItem != null) {
      _sendActiveCatToItem(newlyPlacedItem, emote: '!');
    }
  }

  /// Intersects a screen touch point with the 3D room floor plane (`Y = planeY`).
  vm.Vector3? _screenToFloor3D(Offset localPos, {double planeY = 0.0}) {
    if (!_sceneReady) return null;
    final cam = _cameraComp.toCamera();
    final ray = cam.screenPointToRay(
      vm.Vector2(localPos.dx, localPos.dy),
      Size2D(_viewSize.width, _viewSize.height),
    );
    if (ray.direction.y.abs() < 1e-4) return null;
    final t = (planeY - ray.origin.y) / ray.direction.y;
    if (t <= 0) return null;
    return ray.origin + ray.direction * t;
  }

  SimCat? _hitTestCat3D(vm.Vector3 floorPt) {
    SimCat? best;
    var bestD = 0.56;
    for (final c in _simCats) {
      final (cx, cz) = _floor.toWorldXZ(c.x, c.y);
      final d = math.sqrt(math.pow(floorPt.x - cx, 2) + math.pow(floorPt.z - cz, 2));
      if (d < bestD) {
        bestD = d;
        best = c;
      }
    }
    return best;
  }

  RoomItemId? _hitTestItem3D(vm.Vector3 floorPt) {
    RoomItemId? best;
    var bestD = double.infinity;
    for (final it in _placedItems) {
      final meta = kRoomItemMap[it.id]!;
      final (ix, iz) = _floor.toWorldXZ(it.x, it.y);
      final d = math.sqrt(math.pow(floorPt.x - ix, 2) + math.pow(floorPt.z - iz, 2));
      final hitRadius = math.max(0.42, meta.collisionRadius + 0.14);
      if (d < hitRadius && d < bestD) {
        bestD = d;
        best = it.id;
      }
    }
    return best;
  }

  bool _itemOverlapsOther(RoomItemId movingId, double wx, double wz) {
    final movingMeta = kRoomItemMap[movingId]!;
    if (movingMeta.isRug) return false;
    final mr = movingMeta.collisionRadius;
    for (final it in _placedItems) {
      if (it.id == movingId) continue;
      final otherMeta = kRoomItemMap[it.id]!;
      if (otherMeta.isRug) continue;
      final (ox, oz) = _floor.toWorldXZ(it.x, it.y);
      final d = math.sqrt(math.pow(wx - ox, 2) + math.pow(wz - oz, 2));
      if (d < mr + otherMeta.collisionRadius - 0.04) return true;
    }
    return false;
  }

  void _handleTapUp(TapUpDetails details) {
    if (widget.decorateMode) return;
    final floorPt = _screenToFloor3D(details.localPosition);
    if (floorPt == null) return;

    if (_laserMode) {
      final (cx, cz) = _floor.clampWorldXZ(floorPt.x, floorPt.z);
      _laserPos = _floor.fromWorldXZ(cx, cz);
      return;
    }

    // 1. Check 3D Cat tap
    final hitCat = _hitTestCat3D(floorPt);
    if (hitCat != null) {
      HapticFeedback.lightImpact();
      PanaAudio.instance.play(PanaSfx.purr);
      widget.onPetCat(hitCat.id, fullRub: false);
      final (cx, cz) = _floor.toWorldXZ(hitCat.x, hitCat.y);
      _spawnParticle3D(vm.Vector3(cx, 0.56 + hitCat.worldY, cz), '♥', AtlasColors.vermilion, size: 19);
      const quips = ['Purrrr~ ♡', 'Mrrp~!', 'Rub my ears~', 'So warm~ ♪'];
      _showBubble(hitCat.id, quips[_rng.nextInt(quips.length)]);
      return;
    }

    // 2. Check 3D Furniture / Interactive Prop tap
    final hitItem = _hitTestItem3D(floorPt);
    if (hitItem != null) {
      HapticFeedback.selectionClick();
      _itemWiggles[hitItem] = 0.45;
      switch (hitItem) {
        case RoomItemId.food:
        case RoomItemId.bambooBowls:
        case RoomItemId.autoFeeder:
          PanaAudio.instance.play(PanaSfx.feed);
          widget.onTapFood();
          return;
        case RoomItemId.water:
          PanaAudio.instance.play(PanaSfx.water);
          widget.onTapWater();
          return;
        case RoomItemId.litter:
          widget.onTapLitter();
          return;
        case RoomItemId.toy:
          _flickRollingToy();
          return;
        default:
          PanaAudio.instance.play(PanaSfx.tap);
          final meta = kRoomItemMap[hitItem]!;
          _sendActiveCatToItem(hitItem, emote: '!', bubble: meta.reaction);
          return;
      }
    }

    // 3. Open 3D floor tap -> call active cat smoothly around obstacles!
    if (floorPt.x.abs() <= RoomFloor.worldHalfWidth + 0.35 &&
        floorPt.z.abs() <= RoomFloor.worldHalfDepth + 0.35 &&
        _simCats.isNotEmpty) {
      HapticFeedback.selectionClick();
      PanaAudio.instance.play(PanaSfx.tap);
      final active = _simCats.firstWhere(
        (c) => c.id == widget.household.activeCat.id,
        orElse: () => _simCats.first,
      );
      final (cx, cz) = _floor.clampWorldXZ(floorPt.x, floorPt.z, margin: 0.14);
      _simulation.commandCatToPoint(active, _floor.fromWorldXZ(cx, cz), _floor);
      _spawnParticle3D(vm.Vector3(cx, 0.15, cz), '🐾', AtlasColors.cocoa, size: 15);
    }
  }

  void _handleScaleStart(ScaleStartDetails details) {
    _pinchStartDistance = _camDistanceGoal;
    _lastScaleFocal = details.localFocalPoint;
    if (details.pointerCount >= 2) {
      _isOrbiting = true;
      _dragTarget = null;
      _rubbedCatId = null;
      return;
    }
    _handlePanStart(DragStartDetails(localPosition: details.localFocalPoint));
  }

  void _handleScaleUpdate(ScaleUpdateDetails details) {
    final prev = _lastScaleFocal ?? details.localFocalPoint;
    final delta = details.localFocalPoint - prev;
    _lastScaleFocal = details.localFocalPoint;

    if (details.pointerCount >= 2 || (details.scale - 1.0).abs() > 0.02) {
      final minD = widget.decorateMode ? 4.2 : 1.35;
      final maxD = widget.decorateMode ? 7.6 : 5.35;
      _camDistanceGoal = (_pinchStartDistance / details.scale.clamp(0.4, 2.8)).clamp(minD, maxD);
      _camAzimuthGoal = (_camAzimuthGoal - delta.dx * 0.005).clamp(-0.46, 0.46);
      return;
    }
    _handlePanUpdate(DragUpdateDetails(
      globalPosition: details.focalPoint,
      localPosition: details.localFocalPoint,
      delta: delta,
    ));
  }

  void _handleScaleEnd(ScaleEndDetails details) {
    _lastScaleFocal = null;
    _handlePanEnd(DragEndDetails());
  }

  void _handlePanStart(DragStartDetails details) {
    final floorPt = _screenToFloor3D(details.localPosition);

    if (widget.decorateMode && floorPt != null) {
      final hitItem = _hitTestItem3D(floorPt);
      if (hitItem != null) {
        HapticFeedback.selectionClick();
        setState(() => _dragTarget = _DragTarget3D.item(hitItem));
        _updatePlacementRing(hitItem, floorPt.x, floorPt.z);
        return;
      }
      final hitCat = _hitTestCat3D(floorPt);
      if (hitCat != null) {
        HapticFeedback.selectionClick();
        setState(() => _dragTarget = _DragTarget3D.cat(hitCat.id));
        return;
      }
      _isOrbiting = true;
      return;
    }

    if (_laserMode && floorPt != null) {
      final (cx, cz) = _floor.clampWorldXZ(floorPt.x, floorPt.z);
      _laserPos = _floor.fromWorldXZ(cx, cz);
      return;
    }

    // Check Rub-to-Pet directly on a 3D cat!
    if (floorPt != null) {
      final hitCat = _hitTestCat3D(floorPt);
      if (hitCat != null) {
        _rubbedCatId = hitCat.id;
        _rubProgress = 0.0;
        _lastRubOffset = details.localPosition;
        PanaAudio.instance.play(PanaSfx.purr);
        return;
      }
    }

    // Otherwise smoothly orbit the 3D miniature Japanese diorama!
    _isOrbiting = true;
  }

  void _updatePlacementRing(RoomItemId id, double wx, double wz) {
    final ring = _placementRingNode;
    final mat = _placementRingMat;
    if (ring == null || mat == null) return;
    final (cx, cz) = _floor.clampWorldXZ(wx, wz, margin: 0.12);
    _dragHasCollision = _itemOverlapsOther(id, cx, cz);
    mat.setBaseColor((_dragHasCollision ? AtlasColors.vermilion : AtlasColors.matcha).toRgba());
    ring
      ..visible = true
      ..position = vm.Vector3(cx, 0.018, cz);
  }

  void _handlePanUpdate(DragUpdateDetails details) {
    if (_isOrbiting) {
      final azLim = widget.decorateMode ? 0.55 : 0.42;
      final minPol = widget.decorateMode ? 0.52 : 0.16;
      final maxPol = widget.decorateMode ? 1.06 : 0.78;
      _camAzimuthGoal = (_camAzimuthGoal - details.delta.dx * 0.006).clamp(-azLim, azLim);
      _camPolarGoal = (_camPolarGoal + details.delta.dy * 0.005).clamp(minPol, maxPol);
      return;
    }

    final floorPt = _screenToFloor3D(details.localPosition);

    if (widget.decorateMode && _dragTarget != null && floorPt != null) {
      final (cx, cz) = _floor.clampWorldXZ(floorPt.x, floorPt.z, margin: 0.12);
      final clamped = _floor.fromWorldXZ(cx, cz);
      if (_dragTarget!.isCat) {
        final c = _simCats.where((e) => e.id == _dragTarget!.catId).firstOrNull;
        if (c != null) {
          c.x = clamped.x;
          c.y = clamped.y;
          c.targetX = clamped.x;
          c.targetY = clamped.y;
          c.behavior = CatBehavior.idle;
        }
        widget.onMoveCat(_dragTarget!.catId!, clamped);
      } else {
        final id = _dragTarget!.itemId!;
        _updatePlacementRing(id, cx, cz);
        if (id == RoomItemId.toy && _rollingToy != null) {
          _rollingToy!
            ..x = clamped.x
            ..y = clamped.y
            ..vx = 0
            ..vy = 0;
        }
        widget.onMoveItem(id, clamped);
      }
      return;
    }

    if (_laserMode && floorPt != null) {
      final (cx, cz) = _floor.clampWorldXZ(floorPt.x, floorPt.z);
      _laserPos = _floor.fromWorldXZ(cx, cz);
      return;
    }

    if (_rubbedCatId != null && _lastRubOffset != null) {
      final dist = (details.localPosition - _lastRubOffset!).distance;
      _lastRubOffset = details.localPosition;
      _rubProgress += dist / 210.0;

      final simCat = _simCats.where((c) => c.id == _rubbedCatId).firstOrNull;
      if (simCat != null && _rng.nextDouble() < 0.14) {
        final (cx, cz) = _floor.toWorldXZ(simCat.x, simCat.y);
        _spawnParticle3D(vm.Vector3(cx, 0.56 + simCat.worldY, cz), '♥', AtlasColors.vermilion, size: 15);
      }

      if (_rubProgress >= 1.0 && simCat != null) {
        _rubProgress = 0.0;
        HapticFeedback.mediumImpact();
        PanaAudio.instance.play(PanaSfx.purr);
        PanaAudio.instance.play(PanaSfx.coin);
        widget.onPetCat(simCat.id, fullRub: true);
        final (cx, cz) = _floor.toWorldXZ(simCat.x, simCat.y);
        _spawnParticle3D(vm.Vector3(cx, 0.72 + simCat.worldY, cz), '+1 🐟', AtlasColors.yuzu, size: 14);
        _showBubble(simCat.id, 'Purrrrr~ heaven! ♡');
      }
    }
  }

  void _handlePanEnd(DragEndDetails details) {
    _isOrbiting = false;
    if (_dragTarget != null) {
      _placementRingNode?.visible = false;
      if (_dragTarget!.itemId == RoomItemId.litter) {
        _syncLitterWasteNodes();
      }
      _syncItemGlowLights();
      setState(() => _dragTarget = null);
    }
    _rubbedCatId = null;
    _rubProgress = 0.0;
    _lastRubOffset = null;
  }

  Offset? _projectToScreen(vm.Vector3 worldPt) {
    if (!_sceneReady) return null;
    final cam = _cameraComp.toCamera();
    final pt = cam.worldToScreen(worldPt, Size2D(_viewSize.width, _viewSize.height));
    if (pt == null) return null;
    return Offset(pt.x, pt.y);
  }

  @override
  Widget build(BuildContext context) {
    final litterMessCount = widget.household.litterWastesInRoom().length;
    final hasLitter = widget.household.placedItems.contains(RoomItemId.litter);

    return LayoutBuilder(
      builder: (context, constraints) {
        _viewSize = constraints.biggest;
        return Stack(
          fit: StackFit.expand,
          children: [
            // 1. REAL-TIME 3D JAPANESE HOUSE DIORAMA (or clean fallback during headless unit tests)
            if (_gpuFallback)
              Container(
                color: const Color(0xFFF3ECE0),
                child: Image.asset(
                  _roomSpec.bgAsset,
                  fit: BoxFit.cover,
                ),
              )
            else if (!_sceneReady)
              Container(
                color: const Color(0xFF141210),
                child: Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const SizedBox(
                        width: 28,
                        height: 28,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.6,
                          color: Color(0xFFE8A45C),
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Preparing 3D House...',
                        style: AtlasText.body(
                          size: 13,
                          weight: FontWeight.w700,
                          color: const Color(0xFFDCD3C8),
                        ),
                      ),
                    ],
                  ),
                ),
              )
            else
              GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTapUp: _handleTapUp,
                onScaleStart: _handleScaleStart,
                onScaleUpdate: _handleScaleUpdate,
                onScaleEnd: _handleScaleEnd,
                onDoubleTap: _resetCamera,
                child: SceneView(
                  _scene!,
                  warmUp: !kIsWeb,
                  onTick: _onSceneTick,
                  loadingBuilder: (context, progress) => Container(
                    color: const Color(0xFF141210),
                    child: Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const SizedBox(
                            width: 26,
                            height: 26,
                            child: CircularProgressIndicator(
                              strokeWidth: 2.5,
                              color: Color(0xFFE8A45C),
                            ),
                          ),
                          const SizedBox(height: 10),
                          Text(
                            'Warming shaders...',
                            style: AtlasText.body(
                              size: 12.5,
                              weight: FontWeight.w700,
                              color: const Color(0xFFDCD3C8),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  errorBuilder: (context, error, retry) => Container(
                    color: const Color(0xFF141210),
                    child: Image.asset(_roomSpec.bgAsset, fit: BoxFit.cover),
                  ),
                ),
              ),

            // 2. PROJECTED 3D->2D SPEECH BUBBLES, PARTICLES & PURR RING
            IgnorePointer(
              child: CustomPaint(
                painter: _Projected3DOverlayPainter(
                  repaint: _overlayRepaint,
                  simCats: _simCats,
                  floor: _floor,
                  project: _projectToScreen,
                  particles: _particles,
                  bubbleCatId: _clockSec < _bubbleUntil ? _bubbleCatId : null,
                  bubbleText: _bubbleText,
                  rubbedCatId: _rubbedCatId,
                  rubProgress: _rubProgress,
                ),
              ),
            ),

            // 3. SUBTLE CAMERA PRESET TOGGLE (Top-Right below HUD — Room <-> Close-Up Cat Cam)
            if (!widget.decorateMode && !_laserMode)
              Positioned(
                top: MediaQuery.paddingOf(context).top + 54,
                right: 12,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    GlassHudButton(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      radius: 12,
                      onTap: _toggleCameraMode,
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            _cameraMode == RoomCameraMode.followCat
                                ? Icons.zoom_out_map_rounded
                                : Icons.center_focus_strong_rounded,
                            size: 15,
                            color: const Color(0xFFF3B06B),
                          ),
                          const SizedBox(width: 5),
                          Text(
                            _cameraMode == RoomCameraMode.followCat ? 'Room' : 'Follow',
                            style: AtlasText.body(
                              size: 11.5,
                              weight: FontWeight.w800,
                              color: Colors.white,
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (hasLitter && litterMessCount > 0) ...[
                      const SizedBox(height: 6),
                      GlassHudButton(
                        backgroundColor: const Color(0xE03A7550),
                        borderColor: const Color(0x66A8F0C0),
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        radius: 12,
                        onTap: widget.onTapLitter,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Text('✨', style: TextStyle(fontSize: 12)),
                            const SizedBox(width: 4),
                            Text(
                              'Scoop ($litterMessCount)',
                              style: AtlasText.body(
                                size: 11.5,
                                weight: FontWeight.w800,
                                color: Colors.white,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ],
                ),
              ),

            // 4. BUILD MODE REMOVE BUTTON FOR CURRENTLY DRAGGED ITEM
            if (widget.decorateMode && _dragTarget?.itemId != null)
              Positioned(
                bottom: 14,
                left: 0,
                right: 0,
                child: Center(
                  child: GlassHudButton(
                    backgroundColor: const Color(0xE8B9322F),
                    borderColor: const Color(0x66FFCCC9),
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                    onTap: () {
                      final id = _dragTarget!.itemId!;
                      setState(() => _dragTarget = null);
                      _placementRingNode?.visible = false;
                      widget.onRemoveItem(id);
                    },
                    child: Text(
                      '✕ Remove ${kRoomItemMap[_dragTarget!.itemId!]!.shortLabel}',
                      style: AtlasText.body(size: 12.5, weight: FontWeight.w800, color: Colors.white),
                    ),
                  ),
                ),
              ),

            // 5. LASER MODE BANNER
            if (_laserMode)
              Positioned(
                top: MediaQuery.paddingOf(context).top + 56,
                left: 16,
                right: 16,
                child: Center(
                  child: GlassHudPill(
                    backgroundColor: const Color(0xE6B9322F),
                    borderColor: const Color(0x77FFD5D2),
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          '🔴 Drag floor · Pounces: $_laserCatches',
                          style: AtlasText.body(size: 12, weight: FontWeight.w800, color: Colors.white),
                        ),
                        const SizedBox(width: 8),
                        GestureDetector(
                          onTap: _toggleLaser,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(7),
                            ),
                            child: Text(
                              'Stop',
                              style: AtlasText.body(
                                size: 11,
                                weight: FontWeight.w900,
                                color: AtlasColors.vermilion,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),

            // 6. FLOATING TOAST BANNER
            if (_bannerText != null)
              Positioned(
                top: MediaQuery.paddingOf(context).top + 56,
                left: 22,
                right: 22,
                child: IgnorePointer(
                  child: Center(
                    child: GlassHudPill(
                      backgroundColor: const Color(0xE6181614),
                      borderColor: const Color(0x55F3B06B),
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                      child: Text(
                        _bannerText!,
                        textAlign: TextAlign.center,
                        style: AtlasText.body(
                          size: 13,
                          weight: FontWeight.w800,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}

class _Projected3DOverlayPainter extends CustomPainter {
  _Projected3DOverlayPainter({
    required Listenable repaint,
    required this.simCats,
    required this.floor,
    required this.project,
    required this.particles,
    required this.bubbleCatId,
    required this.bubbleText,
    required this.rubbedCatId,
    required this.rubProgress,
  }) : super(repaint: repaint);

  final List<SimCat> simCats;
  final RoomFloor floor;
  final Offset? Function(vm.Vector3) project;
  final List<_FloatingParticle3D> particles;
  final String? bubbleCatId;
  final String? bubbleText;
  final String? rubbedCatId;
  final double rubProgress;

  @override
  void paint(Canvas canvas, Size size) {
    // 1. Floating 3D-projected particles
    for (final p in particles) {
      final pt = project(p.worldPos);
      if (pt == null) continue;
      final alpha = (p.life / p.maxLife).clamp(0.0, 1.0);
      final tp = TextPainter(
        text: TextSpan(
          text: p.text,
          style: TextStyle(
            fontSize: p.size,
            fontWeight: FontWeight.w900,
            color: p.color.withValues(alpha: alpha),
            shadows: [
              Shadow(
                color: Colors.white.withValues(alpha: alpha * 0.9),
                blurRadius: 3,
              ),
            ],
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(pt.dx - tp.width / 2, pt.dy - tp.height / 2));
    }

    // 2. Rub-to-Pet Circular Purr Ring over active rubbed cat
    if (rubbedCatId != null) {
      final cat = simCats.where((c) => c.id == rubbedCatId).firstOrNull;
      if (cat != null) {
        final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
        final pt = project(vm.Vector3(cx, 0.68 + cat.worldY, cz));
        if (pt != null) {
          const r = 18.0;
          canvas.drawCircle(
            pt,
            r,
            Paint()
              ..color = AtlasColors.paper.withValues(alpha: 0.85)
              ..style = PaintingStyle.stroke
              ..strokeWidth = 5,
          );
          canvas.drawArc(
            Rect.fromCircle(center: pt, radius: r),
            -math.pi / 2,
            math.pi * 2 * rubProgress.clamp(0.0, 1.0),
            false,
            Paint()
              ..color = AtlasColors.vermilion
              ..style = PaintingStyle.stroke
              ..strokeWidth = 5
              ..strokeCap = StrokeCap.round,
          );
        }
      }
    }

    // 3. Cute speech/emote bubble over cat's 3D head
    for (final cat in simCats) {
      final text = (bubbleCatId == cat.id && bubbleText != null)
          ? bubbleText
          : cat.emoteText;
      if (text == null || text.isEmpty) continue;
      final (cx, cz) = floor.toWorldXZ(cat.x, cat.y);
      final pt = project(vm.Vector3(cx, 0.72 + cat.worldY, cz));
      if (pt == null) continue;

      final tp = TextPainter(
        text: TextSpan(
          text: text,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w800,
            color: Color(0xFFFDF7EE),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: 180);

      final w = tp.width + 20;
      final h = tp.height + 10;
      final bx = (pt.dx - w / 2).clamp(10.0, size.width - w - 10.0);
      final by = (pt.dy - h - 6).clamp(64.0, size.height - h - 90.0);
      final rrect = RRect.fromRectAndRadius(
        Rect.fromLTWH(bx, by, w, h),
        const Radius.circular(12),
      );
      canvas.drawRRect(rrect, Paint()..color = const Color(0xD8171513));
      canvas.drawRRect(
        rrect,
        Paint()
          ..color = const Color(0x45FFF2DC)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.1,
      );
      tp.paint(canvas, Offset(bx + 10, by + 5));
    }
  }

  @override
  bool shouldRepaint(covariant _Projected3DOverlayPainter oldDelegate) => true;
}
