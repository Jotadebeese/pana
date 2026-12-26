import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../../domain/data/cat_knowledge.dart';
import '../../../../domain/models/cat_entity.dart';
import '../../../../domain/models/household_state.dart';
import '../../../../domain/models/room_item.dart';
import '../../../core/theme/atlas_theme.dart';
import '../../anatomy/views/cat_anatomy_3d_screen.dart';
import '../../guide/views/care_tab.dart';
import '../../guide/views/checkup_tab.dart';
import '../../guide/views/decode_tab.dart';
import '../../play/views/taiyaki_catch_game.dart';
import '../view_models/room_view_model.dart';
import 'build_catalog_drawer.dart';
import 'house_blueprint_sheet.dart';
import 'living_room_3d_stage.dart';

class PanaHomeScreen extends StatefulWidget {
  const PanaHomeScreen({super.key, required this.viewModel});

  final RoomViewModel viewModel;

  @override
  State<PanaHomeScreen> createState() => _PanaHomeScreenState();
}

class _PanaHomeScreenState extends State<PanaHomeScreen> {
  final LivingRoomController _roomController = LivingRoomController();
  int _navIndex = 0;
  bool _decorateMode = false;
  RoomItemId? _lastPlacedInSession;
  String _liveStatus = 'Relaxing';
  int _liveHeartRateBpm = 154;
  int _liveBreathRateRpm = 26;

  HouseholdState get _state => widget.viewModel.state;

