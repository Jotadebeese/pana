import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';

enum PanaSfx {
  tap('audio/tap.wav', 0.45),
  coin('audio/coin.wav', 0.55),
  purr('audio/purr.wav', 0.50),
  chirp('audio/chirp.wav', 0.55),
  feed('audio/feed.wav', 0.55),
  water('audio/water.wav', 0.55),
  bounce('audio/bounce.wav', 0.50),
  unlock('audio/unlock.wav', 0.65),
  bonk('audio/bonk.wav', 0.55),
  litterDig('audio/litter_dig.wav', 0.48),
  scoop('audio/scoop.wav', 0.55),
  heartbeat('audio/heartbeat.wav', 0.45);

  const PanaSfx(this.assetPath, this.volume);
  final String assetPath;
  final double volume;
}

/// Low-latency pooled native audio manager for cozy sound effects.
/// Fails silently in headless test environments without platform audio channels.
class PanaAudio {
  PanaAudio._();

  static final PanaAudio instance = PanaAudio._();

  bool _muted = false;
  bool get muted => _muted;

  final List<AudioPlayer> _pool = [];
  int _nextIdx = 0;
  DateTime _lastPurr = DateTime.fromMillisecondsSinceEpoch(0);
  DateTime _lastTap = DateTime.fromMillisecondsSinceEpoch(0);

  void setMuted(bool value) {
    _muted = value;
  }

  AudioPlayer _nextPlayer() {
    if (_pool.length < 4) {
      final p = AudioPlayer();
      if (!kIsWeb) {
        p.setPlayerMode(PlayerMode.lowLatency).catchError((_) {});
      }
      _pool.add(p);
      return p;
    }
    final p = _pool[_nextIdx % _pool.length];
    _nextIdx = (_nextIdx + 1) % _pool.length;
    return p;
  }

  Future<void> play(PanaSfx sfx) async {
    if (_muted) return;
    final now = DateTime.now();
    if (sfx == PanaSfx.purr && now.difference(_lastPurr).inMilliseconds < 420) {
      return;
    }
    if (sfx == PanaSfx.tap && now.difference(_lastTap).inMilliseconds < 55) {
      return;
    }
    if (sfx == PanaSfx.purr) _lastPurr = now;
    if (sfx == PanaSfx.tap) _lastTap = now;

    try {
      final player = _nextPlayer();
      await player.setVolume(sfx.volume);
      await player.play(AssetSource(sfx.assetPath));
    } catch (_) {
      // Safe fallback when running inside unit/widget tests or unsupported audio backends.
    }
  }
}
