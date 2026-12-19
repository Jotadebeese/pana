import 'dart:async';
import 'dart:ui' as ui;

import 'package:flutter/services.dart';

/// Preloads and holds decoded GPU `ui.Image` textures for zero-jank 60/120fps pixel blitting.
class SpriteAtlasCache {
  final Map<String, ui.Image> _images = {};
  final Set<String> _loading = {};

  ui.Image? get(String assetPath) => _images[assetPath];

  Future<void> preloadAll(Iterable<String> assetPaths, {VoidCallback? onLoaded}) async {
    final futures = <Future<void>>[];
    for (final path in assetPaths) {
      if (_images.containsKey(path) || _loading.contains(path)) continue;
      _loading.add(path);
      futures.add(_loadOne(path, onLoaded));
    }
    if (futures.isNotEmpty) {
      await Future.wait(futures);
    }
  }

  Future<void> _loadOne(String assetPath, VoidCallback? onLoaded) async {
    try {
      final data = await rootBundle.load(assetPath);
      final codec = await ui.instantiateImageCodec(data.buffer.asUint8List());
      final frame = await codec.getNextFrame();
      _images[assetPath] = frame.image;
      onLoaded?.call();
    } catch (_) {
      // Missing optional asset; skip cleanly.
    } finally {
      _loading.remove(assetPath);
    }
  }

  void dispose() {
    for (final img in _images.values) {
      img.dispose();
    }
    _images.clear();
  }
}
