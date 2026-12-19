import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../../domain/models/household_state.dart';

/// Repository abstracting local persistence for household data.
/// Backed by SharedPreferences in Stage 1; Stage 2/6 plugs binary sprite files
/// into application documents directory via path_provider without touching UI.
class HouseholdRepository {
  static const String _storageKey = 'feline_atlas_household_v1';

  Future<HouseholdState> load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_storageKey);
      if (raw == null || raw.isEmpty) {
        return HouseholdState.initial();
      }
      final decoded = jsonDecode(raw);
      if (decoded is Map<String, dynamic>) {
        return HouseholdState.fromJson(decoded);
      }
    } catch (_) {
      // Fall back cleanly if local storage is fresh or corrupted.
    }
    return HouseholdState.initial();
  }

  Future<void> save(HouseholdState state) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_storageKey, jsonEncode(state.toJson()));
    } catch (_) {
      // Ignore storage write errors on restricted environments.
    }
  }
}