  void _checkMementoBanner() {
    final toast = widget.viewModel.mementoToast;
    if (toast != null) {
      _roomController.showBanner(toast);
      widget.viewModel.clearMementoToast();
    }
  }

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
    _checkMementoBanner();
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
    _checkMementoBanner();
  }

  void _handleLitter({bool allowUncheck = true}) {
    final messes = _state.litterWastesInRoom();
    if (messes.isNotEmpty) {
      final res = widget.viewModel.scoopLitterBox();
      _roomController.celebrateLitterScoop();
      _roomController.showBanner(
        res.bonusAwarded
            ? 'Scooped clean! All 4 care done! +${res.earnedCoins + 2} 🐟'
            : 'Scooped ${messes.length} clean! +${res.earnedCoins + 2} 🐟',
      );
      _checkMementoBanner();
      return;
    }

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
    } else {
      _roomController.sendActiveCatToLitter(
        kind: _state.activeCat.poopNeed >= _state.activeCat.bladderFill
            ? LitterWasteKind.poop
            : LitterWasteKind.pee,
      );
    }
    _checkMementoBanner();
  }

  void _triggerLitterVisit(LitterWasteKind kind) {
    if (_navIndex != 0) {
      setState(() => _navIndex = 0);
    }
    Future<void>.delayed(const Duration(milliseconds: 120), () {
      if (!mounted) return;
      _roomController.sendActiveCatToLitter(kind: kind);
    });
  }

  void _handleTossToy() {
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
    _checkMementoBanner();
  }

  void _openHouseBlueprint() {
    showHouseBlueprintSheet(
      context,
      viewModel: widget.viewModel,
      onBanner: _roomController.showBanner,
    );
  }

  void _openCareSheet() {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AtlasColors.paper,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        side: BorderSide(color: AtlasColors.cocoa, width: 2.5),
      ),
      builder: (ctx) => ListenableBuilder(
        listenable: widget.viewModel,
        builder: (context, _) {
          final state = widget.viewModel.state;
          final cat = state.activeCat;
          final log = state.todayLogFor(cat.id);
          return SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Image.asset(
                        cat.coat.spriteAsset(CatPose.sit),
                        width: 34,
                        height: 34,
                        filterQuality: FilterQuality.none,
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('${cat.name}’s Daily Care', style: AtlasText.pixel(size: 14)),
                            Text(
                              '$_liveStatus · Daily bonus ${log.completedCount}/4 (+$kDailyAllDoneBonus 🐟)',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: AtlasText.body(size: 12.5, color: AtlasColors.inkSoft),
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
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      _MiniCareMeter(icon: '🥣', value: cat.hunger, color: AtlasColors.persimmon),
                      const SizedBox(width: 8),
                      _MiniCareMeter(icon: '💧', value: cat.hydration, color: AtlasColors.sky),
                      const SizedBox(width: 8),
                      _MiniCareMeter(icon: '♥', value: cat.joy, color: AtlasColors.matcha),
                    ],
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      _CareActionTile(
                        icon: Icons.restaurant_rounded,
                        label: 'Feed Meal',
                        sub: log.completed[DailyTaskKey.wetMeal] == true ? 'Done ✓' : '+5 🐟',
                        done: log.completed[DailyTaskKey.wetMeal] == true,
                        accent: AtlasColors.persimmon,
                        onTap: () {
                          Navigator.of(ctx).pop();
                          _handleFeed();
                        },
                      ),
                      const SizedBox(width: 8),
                      _CareActionTile(
                        icon: Icons.water_drop_rounded,
                        label: 'Fresh Water',
                        sub: log.completed[DailyTaskKey.water] == true ? 'Done ✓' : '+5 🐟',
                        done: log.completed[DailyTaskKey.water] == true,
                        accent: AtlasColors.sky,
                        onTap: () {
                          Navigator.of(ctx).pop();
                          _handleWater();
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      _CareActionTile(
                        icon: Icons.cookie_outlined,
                        label: 'Drop Treats',
                        sub: 'Scatter on floor!',
                        done: false,
                        accent: AtlasColors.yuzu,
                        onTap: () {
                          Navigator.of(ctx).pop();
                          _roomController.dropTreats();
                        },
                      ),
                      const SizedBox(width: 8),
                      _CareActionTile(
                        icon: Icons.auto_awesome_rounded,
                        label: state.litterWastesInRoom().isNotEmpty
                            ? 'Scoop Box (${state.litterWastesInRoom().length})'
                            : 'Litter Check',
                        sub: state.litterWastesInRoom().isNotEmpty
                            ? 'Clear messes +2 🐟'
                            : (log.completed[DailyTaskKey.litterOk] == true
                                ? 'Done ✓'
                                : '+5 🐟'),
                        done: state.litterWastesInRoom().isEmpty &&
                            log.completed[DailyTaskKey.litterOk] == true,
                        accent: AtlasColors.matcha,
                        onTap: () {
                          Navigator.of(ctx).pop();
                          _handleLitter(allowUncheck: false);
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      _CareActionTile(
                        icon: Icons.water_outlined,
                        label: 'Pee Break',
                        sub: 'Bladder ${cat.bladderFill}%',
                        done: false,
                        accent: AtlasColors.sky,
                        onTap: () {
                          Navigator.of(ctx).pop();
                          _triggerLitterVisit(LitterWasteKind.pee);
                        },
                      ),
                      const SizedBox(width: 8),
                      _CareActionTile(
                        icon: Icons.spa_outlined,
                        label: 'Poop Break',
                        sub: 'Digestion ${cat.poopNeed}%',
                        done: false,
                        accent: AtlasColors.cocoa,
                        onTap: () {
                          Navigator.of(ctx).pop();
                          _triggerLitterVisit(LitterWasteKind.poop);
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Center(
                    child: Text(
                      'Tip: Rub ${cat.name} in 3D for purrs, or open Inside tab for live X-Ray!',
                      style: AtlasText.body(size: 12, color: AtlasColors.inkMuted),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  void _openPlaySheet() {
    final state = _state;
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
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 22),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text('Playtime', style: AtlasText.pixel(size: 15)),
                  PixelButton(
                    backgroundColor: AtlasColors.paperWarm,
                    padding: const EdgeInsets.all(6),
                    onTap: () => Navigator.of(ctx).pop(),
                    child: const Icon(Icons.close, size: 16, color: AtlasColors.ink),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              // Featured 120fps Arcade Mini-Game Card
              GestureDetector(
                onTap: () {
                  Navigator.of(ctx).pop();
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => TaiyakiCatchScreen(
                        cat: state.activeCat,
                        bestScore: state.miniGameBestScore,
                        onFinish: ({required int score, required int coinsEarned}) =>
                            widget.viewModel.completeMiniGameRound(
                          score: score,
                          coinsEarned: coinsEarned,
                        ),
                      ),
                    ),
                  );
                },
                child: Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: AtlasColors.yuzuSoft,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AtlasColors.cocoa, width: 2.2),
                    boxShadow: const [
                      BoxShadow(color: AtlasColors.cocoa, offset: Offset(0, 3)),
                    ],
                  ),
                  child: Row(
                    children: [
                      Image.asset(
                        'assets/sprites/game-taiyaki.webp',
                        width: 48,
                        height: 48,
                        filterQuality: FilterQuality.none,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Taiyaki Catch Arcade', style: AtlasText.pixel(size: 13)),
                            const SizedBox(height: 3),
                            Text(
                              'Catch treats & dodge toxic lilies to earn Fish Coins!${state.miniGameBestScore > 0 ? ' (Best: ${state.miniGameBestScore})' : ''}',
                              style: AtlasText.body(size: 12.5, color: AtlasColors.inkSoft),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      const Icon(Icons.play_circle_fill_rounded, size: 32, color: AtlasColors.persimmon),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: PixelButton(
                      backgroundColor: AtlasColors.paper,
                      padding: const EdgeInsets.all(12),
                      onTap: () {
                        Navigator.of(ctx).pop();
                        _handleTossToy();
                      },
                      child: Column(
                        children: [
                          Image.asset(
                            'assets/sprites/prop-toy.webp',
                            width: 38,
                            height: 38,
                            filterQuality: FilterQuality.none,
                          ),
                          const SizedBox(height: 6),
                          Text('Toss Fish Toy', style: AtlasText.body(size: 13, weight: FontWeight.w800)),
                          Text('Roll across floor', style: AtlasText.body(size: 11.5, color: AtlasColors.inkSoft)),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: PixelButton(
                      backgroundColor: AtlasColors.vermilionSoft,
                      padding: const EdgeInsets.all(12),
                      onTap: () {
                        Navigator.of(ctx).pop();
                        _roomController.toggleLaser();
                      },
                      child: Column(
                        children: [
                          Container(
                            width: 38,
                            height: 38,
                            decoration: BoxDecoration(
                              color: Colors.white,
                              shape: BoxShape.circle,
                              border: Border.all(color: AtlasColors.cocoa, width: 2),
                            ),
                            child: Center(
                              child: Container(
                                width: 14,
                                height: 14,
                                decoration: const BoxDecoration(
                                  color: Color(0xFFFF3B30),
                                  shape: BoxShape.circle,
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(height: 6),
                          Text('Laser Pointer', style: AtlasText.body(size: 13, weight: FontWeight.w800)),
                          Text('Drag dot to chase', style: AtlasText.body(size: 11.5, color: AtlasColors.inkSoft)),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  void _openDailyTipDialog() {
    final tip = dailyTipForDate(todayDateKey());
    widget.viewModel.markTodayTipSeen();
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AtlasColors.paper,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: const BorderSide(color: AtlasColors.cocoa, width: 2.5),
        ),
        title: Row(
          children: [
            Image.asset(
              _state.activeCat.coat.spriteAsset(CatPose.blink),
              width: 34,
              height: 34,
              filterQuality: FilterQuality.none,
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Text(tip.title, style: AtlasText.body(size: 16, weight: FontWeight.w900)),
            ),
          ],
        ),
        content: Text(tip.body, style: AtlasText.body(size: 14.5, color: AtlasColors.inkSoft)),
        actions: [
          PixelButton(
            backgroundColor: AtlasColors.persimmon,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            onTap: () => Navigator.of(ctx).pop(),
            child: Text('Got it!', style: AtlasText.body(size: 13.5, color: Colors.white)),
          ),
        ],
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
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        side: BorderSide(color: AtlasColors.cocoa, width: 2.5),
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
                            'My Pets (${state.cats.length}/$kMaxCats)',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: AtlasText.pixel(size: 15),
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
                                  style: AtlasText.body(
                                    size: 13,
                                    weight: FontWeight.w800,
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
                            backgroundColor: isAdding ? AtlasColors.matcha : AtlasColors.paper,
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            onTap: () => setModalState(() {
                              isAdding = true;
                              nameController.text = '';
                              draftCoat = CatCoat.values[state.cats.length % CatCoat.values.length];
                            }),
                            child: Text(
                              '+ Add Pet',
                              style: AtlasText.body(
                                size: 13,
                                weight: FontWeight.w800,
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
                              labelText: isAdding ? 'New Pet Name' : 'Pet Name',
                              hintText: 'Mochi, Yuzu, Nori...',
                              filled: true,
                              fillColor: Colors.white,
                              border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(12),
                                borderSide: const BorderSide(color: AtlasColors.cocoa, width: 2),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Text('ANIMATED 16-BIT COAT', style: AtlasText.pixel(size: 10, color: AtlasColors.inkSoft)),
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
                                    style: AtlasText.body(size: 11.5, weight: FontWeight.w800),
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
                        padding: const EdgeInsets.all(11),
                        decoration: BoxDecoration(
                          color: AtlasColors.paperWarm,
                          borderRadius: BorderRadius.circular(14),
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
                                      ? '${current.bondXp}/${bond.nextXp} XP · Shelf Mementos'
                                      : 'Max Bond ★',
                                  style: AtlasText.body(size: 11.5, color: AtlasColors.inkSoft),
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
                            const SizedBox(height: 10),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                for (final m in kMementos)
                                  Container(
                                    width: 54,
                                    height: 44,
                                    padding: const EdgeInsets.all(6),
                                    decoration: BoxDecoration(
                                      color: current.mementos.contains(m.id)
                                          ? AtlasColors.yuzuSoft
                                          : Colors.white.withValues(alpha: 0.65),
                                      borderRadius: BorderRadius.circular(10),
                                      border: Border.all(
                                        color: AtlasColors.cocoa.withValues(
                                          alpha: current.mementos.contains(m.id) ? 1.0 : 0.3,
                                        ),
                                        width: 1.5,
                                      ),
                                    ),
                                    child: Center(
                                      child: current.mementos.contains(m.id)
                                          ? Image.asset(
                                              m.spriteAsset,
                                              filterQuality: FilterQuality.none,
                                            )
                                          : Text(
                                              '?',
                                              style: AtlasText.pixel(
                                                size: 13,
                                                color: AtlasColors.inkMuted,
                                              ),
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
                                isAdding ? 'Welcome New Pet!' : 'Save Changes',
                                style: AtlasText.body(
                                  size: 14,
                                  weight: FontWeight.w800,
                                  color: Colors.white,
                                ),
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
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        side: BorderSide(color: AtlasColors.cocoa, width: 2.5),
      ),
      builder: (ctx) => SafeArea(
        top: false,
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 22),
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
        final bond = activeCat.bondProgress;
        final todayLog = state.todayLogFor(activeCat.id);
        final topPad = MediaQuery.paddingOf(context).top;

        return Scaffold(
          backgroundColor: AtlasColors.appBg,
          body: Column(
            children: [
              Expanded(
                child: switch (_navIndex) {
                  0 => Column(
                      children: [
                        Expanded(
                          child: Stack(
                            fit: StackFit.expand,
                            children: [
                              // 1. REAL-TIME 3D JAPANESE MINIATURE HOUSE STAGE
                              LivingRoom3DStage(
                          controller: _roomController,
                          household: state,
                          decorateMode: _decorateMode,
                          onDecorateModeChanged: (v) {
                            final placed = !v ? _lastPlacedInSession : null;
                            if (!v) _lastPlacedInSession = null;
                            setState(() => _decorateMode = v);
                            if (placed != null && state.placedItems.contains(placed)) {
                              Future<void>.delayed(const Duration(milliseconds: 140), () {
                                if (!mounted) return;
                                _roomController.sendActiveCatToItem(placed, emote: '!');
                                final meta = kRoomItemMap[placed];
                                if (meta != null) {
                                  _roomController.showBanner(
                                    '${_state.activeCat.name} noticed ${meta.shortLabel}!',
                                  );
                                }
                              });
                            }
                          },
                          onPetCat: (id, {bool fullRub = false}) {
                            widget.viewModel.petCat(id, fullRub: fullRub);
                            _checkMementoBanner();
                          },
                          onTreatEaten: widget.viewModel.recordTreatEaten,
                          onTapFood: _handleFeed,
                          onTapWater: _handleWater,
                          onTapLitter: () => _handleLitter(allowUncheck: false),
                          onLitterWasteCreated: ({
                            required String catId,
                            required LitterWasteKind kind,
                            required double localX,
                            required double localZ,
                          }) {
                            widget.viewModel.recordLitterWaste(
                              catId: catId,
                              kind: kind,
                              localX: localX,
                              localZ: localZ,
                            );
                          },
                          onPlayPounce: widget.viewModel.recordPlayPounce,
                          onMoveCat: widget.viewModel.moveCat,
                          onMoveItem: widget.viewModel.moveItem,
                          onRemoveItem: widget.viewModel.toggleItemPlaced,
                          onVitalsChanged: (label, bpm, rpm) {
                            if (mounted) {
                              setState(() {
                                _liveStatus = label;
                                _liveHeartRateBpm = bpm;
                                _liveBreathRateRpm = rpm;
                              });
                            }
                          },
                        ),

                        // 2. SLEEK TRANSLUCENT FLOATING TOP HUD (ZERO TRUNCATION AT 390px!)
                        if (!_decorateMode)
                          Positioned(
                            top: topPad + 8,
                            left: 10,
                            right: 10,
                            child: Row(
                              children: [
                                // Pet pill
                                GlassHudButton(
                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                                  onTap: _openCatStudioSheet,
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Image.asset(
                                        activeCat.coat.spriteAsset(CatPose.sit),
                                        width: 20,
                                        height: 20,
                                        filterQuality: FilterQuality.none,
                                      ),
                                      const SizedBox(width: 5),
                                      Text(
                                        activeCat.name,
                                        style: AtlasText.body(
                                          size: 12.5,
                                          weight: FontWeight.w800,
                                          color: Colors.white,
                                        ),
                                      ),
                                      const SizedBox(width: 4),
                                      Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 4,
                                          vertical: 1.5,
                                        ),
                                        decoration: BoxDecoration(
                                          color: const Color(0x38F3B06B),
                                          borderRadius: BorderRadius.circular(5),
                                        ),
                                        child: Text(
                                          'Lv.${bond.level}',
                                          style: AtlasText.pixel(
                                            size: 7.5,
                                            color: const Color(0xFFF6C282),
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: 6),

                                // Multi-Room House Map Pill
                                Expanded(
                                  child: Align(
                                    alignment: Alignment.centerLeft,
                                    child: Stack(
                                      clipBehavior: Clip.none,
                                      children: [
                                        GlassHudButton(
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 9,
                                            vertical: 7,
                                          ),
                                          onTap: _openHouseBlueprint,
                                          child: Row(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              const Icon(
                                                Icons.cottage_outlined,
                                                size: 14,
                                                color: Color(0xFFF3B06B),
                                              ),
                                              const SizedBox(width: 4),
                                              Flexible(
                                                child: Text(
                                                  state.activeRoomSpec.label,
                                                  maxLines: 1,
                                                  overflow: TextOverflow.ellipsis,
                                                  style: AtlasText.body(
                                                    size: 12,
                                                    weight: FontWeight.w800,
                                                    color: Colors.white,
                                                  ),
                                                ),
                                              ),
                                            ],
                                          ),
                                        ),
                                        if (state.hasAffordableNewRoom)
                                          Positioned(
                                            top: -2,
                                            right: -2,
                                            child: Container(
                                              width: 9,
                                              height: 9,
                                              decoration: BoxDecoration(
                                                color: const Color(0xFF5DC482),
                                                shape: BoxShape.circle,
                                                border: Border.all(
                                                  color: const Color(0xFF171513),
                                                  width: 1.5,
                                                ),
                                              ),
                                            ),
                                          ),
                                      ],
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 6),

                                // Fish Coins Pill
                                GlassHudButton(
                                  backgroundColor: const Color(0xD2282014),
                                  borderColor: const Color(0x55F3C16B),
                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 7),
                                  onTap: _roomController.enterDecorate,
                                  child: Text(
                                    '🐟 ${state.fishCoins}',
                                    style: AtlasText.pixel(
                                      size: 9.5,
                                      color: const Color(0xFFFFD88A),
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 6),

                                // Compact ER icon button
                                GlassHudButton(
                                  backgroundColor: const Color(0xE0C93B37),
                                  borderColor: const Color(0x66FFCECB),
                                  padding: const EdgeInsets.all(6.5),
                                  onTap: _openEmergencySheet,
                                  child: const Icon(
                                    Icons.warning_amber_rounded,
                                    size: 16,
                                    color: Colors.white,
                                  ),
                                ),
                              ],
                            ),
                          ),

                        // Decorate Mode clean top strip
                        if (_decorateMode)
                          Positioned(
                            top: topPad + 10,
                            left: 14,
                            right: 14,
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Flexible(
                                  child: GlassHudPill(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 12,
                                      vertical: 7,
                                    ),
                                    child: Text(
                                      '✋ Drag pets or items',
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: AtlasText.body(
                                        size: 12.5,
                                        weight: FontWeight.w800,
                                        color: Colors.white,
                                      ),
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                GlassHudButton(
                                  backgroundColor: const Color(0xE83D7C55),
                                  borderColor: const Color(0x66A8F0C0),
                                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
                                  onTap: _roomController.exitDecorate,
                                  child: Text(
                                    'Done ✓',
                                    style: AtlasText.pixel(size: 10.5, color: Colors.white),
                                  ),
                                ),
                              ],
                            ),
                          ),

                        // Quick Left/Right Room Hoppers when House has 2+ rooms!
                        if (!_decorateMode && state.unlockedRooms.length > 1) ...[
                          Positioned(
                            left: 10,
                            top: MediaQuery.sizeOf(context).height * 0.42,
                            child: GlassHudButton(
                              padding: const EdgeInsets.all(7),
                              radius: 99,
                              onTap: () => widget.viewModel.cycleUnlockedRoom(-1),
                              child: const Icon(
                                Icons.chevron_left_rounded,
                                size: 20,
                                color: Colors.white,
                              ),
                            ),
                          ),
                          Positioned(
                            right: 10,
                            top: MediaQuery.sizeOf(context).height * 0.42,
                            child: GlassHudButton(
                              padding: const EdgeInsets.all(7),
                              radius: 99,
                              onTap: () => widget.viewModel.cycleUnlockedRoom(1),
                              child: const Icon(
                                Icons.chevron_right_rounded,
                                size: 20,
                                color: Colors.white,
                              ),
                            ),
                          ),
                        ],

                        // Bottom-Left Subtle Daily Micro-Tip / Live Mood Pill
                        if (!_decorateMode)
                          Positioned(
                            left: 12,
                            bottom: 14,
                            child: state.hasUnseenDailyTip
                                ? GlassHudButton(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 11,
                                      vertical: 8,
                                    ),
                                    onTap: _openDailyTipDialog,
                                    child: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        const Icon(
                                          Icons.lightbulb_outline_rounded,
                                          size: 15,
                                          color: Color(0xFFF6C26B),
                                        ),
                                        const SizedBox(width: 5),
                                        Text(
                                          'Daily Tip',
                                          style: AtlasText.body(
                                            size: 12,
                                            weight: FontWeight.w800,
                                            color: Colors.white,
                                          ),
                                        ),
                                      ],
                                    ),
                                  )
                                : GlassHudPill(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 11,
                                      vertical: 7,
                                    ),
                                    child: Text(
                                      '${activeCat.name} · $_liveStatus',
                                      style: AtlasText.body(
                                        size: 12,
                                        weight: FontWeight.w700,
                                        color: const Color(0xFFEBE2D6),
                                      ),
                                    ),
                                  ),
                          ),

                        // Bottom-Right 3 Clean Floating Game Actions: Care, Play, Build!
                        if (!_decorateMode)
                          Positioned(
                            right: 12,
                            bottom: 14,
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                _FloatingRoomAction(
                                  icon: Icons.favorite_border_rounded,
                                  label: 'Care',
                                  bg: const Color(0xCC171513),
                                  fg: const Color(0xFF7BE0A0),
                                  border: const Color(0x457BE0A0),
                                  badgeDot: !todayLog.allDone,
                                  badgeColor: const Color(0xFF5DC482),
                                  onTap: _openCareSheet,
                                ),
                                const SizedBox(width: 7),
                                _FloatingRoomAction(
                                  icon: Icons.pets_rounded,
                                  label: 'Play',
                                  bg: const Color(0xE0C67F18),
                                  fg: Colors.white,
                                  border: const Color(0x66FFE0A6),
                                  onTap: _openPlaySheet,
                                ),
                                const SizedBox(width: 7),
                                _FloatingRoomAction(
                                  icon: Icons.chair_outlined,
                                  label: 'Build',
                                  bg: const Color(0xE6C8532A),
                                  fg: Colors.white,
                                  border: const Color(0x66FFCBB8),
                                  badgeDot: state.hasAffordableNewItem,
                                  badgeColor: const Color(0xFFFFD166),
                                  onTap: _roomController.enterDecorate,
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
                        ),
                        // Docked Categorized 31-Item Build Drawer cleanly BELOW the stage so floor stays 100% uncovered!
                        if (_decorateMode)
                          BuildCatalogDrawer(
                            state: state,
                            onBuyOrToggleItem: (item, wasUnlocked, wasPlaced) {
                              if (wasUnlocked) {
                                if (!wasPlaced) _lastPlacedInSession = item.id;
                                widget.viewModel.toggleItemPlaced(item.id);
                              } else if (widget.viewModel.unlockAndPlaceItem(item.id)) {
                                _lastPlacedInSession = item.id;
                                _roomController.showBanner('Bought ${item.shortLabel}!');
                              }
                            },
                            onOpenHouseMap: _openHouseBlueprint,
                            onResetRoom: () {
                              widget.viewModel.resetCurrentRoomLayout();
                              _roomController.showBanner('Room layout reset!');
                            },
                            onDone: _roomController.exitDecorate,
                          ),
                      ],
                    ),
                  1 => CatAnatomy3DScreen(
                      cat: activeCat,
                      liveHeartRateBpm: _liveHeartRateBpm,
                      liveBreathRateRpm: _liveBreathRateRpm,
                      liveStatus: _liveStatus,
                      onSimulateMeal: () => widget.viewModel.simulatePhysiology(
                        stomachDelta: 28,
                        poopDelta: 24,
                      ),
                      onSimulateWater: () => widget.viewModel.simulatePhysiology(
                        bladderDelta: 30,
                      ),
                      onSendToLitter: (isPoop) => _triggerLitterVisit(
                        isPoop ? LitterWasteKind.poop : LitterWasteKind.pee,
                      ),
                    ),
                  2 => DecodeTab(catName: activeCat.name),
                  3 => CheckupTab(
                      catName: activeCat.name,
                      onOpenEmergency: _openEmergencySheet,
                    ),
                  _ => CareTab(
                      cat: activeCat,
                      onUpdateCatProfile: (updated) =>
                          widget.viewModel.saveCat(updated, isNew: false),
                    ),
                },
              ),

              // SLEEK ARCHITECTURAL 5-TAB BOTTOM DOCK (with proper iPhone Home Indicator SafeArea)
              Container(
                decoration: BoxDecoration(
                  color: _navIndex == 0 ? const Color(0xFF141210) : AtlasColors.paper,
                  border: Border(
                    top: BorderSide(
                      color: _navIndex == 0
                          ? const Color(0x28FFF2DC)
                          : AtlasColors.cocoa.withValues(alpha: 0.18),
                      width: 1.2,
                    ),
                  ),
                ),
                child: SafeArea(
                  top: false,
                  child: Row(
                    children: [
                      _BottomDockTab(
                        icon: Icons.cottage_outlined,
                        label: 'House',
                        selected: _navIndex == 0,
                        darkMode: _navIndex == 0,
                        onTap: () => setState(() => _navIndex = 0),
                      ),
                      _BottomDockTab(
                        icon: Icons.biotech_outlined,
                        label: 'Inside',
                        selected: _navIndex == 1,
                        darkMode: _navIndex == 0,
                        onTap: () => setState(() => _navIndex = 1),
                      ),
                      _BottomDockTab(
                        icon: Icons.auto_awesome_outlined,
                        label: 'Decode',
                        selected: _navIndex == 2,
                        darkMode: _navIndex == 0,
                        onTap: () => setState(() => _navIndex = 2),
                      ),
                      _BottomDockTab(
                        icon: Icons.medical_services_outlined,
                        label: 'Checkup',
                        selected: _navIndex == 3,
                        darkMode: _navIndex == 0,
                        onTap: () => setState(() => _navIndex = 3),
                      ),
                      _BottomDockTab(
                        icon: Icons.shield_outlined,
                        label: 'Care',
                        selected: _navIndex == 4,
                        darkMode: _navIndex == 0,
                        onTap: () => setState(() => _navIndex = 4),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _FloatingRoomAction extends StatelessWidget {
  const _FloatingRoomAction({
    required this.icon,
    required this.label,
    required this.bg,
    required this.fg,
    required this.onTap,
    this.border = const Color(0x38FFF4E0),
    this.badgeDot = false,
    this.badgeColor = AtlasColors.yuzu,
  });

  final IconData icon;
  final String label;
  final Color bg;
  final Color fg;
  final Color border;
  final VoidCallback onTap;
  final bool badgeDot;
  final Color badgeColor;

  @override
  Widget build(BuildContext context) {
    return Stack(
      clipBehavior: Clip.none,
      children: [
        GlassHudButton(
          backgroundColor: bg,
          borderColor: border,
          padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 8),
          radius: 14,
          onTap: onTap,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 16, color: fg),
              const SizedBox(width: 5),
              Text(
                label,
                style: AtlasText.body(size: 12.5, weight: FontWeight.w800, color: fg),
              ),
            ],
          ),
        ),
        if (badgeDot)
          Positioned(
            top: -2,
            right: -2,
            child: Container(
              width: 9,
              height: 9,
              decoration: BoxDecoration(
                color: badgeColor,
                shape: BoxShape.circle,
                border: Border.all(color: const Color(0xFF171513), width: 1.5),
              ),
            ),
          ),
      ],
    );
  }
}

class _CareActionTile extends StatelessWidget {
  const _CareActionTile({
    required this.icon,
    required this.label,
    required this.sub,
    required this.done,
    required this.accent,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final String sub;
  final bool done;
  final Color accent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: PixelButton(
        backgroundColor: done ? AtlasColors.matchaSoft : AtlasColors.paper,
        borderColor: done ? AtlasColors.matcha : AtlasColors.cocoa,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
        onTap: onTap,
        child: Row(
          children: [
            Icon(icon, size: 22, color: done ? AtlasColors.matcha : accent),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AtlasText.body(size: 13, weight: FontWeight.w900),
                  ),
                  Text(
                    sub,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AtlasText.pixel(
                      size: 9,
                      color: done ? AtlasColors.matcha : AtlasColors.inkSoft,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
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
          Text(icon, style: const TextStyle(fontSize: 12)),
          const SizedBox(width: 4),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(99),
              child: LinearProgressIndicator(
                value: (value / 100.0).clamp(0.0, 1.0),
                minHeight: 7,
                backgroundColor: AtlasColors.paperDeep,
                color: color,
              ),
            ),
          ),
          const SizedBox(width: 4),
          Text(
            '$value%',
            style: AtlasText.body(size: 11, weight: FontWeight.w800, color: AtlasColors.inkSoft),
          ),
        ],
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
    this.darkMode = false,
  });

  final IconData icon;
  final String label;
  final bool selected;
  final bool darkMode;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final activeColor = darkMode ? const Color(0xFFF3B06B) : AtlasColors.persimmon;
    final idleColor = darkMode ? const Color(0xFF9C948A) : AtlasColors.inkSoft;
    final activeBg = darkMode ? const Color(0x1CF3B06B) : AtlasColors.persimmonSoft;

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
            color: selected ? activeBg : Colors.transparent,
            border: selected
                ? Border(top: BorderSide(color: activeColor, width: 2.5))
                : null,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                icon,
                size: 21,
                color: selected ? activeColor : idleColor,
              ),
              const SizedBox(height: 2),
              Text(
                label,
                style: AtlasText.body(
                  size: 11.5,
                  weight: FontWeight.w800,
                  color: selected ? activeColor : idleColor,
                ),
              ),
            ],
          ),
        ),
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
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: AtlasColors.vermilionSoft,
        borderRadius: BorderRadius.circular(13),
        border: Border.all(color: AtlasColors.cocoa, width: 1.8),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 24,
            height: 24,
            decoration: BoxDecoration(
              color: AtlasColors.vermilion,
              borderRadius: BorderRadius.circular(7),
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
                Text(title, style: AtlasText.body(size: 13.5, weight: FontWeight.w800)),
                const SizedBox(height: 2),
                Text(detail, style: AtlasText.body(size: 12.5, color: AtlasColors.inkSoft)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
