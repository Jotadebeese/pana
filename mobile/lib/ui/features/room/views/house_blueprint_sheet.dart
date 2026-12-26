import 'package:material_ui/material_ui.dart';

import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../core/theme/atlas_theme.dart';
import '../view_models/room_view_model.dart';

/// Visual 2-story Japanese Cat House Blueprint sheet:
/// switch between unlocked rooms, expand your house with Fish Coins,
/// rename your house, toggle lighting, and mute/unmute cozy SFX.
void showHouseBlueprintSheet(
  BuildContext context, {
  required RoomViewModel viewModel,
  required ValueChanged<String> onBanner,
}) {
  showModalBottomSheet<void>(
    context: context,
    backgroundColor: AtlasColors.paper,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      side: BorderSide(color: AtlasColors.cocoa, width: 2.5),
    ),
    builder: (ctx) => ListenableBuilder(
      listenable: viewModel,
      builder: (context, _) {
        final state = viewModel.state;
        final upstairs = kHouseRooms.where((r) => r.floorLevel == 2).toList()
          ..sort((a, b) => a.slotIndex.compareTo(b.slotIndex));
        final ground = kHouseRooms.where((r) => r.floorLevel == 1).toList()
          ..sort((a, b) => a.slotIndex.compareTo(b.slotIndex));

        return SafeArea(
          top: false,
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 22),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header: House Name + Coins + Sound + Close
                Row(
                  children: [
                    Expanded(
                      child: GestureDetector(
                        onTap: () => _openRenameHouseDialog(context, viewModel),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Flexible(
                              child: Text(
                                state.houseName,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: AtlasText.pixel(size: 15),
                              ),
                            ),
                            const SizedBox(width: 6),
                            const Icon(Icons.edit_outlined, size: 15, color: AtlasColors.inkSoft),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                      decoration: BoxDecoration(
                        color: AtlasColors.yuzuSoft,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AtlasColors.cocoa, width: 1.8),
                      ),
                      child: Text('🐟 ${state.fishCoins}', style: AtlasText.pixel(size: 11)),
                    ),
                    const SizedBox(width: 6),
                    PixelButton(
                      backgroundColor: state.soundMuted ? AtlasColors.paperWarm : AtlasColors.matchaSoft,
                      padding: const EdgeInsets.all(7),
                      onTap: viewModel.toggleMute,
                      child: Icon(
                        state.soundMuted ? Icons.volume_off_rounded : Icons.volume_up_rounded,
                        size: 16,
                        color: state.soundMuted ? AtlasColors.inkSoft : AtlasColors.matcha,
                      ),
                    ),
                    const SizedBox(width: 6),
                    PixelButton(
                      backgroundColor: AtlasColors.paperWarm,
                      padding: const EdgeInsets.all(7),
                      onTap: () => Navigator.of(ctx).pop(),
                      child: const Icon(Icons.close, size: 16, color: AtlasColors.ink),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  '${state.unlockedRooms.length}/${kHouseRooms.length} rooms built · Tap a room to visit or expand your house',
                  style: AtlasText.body(size: 12.5, color: AtlasColors.inkSoft),
                ),

                const SizedBox(height: 14),
                Text('UPSTAIRS · FLOOR 2', style: AtlasText.pixel(size: 10, color: AtlasColors.inkSoft)),
                const SizedBox(height: 7),
                Row(
                  children: [
                    for (var i = 0; i < upstairs.length; i++) ...[
                      Expanded(
                        child: _HouseRoomBlueprintTile(
                          spec: upstairs[i],
                          state: state,
                          onSelect: () {
                            final wasUnlocked = state.unlockedRooms.contains(upstairs[i].id);
                            if (viewModel.selectOrUnlockRoom(upstairs[i].id)) {
                              Navigator.of(ctx).pop();
                              if (!wasUnlocked) {
                                onBanner('Built ${upstairs[i].label}! 🏡');
                              }
                            }
                          },
                        ),
                      ),
                      if (i != upstairs.length - 1) const SizedBox(width: 8),
                    ],
                  ],
                ),

                const SizedBox(height: 12),
                Text('GROUND FLOOR · FLOOR 1', style: AtlasText.pixel(size: 10, color: AtlasColors.inkSoft)),
                const SizedBox(height: 7),
                Row(
                  children: [
                    for (var i = 0; i < ground.length; i++) ...[
                      Expanded(
                        child: _HouseRoomBlueprintTile(
                          spec: ground[i],
                          state: state,
                          onSelect: () {
                            final wasUnlocked = state.unlockedRooms.contains(ground[i].id);
                            if (viewModel.selectOrUnlockRoom(ground[i].id)) {
                              Navigator.of(ctx).pop();
                              if (!wasUnlocked) {
                                onBanner('Built ${ground[i].label}! 🏡');
                              }
                            }
                          },
                        ),
                      ),
                      if (i != ground.length - 1) const SizedBox(width: 8),
                    ],
                  ],
                ),

                const SizedBox(height: 16),
                Text('HOUSE LIGHTING', style: AtlasText.pixel(size: 10, color: AtlasColors.inkSoft)),
                const SizedBox(height: 7),
                Row(
                  children: [
                    for (var i = 0; i < TimeOfDayMode.values.length; i++) ...[
                      Expanded(
                        child: PixelButton(
                          backgroundColor: state.timeMode == TimeOfDayMode.values[i]
                              ? AtlasColors.persimmon
                              : AtlasColors.paperWarm,
                          padding: const EdgeInsets.symmetric(vertical: 8),
                          onTap: () => viewModel.setTimeMode(TimeOfDayMode.values[i]),
                          child: Center(
                            child: Text(
                              TimeOfDayMode.values[i].label,
                              style: AtlasText.body(
                                size: 12,
                                weight: FontWeight.w800,
                                color: state.timeMode == TimeOfDayMode.values[i]
                                    ? Colors.white
                                    : AtlasColors.ink,
                              ),
                            ),
                          ),
                        ),
                      ),
                      if (i != TimeOfDayMode.values.length - 1) const SizedBox(width: 6),
                    ],
                  ],
                ),
              ],
            ),
          ),
        );
      },
    ),
  );
}

