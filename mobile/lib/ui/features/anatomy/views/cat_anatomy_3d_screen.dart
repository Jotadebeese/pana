import 'dart:math' as math;

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/services.dart';
import 'package:flutter_scene/scene.dart';
import 'package:material_ui/material_ui.dart';
import 'package:vector_math/vector_math.dart' as vm;

import '../../../../domain/data/cat_knowledge.dart';
import '../../../../domain/models/cat_entity.dart';
import '../../../core/audio/pana_audio.dart';
import '../../../core/theme/atlas_theme.dart';

/// Exact lighting features used by the 3D X-Ray Anatomy scene.
final _kPanaAnatomySceneFeatures = SceneFeatures.define(const {
  SceneFeature.shadows,
  SceneFeature.ambientOcclusion,
});

/// Interactive 3D "Inside My Cat" X-Ray & Organs Explorer.
///
/// Renders the sculpted 3D anatomical model (`assets/models/cat_anatomy.glb`) in
/// real-time 3D with:
/// - 360° touch orbit + zoom (`OrbitCameraController`)
/// - Smooth Skin ↔ Crystal X-Ray opacity slider driving `BodyShell` alpha live
/// - Live beating Heart (synced to BPM), breathing Lungs, scaling Stomach & Bladder
/// - Direct 3D raycast tap-to-inspect any organ + plain-English owner guidance
/// - Quick toggle to view the illustrated 2D Clinical Atlas Plate as well
class CatAnatomy3DScreen extends StatefulWidget {
  const CatAnatomy3DScreen({
    super.key,
    required this.cat,
    required this.liveHeartRateBpm,
    required this.liveBreathRateRpm,
    required this.liveStatus,
    required this.onSimulateMeal,
    required this.onSimulateWater,
    this.onSendToLitter,
  });

  final CatEntity cat;
  final int liveHeartRateBpm;
  final int liveBreathRateRpm;
  final String liveStatus;
  final VoidCallback onSimulateMeal;
  final VoidCallback onSimulateWater;
  final void Function(bool isPoop)? onSendToLitter;

  @override
  State<CatAnatomy3DScreen> createState() => _CatAnatomy3DScreenState();
}

class _CatAnatomy3DScreenState extends State<CatAnatomy3DScreen> {
  Scene? _scene;
  final Node _cameraNode = Node(name: 'AnatomyCamera');
  late final CameraComponent _cameraComp;
  late final OrbitCameraController _orbit;

  bool _sceneReady = false;
  bool _gpuError = false;
  bool _show2DPlate = false;

  /// Outer fur/skin shell opacity (`0.0` pure organs, `0.28` crystal X-ray, `0.82` soft coat).
  double _shellOpacity = 0.28;
  OrganSystemId _selectedOrgan = OrganSystemId.heart;
  double _animClock = 0.0;

  Node? _modelRoot;
  Node? _bodyShellNode;
  final Map<OrganSystemId, Node> _organNodes = {};
  final Map<OrganSystemId, vm.Vector3> _organBaseScales = {};

  Size _viewportSize = const Size(390, 420);

  OrganSystemInfo get _selectedInfo =>
      kOrganSystems.firstWhere((o) => o.id == _selectedOrgan);

  @override
  void initState() {
    super.initState();
    _cameraComp = CameraComponent(
      projection: PerspectiveProjection(fovRadiansY: 42 * vm.degrees2Radians),
      activateOnMount: true,
    );
    _orbit = OrbitCameraController(
      target: vm.Vector3(0.0, 0.36, 0.0),
      distance: 1.62,
      azimuth: 1.18,
      polar: 0.14,
      minDistance: 0.90,
      maxDistance: 2.9,
      minPolar: -0.55,
      maxPolar: 1.05,
      smoothing: 0.08,
    );
    _cameraNode
      ..addComponent(_cameraComp)
      ..addComponent(_orbit);

    _bootScene();
  }

