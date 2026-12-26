import 'dart:math' as math;

import 'package:flutter/scheduler.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../../domain/models/cat_entity.dart';
import '../../../core/audio/pana_audio.dart';
import '../../../core/sprites/sprite_atlas_cache.dart';
import '../../../core/theme/atlas_theme.dart';

enum _DropKind { taiyaki, wetCan, water, toxicLily }

class _FallingDrop {
  _FallingDrop({
    required this.kind,
    required this.x,
    required this.y,
    required this.speed,
    required this.rot,
  });

  final _DropKind kind;
  double x;
  double y;
  final double speed;
  double rot;
}

class _CatchPopup {
  _CatchPopup({
    required this.x,
    required this.y,
    required this.text,
    required this.color,
  });

  final double x;
  double y;
  final String text;
  final Color color;
  double life = 0.85;
}

/// Native 60/120fps GPU Arcade Mini-Game: Taiyaki Catch!
/// Catch golden taiyaki, wet food, and water drops while dodging toxic lilies
/// to earn Fish Coins for expanding your house & furniture.
class TaiyakiCatchScreen extends StatefulWidget {
  const TaiyakiCatchScreen({
    super.key,
    required this.cat,
    required this.bestScore,
    required this.onFinish,
  });

  final CatEntity cat;
  final int bestScore;
  final int Function({required int score, required int coinsEarned}) onFinish;

  @override
  State<TaiyakiCatchScreen> createState() => _TaiyakiCatchScreenState();
}

