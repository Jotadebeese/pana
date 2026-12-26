import 'package:material_ui/material_ui.dart';

import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../core/theme/atlas_theme.dart';

/// Categorized 31-item Build & Decorate dock that sits cleanly at the bottom of
/// the full-bleed room so you can buy, place, and drag furniture live.
class BuildCatalogDrawer extends StatefulWidget {
  const BuildCatalogDrawer({
    super.key,
    required this.state,
    required this.onBuyOrToggleItem,
    required this.onOpenHouseMap,
    required this.onResetRoom,
    required this.onDone,
  });

  final HouseholdState state;
  final void Function(RoomItemMeta item, bool wasUnlocked, bool wasPlaced) onBuyOrToggleItem;
  final VoidCallback onOpenHouseMap;
  final VoidCallback onResetRoom;
  final VoidCallback onDone;

  @override
  State<BuildCatalogDrawer> createState() => _BuildCatalogDrawerState();
}

class _BuildCatalogDrawerState extends State<BuildCatalogDrawer> {
  ItemCategory _category = ItemCategory.cozy;

  @override
  Widget build(BuildContext context) {
    final state = widget.state;
    final items = kRoomItems.where((i) => i.category == _category).toList();

    return Container(
      decoration: const BoxDecoration(
        color: AtlasColors.paper,
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
        border: Border(
          top: BorderSide(color: AtlasColors.cocoa, width: 2.5),
          left: BorderSide(color: AtlasColors.cocoa, width: 2.5),
          right: BorderSide(color: AtlasColors.cocoa, width: 2.5),
        ),
      ),
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Category Tabs + Fish Coins
          Row(
            children: [
              Expanded(
                child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: [
                      for (final cat in ItemCategory.values) ...[
                        GestureDetector(
                          onTap: () => setState(() => _category = cat),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 5),
                            decoration: BoxDecoration(
                              color: _category == cat
                                  ? AtlasColors.persimmon
                                  : AtlasColors.paperWarm,
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                color: _category == cat
                                    ? AtlasColors.cocoa
                                    : AtlasColors.cocoa.withValues(alpha: 0.35),
                                width: 1.6,
                              ),
                            ),
                            child: Text(
                              cat.label,
                              style: AtlasText.body(
                                size: 12.5,
                                weight: FontWeight.w800,
                                color: _category == cat ? Colors.white : AtlasColors.ink,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 6),
                      ],
                    ],
                  ),
                ),
              ),
              const SizedBox(width: 6),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: AtlasColors.yuzuSoft,
                  borderRadius: BorderRadius.circular(9),
                  border: Border.all(color: AtlasColors.cocoa, width: 1.6),
                ),
                child: Text('🐟 ${state.fishCoins}', style: AtlasText.pixel(size: 10)),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // Horizontal Furniture Cards
          SizedBox(
            height: 112,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: items.length,
              separatorBuilder: (_, _) => const SizedBox(width: 8),
              itemBuilder: (context, idx) {
                final item = items[idx];
                final unlocked = item.cost == 0 || state.unlockedItems.contains(item.id);
                final placed = state.placedItems.contains(item.id);
                final canAfford = state.fishCoins >= item.cost;

                return SizedBox(
                  width: 92,
                  child: PixelButton(
                    enabled: unlocked || canAfford,
                    backgroundColor: placed
                        ? AtlasColors.matchaSoft
                        : unlocked
                            ? AtlasColors.paper
                            : canAfford
                                ? AtlasColors.yuzuSoft
                                : AtlasColors.paperWarm,
                    borderColor: placed ? AtlasColors.matcha : AtlasColors.cocoa,
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
                    onTap: () => widget.onBuyOrToggleItem(item, unlocked, placed),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Image.asset(
                          item.spriteAsset,
                          width: 42,
                          height: 42,
                          filterQuality: FilterQuality.none,
                        ),
                        Text(
                          item.shortLabel,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: AtlasText.body(size: 11, weight: FontWeight.w800),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: unlocked
                                ? (placed ? AtlasColors.matcha : AtlasColors.paperWarm)
                                : (canAfford ? AtlasColors.yuzu : AtlasColors.paperDeep),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            unlocked
                                ? (placed ? 'Placed ✓' : '+ Place')
                                : '🐟 ${item.cost}',
                            style: AtlasText.pixel(
                              size: 8.5,
                              color: (placed || (!unlocked && canAfford))
                                  ? Colors.white
                                  : AtlasColors.inkSoft,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: 8),

          // Footer: House Map + Reset + Done
          Row(
            children: [
              Expanded(
                child: PixelButton(
                  backgroundColor: AtlasColors.persimmonSoft,
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  onTap: widget.onOpenHouseMap,
                  child: Center(
                    child: Text(
                      '🏡 Rooms (${state.unlockedRooms.length}/${kHouseRooms.length})',
                      style: AtlasText.body(size: 12.5, weight: FontWeight.w800),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              PixelButton(
                backgroundColor: AtlasColors.paperWarm,
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                onTap: widget.onResetRoom,
                child: Text('↺ Reset', style: AtlasText.body(size: 12.5, weight: FontWeight.w800)),
              ),
              const SizedBox(width: 8),
              PixelButton(
                backgroundColor: AtlasColors.matcha,
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                onTap: widget.onDone,
                child: Text(
                  'Done ✓',
                  style: AtlasText.pixel(size: 10.5, color: Colors.white),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
