import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../../../domain/data/cat_knowledge.dart';
import '../../../../domain/models/cat_entity.dart';
import '../../../core/theme/atlas_theme.dart';

/// Part 2C: Instant Safe / Caution / Toxic lookup + personalized Smart Bowls targets.
class CareTab extends StatefulWidget {
  const CareTab({
    super.key,
    required this.cat,
    required this.onUpdateCatProfile,
  });

  final CatEntity cat;
  final ValueChanged<CatEntity> onUpdateCatProfile;

  @override
  State<CareTab> createState() => _CareTabState();
}

class _CareTabState extends State<CareTab> {
  final TextEditingController _searchCtrl = TextEditingController();
  SafetyCategory _category = SafetyCategory.all;
  String _query = '';

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  /// Standard veterinary RER × life-stage factor estimate (informational).
  (int kcal, int waterMl, String wetNote) _dailyTargets(CatEntity cat) {
    final rer = 70.0 * math.pow(cat.weightKg.clamp(1.0, 12.0), 0.75);
    final mult = switch (cat.ageStage) {
      CatAgeStage.kitten => 2.0,
      CatAgeStage.adult => 1.2,
      CatAgeStage.senior => 1.1,
    };
    final kcal = (rer * mult).round();
    final waterMl = (cat.weightKg * 55).round();
    final pouches = (kcal / 85).clamp(1.5, 5.0).toStringAsFixed(1);
    return (kcal, waterMl, '~$pouches wet pouches or mix wet + dry');
  }

  @override
  Widget build(BuildContext context) {
    final cat = widget.cat;
    final (kcal, waterMl, wetNote) = _dailyTargets(cat);
    final q = _query.trim().toLowerCase();
    final stem = q.endsWith('y') && q.length > 3
        ? q.substring(0, q.length - 1)
        : (q.endsWith('s') && q.length > 3 ? q.substring(0, q.length - 1) : q);
    final matches = kSafetyCatalog.where((item) {
      if (_category != SafetyCategory.all && item.category != _category) return false;
      if (q.isEmpty) return true;
      final hay = '${item.name} ${item.reason}'.toLowerCase();
      return hay.contains(q) || hay.contains(stem);
    }).toList();

    return SafeArea(
      bottom: false,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 24),
        children: [
          Text('${cat.name}’s Care & Safety', style: AtlasText.pixel(size: 16)),
          const SizedBox(height: 10),

          // Compact Personalized Smart Bowls Card
          PixelPanel(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Image.asset(
                      'assets/sprites/prop-food.webp',
                      width: 32,
                      height: 32,
                      filterQuality: FilterQuality.none,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('SMART DAILY TARGETS', style: AtlasText.pixel(size: 9.5, color: AtlasColors.persimmon)),
                          Text(
                            '${cat.weightKg.toStringAsFixed(1)} kg · ${cat.ageStage.label}',
                            style: AtlasText.body(size: 13, weight: FontWeight.w800),
                          ),
                        ],
                      ),
                    ),
                    // Quick weight -/+ buttons
                    PixelButton(
                      backgroundColor: AtlasColors.paperWarm,
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      onTap: () => widget.onUpdateCatProfile(
                        cat.copyWith(weightKg: (cat.weightKg - 0.5).clamp(1.0, 12.0)),
                      ),
                      child: Text('−', style: AtlasText.pixel(size: 12)),
                    ),
                    const SizedBox(width: 4),
                    PixelButton(
                      backgroundColor: AtlasColors.paperWarm,
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      onTap: () => widget.onUpdateCatProfile(
                        cat.copyWith(weightKg: (cat.weightKg + 0.5).clamp(1.0, 12.0)),
                      ),
                      child: Text('+', style: AtlasText.pixel(size: 12)),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: _TargetBadge(
                        label: 'Daily Energy',
                        value: '$kcal kcal',
                        sub: wetNote,
                        bg: AtlasColors.persimmonSoft,
                        fg: AtlasColors.persimmon,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _TargetBadge(
                        label: 'Water Goal',
                        value: '$waterMl ml',
                        sub: 'Wet food counts toward this!',
                        bg: AtlasColors.skySoft,
                        fg: AtlasColors.sky,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    for (var i = 0; i < CatAgeStage.values.length; i++) ...[
                      Expanded(
                        child: GestureDetector(
                          onTap: () => widget.onUpdateCatProfile(
                            cat.copyWith(ageStage: CatAgeStage.values[i]),
                          ),
                          child: Container(
                            padding: const EdgeInsets.symmetric(vertical: 5),
                            decoration: BoxDecoration(
                              color: cat.ageStage == CatAgeStage.values[i]
                                  ? AtlasColors.cocoa
                                  : AtlasColors.paperWarm,
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: Center(
                              child: Text(
                                CatAgeStage.values[i].id.toUpperCase(),
                                style: AtlasText.pixel(
                                  size: 8.5,
                                  color: cat.ageStage == CatAgeStage.values[i]
                                      ? Colors.white
                                      : AtlasColors.inkSoft,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                      if (i != CatAgeStage.values.length - 1) const SizedBox(width: 6),
                    ],
                  ],
                ),
              ],
            ),
          ),

          const SizedBox(height: 16),
          Text('SAFE OR TOXIC? INSTANT CHECK', style: AtlasText.pixel(size: 10.5, color: AtlasColors.inkSoft)),
          const SizedBox(height: 8),

          // Instant Search Input
          TextField(
            controller: _searchCtrl,
            onChanged: (v) => setState(() => _query = v),
            style: AtlasText.body(size: 14, weight: FontWeight.w700),
            decoration: InputDecoration(
              hintText: 'Search lily, avocado, chicken, milk, monstera...',
              hintStyle: AtlasText.body(size: 13.5, color: AtlasColors.inkMuted),
              prefixIcon: const Icon(Icons.search_rounded, color: AtlasColors.inkSoft),
              suffixIcon: _query.isNotEmpty
                  ? IconButton(
                      icon: const Icon(Icons.close, size: 18),
                      onPressed: () {
                        _searchCtrl.clear();
                        setState(() => _query = '');
                      },
                    )
                  : null,
              filled: true,
              fillColor: AtlasColors.paper,
              contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              enabledBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(14),
                borderSide: const BorderSide(color: AtlasColors.cocoa, width: 2),
              ),
              focusedBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(14),
                borderSide: const BorderSide(color: AtlasColors.persimmon, width: 2.2),
              ),
            ),
          ),
          const SizedBox(height: 10),

          Row(
            children: [
              for (var i = 0; i < SafetyCategory.values.length; i++) ...[
                Expanded(
                  child: PixelButton(
                    backgroundColor: _category == SafetyCategory.values[i]
                        ? AtlasColors.persimmon
                        : AtlasColors.paper,
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    onTap: () => setState(() => _category = SafetyCategory.values[i]),
                    child: Center(
                      child: Text(
                        SafetyCategory.values[i].label,
                        style: AtlasText.body(
                          size: 12.5,
                          weight: FontWeight.w800,
                          color: _category == SafetyCategory.values[i]
                              ? Colors.white
                              : AtlasColors.ink,
                        ),
                      ),
                    ),
                  ),
                ),
                if (i != SafetyCategory.values.length - 1) const SizedBox(width: 6),
              ],
            ],
          ),
          const SizedBox(height: 12),

          if (matches.isEmpty)
            PixelPanel(
              padding: const EdgeInsets.all(16),
              child: Text(
                'Not listed yet — when unsure about a food or plant, keep it out of reach and verify with your vet.',
                textAlign: TextAlign.center,
                style: AtlasText.body(size: 13, color: AtlasColors.inkSoft),
              ),
            )
          else
            for (final item in matches) ...[
              _SafetyResultRow(item: item),
              const SizedBox(height: 8),
            ],
        ],
      ),
    );
  }
}

