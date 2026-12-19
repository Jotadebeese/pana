import 'package:material_ui/material_ui.dart';

import 'data/repositories/household_repository.dart';
import 'ui/core/theme/atlas_theme.dart';
import 'ui/features/room/view_models/room_view_model.dart';
import 'ui/features/room/views/room_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const FelineAtlasApp());
}

class FelineAtlasApp extends StatefulWidget {
  const FelineAtlasApp({super.key});

  @override
  State<FelineAtlasApp> createState() => _FelineAtlasAppState();
}

class _FelineAtlasAppState extends State<FelineAtlasApp> {
  late final RoomViewModel _viewModel;

  @override
  void initState() {
    super.initState();
    _viewModel = RoomViewModel(repository: HouseholdRepository())..init();
  }

  @override
  void dispose() {
    _viewModel.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Feline Atlas',
      debugShowCheckedModeBanner: false,
      theme: buildAtlasTheme(),
      home: FelineAtlasHomeScreen(viewModel: _viewModel),
    );
  }
}
