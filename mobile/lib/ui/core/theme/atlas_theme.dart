import 'package:flutter/services.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:material_ui/material_ui.dart';

import '../audio/pana_audio.dart';

class AtlasColors {
  AtlasColors._();

  static const Color desk = Color(0xFFE9DAC0);
  static const Color appBg = Color(0xFFF6ECD7);
  static const Color paper = Color(0xFFFFFAF0);
  static const Color paperWarm = Color(0xFFF8EEDB);
  static const Color paperDeep = Color(0xFFEEDEC1);
  static const Color cocoa = Color(0xFF4A3328);
  static const Color ink = Color(0xFF3A261B);
  static const Color inkSoft = Color(0xFF6E5546);
  static const Color inkMuted = Color(0xFF8B7261);

  static const Color persimmon = Color(0xFFD96236);
  static const Color persimmonSoft = Color(0xFFFDECE3);
  static const Color matcha = Color(0xFF45865D);
  static const Color matchaSoft = Color(0xFFE8F5EC);
  static const Color yuzu = Color(0xFFCF8A1D);
  static const Color yuzuSoft = Color(0xFFFEF4DC);
  static const Color vermilion = Color(0xFFC93B37);
  static const Color vermilionSoft = Color(0xFFFDEAEA);
  static const Color sky = Color(0xFF3D8CB8);
  static const Color skySoft = Color(0xFFE7F5FC);
}

class AtlasText {
  AtlasText._();

  /// Pixel display typography — reserved strictly for titles, coins & compact badges.
  static TextStyle pixel({
    double size = 12,
    Color color = AtlasColors.ink,
    FontWeight weight = FontWeight.w700,
    double? height,
  }) =>
      GoogleFonts.silkscreen(
        fontSize: size,
        color: color,
        fontWeight: weight,
        height: height,
        letterSpacing: 0.1,
      );

  /// Clean, calm, rounded UI sans-serif for readable iPhone buttons, labels, and care guides.
  static TextStyle body({
    double size = 14,
    Color color = AtlasColors.ink,
    FontWeight weight = FontWeight.w700,
    double? height,
  }) =>
      GoogleFonts.nunito(
        fontSize: size,
        color: color,
        fontWeight: weight,
        height: height,
      );
}

ThemeData buildAtlasTheme() {
  final base = ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: AtlasColors.appBg,
    colorScheme: ColorScheme.fromSeed(
      seedColor: AtlasColors.persimmon,
      surface: AtlasColors.paper,
    ),
  );
  return base.copyWith(
    textTheme: GoogleFonts.nunitoTextTheme(base.textTheme),
  );
}

/// Chunky cozy Japanese Washi panel with cocoa outline and hard tactile depth.
class PixelPanel extends StatelessWidget {
  const PixelPanel({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(12),
    this.color = AtlasColors.paper,
    this.borderColor = AtlasColors.cocoa,
    this.radius = 16,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color color;
  final Color borderColor;
  final double radius;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: borderColor, width: 2.2),
        boxShadow: const [
          BoxShadow(
            color: AtlasColors.cocoa,
            offset: Offset(0, 3.5),
            blurRadius: 0,
          ),
        ],
      ),
      child: child,
    );
  }
}

/// Tactile pressable cozy button with native iOS haptic feedback + soft wood-tap SFX.
class PixelButton extends StatefulWidget {
  const PixelButton({
    super.key,
    required this.child,
    required this.onTap,
    this.backgroundColor = AtlasColors.paper,
    this.borderColor = AtlasColors.cocoa,
    this.padding = const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
    this.radius = 13,
    this.enabled = true,
    this.haptic = true,
    this.playSound = true,
    this.minHeight,
  });

  final Widget child;
  final VoidCallback? onTap;
  final Color backgroundColor;
  final Color borderColor;
  final EdgeInsetsGeometry padding;
  final double radius;
  final bool enabled;
  final bool haptic;
  final bool playSound;
  final double? minHeight;

  @override
  State<PixelButton> createState() => _PixelButtonState();
}

class _PixelButtonState extends State<PixelButton> {
  bool _pressed = false;

