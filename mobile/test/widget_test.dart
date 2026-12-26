import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:material_ui/material_ui.dart';
import 'package:pana/main.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  testWidgets(
      'PanaApp renders full-bleed multi-room house, 31-item build catalog, Decode, Checkup, Care & Taiyaki Catch cleanly',
      (WidgetTester tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() {
      tester.view.resetPhysicalSize();
      tester.view.resetDevicePixelRatio();
    });

    Future<void> pumpTransition() async {
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 420));
      await tester.pump(const Duration(milliseconds: 100));
    }

    await tester.pumpWidget(const PanaApp());
    await pumpTransition();

    // 1. Minimal full-bleed floating HUD
    expect(find.text('Mochi'), findsWidgets);
    expect(find.text('Kyoto Living'), findsOneWidget);
    expect(find.text('🐟 45'), findsOneWidget);
    expect(find.text('Care'), findsWidgets);
    expect(find.text('Play'), findsOneWidget);
    expect(find.text('Build'), findsOneWidget);

    // 2. Open House Blueprint Map & expand house by building Sakura Courtyard (-25 coins: 45 -> 20)
    await tester.tap(find.text('Kyoto Living'));
    await pumpTransition();
    expect(find.text('Mochi’s House'), findsOneWidget);
    expect(find.text('Sakura Garden'), findsOneWidget);
    await tester.tap(find.text('Sakura Garden'));
    await pumpTransition();
    expect(find.text('Sakura Garden'), findsOneWidget);
    expect(find.text('🐟 20'), findsOneWidget);

    // 3. Open Care sheet & feed (+5 coins: 20 -> 25)
    await tester.tap(find.text('Care').first);
    await pumpTransition();
    expect(find.text('Feed Meal'), findsOneWidget);
    await tester.tap(find.text('Feed Meal'));
    await pumpTransition();
    expect(find.text('🐟 25'), findsOneWidget);

    // 4. Enter Build mode & verify categorized catalog + buy Box (-10 coins: 25 -> 15)
    await tester.tap(find.text('Build'));
    await pumpTransition();
    expect(find.text('✋ Drag pets or items'), findsOneWidget);
    expect(find.text('Cozy'), findsOneWidget);
    expect(find.text('Box'), findsOneWidget);
    await tester.tap(find.text('Box'));
    await pumpTransition();
    expect(find.text('🐟 15'), findsWidgets);
    await tester.tap(find.text('Done ✓').first);
    await pumpTransition();

    // 5. Switch to Decode tab (Part 2A)
    await tester.tap(find.text('Decode'));
    await pumpTransition();
    expect(find.text('Decode Mochi'), findsOneWidget);
    expect(find.text('Question-Mark Tail'), findsOneWidget);

    // 6. Switch to Checkup tab (Part 2B: Feline Grimace Scale + Symptoms)
    await tester.tap(find.text('Checkup'));
    await pumpTransition();
    expect(find.text('Is Mochi Okay?'), findsOneWidget);
    expect(find.text('FELINE GRIMACE SCALE'), findsOneWidget);

    // 7. Switch to Care & Safety tab (Part 2C) and search "lily"
    await tester.tap(find.text('Care').last);
    await pumpTransition();
    expect(find.text('Mochi’s Care & Safety'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'lily');
    await pumpTransition();
    expect(find.textContaining('Lilies'), findsOneWidget);
    expect(find.text('TOXIC'), findsWidgets);

    // 8. Return to House, open Play sheet, and launch Taiyaki Catch Arcade
    await tester.tap(find.text('House'));
    await pumpTransition();
    await tester.tap(find.text('Play'));
    await pumpTransition();
    expect(find.text('Taiyaki Catch Arcade'), findsOneWidget);
    await tester.tap(find.text('Taiyaki Catch Arcade'));
    await pumpTransition();
    expect(find.text('Slide to catch treats · Dodge toxic lilies!'), findsOneWidget);
  });
}