  Future<void> _bootScene() async {
    try {
      await Scene.initializeStaticResources();
      if (!mounted) return;
      final scene = Scene()
        ..features = _kPanaAnatomySceneFeatures
        ..renderScale = kIsWeb ? 0.85 : 1.0
        ..antiAliasingMode = kIsWeb ? AntiAliasingMode.fxaa : AntiAliasingMode.auto;
      scene.renderQuality.tier =
          kIsWeb ? RenderQualityTier.medium : RenderQualityTier.high;
      scene.renderQuality.adaptive = true;
      _scene = scene;

      scene.root.add(_cameraNode);

      // Deep Obsidian-Slate Medical Visualization Studio (Apple Vision Pro / NatGeo clarity!)
      scene.skybox = Skybox(
        GradientSkySource(
          zenithColor: const Color(0xFF0A1018).toLinearRgb(),
          horizonColor: const Color(0xFF152230).toLinearRgb(),
          groundColor: const Color(0xFF0C131C).toLinearRgb(),
          sunDirection: vm.Vector3(0.45, 0.85, 0.55),
          sunColor: vm.Vector3(1.5, 1.65, 1.85),
        ),
      );
      scene.hemisphereLight = HemisphereLight(
        skyColor: const Color(0xFF8BB8D6).toLinearRgb(),
        groundColor: const Color(0xFF283440).toLinearRgb(),
        intensity: 0.65,
      );
      scene.directionalLight = DirectionalLight(
        direction: vm.Vector3(-0.35, -0.82, -0.45),
        color: const Color(0xFFF2F7FF).toLinearRgb(),
        intensity: 2.85,
        castsShadow: true,
        shadowCascadeCount: 1,
        shadowMaxDistance: 5.5,
        shadowMapResolution: kIsWeb ? 512 : 1024,
        shadowDepthBias: 0.004,
        shadowNormalBias: 0.012,
        shadowSoftness: 0.08,
      );
      scene.environmentIntensity = 0.62;
      scene.environmentSettings = EnvironmentSettings(
        toneMapping: ToneMappingMode.aces,
        exposure: 1.04,
        colorGradingEnabled: true,
        contrast: 1.08,
        saturation: 1.08,
        ambientOcclusionEnabled: true,
        ambientOcclusionMethod: AmbientOcclusionMethod.obscurance,
        ambientOcclusionHalfResolution: true,
        ambientOcclusionIntensity: 0.85,
        ambientOcclusionMultiBounce: 0.3,
        bloomEnabled: true,
        bloomThreshold: 0.90,
        bloomIntensity: 0.22,
        bloomScatter: 0.62,
        vignetteEnabled: true,
        vignetteIntensity: 0.26,
      );

      // Sleek brushed dark-titanium turntable pedestal under the cat's paws
      final pedestalMat = PhysicallyBasedMaterial()
        ..setBaseColor(const Color(0xFF1D2936).toRgba())
        ..roughnessFactor = 0.42
        ..metallicFactor = 0.35;
      final pedestal = Node(
        name: 'AnatomyPedestal',
        localTransform: vm.Matrix4.translation(vm.Vector3(0, -0.022, 0)),
        mesh: Mesh(
          CylinderGeometry(bottomRadius: 0.66, topRadius: 0.64, height: 0.04, radialSegments: 48),
          pedestalMat,
        ),
      )
        ..raycastable = false
        ..shadowStatic = true;
      scene.root.add(pedestal);

      // Load our Blender-sculpted 3D feline anatomy model!
      Node? root;
      try {
        root = await loadScene('assets/models/cat_anatomy.glb');
      } catch (_) {
        root = await Node.fromGlbAsset('assets/models/cat_anatomy.glb');
      }
      if (!mounted) return;

      _modelRoot = root;
      scene.root.add(root);

      _bodyShellNode = root.getChildByName('BodyShell');
      if (_bodyShellNode != null) {
        _bodyShellNode!.raycastable = false;
        _bodyShellNode!.shadowCastingMode = ShadowCastingMode.off;
      }

      for (final organ in kOrganSystems) {
        final node = root.getChildByName(organ.nodeName);
        if (node != null) {
          _organNodes[organ.id] = node;
          _organBaseScales[organ.id] = node.scale;
        }
      }

      _applyShellOpacity();
      _applyOrganHighlights();

      if (mounted) setState(() => _sceneReady = true);
    } catch (_) {
      if (mounted) setState(() => _gpuError = true);
    }
  }

  void _applyShellOpacity() {
    final shell = _bodyShellNode;
    if (shell == null) return;
    shell.visible = _shellOpacity > 0.02;
    void walk(Node n) {
      final mesh = n.mesh;
      if (mesh != null) {
        for (final p in mesh.primitives) {
          final mat = p.material;
          if (mat is PhysicallyBasedMaterial) {
            mat.alphaMode = AlphaMode.blend;
            final c = const Color(0xFFD5E6F2).toLinearRgba();
            mat.baseColorFactor = vm.Vector4(c.x, c.y, c.z, _shellOpacity.clamp(0.0, 0.88));
          }
        }
      }
      for (final child in n.children) {
        walk(child);
      }
    }

    walk(shell);
  }

