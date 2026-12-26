import 'package:material_ui/material_ui.dart';

import '../../../../domain/data/cat_knowledge.dart';
import '../../../core/theme/atlas_theme.dart';

/// Part 2B: Calm Health Check & Visual Feline Grimace Scale matcher.
class CheckupTab extends StatefulWidget {
  const CheckupTab({
    super.key,
    required this.catName,
    required this.onOpenEmergency,
  });

  final String catName;
  final VoidCallback onOpenEmergency;

  @override
  State<CheckupTab> createState() => _CheckupTabState();
}

class _CheckupTabState extends State<CheckupTab> {
  int _selectedGrimace = 0;
  String? _expandedSymptomId;

  @override
  Widget build(BuildContext context) {
    final activeLevel = kGrimaceLevels[_selectedGrimace];
    final (levelBg, levelFg) = switch (activeLevel.score) {
      0 => (AtlasColors.matchaSoft, AtlasColors.matcha),
      1 => (AtlasColors.yuzuSoft, AtlasColors.yuzu),
      _ => (AtlasColors.vermilionSoft, AtlasColors.vermilion),
    };

    return SafeArea(
      bottom: false,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 24),
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Is ${widget.catName} Okay?', style: AtlasText.pixel(size: 16)),
                    const SizedBox(height: 3),
                    Text(
                      'Calm visual check — zero panic.',
                      style: AtlasText.body(size: 13, color: AtlasColors.inkSoft),
                    ),
                  ],
                ),
              ),
              PixelButton(
                backgroundColor: AtlasColors.vermilion,
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                onTap: widget.onOpenEmergency,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.warning_amber_rounded, size: 15, color: Colors.white),
                    const SizedBox(width: 4),
                    Text('ER Signs', style: AtlasText.pixel(size: 10, color: Colors.white)),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // Visual Feline Grimace Scale Matcher
          PixelPanel(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('FELINE GRIMACE SCALE', style: AtlasText.pixel(size: 10, color: AtlasColors.persimmon)),
                const SizedBox(height: 3),
                Text(
                  'Tap the face closest to ${widget.catName} while resting:',
                  style: AtlasText.body(size: 13.5, weight: FontWeight.w800),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    for (var i = 0; i < kGrimaceLevels.length; i++) ...[
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _selectedGrimace = i),
                          child: Container(
                            padding: const EdgeInsets.all(6),
                            decoration: BoxDecoration(
                              color: _selectedGrimace == i
                                  ? (i == 0
                                      ? AtlasColors.matchaSoft
                                      : i == 1
                                          ? AtlasColors.yuzuSoft
                                          : AtlasColors.vermilionSoft)
                                  : AtlasColors.paperWarm,
                              borderRadius: BorderRadius.circular(12),
                              border: Border.all(
                                color: _selectedGrimace == i
                                    ? (i == 0
                                        ? AtlasColors.matcha
                                        : i == 1
                                            ? AtlasColors.yuzu
                                            : AtlasColors.vermilion)
                                    : AtlasColors.cocoa.withValues(alpha: 0.4),
                                width: _selectedGrimace == i ? 2.4 : 1.5,
                              ),
                            ),
                            child: Column(
                              children: [
                                Image.asset(
                                  kGrimaceLevels[i].spriteAsset,
                                  height: 76,
                                  fit: BoxFit.contain,
                                  filterQuality: FilterQuality.none,
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  kGrimaceLevels[i].label,
                                  textAlign: TextAlign.center,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: AtlasText.body(size: 11, weight: FontWeight.w800),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                      if (i != kGrimaceLevels.length - 1) const SizedBox(width: 8),
                    ],
                  ],
                ),
                const SizedBox(height: 10),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(11),
                  decoration: BoxDecoration(
                    color: levelBg,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: levelFg, width: 1.6),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        activeLevel.summary,
                        style: AtlasText.body(size: 14, weight: FontWeight.w800, color: levelFg),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        activeLevel.cues,
                        style: AtlasText.body(size: 12.5, color: AtlasColors.inkSoft),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        activeLevel.guidance,
                        style: AtlasText.body(size: 13, weight: FontWeight.w800),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          const SizedBox(height: 16),
          Text('QUICK SYMPTOM CHECK', style: AtlasText.pixel(size: 10.5, color: AtlasColors.inkSoft)),
          const SizedBox(height: 8),
          for (final item in kSymptomChecks) ...[
            _SymptomCard(
              item: item,
              expanded: _expandedSymptomId == item.id,
              onToggle: () => setState(() {
                _expandedSymptomId = _expandedSymptomId == item.id ? null : item.id;
              }),
            ),
            const SizedBox(height: 8),
          ],
          const SizedBox(height: 4),
          Text(
            'Informational guide only — always contact a veterinarian for medical diagnosis.',
            textAlign: TextAlign.center,
            style: AtlasText.body(size: 11.5, color: AtlasColors.inkMuted),
          ),
        ],
      ),
    );
  }
}

class _SymptomCard extends StatelessWidget {
  const _SymptomCard({
    required this.item,
    required this.expanded,
    required this.onToggle,
  });

  final SymptomCheck item;
  final bool expanded;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    final (bg, fg) = switch (item.urgency) {
      TriageUrgency.green => (AtlasColors.matchaSoft, AtlasColors.matcha),
      TriageUrgency.amber => (AtlasColors.yuzuSoft, AtlasColors.yuzu),
      TriageUrgency.red => (AtlasColors.vermilionSoft, AtlasColors.vermilion),
    };

    return GestureDetector(
      onTap: onToggle,
      child: PixelPanel(
        color: expanded ? bg : AtlasColors.paper,
        borderColor: expanded ? fg : AtlasColors.cocoa,
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 28,
                  height: 28,
                  decoration: BoxDecoration(
                    color: bg,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: fg.withValues(alpha: 0.55)),
                  ),
                  child: Icon(
                    switch (item.urgency) {
                      TriageUrgency.red => Icons.warning_amber_rounded,
                      TriageUrgency.amber => Icons.visibility_outlined,
                      TriageUrgency.green => Icons.check_circle_outline_rounded,
                    },
                    size: 17,
                    color: fg,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    item.title,
                    style: AtlasText.body(size: 13.5, weight: FontWeight.w800),
                  ),
                ),
                Icon(
                  expanded ? Icons.expand_less_rounded : Icons.expand_more_rounded,
                  color: AtlasColors.inkSoft,
                ),
              ],
            ),
            if (expanded) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: fg,
                  borderRadius: BorderRadius.circular(7),
                ),
                child: Text(
                  item.verdict,
                  style: AtlasText.pixel(size: 9.5, color: Colors.white),
                ),
              ),
              const SizedBox(height: 6),
              Text(item.nextStep, style: AtlasText.body(size: 13, color: AtlasColors.ink)),
            ],
          ],
        ),
      ),
    );
  }
}