class _TargetBadge extends StatelessWidget {
  const _TargetBadge({
    required this.label,
    required this.value,
    required this.sub,
    required this.bg,
    required this.fg,
  });

  final String label;
  final String value;
  final String sub;
  final Color bg;
  final Color fg;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(9),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(11),
        border: Border.all(color: fg.withValues(alpha: 0.45)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: AtlasText.body(size: 11, color: AtlasColors.inkSoft)),
          Text(value, style: AtlasText.body(size: 17, weight: FontWeight.w900, color: fg)),
          const SizedBox(height: 2),
          Text(
            sub,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: AtlasText.body(size: 11, color: AtlasColors.inkSoft),
          ),
        ],
      ),
    );
  }
}

class _SafetyResultRow extends StatelessWidget {
  const _SafetyResultRow({required this.item});

  final SafetyItem item;

  @override
  Widget build(BuildContext context) {
    final (bg, fg) = switch (item.rating) {
      SafetyRating.safe => (AtlasColors.matchaSoft, AtlasColors.matcha),
      SafetyRating.caution => (AtlasColors.yuzuSoft, AtlasColors.yuzu),
      SafetyRating.toxic => (AtlasColors.vermilionSoft, AtlasColors.vermilion),
    };

    return Container(
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: AtlasColors.paper,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AtlasColors.cocoa, width: 1.8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  item.name,
                  style: AtlasText.body(size: 14, weight: FontWeight.w800),
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: bg,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: fg, width: 1.4),
                ),
                child: Text(
                  item.rating.badge,
                  style: AtlasText.pixel(size: 9, color: fg),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            item.reason,
            style: AtlasText.body(size: 12.5, color: AtlasColors.inkSoft),
          ),
        ],
      ),
    );
  }
}