  void _applyOrganHighlights() {
    for (final organ in kOrganSystems) {
      final node = _organNodes[organ.id];
      if (node == null) continue;
      final selected = organ.id == _selectedOrgan;
      node.highlightColor = selected
          ? Color(organ.accentHex).toLinearRgba()
          : null;
    }
  }

  void _onTick(Duration elapsed, double dt) {
    final safeDt = dt.clamp(0.001, 0.05);
    _animClock += safeDt;

    // 1. Live Beating 3D Heart (realistic lub-dub double-pulse synced to BPM!)
    final heart = _organNodes[OrganSystemId.heart];
    if (heart != null) {
      final beatsPerSec = widget.liveHeartRateBpm / 60.0;
      final phase = (_animClock * beatsPerSec) % 1.0;
      double pulse = 0.0;
      if (phase < 0.16) {
        pulse = math.sin((phase / 0.16) * math.pi) * 0.12;
      } else if (phase > 0.22 && phase < 0.36) {
        pulse = math.sin(((phase - 0.22) / 0.14) * math.pi) * 0.075;
      }
      final base = _organBaseScales[OrganSystemId.heart] ?? vm.Vector3.all(1.0);
      final s = 1.0 + pulse + (_selectedOrgan == OrganSystemId.heart ? 0.05 : 0.0);
      heart.scale = base * s;
    }

    // 2. Live Breathing 3D Lungs (smooth rhythmic respiratory expansion!)
    final lungs = _organNodes[OrganSystemId.lungs];
    if (lungs != null) {
      final breathsPerSec = widget.liveBreathRateRpm / 60.0;
      final breath = (math.sin(_animClock * breathsPerSec * math.pi * 2) * 0.5 + 0.5) * 0.075;
      final base = _organBaseScales[OrganSystemId.lungs] ?? vm.Vector3.all(1.0);
      lungs.scale = base * (0.97 + breath);
    }

    // 3. Live Stomach scaled by current fullness (`cat.stomachFill`)!
    final stomach = _organNodes[OrganSystemId.stomach];
    if (stomach != null) {
      final fillT = (widget.cat.stomachFill / 100.0).clamp(0.0, 1.0);
      final digestPulse = math.sin(_animClock * 2.6) * 0.025 * fillT;
      final base = _organBaseScales[OrganSystemId.stomach] ?? vm.Vector3.all(1.0);
      stomach.scale = base * (0.78 + fillT * 0.36 + digestPulse);
    }

    // 4. Live Bladder scaled directly by hydration/bladder fill (`cat.bladderFill`)!
    final bladder = _organNodes[OrganSystemId.bladder];
    if (bladder != null) {
      final fillT = (widget.cat.bladderFill / 100.0).clamp(0.0, 1.0);
      final base = _organBaseScales[OrganSystemId.bladder] ?? vm.Vector3.all(1.0);
      final pulse = fillT > 0.72 ? math.sin(_animClock * 4.8) * 0.035 : 0.0;
      bladder.scale = base * (0.68 + fillT * 0.54 + pulse);
    }

    // 5. Gentle peristalsis glow pulse on Intestines when digesting toward poop
    final intestines = _organNodes[OrganSystemId.intestines];
    if (intestines != null) {
      final poopT = (widget.cat.poopNeed / 100.0).clamp(0.0, 1.0);
      final base = _organBaseScales[OrganSystemId.intestines] ?? vm.Vector3.all(1.0);
      final wave = math.sin(_animClock * 2.1) * 0.028 * (0.3 + poopT * 0.7);
      intestines.scale = base * (0.96 + poopT * 0.10 + wave);
    }
  }

  void _handleTap3D(TapUpDetails details) {
    final scene = _scene;
    if (!_sceneReady || scene == null || _modelRoot == null) return;
    final cam = _cameraComp.toCamera();
    final ray = cam.screenPointToRay(
      vm.Vector2(details.localPosition.dx, details.localPosition.dy),
      Size2D(_viewportSize.width, _viewportSize.height),
    );
    final hit = scene.raycast(
      ray,
      where: (node) => node.name != 'BodyShell' && node.name != 'AnatomyPedestal',
    );
    if (hit == null) return;

    // Walk up from hit mesh node to find its named Organ_* node
    Node? cursor = hit.node;
    while (cursor != null) {
      final info = organSystemByNodeName(cursor.name);
      if (info != null) {
        _selectOrgan(info.id);
        return;
      }
      cursor = cursor.parent;
    }
  }