  void _handleTap() {
    if (!widget.enabled || widget.onTap == null) return;
    if (widget.haptic) {
      HapticFeedback.selectionClick();
    }
    if (widget.playSound) {
      PanaAudio.instance.play(PanaSfx.tap);
    }
    widget.onTap!();
  }

  @override
  Widget build(BuildContext context) {
    final active = widget.enabled && widget.onTap != null;
    final offsetY = _pressed && active ? 2.0 : 0.0;
    final shadowY = _pressed && active ? 1.0 : 3.0;

    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTapDown: active ? (_) => setState(() => _pressed = true) : null,
      onTapUp: active ? (_) => setState(() => _pressed = false) : null,
      onTapCancel: active ? () => setState(() => _pressed = false) : null,
      onTap: active ? _handleTap : null,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 60),
        constraints: widget.minHeight != null
            ? BoxConstraints(minHeight: widget.minHeight!)
            : null,
        transform: Matrix4.translationValues(0, offsetY, 0),
        padding: widget.padding,
        decoration: BoxDecoration(
          color: widget.backgroundColor,
          borderRadius: BorderRadius.circular(widget.radius),
          border: Border.all(color: widget.borderColor, width: 2),
          boxShadow: [
            BoxShadow(
              color: widget.borderColor,
              offset: Offset(0, shadowY),
              blurRadius: 0,
            ),
          ],
        ),
        child: Opacity(
          opacity: active ? 1.0 : 0.55,
          child: widget.child,
        ),
      ),
    );
  }
}

/// Sleek, translucent warm-obsidian cinema HUD pill for floating controls over
/// photorealistic 3D viewports — crisp legibility with zero cartoon outline clash.
class GlassHudPill extends StatelessWidget {
  const GlassHudPill({
    super.key,
    required this.child,
    this.backgroundColor = const Color(0xCC171513),
    this.borderColor = const Color(0x36FFF4E0),
    this.padding = const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
    this.radius = 14,
  });

  final Widget child;
  final Color backgroundColor;
  final Color borderColor;
  final EdgeInsetsGeometry padding;
  final double radius;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: backgroundColor,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: borderColor, width: 1.1),
        boxShadow: const [
          BoxShadow(
            color: Color(0x4A000000),
            offset: Offset(0, 4),
            blurRadius: 12,
          ),
        ],
      ),
      child: child,
    );
  }
}

/// Tactile pressable dark-glass HUD button over the 3D House & 3D X-Ray scenes.
class GlassHudButton extends StatefulWidget {
  const GlassHudButton({
    super.key,
    required this.child,
    required this.onTap,
    this.backgroundColor = const Color(0xCC171513),
    this.borderColor = const Color(0x36FFF4E0),
    this.padding = const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
    this.radius = 14,
    this.enabled = true,
    this.haptic = true,
    this.playSound = true,
  });

  final Widget child;
  final VoidCallback? onTap;
  final Color backgroundColor;
  final Color borderColor;
  final EdgeInsetsGeometry padding;
  final double radius;
  final bool enabled;
  final bool haptic;
  final bool playSound;

  @override
  State<GlassHudButton> createState() => _GlassHudButtonState();
}

class _GlassHudButtonState extends State<GlassHudButton> {
  bool _pressed = false;

  void _handleTap() {
    if (!widget.enabled || widget.onTap == null) return;
    if (widget.haptic) {
      HapticFeedback.selectionClick();
    }
    if (widget.playSound) {
      PanaAudio.instance.play(PanaSfx.tap);
    }
    widget.onTap!();
  }

  @override
  Widget build(BuildContext context) {
    final active = widget.enabled && widget.onTap != null;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTapDown: active ? (_) => setState(() => _pressed = true) : null,
      onTapUp: active ? (_) => setState(() => _pressed = false) : null,
      onTapCancel: active ? () => setState(() => _pressed = false) : null,
      onTap: active ? _handleTap : null,
      child: AnimatedScale(
        scale: _pressed && active ? 0.95 : 1.0,
        duration: const Duration(milliseconds: 70),
        child: GlassHudPill(
          backgroundColor: widget.backgroundColor,
          borderColor: widget.borderColor,
          padding: widget.padding,
          radius: widget.radius,
          child: Opacity(
            opacity: active ? 1.0 : 0.5,
            child: widget.child,
          ),
        ),
      ),
    );
  }
}
