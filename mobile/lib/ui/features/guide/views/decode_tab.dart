import 'package:material_ui/material_ui.dart';

import '../../../../domain/data/cat_knowledge.dart';
import '../../../core/theme/atlas_theme.dart';

/// Part 2A: Visual Body Language Decoder ("Tap what you see right now").
class DecodeTab extends StatefulWidget {
  const DecodeTab({super.key, required this.catName});

  final String catName;

  @override
  State<DecodeTab> createState() => _DecodeTabState();
}

class _DecodeTabState extends State<DecodeTab> {
  DecodeGroup _group = DecodeGroup.all;

  Color _toneBg(MoodTone tone) => switch (tone) {
        MoodTone.happy => AtlasColors.matchaSoft,
        MoodTone.calm => AtlasColors.skySoft,
        MoodTone.alert => AtlasColors.yuzuSoft,
        MoodTone.stress => AtlasColors.vermilionSoft,
      };

  Color _toneFg(MoodTone tone) => switch (tone) {
        MoodTone.happy => AtlasColors.matcha,
        MoodTone.calm => AtlasColors.sky,
        MoodTone.alert => AtlasColors.yuzu,
        MoodTone.stress => AtlasColors.vermilion,
      };

  String _toneLabel(MoodTone tone) => switch (tone) {
        MoodTone.happy => 'Happy & Safe',
        MoodTone.calm => 'Relaxed',
        MoodTone.alert => 'Playful',
        MoodTone.stress => 'Needs Space',
      };

  void _openCueSheet(DecodeCue cue) {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AtlasColors.paper,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        side: BorderSide(color: AtlasColors.cocoa, width: 2.5),
      ),
      builder: (ctx) => SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(18, 18, 18, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 82,
                    height: 82,
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: _toneBg(cue.tone),
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: AtlasColors.cocoa, width: 2),
                    ),
                    child: Image.asset(
                      cue.spriteAsset,
                      filterQuality: FilterQuality.none,
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: _toneBg(cue.tone),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: _toneFg(cue.tone)),
                          ),
                          child: Text(
                            _toneLabel(cue.tone),
                            style: AtlasText.pixel(size: 9, color: _toneFg(cue.tone)),
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(cue.title, style: AtlasText.pixel(size: 14)),
                        const SizedBox(height: 2),
                        Text(
                          cue.shortCue,
                          style: AtlasText.body(size: 13, color: AtlasColors.inkSoft),
                        ),
                      ],
                    ),
                  ),
                  PixelButton(
                    backgroundColor: AtlasColors.paperWarm,
                    padding: const EdgeInsets.all(6),
                    onTap: () => Navigator.of(ctx).pop(),
                    child: const Icon(Icons.close, size: 16, color: AtlasColors.ink),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AtlasColors.paperWarm,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AtlasColors.cocoa, width: 1.8),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('WHAT IT MEANS', style: AtlasText.pixel(size: 9.5, color: AtlasColors.inkSoft)),
                    const SizedBox(height: 4),
                    Text(cue.meaning, style: AtlasText.body(size: 14.5, weight: FontWeight.w700)),
                  ],
                ),
              ),
              const SizedBox(height: 10),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: _toneBg(cue.tone),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: _toneFg(cue.tone), width: 1.8),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'WHAT TO DO RIGHT NOW',
                      style: AtlasText.pixel(size: 9.5, color: _toneFg(cue.tone)),
                    ),
                    const SizedBox(height: 4),
                    Text(cue.actionNow, style: AtlasText.body(size: 14.5, weight: FontWeight.w800)),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final cues = _group == DecodeGroup.all
        ? kDecodeCues
        : kDecodeCues.where((c) => c.group == _group).toList();

    return SafeArea(
      bottom: false,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 24),
        children: [
          Text('Decode ${widget.catName}', style: AtlasText.pixel(size: 17)),
          const SizedBox(height: 4),
          Text(
            'Tap the tail, ears, or posture you see right now.',
            style: AtlasText.body(size: 13.5, color: AtlasColors.inkSoft),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              for (var i = 0; i < DecodeGroup.values.length; i++) ...[
                Expanded(
                  child: PixelButton(
                    backgroundColor: _group == DecodeGroup.values[i]
                        ? AtlasColors.persimmon
                        : AtlasColors.paper,
                    padding: const EdgeInsets.symmetric(vertical: 7),
                    onTap: () => setState(() => _group = DecodeGroup.values[i]),
                    child: Center(
                      child: Text(
                        DecodeGroup.values[i].label,
                        style: AtlasText.body(
                          size: 13,
                          weight: FontWeight.w800,
                          color: _group == DecodeGroup.values[i]
                              ? Colors.white
                              : AtlasColors.ink,
                        ),
                      ),
                    ),
                  ),
                ),
                if (i != DecodeGroup.values.length - 1) const SizedBox(width: 6),
              ],
            ],
          ),
          const SizedBox(height: 14),
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: cues.length,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              mainAxisSpacing: 12,
              crossAxisSpacing: 12,
              childAspectRatio: 0.90,
            ),
            itemBuilder: (context, idx) {
              final cue = cues[idx];
              return GestureDetector(
                onTap: () => _openCueSheet(cue),
                child: PixelPanel(
                  padding: const EdgeInsets.all(10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Expanded(
                        child: Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: _toneBg(cue.tone),
                            borderRadius: BorderRadius.circular(11),
                          ),
                          child: Image.asset(
                            cue.spriteAsset,
                            fit: BoxFit.contain,
                            filterQuality: FilterQuality.none,
                          ),
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        cue.title,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: AtlasText.body(size: 13.5, weight: FontWeight.w800),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        cue.shortCue,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: AtlasText.body(size: 11.5, color: AtlasColors.inkSoft),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        ],
      ),
    );
  }
}