void _openRenameHouseDialog(BuildContext context, RoomViewModel viewModel) {
  final controller = TextEditingController(text: viewModel.state.houseName);
  showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: AtlasColors.paper,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: AtlasColors.cocoa, width: 2.5),
      ),
      title: Text('Name Your House', style: AtlasText.pixel(size: 14)),
      content: TextField(
        controller: controller,
        maxLength: 22,
        autofocus: true,
        style: AtlasText.body(size: 15, weight: FontWeight.w800),
        decoration: InputDecoration(
          counterText: '',
          hintText: 'Mochi’s House',
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: AtlasColors.cocoa, width: 2),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(ctx).pop(),
          child: Text('Cancel', style: AtlasText.body(color: AtlasColors.inkSoft)),
        ),
        PixelButton(
          backgroundColor: AtlasColors.persimmon,
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          onTap: () {
            viewModel.renameHouse(controller.text);
            Navigator.of(ctx).pop();
          },
          child: Text('Save', style: AtlasText.body(size: 13, color: Colors.white)),
        ),
      ],
    ),
  ).whenComplete(controller.dispose);
}

class _HouseRoomBlueprintTile extends StatelessWidget {
  const _HouseRoomBlueprintTile({
    required this.spec,
    required this.state,
    required this.onSelect,
  });

  final HouseRoomSpec spec;
  final HouseholdState state;
  final VoidCallback onSelect;

  @override
  Widget build(BuildContext context) {
    final unlocked = spec.cost == 0 || state.unlockedRooms.contains(spec.id);
    final active = state.activeRoomId == spec.id;
    final canAfford = state.fishCoins >= spec.cost;
    final roomCats = [
      for (final c in state.cats)
        if ((state.catRooms[c.id] ?? HouseRoomId.livingRoom) == spec.id) c,
    ];
    final itemCount = state.layoutFor(spec.id).placedItems.length;

    return GestureDetector(
      onTap: (unlocked || canAfford) ? onSelect : null,
      child: Opacity(
        opacity: (unlocked || canAfford) ? 1.0 : 0.62,
        child: Container(
          padding: const EdgeInsets.all(6),
          decoration: BoxDecoration(
            color: active
                ? AtlasColors.persimmonSoft
                : unlocked
                    ? AtlasColors.paper
                    : AtlasColors.paperWarm,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: active ? AtlasColors.persimmon : AtlasColors.cocoa,
              width: active ? 2.5 : 1.8,
            ),
            boxShadow: const [
              BoxShadow(color: AtlasColors.cocoa, offset: Offset(0, 2.5)),
            ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              AspectRatio(
                aspectRatio: 1.05,
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(9),
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      ColorFiltered(
                        colorFilter: unlocked
                            ? const ColorFilter.mode(Colors.transparent, BlendMode.dst)
                            : const ColorFilter.mode(Color(0x664A3328), BlendMode.darken),
                        child: Image.asset(
                          spec.bgAsset,
                          fit: BoxFit.cover,
                          filterQuality: FilterQuality.none,
                        ),
                      ),
                      if (!unlocked)
                        const Center(
                          child: Icon(Icons.add_home_outlined, color: Colors.white, size: 24),
                        ),
                      if (unlocked && roomCats.isNotEmpty)
                        Positioned(
                          bottom: 3,
                          right: 3,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                            decoration: BoxDecoration(
                              color: AtlasColors.paper.withValues(alpha: 0.92),
                              borderRadius: BorderRadius.circular(7),
                              border: Border.all(color: AtlasColors.cocoa, width: 1.2),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                for (final c in roomCats.take(2))
                                  Image.asset(
                                    c.coat.spriteAsset(CatPose.sit),
                                    width: 15,
                                    height: 15,
                                    filterQuality: FilterQuality.none,
                                  ),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 5),
              Text(
                spec.label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: AtlasText.body(size: 11.5, weight: FontWeight.w800),
              ),
              const SizedBox(height: 3),
              Container(
                padding: const EdgeInsets.symmetric(vertical: 3),
                decoration: BoxDecoration(
                  color: active
                      ? AtlasColors.persimmon
                      : unlocked
                          ? AtlasColors.paperWarm
                          : canAfford
                              ? AtlasColors.yuzu
                              : AtlasColors.paperDeep,
                  borderRadius: BorderRadius.circular(7),
                ),
                child: Center(
                  child: Text(
                    active
                        ? 'Here · $itemCount'
                        : unlocked
                            ? 'Visit · $itemCount'
                            : '+ Add · 🐟 ${spec.cost}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AtlasText.pixel(
                      size: 8.5,
                      color: (active || (!unlocked && canAfford))
                          ? Colors.white
                          : AtlasColors.inkSoft,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