class _TaiyakiCatchScreenState extends State<TaiyakiCatchScreen>
    with SingleTickerProviderStateMixin {
  final SpriteAtlasCache _cache = SpriteAtlasCache();
  final ValueNotifier<int> _repaint = ValueNotifier<int>(0);
  final math.Random _rng = math.Random();
  late final Ticker _ticker;

  Duration _lastElapsed = Duration.zero;
  double _timeLeft = 35.0;
  double _spawnTimer = 0.4;
  double _catX = 0.50;
  bool _facingRight = true;
  double _catStride = 0.0;
  double _hitFlash = 0.0;

  int _score = 0;
  int _combo = 0;
  int _lives = 3;
  bool _finished = false;
  int _awardedCoins = 0;
  String? _tipToast;

  final List<_FallingDrop> _drops = [];
  final List<_CatchPopup> _popups = [];

  static const _assets = [
    'assets/sprites/room-kyoto-9x16.webp',
    'assets/sprites/game-taiyaki.webp',
    'assets/sprites/game-wetcan.webp',
    'assets/sprites/game-water.webp',
    'assets/sprites/game-lily.webp',
  ];

  @override
  void initState() {
    super.initState();
    _cache.preloadAll(
      [..._assets, ...widget.cat.coat.allSpriteAssets],
      onLoaded: () {
        if (mounted) _repaint.value++;
      },
    );
    _ticker = createTicker(_onTick)..start();
  }

  @override
  void dispose() {
    _ticker.dispose();
    _repaint.dispose();
    _cache.dispose();
    super.dispose();
  }

  void _restart() {
    setState(() {
      _timeLeft = 35.0;
      _spawnTimer = 0.4;
      _catX = 0.50;
      _score = 0;
      _combo = 0;
      _lives = 3;
      _finished = false;
      _awardedCoins = 0;
      _tipToast = null;
      _drops.clear();
      _popups.clear();
    });
    _lastElapsed = Duration.zero;
  }

  void _endRound() {
    if (_finished) return;
    _finished = true;
    final rawCoins = math.max(3, (_score / 3.5).round());
    final total = widget.onFinish(score: _score, coinsEarned: rawCoins);
    setState(() {
      _awardedCoins = total;
    });
  }

  void _onTick(Duration elapsed) {
    final dt = _lastElapsed == Duration.zero
        ? 0.016
        : ((elapsed - _lastElapsed).inMicroseconds / 1e6).clamp(0.001, 0.05);
    _lastElapsed = elapsed;

    if (!_finished) {
      _timeLeft = math.max(0.0, _timeLeft - dt);
      _catStride += dt;
      if (_hitFlash > 0) _hitFlash = math.max(0.0, _hitFlash - dt * 2.5);

      if (_timeLeft <= 0) {
        _endRound();
      } else {
        // Difficulty ramps smoothly as time progresses
        final progress = 1.0 - (_timeLeft / 35.0);
        _spawnTimer -= dt;
        if (_spawnTimer <= 0) {
          _spawnTimer = (0.64 - progress * 0.24).clamp(0.32, 0.65);
          final r = _rng.nextDouble();
          final kind = r < 0.22
              ? _DropKind.toxicLily
              : r < 0.56
                  ? _DropKind.taiyaki
                  : r < 0.80
                      ? _DropKind.wetCan
                      : _DropKind.water;
          _drops.add(_FallingDrop(
            kind: kind,
            x: 0.12 + _rng.nextDouble() * 0.76,
            y: -0.05,
            speed: (0.34 + progress * 0.22 + _rng.nextDouble() * 0.12),
            rot: (_rng.nextDouble() - 0.5) * 0.4,
          ));
        }

        // Move drops & check catches against cat at y ~ 0.80
        _drops.removeWhere((d) {
          d.y += d.speed * dt;
          d.rot += dt * 1.4;
          if (d.y >= 0.73 && d.y <= 0.86 && (d.x - _catX).abs() <= 0.115) {
            if (d.kind == _DropKind.toxicLily) {
              _combo = 0;
              _lives -= 1;
              _hitFlash = 1.0;
              HapticFeedback.heavyImpact();
              PanaAudio.instance.play(PanaSfx.bonk);
              _popups.add(_CatchPopup(
                x: d.x,
                y: 0.72,
                text: 'Toxic Lily!',
                color: AtlasColors.vermilion,
              ));
              setState(() => _tipToast = 'Real tip: Lilies are toxic to cats — dodge them!');
              if (_lives <= 0) _endRound();
            } else {
              _combo += 1;
              final base = d.kind == _DropKind.taiyaki ? 3 : 2;
              final mult = _combo >= 6 ? 2 : 1;
              final pts = base * mult;
              _score += pts;
              HapticFeedback.lightImpact();
              PanaAudio.instance.play(
                d.kind == _DropKind.water ? PanaSfx.water : PanaSfx.coin,
              );
              _popups.add(_CatchPopup(
                x: d.x,
                y: 0.72,
                text: mult > 1 ? '+$pts 🔥' : '+$pts',
                color: d.kind == _DropKind.water ? AtlasColors.sky : AtlasColors.yuzu,
              ));
            }
            return true;
          }
          return d.y > 1.04;
        });
      }
    }

    _popups.removeWhere((p) {
      p.life -= dt;
      p.y -= 0.11 * dt;
      return p.life <= 0;
    });

    _repaint.value++;
  }

  void _updateCatX(double localDx, double width) {
    if (_finished) return;
    final nextX = (localDx / math.max(1.0, width)).clamp(0.10, 0.90);
    if ((nextX - _catX).abs() > 0.002) {
      _facingRight = nextX >= _catX;
    }
    _catX = nextX;
  }

  @override
  Widget build(BuildContext context) {
    final best = math.max(widget.bestScore, _score);
    return Scaffold(
      backgroundColor: const Color(0xFFEAD8B8),
      body: LayoutBuilder(
        builder: (context, constraints) {
          return Stack(
            fit: StackFit.expand,
            children: [
              GestureDetector(
                behavior: HitTestBehavior.opaque,
                onPanDown: (d) => _updateCatX(d.localPosition.dx, constraints.maxWidth),
                onPanUpdate: (d) => _updateCatX(d.localPosition.dx, constraints.maxWidth),
                onTapDown: (d) => _updateCatX(d.localPosition.dx, constraints.maxWidth),
                child: CustomPaint(
                  painter: _TaiyakiGamePainter(
                    repaint: _repaint,
                    cache: _cache,
                    cat: widget.cat,
                    catXProvider: () => _catX,
                    facingRightProvider: () => _facingRight,
                    strideProvider: () => _catStride,
                    hitFlashProvider: () => _hitFlash,
                    drops: _drops,
                    popups: _popups,
                  ),
                ),
              ),

              // Minimal Top Arcade HUD
              Positioned(
                top: MediaQuery.paddingOf(context).top + 10,
                left: 14,
                right: 14,
                child: ValueListenableBuilder<int>(
                  valueListenable: _repaint,
                  builder: (context, _, _) => Row(
                    children: [
                      PixelButton(
                        backgroundColor: AtlasColors.paper.withValues(alpha: 0.95),
                        padding: const EdgeInsets.all(8),
                        onTap: () => Navigator.of(context).pop(),
                        child: const Icon(Icons.arrow_back_rounded, size: 18, color: AtlasColors.ink),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: AtlasColors.paper.withValues(alpha: 0.95),
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AtlasColors.cocoa, width: 2),
                        ),
                        child: Text(
                          '★ $_score${_combo >= 3 ? ' · ${_combo}x' : ''}',
                          style: AtlasText.pixel(size: 11, color: AtlasColors.persimmon),
                        ),
                      ),
                      const Spacer(),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: AtlasColors.paper.withValues(alpha: 0.95),
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AtlasColors.cocoa, width: 2),
                        ),
                        child: Text(
                          '${'♥' * _lives} · ${_timeLeft.ceil()}s',
                          style: AtlasText.pixel(size: 11, color: AtlasColors.vermilion),
                        ),
                      ),
                    ],
                  ),
                ),
              ),

              if (_tipToast != null && !_finished)
                Positioned(
                  top: MediaQuery.paddingOf(context).top + 62,
                  left: 20,
                  right: 20,
                  child: Center(
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                      decoration: BoxDecoration(
                        color: AtlasColors.vermilionSoft,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AtlasColors.cocoa, width: 1.8),
                      ),
                      child: Text(
                        _tipToast!,
                        style: AtlasText.body(
                          size: 12,
                          weight: FontWeight.w800,
                          color: AtlasColors.vermilion,
                        ),
                      ),
                    ),
                  ),
                ),

              // Bottom slide hint
              if (!_finished)
                Positioned(
                  bottom: MediaQuery.paddingOf(context).bottom + 14,
                  left: 0,
                  right: 0,
                  child: IgnorePointer(
                    child: Center(
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 5),
                        decoration: BoxDecoration(
                          color: AtlasColors.paper.withValues(alpha: 0.88),
                          borderRadius: BorderRadius.circular(999),
                          border: Border.all(color: AtlasColors.cocoa, width: 1.6),
                        ),
                        child: Text(
                          'Slide to catch treats · Dodge toxic lilies!',
                          style: AtlasText.body(size: 12, weight: FontWeight.w800),
                        ),
                      ),
                    ),
                  ),
                ),

              // Finish Summary Card
              if (_finished)
                Container(
                  color: Colors.black.withValues(alpha: 0.45),
                  child: Center(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 28),
                      child: PixelPanel(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Image.asset(
                              widget.cat.coat.spriteAsset(CatPose.blink),
                              width: 72,
                              height: 72,
                              filterQuality: FilterQuality.none,
                            ),
                            const SizedBox(height: 8),
                            Text('Taiyaki Catch!', style: AtlasText.pixel(size: 16)),
                            const SizedBox(height: 6),
                            Text(
                              'Score: $_score   ·   Best: $best',
                              style: AtlasText.body(size: 14, color: AtlasColors.inkSoft),
                            ),
                            const SizedBox(height: 12),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                              decoration: BoxDecoration(
                                color: AtlasColors.yuzuSoft,
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(color: AtlasColors.cocoa, width: 2),
                              ),
                              child: Text(
                                '+$_awardedCoins 🐟 Fish Coins Earned!',
                                style: AtlasText.pixel(size: 12, color: AtlasColors.ink),
                              ),
                            ),
                            const SizedBox(height: 16),
                            Row(
                              children: [
                                Expanded(
                                  child: PixelButton(
                                    backgroundColor: AtlasColors.paperWarm,
                                    minHeight: 44,
                                    onTap: () => Navigator.of(context).pop(),
                                    child: Center(
                                      child: Text(
                                        'Back to House',
                                        style: AtlasText.body(size: 13.5, weight: FontWeight.w800),
                                      ),
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: PixelButton(
                                    backgroundColor: AtlasColors.persimmon,
                                    minHeight: 44,
                                    onTap: _restart,
                                    child: Center(
                                      child: Text(
                                        'Play Again',
                                        style: AtlasText.body(
                                          size: 13.5,
                                          weight: FontWeight.w800,
                                          color: Colors.white,
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}

class _TaiyakiGamePainter extends CustomPainter {
  _TaiyakiGamePainter({
    required Listenable repaint,
    required this.cache,
    required this.cat,
    required this.catXProvider,
    required this.facingRightProvider,
    required this.strideProvider,
    required this.hitFlashProvider,
    required this.drops,
    required this.popups,
  }) : super(repaint: repaint);

  final SpriteAtlasCache cache;
  final CatEntity cat;
  final double Function() catXProvider;
  final bool Function() facingRightProvider;
  final double Function() strideProvider;
  final double Function() hitFlashProvider;
  final List<_FallingDrop> drops;
  final List<_CatchPopup> popups;

  static final Paint _pixel = Paint()..filterQuality = FilterQuality.none;

  @override
  void paint(Canvas canvas, Size size) {
    final bg = cache.get('assets/sprites/room-kyoto-9x16.webp');
    if (bg != null) {
      canvas.drawImageRect(
        bg,
        Rect.fromLTWH(0, 0, bg.width.toDouble(), bg.height.toDouble()),
        Rect.fromLTWH(0, 0, size.width, size.height),
        _pixel,
      );
    }

    // Soft scrim so falling sprites pop clearly
    canvas.drawRect(
      Rect.fromLTWH(0, 0, size.width, size.height),
      Paint()..color = const Color.fromRGBO(255, 248, 232, 0.22),
    );

    // Draw falling drops
    for (final d in drops) {
      final path = switch (d.kind) {
        _DropKind.taiyaki => 'assets/sprites/game-taiyaki.webp',
        _DropKind.wetCan => 'assets/sprites/game-wetcan.webp',
        _DropKind.water => 'assets/sprites/game-water.webp',
        _DropKind.toxicLily => 'assets/sprites/game-lily.webp',
      };
      final img = cache.get(path);
      final cx = d.x * size.width;
      final cy = d.y * size.height;
      final s = size.width * 0.14;

      if (d.kind == _DropKind.toxicLily) {
        canvas.drawCircle(
          Offset(cx, cy),
          s * 0.52,
          Paint()..color = const Color.fromRGBO(201, 59, 55, 0.22),
        );
      }
      if (img != null) {
        canvas.save();
        canvas.translate(cx, cy);
        canvas.rotate(math.sin(d.rot) * 0.22);
        canvas.drawImageRect(
          img,
          Rect.fromLTWH(0, 0, img.width.toDouble(), img.height.toDouble()),
          Rect.fromCenter(center: Offset.zero, width: s, height: s),
          _pixel,
        );
        canvas.restore();
      }
    }

    // Draw player cat on the floor
    final catX = catXProvider() * size.width;
    final catY = size.height * 0.82;
    final stride = strideProvider();
    final pose = (stride * 9).floor().isEven ? CatPose.walk1 : CatPose.walk2;
    final catImg = cache.get(cat.coat.spriteAsset(pose)) ??
        cache.get(cat.coat.spriteAsset(CatPose.sit));
    final drawW = size.width * 0.25;

    canvas.drawOval(
      Rect.fromCenter(center: Offset(catX, catY + drawW * 0.34), width: drawW * 0.85, height: 14),
      Paint()
        ..color = const Color.fromRGBO(52, 33, 21, 0.32)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 2.5),
    );

    if (catImg != null) {
      final aspect = catImg.height / math.max(1, catImg.width);
      final drawH = drawW * aspect;
      canvas.save();
      canvas.translate(catX, catY + drawH * 0.35);
      canvas.scale(facingRightProvider() ? 1.0 : -1.0, 1.0);
      canvas.drawImageRect(
        catImg,
        Rect.fromLTWH(0, 0, catImg.width.toDouble(), catImg.height.toDouble()),
        Rect.fromLTWH(-drawW * 0.5, -drawH * 0.94, drawW, drawH),
        _pixel,
      );
      canvas.restore();
    }

    // Floating score popups
    for (final p in popups) {
      final alpha = (p.life / 0.85).clamp(0.0, 1.0);
      final tp = TextPainter(
        text: TextSpan(
          text: p.text,
          style: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w900,
            color: p.color.withValues(alpha: alpha),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(p.x * size.width - tp.width / 2, p.y * size.height));
    }

    // Brief red flash if lily hit
    final flash = hitFlashProvider();
    if (flash > 0.01) {
      canvas.drawRect(
        Rect.fromLTWH(0, 0, size.width, size.height),
        Paint()..color = Color.fromRGBO(201, 59, 55, 0.22 * flash),
      );
    }
  }

  @override
  bool shouldRepaint(covariant _TaiyakiGamePainter oldDelegate) => false;
}
