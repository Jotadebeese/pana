import 'package:feline_atlas/main.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  testWidgets('FelineAtlasApp renders mobile living room, care actions, and decorate tray cleanly',
      (WidgetTester tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() {
      tester.view.resetPhysicalSize();
      tester.view.resetDevicePixelRatio();
    });

    await tester.pumpWidget(const FelineAtlasApp());
    await tester.pump(const Duration(milliseconds: 200));

    // Top bar & main living room action dock
    expect(find.text('Mochi'), findsWidgets);
    expect(find.text('Feed'), findsOneWidget);
    expect(find.text('Water'), findsOneWidget);
    expect(find.text('Toss Toy'), findsOneWidget);
    expect(find.text('Decor'), findsOneWidget);
    expect(find.text('ER'), findsOneWidget);

    // Feed earns +5 Fish Coins (24 -> 29) and checks off Wet Meal
    await tester.tap(find.text('Feed'));
    await tester.pump(const Duration(milliseconds: 250));
    expect(find.text('Done ✓'), findsWidgets);
    expect(find.text('🐟 29'), findsOneWidget);

    // Open Decorate Mode and confirm furniture tray renders with zero overflow
    await tester.tap(find.text('Decor'));
    await tester.pump(const Duration(milliseconds: 250));
    expect(find.text('✋ Drag cats or items'), findsOneWidget);
    expect(find.text('Box'), findsOneWidget);

    // Buy & place Cardboard Box (10 Fish Coins: 29 -> 19)
    await tester.tap(find.text('Box'));
    await tester.pump(const Duration(milliseconds: 250));
    expect(find.text('🐟 19'), findsWidgets);

    // Exit Decorate Mode cleanly
    await tester.tap(find.text('Done'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Feed'), findsOneWidget);

    Future<void> pumpTransition() async {
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 450));
      await tester.pump(const Duration(milliseconds: 100));
    }

    // Open Room Themes sheet cleanly
    await tester.tap(find.text('Room').first);
    await pumpTransition();
    expect(find.text('Cozy Rooms'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.close));
    await pumpTransition();

    // Open Cat Studio sheet cleanly
    await tester.tap(find.text('Mochi').first);
    await pumpTransition();
    expect(find.text('My Cats (1/4)'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.close));
    await pumpTransition();

    // Emergency modal opens cleanly
    await tester.tap(find.text('ER'));
    await pumpTransition();
    expect(find.text('3 Signs Never to Wait On'), findsOneWidget);
  });
}
