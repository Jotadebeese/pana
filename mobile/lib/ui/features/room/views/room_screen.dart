import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../core/theme/atlas_theme.dart';
import '../view_models/room_view_model.dart';
import 'living_room_stage.dart';

class FelineAtlasHomeScreen extends StatefulWidget {
  const FelineAtlasHomeScreen({super.key, required this.viewModel});

  final RoomViewModel viewModel;

  @override
  State<FelineAtlasHomeScreen> createState() => _FelineAtlasHomeScreenState();
}

class _FelineAtlasHomeScreenState extends State<FelineAtlasHomeScreen> {
  final LivingRoomController _roomController = LivingRoomController();
  int _navIndex = 0;
  bool _decorateMode = false;
  RoomItemId? _lastPlacedInSession;
  String _liveStatus = 'Relaxing';

  HouseholdState get _state => widget.viewModel.state;

  void _handleFeed() {
    final res = widget.viewModel.completeDailyTask(DailyTaskKey.wetMeal);
    _roomController.sendActiveCatToItem(
      RoomItemId.food,
      emote: '🥣',
      bubble: res.newlyDone ? 'Yum! Wet food~' : 'Snack time~ ♡',
    );
    if (res.bonusAwarded) {
      _roomController.showBanner('All 4 care done! +${res.earnedCoins} 🐟');
    } else if (res.earnedCoins > 0) {
      _roomController.showBanner('Fed ${_state.activeCat.name}! +${res.earnedCoins} 🐟');
    }
  }

  void _handleWater() {
    final res = widget.viewModel.completeDailyTask(DailyTaskKey.water);
    _roomController.sendActiveCatToItem(
      RoomItemId.water,
      emote: '💧',
      bubble: res.newlyDone ? 'Splish~ cool water!' : 'Sip sip~ 💧',
    );
    if (res.bonusAwarded) {
      _roomController.showBanner('All 4 care done! +${res.earnedCoins} 🐟');
    } else if (res.earnedCoins > 0) {
      _roomController.showBanner('Fresh water! +${res.earnedCoins} 🐟');
    }
  }

  void _handleLitter({bool allowUncheck = true}) {
    final res = widget.viewModel.completeDailyTask(
      DailyTaskKey.litterOk,
      allowUncheck: allowUncheck,
    );
    if (res.earnedCoins > 0) {
      _roomController.sendActiveCatToItem(
        RoomItemId.litter,
        emote: '✨',
        bubble: 'Clean box! ✨',
      );
      _roomController.showBanner(
        res.bonusAwarded
            ? 'All 4 care done! +${res.earnedCoins} 🐟'
            : 'Litter OK! +${res.earnedCoins} 🐟',
      );
    }
  }

  void _handlePlayTap() {
    HapticFeedback.mediumImpact();
    _roomController.flickToy();
    final res = widget.viewModel.completeDailyTask(DailyTaskKey.play);
    if (res.earnedCoins > 0) {
      _roomController.showBanner(
        res.bonusAwarded
            ? 'All 4 care done! +${res.earnedCoins} 🐟'
            : 'Playtime! +${res.earnedCoins} 🐟',
      );
    }
  }