  void _selectOrgan(OrganSystemId id) {
    HapticFeedback.selectionClick();
    if (id == OrganSystemId.heart) {
      PanaAudio.instance.play(PanaSfx.heartbeat);
    } else {
      PanaAudio.instance.play(PanaSfx.tap);
    }
    setState(() => _selectedOrgan = id);
    _applyOrganHighlights();
  }

  String _liveReadingFor(OrganSystemId id) {
    final c = widget.cat;
    return switch (id) {
      OrganSystemId.heart => '${widget.liveHeartRateBpm} BPM · ${widget.liveStatus}',
      OrganSystemId.lungs => '${widget.liveBreathRateRpm} breaths/min · Quiet nose breathing',
      OrganSystemId.stomach => '${c.stomachFill}% full · Hunger ${c.hunger}%',
      OrganSystemId.intestines => 'Digestion ${c.poopNeed}% toward next poop visit',
      OrganSystemId.kidneys => 'Hydration ${c.hydration}% · Filtering smoothly',
      OrganSystemId.bladder => '${c.bladderFill}% full${c.bladderFill >= 75 ? ' · Ready to pee!' : ' · Comfortable'}',
      OrganSystemId.liver => 'Healthy metabolism · ${c.weightKg.toStringAsFixed(1)} kg',
      OrganSystemId.brain => 'Joy ${c.joy}% · Alert & curious',
      OrganSystemId.spine => 'Age: ${c.ageStage.label} · Agile & springy',
    };
  }

