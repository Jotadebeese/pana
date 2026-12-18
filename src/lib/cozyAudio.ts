/**
 * Gentle, cozy Japanese pentatonic / wooden game UI chimes using pure Web Audio API.
 * Zero external audio assets needed; silently no-ops if muted or blocked.
 */
class CozySfxEngine {
  private ctx: AudioContext | null = null;
  private scratchNoiseBuf: AudioBuffer | null = null;
  public enabled = true;

  private ensureContext(): AudioContext | null {
    if (!this.enabled || typeof window === 'undefined') return null;
    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtx) return null;
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  private playTone(
    freq: number,
    durationSec: number,
    type: OscillatorType,
    volume: number,
    delaySec = 0
  ) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const now = ctx.currentTime + delaySec;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);

    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(volume, now + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + durationSec + 0.02);
  }

  private playSweep(
    startFreq: number,
    endFreq: number,
    durationSec: number,
    type: OscillatorType,
    volume: number,
    delaySec = 0
  ) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const now = ctx.currentTime + delaySec;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(startFreq, now);
    osc.frequency.exponentialRampToValueAtTime(endFreq, now + durationSec * 0.88);

    const attackSec = Math.min(0.012, durationSec * 0.25);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(volume, now + attackSec);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + durationSec + 0.02);
  }

  private getScratchNoiseBuffer(ctx: AudioContext): AudioBuffer | null {
    if (typeof ctx.createBuffer !== 'function') return null;
    if (!this.scratchNoiseBuf || this.scratchNoiseBuf.sampleRate !== ctx.sampleRate) {
      const length = Math.max(1, Math.floor(ctx.sampleRate * 0.065));
      const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
      const data = buffer.getChannelData(0);
      // Warm softened noise (simple 1-pole smoothing avoids harsh digital hiss)
      let prev = 0;
      for (let i = 0; i < length; i++) {
        const white = Math.random() * 2 - 1;
        prev = prev * 0.55 + white * 0.45;
        data[i] = prev;
      }
      this.scratchNoiseBuf = buffer;
    }
    return this.scratchNoiseBuf;
  }

  /** Soft wooden click for pixel tabs & buttons */
  playTap() {
    this.playTone(440, 0.06, 'triangle', 0.07);
    this.playTone(660, 0.045, 'sine', 0.04, 0.018);
  }

  /** Warm Japanese pentatonic chime when petting the cat */
  playPet() {
    // C5 -> E5 -> G5 soft cozy koto pluck
    this.playTone(523.25, 0.14, 'triangle', 0.08, 0);
    this.playTone(659.25, 0.14, 'triangle', 0.07, 0.065);
    this.playTone(783.99, 0.22, 'sine', 0.08, 0.13);
  }

  /** Bubbly water drop sound when adding wet food or water splash */
  playSplash() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(340, now);
    osc.frequency.exponentialRampToValueAtTime(760, now + 0.11);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(0.08, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.13);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.15);
  }

  /** Tiny lucky bell chime for Maneki-Neko or toy */
  playBell() {
    this.playTone(1046.5, 0.24, 'sine', 0.06, 0);
    this.playTone(1318.5, 0.28, 'sine', 0.05, 0.08);
  }

  /** Soft alert double-boop for emergency selection */
  playAlert() {
    this.playTone(330, 0.12, 'triangle', 0.08, 0);
    this.playTone(261.63, 0.18, 'triangle', 0.08, 0.11);
  }

  /** Cute double gentle crunch/pop for eating treats & meals */
  playMunch() {
    // First cozy "nom" pop
    this.playSweep(410, 235, 0.058, 'triangle', 0.072, 0);
    this.playSweep(740, 500, 0.034, 'sine', 0.04, 0.006);
    // Second slightly perkier "nom" pop
    this.playSweep(465, 275, 0.062, 'triangle', 0.075, 0.095);
    this.playSweep(820, 560, 0.036, 'sine', 0.044, 0.102);
  }

  /** Soft quick wood/rope rhythmic brush sound for scratching post */
  playScratch() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const noiseBuf = this.getScratchNoiseBuffer(ctx);
    const strokes = [0, 0.075, 0.15];

    strokes.forEach((delay, idx) => {
      const pitchShift = 1 + idx * 0.07;
      // Warm wooden post thump under each brush stroke
      this.playSweep(225 * pitchShift, 315 * pitchShift, 0.045, 'triangle', 0.042, delay);

      if (!noiseBuf) return;
      const now = ctx.currentTime + delay;
      const src = ctx.createBufferSource();
      src.buffer = noiseBuf;

      const filter = ctx.createBiquadFilter();
      filter.type = 'bandpass';
      filter.Q.setValueAtTime(2.4, now);
      filter.frequency.setValueAtTime(1150 * pitchShift, now);
      filter.frequency.exponentialRampToValueAtTime(1650 * pitchShift, now + 0.05);

      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(0.034, now + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.058);

      src.connect(filter);
      filter.connect(gain);
      gain.connect(ctx.destination);
      src.start(now);
      src.stop(now + 0.065);
    });
  }

  /** Playful bouncy rising sparkle chirp for pounces & combo milestones */
  playLaserPounce() {
    this.playSweep(420, 980, 0.115, 'sine', 0.065, 0);
    this.playSweep(660, 1180, 0.09, 'triangle', 0.046, 0.045);
    // Warm twinkling sparkle tail (E6 -> G6)
    this.playTone(1318.51, 0.14, 'sine', 0.042, 0.095);
    this.playTone(1567.98, 0.19, 'sine', 0.036, 0.14);
  }

  /** Joyful 4-note Kyoto pentatonic chime (C5-D5-G5-C6) for unlocks & new high scores */
  playLevelUp() {
    // C5 -> D5 -> G5 -> C6 warm koto/shrine chime arpeggio
    this.playTone(523.25, 0.2, 'triangle', 0.075, 0);
    this.playTone(587.33, 0.2, 'triangle', 0.075, 0.085);
    this.playTone(783.99, 0.25, 'triangle', 0.08, 0.17);
    this.playTone(1046.5, 0.42, 'triangle', 0.085, 0.265);
    // Gentle warm shimmer overtone on the final C6 chord
    this.playTone(1046.5, 0.5, 'sine', 0.045, 0.265);
    this.playTone(783.99, 0.38, 'sine', 0.032, 0.265);
  }
}

export const cozySfx = new CozySfxEngine();