  void _openRoomThemesSheet() {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AtlasColors.paper,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
        side: BorderSide(color: AtlasColors.cocoa, width: 3),
      ),
      builder: (ctx) => ListenableBuilder(
        listenable: widget.viewModel,
        builder: (context, _) {
          final state = widget.viewModel.state;
          return SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        children: [
                          Text('Cozy Rooms', style: AtlasText.pixel(size: 16)),
                          const SizedBox(width: 8),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: BoxDecoration(
                              color: AtlasColors.yuzuSoft,
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: AtlasColors.cocoa, width: 1.8),
                            ),
                            child: Text(
                              '🐟 ${state.fishCoins}',
                              style: AtlasText.pixel(size: 11),
                            ),
                          ),
                        ],
                      ),
                      PixelButton(
                        backgroundColor: AtlasColors.paperWarm,
                        padding: const EdgeInsets.all(6),
                        onTap: () => Navigator.of(ctx).pop(),
                        child: const Icon(Icons.close, size: 16, color: AtlasColors.ink),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  GridView.count(
                    crossAxisCount: 2,
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    mainAxisSpacing: 10,
                    crossAxisSpacing: 10,
                    childAspectRatio: 0.94,
                    children: [
                      for (final theme in kRoomThemes)
                        _RoomThemeCard(
                          spec: theme,
                          active: state.roomTheme == theme.id,
                          unlocked: theme.cost == 0 || state.unlockedThemes.contains(theme.id),
                          canAfford: state.fishCoins >= theme.cost,
                          onSelect: () {
                            if (widget.viewModel.selectOrUnlockRoomTheme(theme.id)) {
                              Navigator.of(ctx).pop();
                            }
                          },
                        ),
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

  void _openCatStudioSheet({bool startAdding = false}) {
    final active = _state.activeCat;
    var isAdding = startAdding;
    final nameController = TextEditingController(text: isAdding ? '' : active.name);
    var draftCoat = isAdding
        ? CatCoat.values[_state.cats.length % CatCoat.values.length]
        : active.coat;

    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AtlasColors.paper,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
        side: BorderSide(color: AtlasColors.cocoa, width: 3),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          final state = widget.viewModel.state;
          final current = state.activeCat;
          final bond = current.bondProgress;
          return SafeArea(
            top: false,
            child: Padding(
              padding: EdgeInsets.fromLTRB(
                16,
                16,
                16,
                20 + MediaQuery.of(context).viewInsets.bottom,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Text(
                            'My Cats (${state.cats.length}/$kMaxCats)',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: AtlasText.pixel(size: 16),
                          ),
                        ),
                        const SizedBox(width: 8),
                        PixelButton(
                          backgroundColor: AtlasColors.paperWarm,
                          padding: const EdgeInsets.all(6),
                          onTap: () => Navigator.of(ctx).pop(),
                          child: const Icon(Icons.close, size: 16, color: AtlasColors.ink),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final cat in state.cats)
                          PixelButton(
                            backgroundColor: !isAdding && cat.id == current.id
                                ? AtlasColors.persimmon
                                : AtlasColors.paperWarm,
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            onTap: () {
                              widget.viewModel.selectCat(cat.id);
                              setModalState(() {
                                isAdding = false;
                                nameController.text = cat.name;
                                draftCoat = cat.coat;
                              });
                            },
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Image.asset(
                                  cat.coat.spriteAsset(CatPose.sit),
                                  width: 22,
                                  height: 22,
                                  filterQuality: FilterQuality.none,
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  cat.name,
                                  style: AtlasText.pixel(
                                    size: 11,
                                    color: !isAdding && cat.id == current.id
                                        ? Colors.white
                                        : AtlasColors.ink,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        if (state.cats.length < kMaxCats)
                          PixelButton(
                            backgroundColor:
                                isAdding ? AtlasColors.matcha : AtlasColors.paper,
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            onTap: () => setModalState(() {
                              isAdding = true;
                              nameController.text = '';
                              draftCoat = CatCoat.values[state.cats.length % CatCoat.values.length];
                            }),
                            child: Text(
                              '+ Add Cat',
                              style: AtlasText.pixel(
                                size: 11,
                                color: isAdding ? Colors.white : AtlasColors.matcha,
                              ),
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Container(
                          width: 72,
                          height: 72,
                          padding: const EdgeInsets.all(6),
                          decoration: BoxDecoration(
                            color: AtlasColors.paperWarm,
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(color: AtlasColors.cocoa, width: 2),
                          ),
                          child: Image.asset(
                            draftCoat.spriteAsset(CatPose.sit),
                            filterQuality: FilterQuality.none,
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: TextField(
                            controller: nameController,
                            maxLength: 16,
                            style: AtlasText.body(size: 15, weight: FontWeight.w800),
                            decoration: InputDecoration(
                              counterText: '',
                              labelText: isAdding ? 'New Cat Name' : 'Cat Name',
                              hintText: 'Mochi, Yuzu, Nori...',
                              filled: true,
                              fillColor: Colors.white,
                              border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(12),
                                borderSide: const BorderSide(
                                  color: AtlasColors.cocoa,
                                  width: 2,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Text('Choose 16-bit Animated Coat', style: AtlasText.pixel(size: 11)),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        for (final coat in CatCoat.values) ...[
                          Expanded(
                            child: PixelButton(
                              backgroundColor: draftCoat == coat
                                  ? AtlasColors.persimmonSoft
                                  : AtlasColors.paper,
                              borderColor: draftCoat == coat
                                  ? AtlasColors.persimmon
                                  : AtlasColors.cocoa,
                              padding: const EdgeInsets.symmetric(vertical: 8),
                              onTap: () => setModalState(() => draftCoat = coat),
                              child: Column(
                                children: [
                                  Image.asset(
                                    coat.spriteAsset(CatPose.sit),
                                    width: 38,
                                    height: 38,
                                    filterQuality: FilterQuality.none,
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    coat.shortLabel,
                                    style: AtlasText.pixel(size: 9),
                                  ),
                                ],
                              ),
                            ),
                          ),
                          if (coat != CatCoat.values.last) const SizedBox(width: 6),
                        ],
                      ],
                    ),
                    if (!isAdding) ...[
                      const SizedBox(height: 14),
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: AtlasColors.paperWarm,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AtlasColors.cocoa, width: 2),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  '★ Bond Lv.${bond.level}',
                                  style: AtlasText.pixel(size: 11, color: AtlasColors.persimmon),
                                ),
                                Text(
                                  bond.nextXp != null
                                      ? '${current.bondXp}/${bond.nextXp} XP'
                                      : 'Max Bond ★',
                                  style: AtlasText.pixel(size: 10, color: AtlasColors.inkSoft),
                                ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            ClipRRect(
                              borderRadius: BorderRadius.circular(99),
                              child: LinearProgressIndicator(
                                value: bond.progress,
                                minHeight: 8,
                                backgroundColor: Colors.white,
                                color: AtlasColors.persimmon,
                              ),
                            ),
                            const SizedBox(height: 8),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                for (final m in kMementos)
                                  Container(
                                    width: 52,
                                    padding: const EdgeInsets.symmetric(vertical: 6),
                                    decoration: BoxDecoration(
                                      color: current.mementos.contains(m.id)
                                          ? AtlasColors.yuzuSoft
                                          : Colors.white.withValues(alpha: 0.6),
                                      borderRadius: BorderRadius.circular(9),
                                      border: Border.all(
                                        color: AtlasColors.cocoa.withValues(
                                          alpha: current.mementos.contains(m.id) ? 1.0 : 0.3,
                                        ),
                                        width: 1.5,
                                      ),
                                    ),
                                    child: Center(
                                      child: Text(
                                        current.mementos.contains(m.id) ? m.emoji : '?',
                                        style: const TextStyle(fontSize: 16),
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Expanded(
                          child: PixelButton(
                            backgroundColor: AtlasColors.persimmon,
                            minHeight: 44,
                            onTap: () {
                              final clean = nameController.text.trim();
                              final name = clean.isEmpty
                                  ? (isAdding ? 'Yuzu' : current.name)
                                  : clean;
                              if (isAdding) {
                                widget.viewModel.saveCat(
                                  CatEntity.fresh(
                                    id: 'cat-${DateTime.now().millisecondsSinceEpoch}',
                                    name: name,
                                    coat: draftCoat,
                                  ),
                                  isNew: true,
                                );
                              } else {
                                widget.viewModel.saveCat(
                                  current.copyWith(name: name, coat: draftCoat),
                                  isNew: false,
                                );
                              }
                              Navigator.of(ctx).pop();
                            },
                            child: Center(
                              child: Text(
                                isAdding ? 'Welcome New Cat!' : 'Save Changes',
                                style: AtlasText.pixel(size: 12, color: Colors.white),
                              ),
                            ),
                          ),
                        ),
                        if (!isAdding && state.cats.length > 1) ...[
                          const SizedBox(width: 8),
                          PixelButton(
                            backgroundColor: AtlasColors.vermilionSoft,
                            minHeight: 44,
                            padding: const EdgeInsets.symmetric(horizontal: 12),
                            onTap: () {
                              widget.viewModel.deleteCat(current.id);
                              Navigator.of(ctx).pop();
                            },
                            child: const Icon(
                              Icons.delete_outline,
                              size: 18,
                              color: AtlasColors.vermilion,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    ).whenComplete(nameController.dispose);
  }

  void _openEmergencySheet() {
    HapticFeedback.heavyImpact();
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AtlasColors.paper,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
        side: BorderSide(color: AtlasColors.cocoa, width: 3),
      ),
      builder: (ctx) => SafeArea(
        top: false,
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      '3 Signs Never to Wait On',
                      style: AtlasText.pixel(size: 14),
                    ),
                  ),
                  const SizedBox(width: 8),
                  PixelButton(
                    backgroundColor: AtlasColors.paperWarm,
                    padding: const EdgeInsets.all(6),
                    onTap: () => Navigator.of(ctx).pop(),
                    child: const Icon(Icons.close, size: 16, color: AtlasColors.ink),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              const _EmergencyRow(
                number: '1',
                title: 'Straining in the litter box with no pee',
                detail: 'Especially urgent in boy cats — a urinary blockage can turn fatal in 24–48 hours.',
              ),
              const SizedBox(height: 8),
              const _EmergencyRow(
                number: '2',
                title: 'Open-mouth breathing or panting at rest',
                detail: 'Healthy cats breathe quietly through their nose. Panting while calm is an ER sign.',
              ),
              const SizedBox(height: 8),
              const _EmergencyRow(
                number: '3',
                title: 'Refusing all food for 24–48 hours',
                detail: 'Cats cannot safely fast — skipping meals quickly strains their liver.',
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.viewModel,
      builder: (context, _) {
        final state = widget.viewModel.state;
        final activeCat = state.activeCat;
        final todayLog = state.todayLogFor(activeCat.id);
        final bond = activeCat.bondProgress;

        return Scaffold(
          backgroundColor: AtlasColors.appBg,
          body: SafeArea(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 480),
                child: Column(
                  children: [
                    // TOP BAR
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: const BoxDecoration(
                        color: AtlasColors.paper,
                        border: Border(
                          bottom: BorderSide(color: AtlasColors.cocoa, width: 2.5),
                        ),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: SingleChildScrollView(
                              scrollDirection: Axis.horizontal,
                              child: Row(
                                children: [
                                  for (final cat in state.cats) ...[
                                    PixelButton(
                                      backgroundColor: cat.id == activeCat.id
                                          ? AtlasColors.persimmon
                                          : AtlasColors.paperWarm,
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 8,
                                        vertical: 5,
                                      ),
                                      onTap: () {
                                        if (cat.id == activeCat.id) {
                                          _openCatStudioSheet();
                                        } else {
                                          widget.viewModel.selectCat(cat.id);
                                        }
                                      },
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          Image.asset(
                                            cat.coat.spriteAsset(CatPose.sit),
                                            width: 20,
                                            height: 20,
                                            filterQuality: FilterQuality.none,
                                          ),
                                          const SizedBox(width: 5),
                                          Text(
                                            cat.name,
                                            style: AtlasText.pixel(
                                              size: 11,
                                              color: cat.id == activeCat.id
                                                  ? Colors.white
                                                  : AtlasColors.ink,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                    const SizedBox(width: 6),
                                  ],
                                  if (state.cats.length < kMaxCats)
                                    PixelButton(
                                      backgroundColor: AtlasColors.paper,
                                      padding: const EdgeInsets.all(6),
                                      onTap: () => _openCatStudioSheet(startAdding: true),
                                      child: const Icon(
                                        Icons.add,
                                        size: 16,
                                        color: AtlasColors.matcha,
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(width: 6),
                          PixelButton(
                            backgroundColor: AtlasColors.yuzuSoft,
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                            onTap: () => setState(() => _decorateMode = !_decorateMode),
                            child: Text(
                              '🐟 ${state.fishCoins}',
                              style: AtlasText.pixel(size: 11),
                            ),
                          ),
                          const SizedBox(width: 6),
                          PixelButton(
                            backgroundColor: AtlasColors.vermilion,
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                            onTap: _openEmergencySheet,
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(
                                  Icons.warning_amber_rounded,
                                  size: 14,
                                  color: Colors.white,
                                ),
                                const SizedBox(width: 3),
                                Text(
                                  'ER',
                                  style: AtlasText.pixel(size: 11, color: Colors.white),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),

                    // MAIN SCROLLABLE CONTENT
                    Expanded(
                      child: _navIndex == 0
                          ? SingleChildScrollView(
                              padding: const EdgeInsets.fromLTRB(12, 10, 12, 16),
                              child: Column(
                                children: [
                                  LivingRoomStage(
                                    controller: _roomController,
                                    household: state,
                                    decorateMode: _decorateMode,
                                    onDecorateModeChanged: (v) {
                                      final placed = !v ? _lastPlacedInSession : null;
                                      if (!v) _lastPlacedInSession = null;
                                      setState(() => _decorateMode = v);
                                      if (placed != null &&
                                          state.placedItems.contains(placed)) {
                                        Future<void>.delayed(
                                          const Duration(milliseconds: 140),
                                          () {
                                            if (!mounted) return;
                                            _roomController.sendActiveCatToItem(
                                              placed,
                                              emote: '!',
                                            );
                                            final meta = kRoomItemMap[placed];
                                            if (meta != null) {
                                              _roomController.showBanner(
                                                '${_state.activeCat.name} noticed ${meta.shortLabel}!',
                                              );
                                            }
                                          },
                                        );
                                      }
                                    },
                                    onPetCat: widget.viewModel.petCat,
                                    onTapFood: _handleFeed,
                                    onTapWater: _handleWater,
                                    onTapLitter: () => _handleLitter(allowUncheck: false),
                                    onPlayPounce: widget.viewModel.recordPlayPounce,
                                    onMoveCat: widget.viewModel.moveCat,
                                    onMoveItem: widget.viewModel.moveItem,
                                    onRemoveItem: widget.viewModel.toggleItemPlaced,
                                    onOpenRoomThemes: _openRoomThemesSheet,
                                    onStatusChanged: (label) {
                                      if (mounted) setState(() => _liveStatus = label);
                                    },
                                  ),
                                  const SizedBox(height: 10),

                                  if (_decorateMode)
                                    _buildDecorateTray(state)
                                  else ...[
                                    // ACTION DOCK + LIVE ACTIVITY & CARE METERS
                                    PixelPanel(
                                      padding: const EdgeInsets.all(10),
                                      child: Column(
                                        children: [
                                          Row(
                                            children: [
                                              Flexible(
                                                flex: 0,
                                                child: Text(
                                                  activeCat.name,
                                                  maxLines: 1,
                                                  overflow: TextOverflow.ellipsis,
                                                  style: AtlasText.pixel(
                                                    size: 11,
                                                    color: AtlasColors.persimmon,
                                                  ),
                                                ),
                                              ),
                                              const SizedBox(width: 6),
                                              Container(
                                                padding: const EdgeInsets.symmetric(
                                                  horizontal: 5,
                                                  vertical: 1,
                                                ),
                                                decoration: BoxDecoration(
                                                  color: AtlasColors.yuzuSoft,
                                                  borderRadius: BorderRadius.circular(5),
                                                  border: Border.all(
                                                    color: AtlasColors.cocoa.withValues(alpha: 0.45),
                                                  ),
                                                ),
                                                child: Text(
                                                  'Lv.${bond.level}',
                                                  style: AtlasText.pixel(size: 8.5),
                                                ),
                                              ),
                                              const SizedBox(width: 6),
                                              Expanded(
                                                child: Text(
                                                  '· $_liveStatus',
                                                  maxLines: 1,
                                                  overflow: TextOverflow.ellipsis,
                                                  style: AtlasText.body(
                                                    size: 11.5,
                                                    color: AtlasColors.inkSoft,
                                                  ),
                                                ),
                                              ),
                                            ],
                                          ),
                                          const SizedBox(height: 6),
                                          Row(
                                            children: [
                                              _MiniCareMeter(
                                                icon: '🥣',
                                                value: activeCat.hunger,
                                                color: AtlasColors.persimmon,
                                              ),
                                              const SizedBox(width: 8),
                                              _MiniCareMeter(
                                                icon: '💧',
                                                value: activeCat.hydration,
                                                color: AtlasColors.sky,
                                              ),
                                              const SizedBox(width: 8),
                                              _MiniCareMeter(
                                                icon: '♥',
                                                value: activeCat.joy,
                                                color: AtlasColors.matcha,
                                              ),
                                            ],
                                          ),
                                          const SizedBox(height: 8),
                                          Row(
                                            children: [
                                              _ActionDockButton(
                                                icon: Icons.restaurant,
                                                label: 'Feed',
                                                sub: todayLog.completed[DailyTaskKey.wetMeal] ==
                                                        true
                                                    ? 'Done ✓'
                                                    : '+5 🐟',
                                                bg: todayLog.completed[DailyTaskKey.wetMeal] == true
                                                    ? AtlasColors.matchaSoft
                                                    : AtlasColors.paper,
                                                fg: todayLog.completed[DailyTaskKey.wetMeal] == true
                                                    ? AtlasColors.matcha
                                                    : AtlasColors.ink,
                                                onTap: _handleFeed,
                                              ),
                                              const SizedBox(width: 6),
                                              _ActionDockButton(
                                                icon: Icons.water_drop_outlined,
                                                label: 'Water',
                                                sub:
                                                    todayLog.completed[DailyTaskKey.water] == true
                                                        ? 'Done ✓'
                                                        : '+5 🐟',
                                                bg: todayLog.completed[DailyTaskKey.water] == true
                                                    ? AtlasColors.matchaSoft
                                                    : AtlasColors.paper,
                                                fg: todayLog.completed[DailyTaskKey.water] == true
                                                    ? AtlasColors.matcha
                                                    : AtlasColors.sky,
                                                onTap: _handleWater,
                                              ),
                                              const SizedBox(width: 6),
                                              _ActionDockButton(
                                                icon: Icons.pets,
                                                label: 'Toss Toy',
                                                sub: todayLog.completed[DailyTaskKey.play] == true
                                                    ? 'Roll!'
                                                    : '+5 🐟',
                                                bg: AtlasColors.yuzu,
                                                fg: Colors.white,
                                                onTap: _handlePlayTap,
                                              ),
                                              const SizedBox(width: 6),
                                              _ActionDockButton(
                                                icon: Icons.chair_outlined,
                                                label: 'Decor',
                                                sub: state.hasAffordableNewItem
                                                    ? 'Buy New!'
                                                    : 'Move',
                                                bg: AtlasColors.persimmon,
                                                fg: Colors.white,
                                                onTap: _roomController.toggleDecorate,
                                              ),
                                            ],
                                          ),
                                        ],
                                      ),
                                    ),
                                    const SizedBox(height: 10),
                                    // COMPACT DAILY CARE BONUS BAR
                                    PixelPanel(
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 10,
                                        vertical: 8,
                                      ),
                                      child: Column(
                                        children: [
                                          Row(
                                            children: [
                                              Expanded(
                                                child: Text(
                                                  todayLog.allDone
                                                      ? '★ All 4 Care Done! (+$kDailyAllDoneBonus 🐟)'
                                                      : '✨ Daily Care ${todayLog.completedCount}/4 · +$kDailyAllDoneBonus 🐟',
                                                  maxLines: 1,
                                                  overflow: TextOverflow.ellipsis,
                                                  style: AtlasText.pixel(size: 9.5),
                                                ),
                                              ),
                                              const SizedBox(width: 8),
                                              PixelButton(
                                                backgroundColor:
                                                    todayLog.completed[DailyTaskKey.litterOk] == true
                                                        ? AtlasColors.matcha
                                                        : AtlasColors.paper,
                                                padding: const EdgeInsets.symmetric(
                                                  horizontal: 9,
                                                  vertical: 5,
                                                ),
                                                onTap: () => _handleLitter(allowUncheck: true),
                                                child: Text(
                                                  todayLog.completed[DailyTaskKey.litterOk] == true
                                                      ? 'Litter ✓'
                                                      : '✨ Litter',
                                                  style: AtlasText.pixel(
                                                    size: 9.5,
                                                    color:
                                                        todayLog.completed[DailyTaskKey.litterOk] ==
                                                                true
                                                            ? Colors.white
                                                            : AtlasColors.ink,
                                                  ),
                                                ),
                                              ),
                                            ],
                                          ),
                                          const SizedBox(height: 6),
                                          Row(
                                            children: [
                                              for (final task in DailyTaskKey.values) ...[
                                                Expanded(
                                                  child: Container(
                                                    padding: const EdgeInsets.symmetric(
                                                      horizontal: 4,
                                                      vertical: 3,
                                                    ),
                                                    decoration: BoxDecoration(
                                                      color: todayLog.completed[task] == true
                                                          ? AtlasColors.matchaSoft
                                                          : AtlasColors.paperWarm,
                                                      borderRadius: BorderRadius.circular(6),
                                                      border: Border.all(
                                                        color: todayLog.completed[task] == true
                                                            ? AtlasColors.matcha
                                                            : AtlasColors.cocoa
                                                                .withValues(alpha: 0.25),
                                                      ),
                                                    ),
                                                    child: FittedBox(
                                                      fit: BoxFit.scaleDown,
                                                      child: Text(
                                                        '${task.emoji} ${task.shortLabel}${todayLog.completed[task] == true ? ' ✓' : ''}',
                                                        style: AtlasText.pixel(
                                                          size: 8.5,
                                                          color: todayLog.completed[task] == true
                                                              ? AtlasColors.matcha
                                                              : AtlasColors.inkMuted,
                                                        ),
                                                      ),
                                                    ),
                                                  ),
                                                ),
                                                if (task != DailyTaskKey.values.last)
                                                  const SizedBox(width: 5),
                                              ],
                                            ],
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                            )
                          : _StagePlaceholderTab(
                              tabIndex: _navIndex,
                              catName: activeCat.name,
                            ),
                    ),

                    // NATIVE BOTTOM DOCK
                    Container(
                      decoration: const BoxDecoration(
                        color: AtlasColors.paper,
                        border: Border(
                          top: BorderSide(color: AtlasColors.cocoa, width: 2.5),
                        ),
                      ),
                      child: Row(
                        children: [
                          _BottomDockTab(
                            icon: Icons.home_outlined,
                            label: 'Room',
                            selected: _navIndex == 0,
                            onTap: () => setState(() => _navIndex = 0),
                          ),
                          _BottomDockTab(
                            icon: Icons.auto_awesome_outlined,
                            label: 'Decode',
                            selected: _navIndex == 1,
                            onTap: () => setState(() => _navIndex = 1),
                          ),
                          _BottomDockTab(
                            icon: Icons.medical_services_outlined,
                            label: 'Checkup',
                            selected: _navIndex == 2,
                            onTap: () => setState(() => _navIndex = 2),
                          ),
                          _BottomDockTab(
                            icon: Icons.restaurant_outlined,
                            label: 'Bowls',
                            selected: _navIndex == 3,
                            onTap: () => setState(() => _navIndex = 3),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildDecorateTray(HouseholdState state) {
    return PixelPanel(
      padding: const EdgeInsets.all(10),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Tap to Buy / Place · Drag in Room',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: AtlasText.pixel(size: 10),
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                decoration: BoxDecoration(
                  color: AtlasColors.yuzuSoft,
                  borderRadius: BorderRadius.circular(7),
                  border: Border.all(color: AtlasColors.cocoa, width: 1.5),
                ),
                child: Text('🐟 ${state.fishCoins}', style: AtlasText.pixel(size: 10)),
              ),
            ],
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 112,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: kRoomItems.length,
              separatorBuilder: (_, _) => const SizedBox(width: 8),
              itemBuilder: (context, idx) {
                final item = kRoomItems[idx];
                final unlocked =
                    item.cost == 0 || state.unlockedItems.contains(item.id);
                final placed = state.placedItems.contains(item.id);
                final canAfford = state.fishCoins >= item.cost;

                return SizedBox(
                  width: 96,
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
                    onTap: () {
                      if (unlocked) {
                        if (!placed) _lastPlacedInSession = item.id;
                        widget.viewModel.toggleItemPlaced(item.id);
                      } else if (canAfford) {
                        _lastPlacedInSession = item.id;
                        if (widget.viewModel.unlockAndPlaceItem(item.id)) {
                          _roomController.showBanner('Bought ${item.shortLabel}!');
                        }
                      }
                    },
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Image.asset(
                          item.spriteAsset,
                          width: 38,
                          height: 38,
                          filterQuality: FilterQuality.none,
                        ),
                        Text(
                          item.shortLabel,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: AtlasText.pixel(size: 8.5),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 2),
                          decoration: BoxDecoration(
                            color: unlocked
                                ? (placed ? AtlasColors.matcha : AtlasColors.paperWarm)
                                : (canAfford ? AtlasColors.yuzu : AtlasColors.paperDeep),
                            borderRadius: BorderRadius.circular(5),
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
          Row(
            children: [
              Expanded(
                child: PixelButton(
                  backgroundColor: AtlasColors.persimmonSoft,
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  onTap: _openRoomThemesSheet,
                  child: Center(
                    child: Text('🏡 Room Style', style: AtlasText.pixel(size: 10)),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: PixelButton(
                  backgroundColor: AtlasColors.paperWarm,
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  onTap: () {
                    widget.viewModel.resetLayout();
                    _roomController.showBanner('Layout reset!');
                  },
                  child: Center(
                    child: Text('↺ Reset', style: AtlasText.pixel(size: 10)),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              PixelButton(
                backgroundColor: AtlasColors.matcha,
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                onTap: () => _roomController.exitDecorate(),
                child: Text('Done ✓', style: AtlasText.pixel(size: 10, color: Colors.white)),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _MiniCareMeter extends StatelessWidget {
  const _MiniCareMeter({
    required this.icon,
    required this.value,
    required this.color,
  });

  final String icon;
  final int value;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Row(
        children: [
          Text(icon, style: const TextStyle(fontSize: 11)),
          const SizedBox(width: 4),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(99),
              child: LinearProgressIndicator(
                value: (value / 100.0).clamp(0.0, 1.0),
                minHeight: 6,
                backgroundColor: AtlasColors.paperDeep,
                color: color,
              ),
            ),
          ),
          const SizedBox(width: 4),
          Text(
            '$value%',
            style: AtlasText.body(
              size: 10,
              weight: FontWeight.w800,
              color: AtlasColors.inkSoft,
            ),
          ),
        ],
      ),
    );
  }
}

class _ActionDockButton extends StatelessWidget {
  const _ActionDockButton({
    required this.icon,
    required this.label,
    required this.sub,
    required this.bg,
    required this.fg,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final String sub;
  final Color bg;
  final Color fg;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: PixelButton(
        backgroundColor: bg,
        padding: const EdgeInsets.symmetric(vertical: 7, horizontal: 4),
        onTap: onTap,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 17, color: fg),
            const SizedBox(height: 2),
            Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: AtlasText.pixel(size: 9.5, color: fg),
            ),
            Text(
              sub,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: AtlasText.pixel(
                size: 8,
                color: fg.withValues(alpha: 0.85),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _BottomDockTab extends StatelessWidget {
  const _BottomDockTab({
    required this.icon,
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () {
          HapticFeedback.selectionClick();
          onTap();
        },
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 9),
          decoration: BoxDecoration(
            color: selected ? AtlasColors.persimmonSoft : Colors.transparent,
            border: selected
                ? const Border(
                    top: BorderSide(color: AtlasColors.persimmon, width: 3),
                  )
                : null,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                icon,
                size: 20,
                color: selected ? AtlasColors.persimmon : AtlasColors.inkSoft,
              ),
              const SizedBox(height: 2),
              Text(
                label,
                style: AtlasText.pixel(
                  size: 10,
                  color: selected ? AtlasColors.persimmon : AtlasColors.inkSoft,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _RoomThemeCard extends StatelessWidget {
  const _RoomThemeCard({
    required this.spec,
    required this.active,
    required this.unlocked,
    required this.canAfford,
    required this.onSelect,
  });

  final RoomThemeSpec spec;
  final bool active;
  final bool unlocked;
  final bool canAfford;
  final VoidCallback onSelect;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(7),
      decoration: BoxDecoration(
        color: active ? AtlasColors.persimmonSoft : AtlasColors.paper,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AtlasColors.cocoa, width: 2),
        boxShadow: const [
          BoxShadow(color: AtlasColors.cocoa, offset: Offset(0, 3)),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Image.asset(
                spec.bgAsset,
                fit: BoxFit.cover,
                filterQuality: FilterQuality.none,
              ),
            ),
          ),
          const SizedBox(height: 5),
          Text(
            spec.label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: AtlasText.pixel(size: 10),
          ),
          const SizedBox(height: 4),
          PixelButton(
            enabled: unlocked || canAfford,
            backgroundColor: active
                ? AtlasColors.persimmon
                : unlocked
                    ? AtlasColors.paperWarm
                    : AtlasColors.yuzu,
            padding: const EdgeInsets.symmetric(vertical: 5),
            onTap: onSelect,
            child: Center(
              child: Text(
                active
                    ? 'Active'
                    : unlocked
                        ? 'Use Room'
                        : '🐟 ${spec.cost}',
                style: AtlasText.pixel(
                  size: 9.5,
                  color: (active || !unlocked) ? Colors.white : AtlasColors.ink,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _EmergencyRow extends StatelessWidget {
  const _EmergencyRow({
    required this.number,
    required this.title,
    required this.detail,
  });

  final String number;
  final String title;
  final String detail;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: AtlasColors.vermilionSoft,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AtlasColors.cocoa, width: 2),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 24,
            height: 24,
            decoration: BoxDecoration(
              color: AtlasColors.vermilion,
              borderRadius: BorderRadius.circular(6),
              border: Border.all(color: AtlasColors.cocoa, width: 1.5),
            ),
            child: Center(
              child: Text(number, style: AtlasText.pixel(size: 11, color: Colors.white)),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: AtlasText.body(size: 13, weight: FontWeight.w800)),
                const SizedBox(height: 2),
                Text(detail, style: AtlasText.body(size: 12, color: AtlasColors.inkSoft)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _StagePlaceholderTab extends StatelessWidget {
  const _StagePlaceholderTab({required this.tabIndex, required this.catName});

  final int tabIndex;
  final String catName;

  @override
  Widget build(BuildContext context) {
    final (title, note) = switch (tabIndex) {
      1 => ('Decode $catName', 'Stage 5 — Interactive Tail/Ears/Eyes mood translator & Grimace Pain Check.'),
      2 => ('Is $catName Okay?', 'Stage 5 — Calm 2-step symptom triage & 7-day care streak.'),
      _ => ('$catName’s Bowls & Safe', 'Stage 5 — Daily wet/dry hydration balance & Safe/Toxic lookup.'),
    };
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: PixelPanel(
          padding: const EdgeInsets.all(18),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(title, style: AtlasText.pixel(size: 16)),
              const SizedBox(height: 8),
              Text(
                note,
                textAlign: TextAlign.center,
                style: AtlasText.body(size: 13, color: AtlasColors.inkSoft),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