  @override
  Widget build(BuildContext context) {
    final info = _selectedInfo;
    final accent = Color(info.accentHex);
    final topPad = MediaQuery.paddingOf(context).top;

    return Container(
      color: AtlasColors.appBg,
      child: Column(
        children: [
          // 1. TOP BAR: Inside {Cat Name} + 3D/2D Switcher
          Padding(
            padding: EdgeInsets.fromLTRB(14, topPad + 8, 14, 6),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Inside ${widget.cat.name}', style: AtlasText.pixel(size: 14)),
                      Text(
                        '360° X-Ray · Drag to rotate, tap any organ',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: AtlasText.body(size: 11.5, color: AtlasColors.inkSoft),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                PixelButton(
                  backgroundColor: _show2DPlate ? AtlasColors.persimmon : AtlasColors.paper,
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  onTap: () {
                    HapticFeedback.selectionClick();
                    setState(() => _show2DPlate = !_show2DPlate);
                  },
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        _show2DPlate ? Icons.view_in_ar_rounded : Icons.layers_outlined,
                        size: 15,
                        color: _show2DPlate ? Colors.white : AtlasColors.persimmon,
                      ),
                      const SizedBox(width: 4),
                      Text(
                        _show2DPlate ? '3D X-Ray' : 'Atlas Plate',
                        style: AtlasText.body(
                          size: 11.5,
                          weight: FontWeight.w800,
                          color: _show2DPlate ? Colors.white : AtlasColors.ink,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          // 2. INTERACTIVE 3D X-RAY VIEWPORT (or Illustrated 2D Anatomy Plate)
          Expanded(
            flex: 11,
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(20),
                child: Container(
                  decoration: BoxDecoration(
                    color: const Color(0xFF0D141D),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: const Color(0xFF283645), width: 1.4),
                  ),
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      if (_show2DPlate || _gpuError)
                        _IllustratedAnatomyPlate(
                          shellOpacity: _shellOpacity,
                          catName: widget.cat.name,
                        )
                      else if (!_sceneReady)
                        Center(
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const SizedBox(
                                width: 26,
                                height: 26,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2.6,
                                  color: Color(0xFF7EC8E3),
                                ),
                              ),
                              const SizedBox(height: 10),
                              Text(
                                'Preparing 3D X-Ray...',
                                style: AtlasText.body(
                                  size: 12.5,
                                  weight: FontWeight.w700,
                                  color: const Color(0xFFBFD2E2),
                                ),
                              ),
                            ],
                          ),
                        )
                      else
                        LayoutBuilder(
                          builder: (context, constraints) {
                            _viewportSize = constraints.biggest;
                            return CameraControls(
                              controller: _orbit,
                              child: GestureDetector(
                                behavior: HitTestBehavior.translucent,
                                onTapUp: _handleTap3D,
                                child: SceneView(
                                  _scene!,
                                  warmUp: !kIsWeb,
                                  onTick: _onTick,
                                  errorBuilder: (context, error, retry) =>
                                      _IllustratedAnatomyPlate(
                                    shellOpacity: _shellOpacity,
                                    catName: widget.cat.name,
                                  ),
                                ),
                              ),
                            );
                          },
                        ),

                      // Live Vital Telemetry Pill (Top-Left inside obsidian studio)
                      Positioned(
                        top: 10,
                        left: 10,
                        child: GlassHudPill(
                          backgroundColor: const Color(0xCC111922),
                          borderColor: const Color(0x3890C4E8),
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                          radius: 12,
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(
                                Icons.favorite_rounded,
                                size: 13,
                                color: Color(0xFFFF6B73),
                              ),
                              const SizedBox(width: 4),
                              Text(
                                '${widget.liveHeartRateBpm} BPM',
                                style: AtlasText.pixel(
                                  size: 9,
                                  color: const Color(0xFFFF7A7A),
                                ),
                              ),
                              const SizedBox(width: 8),
                              const Icon(
                                Icons.water_drop_rounded,
                                size: 13,
                                color: Color(0xFF7EC8F2),
                              ),
                              const SizedBox(width: 3),
                              Text(
                                '${widget.cat.bladderFill}%',
                                style: AtlasText.pixel(
                                  size: 9,
                                  color: const Color(0xFF7EC8F2),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),

                      // Interactive Physiology Simulation Chips (Top-Right)
                      Positioned(
                        top: 10,
                        right: 10,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            GlassHudButton(
                              backgroundColor: const Color(0xCC111922),
                              borderColor: const Color(0x3890C4E8),
                              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
                              radius: 11,
                              onTap: () {
                                HapticFeedback.lightImpact();
                                PanaAudio.instance.play(PanaSfx.feed);
                                widget.onSimulateMeal();
                                _selectOrgan(OrganSystemId.stomach);
                              },
                              child: Text(
                                '🥣 Feed',
                                style: AtlasText.body(
                                  size: 11.5,
                                  weight: FontWeight.w800,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                            const SizedBox(width: 6),
                            GlassHudButton(
                              backgroundColor: const Color(0xCC111922),
                              borderColor: const Color(0x3890C4E8),
                              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
                              radius: 11,
                              onTap: () {
                                HapticFeedback.lightImpact();
                                PanaAudio.instance.play(PanaSfx.water);
                                widget.onSimulateWater();
                                _selectOrgan(OrganSystemId.bladder);
                              },
                              child: Text(
                                '💧 Drink',
                                style: AtlasText.body(
                                  size: 11.5,
                                  weight: FontWeight.w800,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),

                      // Bottom Floating Skin <-> X-Ray Slider inside obsidian studio
                      Positioned(
                        left: 12,
                        right: 12,
                        bottom: 10,
                        child: GlassHudPill(
                          backgroundColor: const Color(0xCC111922),
                          borderColor: const Color(0x3890C4E8),
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
                          radius: 14,
                          child: Row(
                            children: [
                              Text(
                                'Organs',
                                style: AtlasText.body(
                                  size: 11,
                                  weight: FontWeight.w800,
                                  color: const Color(0xFFF3B06B),
                                ),
                              ),
                              Expanded(
                                child: SliderTheme(
                                  data: SliderTheme.of(context).copyWith(
                                    trackHeight: 4,
                                    thumbShape: const RoundSliderThumbShape(
                                      enabledThumbRadius: 7,
                                    ),
                                    overlayShape: const RoundSliderOverlayShape(
                                      overlayRadius: 14,
                                    ),
                                  ),
                                  child: Slider(
                                    value: _shellOpacity,
                                    min: 0.0,
                                    max: 0.85,
                                    activeColor: const Color(0xFFF3B06B),
                                    inactiveColor: const Color(0x40FFFFFF),
                                    onChanged: (v) {
                                      setState(() => _shellOpacity = v);
                                      _applyShellOpacity();
                                    },
                                  ),
                                ),
                              ),
                              Text(
                                'Coat',
                                style: AtlasText.body(
                                  size: 11,
                                  weight: FontWeight.w800,
                                  color: const Color(0xFFB5C7D8),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),

          // 3. HORIZONTAL ORGAN SELECTOR STRIP
          SizedBox(
            height: 44,
            child: ListView.separated(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
              scrollDirection: Axis.horizontal,
              itemCount: kOrganSystems.length,
              separatorBuilder: (_, _) => const SizedBox(width: 6),
              itemBuilder: (context, idx) {
                final organ = kOrganSystems[idx];
                final selected = organ.id == _selectedOrgan;
                return GestureDetector(
                  onTap: () => _selectOrgan(organ.id),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    decoration: BoxDecoration(
                      color: selected ? Color(organ.accentHex) : AtlasColors.paper,
                      borderRadius: BorderRadius.circular(11),
                      border: Border.all(
                        color: AtlasColors.cocoa,
                        width: selected ? 2.0 : 1.5,
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(organ.emoji, style: const TextStyle(fontSize: 13)),
                        const SizedBox(width: 5),
                        Text(
                          organ.shortLabel,
                          style: AtlasText.body(
                            size: 12,
                            weight: FontWeight.w800,
                            color: selected ? Colors.white : AtlasColors.ink,
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
          ),

          // 4. SELECTED ORGAN PLAIN-ENGLISH CARD (Clean, scannable, zero clutter)
          Expanded(
            flex: 8,
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 10),
              child: Container(
                padding: const EdgeInsets.all(13),
                decoration: BoxDecoration(
                  color: AtlasColors.paper,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AtlasColors.cocoa, width: 2.2),
                  boxShadow: const [
                    BoxShadow(color: AtlasColors.cocoa, offset: Offset(0, 3)),
                  ],
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          width: 34,
                          height: 34,
                          decoration: BoxDecoration(
                            color: accent.withValues(alpha: 0.16),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: accent, width: 1.6),
                          ),
                          child: Center(
                            child: Text(info.emoji, style: const TextStyle(fontSize: 18)),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(info.title, style: AtlasText.body(size: 14.5, weight: FontWeight.w900)),
                              Text(
                                _liveReadingFor(info.id),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: AtlasText.body(
                                  size: 12,
                                  weight: FontWeight.w800,
                                  color: accent,
                                ),
                              ),
                            ],
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                          decoration: BoxDecoration(
                            color: AtlasColors.paperWarm,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: AtlasColors.cocoa.withValues(alpha: 0.35),
                            ),
                          ),
                          child: Text(
                            info.normalStat,
                            style: AtlasText.body(
                              size: 10.5,
                              weight: FontWeight.w800,
                              color: AtlasColors.inkSoft,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 9),
                    Text(
                      info.howItWorks,
                      style: AtlasText.body(size: 13, color: AtlasColors.ink),
                    ),
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      decoration: BoxDecoration(
                        color: AtlasColors.vermilionSoft.withValues(alpha: 0.55),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: AtlasColors.vermilion.withValues(alpha: 0.4),
                        ),
                      ),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('🩺 ', style: TextStyle(fontSize: 13)),
                          Expanded(
                            child: Text(
                              'Watch for: ${info.watchFor}',
                              style: AtlasText.body(
                                size: 12.2,
                                weight: FontWeight.w700,
                                color: AtlasColors.ink,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    if ((info.id == OrganSystemId.bladder ||
                            info.id == OrganSystemId.intestines) &&
                        widget.onSendToLitter != null) ...[
                      const SizedBox(height: 9),
                      PixelButton(
                        backgroundColor: AtlasColors.matcha,
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                        onTap: () => widget.onSendToLitter!(
                          info.id == OrganSystemId.intestines,
                        ),
                        child: Center(
                          child: Text(
                            info.id == OrganSystemId.intestines
                                ? 'Watch ${widget.cat.name} Poop in Litter Box →'
                                : 'Watch ${widget.cat.name} Pee in Litter Box →',
                            style: AtlasText.body(
                              size: 12.5,
                              weight: FontWeight.w800,
                              color: Colors.white,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Crisp studio-illustrated 2D X-Ray plate companion (cross-fades outside coat & organs).
class _IllustratedAnatomyPlate extends StatelessWidget {
  const _IllustratedAnatomyPlate({
    required this.shellOpacity,
    required this.catName,
  });

  final double shellOpacity;
  final String catName;

  @override
  Widget build(BuildContext context) {
    return Container(
      color: const Color(0xFFF6F1E5),
      padding: const EdgeInsets.fromLTRB(16, 46, 16, 56),
      child: Center(
        child: Stack(
          alignment: Alignment.center,
          children: [
            Image.asset(
              'assets/anatomy/cat-body-inside.webp',
              fit: BoxFit.contain,
            ),
            Opacity(
              opacity: (shellOpacity / 0.85).clamp(0.0, 1.0),
              child: Image.asset(
                'assets/anatomy/cat-body-outside.webp',
                fit: BoxFit.contain,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
